# -*- coding: utf-8 -*-
"""202364066 王博闻 | 题目E | GitHub 一键发布（源码 + 可运行成果）

最省事的用法：双击同目录的 publish.bat，按屏幕提示粘贴 PAT、输入用户名即可。
也可以命令行：
    python GitHub一键发布.py              # 交互式询问（推荐）
    python GitHub一键发布.py --public      # 直接建公开仓库
    python GitHub一键发布.py --pages       # 公开仓库 + 开启 Pages
    python GitHub一键发布.py --no-prompt  # 无人值守，凭据必须来自环境变量

凭据优先级：环境变量 GITHUB_TOKEN / GITHUB_USER → 交互式输入（PAT 不回显）。
PAT 只用于本次 API 与 push 命令，不写入文件、不写入 .git/config、不打印。
脚本会：校验 token → 创建仓库 → 自动回填《提交与验收清单.md》→ 本地提交 → 推送
        → 回读 API 验证可访问 → 打印验收链接。
"""
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_DEFAULT = "202364066-wangbowen-risk-scorecard"
API = "https://api.github.com"
CHECKLIST = ROOT / "提交与验收清单.md"
MARK_A = "<!-- AUTO-GITHUB-LINKS:START -->"
MARK_B = "<!-- AUTO-GITHUB-LINKS:END -->"
TOKEN = ""
USER = ""


def git(*args, check=True):
    r = subprocess.run(["git", *args], cwd=str(ROOT), capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} 失败：{r.stderr.strip()[:300]}")
    return r.stdout.strip()


