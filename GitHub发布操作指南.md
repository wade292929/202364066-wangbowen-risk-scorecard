# GitHub 发布 · 手把手操作指南（202364066 王博闻）

> 目标：把程序类作品发布到 GitHub，拿到可提交、可登录访问的链接。
> **最简单的方式：双击 `publish.bat`，全程按屏幕提示做，不用手敲任何环境变量。**
> 全程约 3 分钟。若没有 GitHub 账号，先花 2 分钟注册：https://github.com/signup

---

## 第 1 步｜申请一次性的 PAT（相当于临时密码）

1. 浏览器登录 https://github.com
2. 右上角头像 → **Settings**
3. 左侧菜单拉到最底 → **Developer settings**
4. **Personal access tokens** → **Tokens (classic)**（不要用 fine-grained）
5. **Generate new token** → **Generate new token (classic)**
6. 填写：
   - `Note`：`course-homework-202364066`
   - `Expiration`：`30 days`（交完作业即可吊销）
   - 勾选 **`repo`** 这一整组权限（创建/推送仓库必须）
7. 拉到页面底部点 **Generate token**
8. 复制出现的 `ghp_...` 字符串 —— **只显示这一次**，先暂存到记事本，用完删掉

> PAT 等同账号密码：不要发给别人、不要截图、不要写进任何文件、不要提交到仓库。

## 第 2 步｜双击运行

打开交付包目录 `C:\Users\zxt13\Desktop\202364066_王博闻_E\`，**双击 `publish.bat`**（黑色的命令行窗口会弹出）。依次回答三个问题：

| 屏幕提示 | 你要做什么 |
|---|---|
| `GitHub Personal Access Token:` | 在窗口里**点鼠标右键 → 粘贴**（`Ctrl+V` 在老式 cmd 窗口可能无效）；输入**不会显示任何字符**，这是正常的安全设计，粘完直接回车 |
| `GitHub 用户名（直接回车默认 breeze333-c）:` | 若 `breeze333-c` 就是你的账号，直接回车；否则输入你的 GitHub 用户名后回车 |
| `是否建公开仓库？[y/N]:` | 见下方选择 |

**关于最后一个问题怎么选：**

- 输 **`y`**（公开）：教师打开链接**无需登录**即可看源码和报告，最省事，符合"提交登录链接并确保能有效登录"里的免登录验收。数据全是虚构公司编号的模拟脱敏数据。
- **直接回车**（N，私有，默认）：符合《03_学术诚信与数据合规》里"课程数据不公开发布"的条款，但**必须额外做第 4 步邀请教师**，否则教师用自己的账号登录也看不到，会被判"链接无法访问"。

## 第 3 步｜等它跑完，复制链接

脚本会自动完成：验证 PAT → 创建仓库 → **把真实链接自动回填进 `提交与验收清单.md`** → 本地提交 → 推送 → 回读 API 验证仓库确实可访问。

看到 `验证通过（仓库确实存在且可访问）` 就成功了。窗口最后会打印：

```
登录入口    ：https://github.com/login
仓库地址    ：https://github.com/<你的用户名>/202364066-wangbowen-risk-scorecard
源码下载    ：https://github.com/<你的用户名>/202364066-wangbowen-risk-scorecard/archive/refs/heads/main.zip
在线预览    ：...（双击 03_应用/index.html 等效）
可见性      ：public / private
```

窗口会 `pause` 停留，方便你选中复制。`提交与验收清单.md` 第六节也已自动写好同样的链接，直接把那一段贴到作业系统即可。

> 作业系统若只允许填一个链接，填**仓库地址**；若另有"登录链接"一栏，填 `https://github.com/login`。
> 记分卡是单文件静态页面，**本身没有账号体系、不需要登录**，双击 `03_应用/index.html` 就能逐项验收。

## 第 4 步｜仅当第 2 步选了「私有」时必做

浏览器打开仓库 → **Settings** → **Collaborators** → **Add people** → 输入指导教师的 GitHub 账号并发出邀请。
或者干脆回到第 2 步，重新双击 `publish.bat` 并输 `y`，改成公开仓库（脚本可重复运行，幂等）。

**验收自测**：用浏览器无痕窗口打开仓库地址。公开仓库应能直接看到全部文件；私有仓库应确认教师账号已被邀请，否则就是"链接有效但登不进去"。

## 常见问题

| 现象 | 原因与处理 |
|---|---|
| `PAT 校验失败（HTTP 401）` | token 复制不完整 / 已过期 / 没勾 `repo`；重新生成 Tokens (classic) 再试 |
| `HTTP 404` 或提示 fine-grained | 用了细粒度 token，改用 **Tokens (classic)** |
| `创建失败 HTTP 422` | 通常是已存在同名仓库，脚本会自动沿用；若里面是别的内容，重跑前先设 `set GITHUB_REPO=换个名字` |
| `non-fast-forward` | 远端仓库已有无关提交，换个新仓库名重跑（脚本不会强推，避免覆盖） |
| `网络不可达` | 检查代理/网络；本机此前实测 `https://api.github.com/rate_limit` 返回 200，是通的 |
| 中文显示成乱码 | 不影响功能；`publish.bat` 已设 `chcp 65001`，可重开窗口再试 |
| 在 Git Bash 里 `set GITHUB_TOKEN=xxx` 没生效 | **`set` 是 CMD 写法，bash 里要用 `export`**；最省事还是直接双击 `publish.bat` |

## 命令行方式（可选，给熟悉终端的人）

```bat
:: CMD
cd /d "C:\Users\zxt13\Desktop\202364066_王博闻_E"
set GITHUB_TOKEN=ghp_你的token
set GITHUB_USER=你的用户名
python GitHub一键发布.py --public
```

```bash
# Git Bash（注意是 export，不是 set）
cd "C:/Users/zxt13/Desktop/202364066_王博闻_E"
export GITHUB_TOKEN=ghp_你的token
export GITHUB_USER=你的用户名
python GitHub一键发布.py --public
```

参数：`--public` 建公开仓库；`--pages` 公开仓库并开启 GitHub Pages（生成记分卡在线预览链接）；`--no-prompt` 无人值守（凭据必须来自环境变量）。

> 关于在线预览：GitHub Pages 的源目录只接受仓库根目录 `/` 或 `/docs`，不接受 `03_应用` 这类自定义目录。因此脚本在 `--pages` 模式下会把单文件记分卡复制一份到仓库根目录 `index.html`，与 `03_应用/index.html` 内容完全相同；首次构建约需 1—2 分钟，未生效时双击 `03_应用/index.html` 即可等效验收。

## 收尾（安全）

作业提交完成后，到 GitHub → Settings → Developer settings → Personal access tokens，**Revoke** 掉这个临时 token。脚本不会把 token 写进任何文件，输出里也会把 token 替换成 `***TOKEN***`。

> 即使暂时不发布 GitHub，压缩包内源码、数据、报告、过程留痕也是完整的，不影响本地验收；但作业要求里明确写了程序类需在 GitHub 发布，建议完成这一步。
