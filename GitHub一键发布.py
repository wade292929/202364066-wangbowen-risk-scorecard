# -*- coding: utf-8 -*-
"""202364066 王博闻 | 题目E | GitHub 一键发布（源码 + 可运行成果）

提交要求中的「程序类作品在 GitHub 发布、提交可登录访问链接」由本脚本完成。
凭据**只从环境变量读取**，不写入文件、不写入 .git/config、不打印。

用法（在交付包根目录，先设置环境变量）：
    set GITHUB_TOKEN=ghp_xxxxxxxxxxxxxxxxxxxx
    set GITHUB_USER=你的GitHub用户名
    python GitHub一键发布.py                 # 私有仓库 + 推送（默认，符合课程数据合规）
    python GitHub一键发布.py --public        # 公开仓库
    python GitHub一键发布.py --pages        # 公开仓库 + 开启 GitHub Pages（记分卡在线可访问）

前置：本机已装 git。脚本会自动初始化本地仓库（兼容从压缩包解压后直接发布）。
脚本会：校验/初始化 → 创建远端仓库 → 推送 main → 回读 API 验证可访问 → 打印验收链接。
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_DEFAULT = "202364066-wangbowen-risk-scorecard"
API = "https://api.github.com"
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
USER = os.environ.get("GITHUB_USER", "").strip()
PUBLIC = "--public" in sys.argv or "--pages" in sys.argv
PAGES = "--pages" in sys.argv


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
        return e.code, json.loads(e.read().decode() or "{}")


def main():
    print("=" * 66)
    print("202364066 王博闻 · 题目E · GitHub 发布")
    print("=" * 66)
    if not TOKEN:
        print("""
未检测到 GITHUB_TOKEN。请先申请 Personal Access Token（勾选 repo 权限）：
  GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic)
然后在命令行执行（不要发给任何人、不要写进文件）：
  set GITHUB_TOKEN=ghp_你的token
  set GITHUB_USER=你的用户名
  python GitHub一键发布.py
""")
        return 2
    if not USER:
        USER = git("config", "user.name", check=False) or ""
    if not USER:
        print("未检测到 GITHUB_USER，且 git config user.name 为空，请显式设置。")
        return 2

    if not (ROOT / ".git").exists():
        # 兼容从资料压缩包解压后直接发布的场景
        print("[0] 未发现 .git，自动初始化本地仓库并提交")
        git("init", "-q")
        if not git("config", "user.name", check=False):
            git("config", "user.name", USER)
        if not git("config", "user.email", check=False):
            git("config", "user.email", f"{USER}@users.noreply.github.com")
        git("add", ".")
        r = subprocess.run(["git", "commit", "-q", "-m",
                            "feat: 题目E 上市公司财务风险预警与可解释记分卡（202364066 王博闻）"],
                           cwd=str(ROOT), capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print("    本地提交失败：" + r.stderr.strip()[-300:])
            return 2
    branch = git("branch", "--show-current") or "main"
    status = git("status", "--porcelain")
    if status:
        print("工作区有未提交改动，请先 git add . && git commit。未提交文件：")
        print(status[:500])
        return 2

    repo = os.environ.get("GITHUB_REPO", REPO_DEFAULT)
    print(f"\n[1] 创建远端仓库 {USER}/{repo}（{'public' if PUBLIC else 'private'}）")
    code, body = api("POST", "/user/repos", {
        "name": repo,
        "private": not PUBLIC,
        "description": "《人工智能工具应用实践》期末大作业｜题目E 上市公司财务风险预警与可解释记分卡｜202364066 王博闻",
        "has_issues": False, "has_wiki": False,
    })
    if code == 201:
        print("    已创建")
    elif code == 422 and "already exists" in json.dumps(body, ensure_ascii=False):
        print("    仓库已存在，沿用")
    else:
        print(f"    创建失败 HTTP {code}: {json.dumps(body, ensure_ascii=False)[:300]}")
        return 1

    print("[2] 推送源码（token 仅在本次命令行使用，不落盘）")
    push_url = f"https://{USER}:{TOKEN}@github.com/{USER}/{repo}.git"
    r = subprocess.run(["git", "push", "-u", push_url, f"{branch}:main"], cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("    " + (r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr.strip()[:200]))
    if r.returncode != 0:
        print("    推送失败：" + r.stderr.strip()[-400:])
        return 1
    # 把 remote 改写为不含凭据的干净 URL
    clean = f"https://github.com/{USER}/{repo}.git"
    existing = git("remote", check=False)
    if "origin" in existing.split():
        git("remote", "set-url", "origin", clean)
    else:
        git("remote", "add", "origin", clean)

    if PAGES:
        print("[3] 开启 GitHub Pages（03_应用 目录）")
        code, body = api("POST", f"/repos/{USER}/{repo}/pages",
                         {"source": {"branch": "main", "path": "/03_应用"}})
        print("    " + ("已提交 Pages 配置" if code in (201, 204) else f"HTTP {code}，可稍后在仓库 Settings→Pages 手动开启"))
        pages_url = f"https://{USER}.github.io/{repo}/index.html"
    else:
        pages_url = "（私有仓库未开启 Pages；本地双击 03_应用/index.html 即可运行）"

    print("[4] 回读验证仓库可访问")
    code, body = api("GET", f"/repos/{USER}/{repo}")
    ok = code == 200 and body.get("name") == repo
    print("    " + ("验证通过" if ok else f"验证异常 HTTP {code}"))

    print("\n" + "=" * 66)
    print("提交用链接（写入《提交与验收清单.md》或直接粘贴到作业系统）：")
    print(f"  GitHub 登录入口：https://github.com/login")
    print(f"  仓库地址（登录后访问）：https://github.com/{USER}/{repo}")
    print(f"  源码下载：https://github.com/{USER}/{repo}/archive/refs/heads/main.zip")
    print(f"  记分卡在线预览：{pages_url}")
    print(f"  仓库可见性：{'public' if PUBLIC else 'private'}")
    print("\n若仓库为 private，请在 仓库 Settings → Collaborators 邀请指导教师账号，")
    print("或改为 --public 后重跑；否则教师将无法用其账号登录访问。")
    print("=" * 66)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