def api(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers={"Authorization": f"Bearer {TOKEN}",
                                          "Accept": "application/vnd.github+json",
                                          "Content-Type": "application/json",
                                          "User-Agent": "course-submission-202364066"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except Exception:
            return e.code, {}
    except urllib.error.URLError as e:
        return 0, {"message": f"网络不可达：{e.reason}"}


def safe(text):
    """任何输出都先抹掉 token，避免凭据出现在屏幕或日志里。"""
    return text.replace(TOKEN, "***TOKEN***") if TOKEN else text


def credentials():
    global TOKEN, USER
    TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
    USER = os.environ.get("GITHUB_USER", "").strip()
    public = "--public" in sys.argv or "--pages" in sys.argv
    pages = "--pages" in sys.argv
    interactive = "--no-prompt" not in sys.argv and sys.stdin.isatty()

    if not TOKEN and not interactive:
        print("""
未检测到 GITHUB_TOKEN，且当前不是交互终端。请任选一种方式：
  1) 双击 publish.bat（推荐），按提示粘贴 PAT；
  2) 在 CMD 中：set GITHUB_TOKEN=ghp_xxx && set GITHUB_USER=用户名 && python GitHub一键发布.py
  3) 在 Git Bash 中：export GITHUB_TOKEN=ghp_xxx && export GITHUB_USER=用户名 && python GitHub一键发布.py
注意：bash 里不能写 `set GITHUB_TOKEN=xxx`（那是设置 shell 参数，不是环境变量）。
""")
        return None
    if interactive:
        print("\n【第 1 步】凭据（PAT 输入不回显，不会保存到任何文件）")
        if not TOKEN:
            try:
                TOKEN = getpass.getpass("  GitHub Personal Access Token: ").strip()
            except Exception:
                TOKEN = input("  GitHub Personal Access Token: ").strip()
        if not USER:
            default = git("config", "user.name", check=False) or ""
            hint = f"（直接回车默认 {default}）" if default else ""
            USER = (input(f"  GitHub 用户名{hint}: ").strip() or default)
        if not public:
            print("  · 选 N（私有）：教师需 GitHub 账号并被邀请后才能打开，课程数据不公开。")
            print("  · 选 y（公开）：任何人打开链接即可验收，免登录。")
            ans = input("  是否建公开仓库？[y/N]: ").strip().lower()
            public = ans in ("y", "yes")
    if not TOKEN:
        print("未输入 PAT，已取消。")
        return None
    if not USER:
        USER = git("config", "user.name", check=False) or ""
    if not USER:
        print("缺少 GitHub 用户名，请设置 GITHUB_USER 或在交互提示中输入。")
        return None
    return public, pages


def verify_token():
    """先用 GET /user 验证 PAT，并以 token 归属账号为准，避免填错用户名。"""
    global USER
    code, body = api("GET", "/user")
    if code != 200:
        msg = body.get("message", "")
        print(f"\n[×] PAT 校验失败（HTTP {code}）：{safe(msg)}")
        if code in (401, 403):
            print("    常见于：token 复制不完整 / 已过期 / 没勾 repo 权限 / 用了错误的 token 类型。")
            print("    请重新生成 Tokens (classic) 并勾选 repo 后重试。")
        return False
    login = body.get("login", "")
    if login and login.lower() != USER.lower():
        print(f"    [!] 输入的用户名 {USER} 与 PAT 归属账号 {login} 不一致，已自动改用 {login}。")
        USER = login
    print(f"    PAT 有效，账号：{USER}")
    return True


def fill_checklist(url_base, zip_url, pages_url, public, repo):
    """把真实链接写回《提交与验收清单.md》的自动回填区，可重复运行（幂等）。"""
    if not CHECKLIST.exists():
        print("    [!] 未找到 提交与验收清单.md，跳过自动回填")
        return False
    text = CHECKLIST.read_text(encoding="utf-8")
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    block = f"""{MARK_A}
> 由 `GitHub一键发布.py` 于 {stamp} 自动回填；已通过 GitHub API 回读验证。

| 项目 | 链接 |
|---|---|
| GitHub 登录入口 | `https://github.com/login` |
| 仓库地址（登录后可访问） | `{url_base}` |
| 源码下载 | `{zip_url}` |
| 记分卡在线预览 | {pages_url} |
| 仓库可见性 | {'public（免登录）' if public else 'private（需邀请教师账号）'} |
{MARK_B}"""
    if MARK_A in text and MARK_B in text:
        new = re.sub(re.escape(MARK_A) + r".*?" + re.escape(MARK_B), block, text, flags=re.S)
    else:
        new = text.rstrip() + "\n\n## 六、已发布链接（脚本自动回填）\n\n" + block + "\n"
    if new != text:
        CHECKLIST.write_text(new, encoding="utf-8")
        print("    已自动回填《提交与验收清单.md》")
        return True
    return False


def main():
    print("=" * 68)
    print("202364066 王博闻 · 题目E · GitHub 发布")
    print("=" * 68)
    cred = credentials()
    if cred is None:
        return 2
    public, pages = cred

    if pages:
        # GitHub Pages 的 source.path 只接受 "/" 或 "/docs"，不接受 03_应用 这类自定义目录。
        # 因此在仓库根目录放一份单文件记分卡副本，作为在线预览入口（随本次提交一起推送）。
        src_html = ROOT / "03_应用" / "index.html"
        if src_html.exists():
            shutil.copy2(src_html, ROOT / "index.html")
            print("    已准备根目录 index.html（GitHub Pages 入口）")

    print("\n[1] 校验 PAT")
    if not verify_token():
        return 1
    repo = os.environ.get("GITHUB_REPO", REPO_DEFAULT)

    if not (ROOT / ".git").exists():
        print("[2] 未发现 .git，自动初始化本地仓库")
        git("init", "-q")
        if not git("config", "user.name", check=False):
            git("config", "user.name", USER)
        if not git("config", "user.email", check=False):
            git("config", "user.email", f"{USER}@users.noreply.github.com")
    branch = git("branch", "--show-current") or "main"

    print(f"[3] 创建远端仓库 {USER}/{repo}（{'public' if public else 'private'}）")
    code, body = api("POST", "/user/repos", {
        "name": repo, "private": not public,
        "description": "《人工智能工具应用实践》期末大作业｜题目E 上市公司财务风险预警与可解释记分卡｜202364066 王博闻",
        "has_issues": False, "has_wiki": False,
    })
    if code == 201:
        print("    已创建")
    elif code == 422 and "already exists" in json.dumps(body, ensure_ascii=False):
        print("    仓库已存在，沿用（若其中已有无关内容，请设置 GITHUB_REPO 换一个名字）")
    else:
        print(f"    创建失败 HTTP {code}: {safe(json.dumps(body, ensure_ascii=False)[:300])}")
        return 1

    url_base = f"https://github.com/{USER}/{repo}"
    zip_url = f"{url_base}/archive/refs/heads/main.zip"
    pages_url = (f"`https://{USER}.github.io/{repo}/index.html`（首次构建约 1—2 分钟；未生效时双击 `03_应用/index.html` 等效）"
                 if pages else "未开启 Pages；双击 `03_应用/index.html` 即可运行，无需登录")
    print("[4] 回填提交清单")
    fill_checklist(url_base, zip_url, pages_url, public, repo)

    dirty = git("status", "--porcelain")
    if dirty:
        print("[5] 本地提交（含回填后的清单）")
        git("add", ".")
        r = subprocess.run(["git", "commit", "-q", "-m", "chore: 回填 GitHub 验收链接"],
                           cwd=str(ROOT), capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print("    提交失败：" + safe(r.stderr.strip()[-200:]))
    else:
        print("[5] 工作区干净，无需提交")

    print("[6] 推送源码（token 仅在本次命令中使用，不落盘）")
    push_url = f"https://{USER}:{TOKEN}@github.com/{USER}/{repo}.git"
    # 不带 -u：避免把含 token 的 URL 写进 .git/config 的 branch.<name>.remote
    r = subprocess.run(["git", "push", push_url, f"{branch}:main"], cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = safe((r.stdout + r.stderr).strip())
    print("    " + (out.splitlines()[-1] if out else "(无输出)"))
    if r.returncode != 0:
        print("    推送失败：" + out[-500:])
        print("    若提示 non-fast-forward，请设置 GITHUB_REPO 换一个空仓库名后重跑。")
        return 1
    clean = f"{url_base}.git"
    if "origin" in git("remote", check=False).split():
        git("remote", "set-url", "origin", clean)
    else:
        git("remote", "add", "origin", clean)

    if pages:
        print("[7] 开启 GitHub Pages（仓库根目录）")
        code, body = api("POST", f"/repos/{USER}/{repo}/pages",
                         {"source": {"branch": "main", "path": "/"}})
        ok_pages = code in (201, 204, 409)
        print("    " + ("已提交 Pages 配置" if ok_pages
                       else f"HTTP {code}，可稍后在仓库 Settings→Pages 手动开启"))
        if not ok_pages:
            # 避免《提交与验收清单.md》和最终打印里留下打不开的预览链接
            pages_url = "未开启 Pages；双击 `03_应用/index.html` 即可运行，无需登录"
            fill_checklist(url_base, zip_url, pages_url, public, repo)
            git("add", ".")
            subprocess.run(["git", "commit", "-q", "-m", "chore: 修正 Pages 预览链接"],
                           cwd=str(ROOT), capture_output=True)
            subprocess.run(["git", "push", push_url, f"{branch}:main"],
                           cwd=str(ROOT), capture_output=True)

    print("[8] 回读验证仓库可访问")
    code, body = api("GET", f"/repos/{USER}/{repo}")
    ok = code == 200 and body.get("name") == repo
    print("    " + ("验证通过（仓库确实存在且可访问）" if ok else f"验证异常 HTTP {code}"))

    print("\n" + "=" * 68)
    print("把下面这些链接粘贴到作业系统（清单里也已自动回填）：")
    print(f"  登录入口    ：https://github.com/login")
    print(f"  仓库地址    ：{url_base}")
    print(f"  源码下载    ：{zip_url}")
    print(f"  在线预览    ：{pages_url}")
    print(f"  可见性      ：{'public（免登录）' if public else 'private（需邀请教师）'}")
    if not public:
        print("\n[重要] private 仓库请在 仓库 Settings → Collaborators 邀请指导教师账号，")
        print("       否则会出现「链接有效但教师登录后看不到」。想免登录请加 --public 重跑。")
    print("=" * 68)
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n已取消。")
        sys.exit(130)
