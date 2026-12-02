<p align="center"><img src="petai-logo.png" width="160" alt="PETAI"></p>

<h1 align="center">PETAI</h1>

<p align="center">一个像素风吉祥物,在 Windows 上始终置顶显示你的 <b>Claude Code</b> 和 <b>Codex</b> 用量限额,并对它们正在做的事做出反应。</p>

<p align="center"><a href="../README.md">English</a> · <a href="README.pt.md">Português</a> · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a> · <a href="README.de.md">Deutsch</a> · <b>简体中文</b> · <a href="README.ja.md">日本語</a> · <a href="README.ru.md">Русский</a></p>

> 非官方项目,与 Anthropic 或 OpenAI 无任何关联。

## 预览

![PETAI](img/zh/preview.gif)

![PETAI 条形模式,Claude 和 Codex 正在工作](img/zh/bar.png)

![两个吉祥物互相讲笑话](img/zh/joke.png)

## 显示内容

| | Claude Code | Codex |
|---|---|---|
| 出现条件 | 你已登录 `claude` | 你已登录 `codex` |
| 用量 | 5 小时会话和每周(7d)限额,并显示重置倒计时 | 5 小时会话和每周(7d)限额,并显示重置倒计时 |
| 进度条 | 橙色 | 蓝色 |
| 吉祥物 | 橙色,对 Claude 正在做的事做出反应 | 同一个吉祥物,黑色配蓝色眼睛,对 Codex 做出反应 |

- **只登录了其中一个:** 只显示该项。**两个都没登录:** 不显示用量,并提示你在 CLI 中运行 `claude` 或 `codex`。
- **两个都已登录:** Claude 在上一行,Codex 在下一行。两个吉祥物共处同一场景,会互相打招呼,对方完成任务时一起庆祝,还会互相讲笑话。只有一个吉祥物时,它会把笑话讲给你听(菜单中的“讲个笑话”)。
- 场景中的太阳、月亮和星星与现实时间同步,还有**真实天气**(下雨时它会撑着伞)和视觉特效。这一切都可以在菜单中关闭。
- **场景与你所在的地方相符:**乡村(谷仓、风车)、小镇(房屋、教堂)或大城市(夜晚亮灯的高楼),可带或不带海(沙滩、棕榈树、小船)。根据位置自动识别,也可在菜单 > *场景* 中选择。
- **用量到 100%?** 对应的吉祥物会快速休个假:离开画面,只剩一块挂着的“马上回来”牌子,它那一行会一直显示“马上回来”,直到额度重置。
- **条形**模式(位于屏幕顶部,可调整宽度和高度)或**卡片**模式。
- 只使用 Python 标准库(tkinter)。无需 `pip`,也不用 Electron。

## 语言

PETAI 会自动选择你的 Windows 语言,找不到时回退为英语。你可以通过右键菜单 > **语言** 更改:English、Português、Español、Français、Deutsch、简体中文、日本語、Русский。每种语言都有各自的吉祥物笑话。

## 安装

双击 **`Instalar.cmd`**(或 `setup.pyw`)。向导会询问安装文件夹、快捷方式、是否随 Windows 启动以及外观,并且只为当前用户安装,无需管理员权限(`%LOCALAPPDATA%\Programs\ClaudePet`)。卸载:设置 > 应用,或运行 `setup.pyw --uninstall`。

静默安装:

```powershell
pythonw setup.pyw --silent --no-launch
pythonw setup.pyw --uninstall --silent --purge
```

需要 Windows 10/11 以及带 tkinter 的 Python 3。如果没有 Python,`Instalar.cmd` 会提议通过 `winget` 安装 3.12。

## 使用

无需安装:**`Abrir.cmd`**(或 `pythonw claudepet.pyw`;`pythonw claudebar.py` 只打开条形窗口,不带吉祥物)。

- 拖动可移动位置;拖动**右边缘**可调整宽度,拖动**下边缘**可调整高度(场景和吉祥物会随之缩放);点击用量可打开面板。
- 右键:菜单(条形/卡片、校准、笑话、显示 Codex、语言、更新、始终置顶)。
- `–` 最小化到托盘;同一时间只运行一个实例。
- 设置保存在 `%APPDATA%\ClaudeBar\`。

## 数据来源

- **Claude:** 使用 Claude Code 的登录凭据(`~\.claude\.credentials.json`)请求 `GET api.anthropic.com/api/oauth/usage`。这是未公开文档的接口,可能会变化。每 5 分钟轮询一次;失败时保留上一次的真实值。没有 API 时,会根据 `~\.claude\projects` 在本地估算(用 `~` 标记)。如果令牌过期,请在 `claude` 中运行 `/login`。
- **Codex:** 仅在本地读取 `~\.codex\sessions` 中会话文件的 `rate_limits` 字段,不联网。Codex 记录下该时间窗口的首次使用后,限额才会显示。
- 吉祥物通过读取对话记录来推断状态。**不会安装任何 hook**,也不会修改 Claude Code 或 Codex 的任何设置。

## 安全与隐私

- Claude 令牌从本地文件读取,并**仅**发送到 `api.anthropic.com`(HTTPS)。它不会被存储或写入日志。Codex 登录只做检查(是否存在),绝不会发送到任何地方。
- **天气(可选,默认开启):** 会查询 `ipwho.is`(你的公网 IP)和 `api.open-meteo.com`(经纬度取整到约 11 公里)。若要避免 IP 查询,请使用“设置天气位置...”;若要关闭,请取消勾选“场景显示真实天气(使用大致位置)”。
- **场景(与天气同一开关):**偶尔会用同样取整的经纬度(约 11 公里)查询 `nominatim.openstreetmap.org`(地点类型/人口)和 `marine-api.open-meteo.com`(附近是否有海)。也可在菜单中手动设置,这样不会发起任何查询。
- 除天气外:没有遥测,运行时也不下载任何内容。应用只读取 `~\.claude` 和 `~\.codex`,只写入 `%APPDATA%\ClaudeBar`。
- 以 Python 代码形式发布,没有 `.exe`,因此不会触发杀毒软件拦截。

## 自动更新

启动 20 秒后检查仓库,之后每 6 小时检查一次。如果有新版本,会下载、校验并在原位置重启。菜单:开/关、“立即检查更新”和“撤销上次更新”。

安全性([`updater.py`](../updater.py)):只接受 `Math-benites/petai` 和 GitHub 主机;每个文件都必须与 `MANIFEST.sha256` 匹配;只安装 `.py`、`.pyw`、`.svg`、`.md`、`.txt`、`LICENSE` 和 `VERSION`;先检查语法;任何失败都会保持原状;带有 `.git` 的文件夹永远不会被更新。真实性依赖于 GitHub 的 HTTPS 和仓库所有者的账号;如果这对你不够,请关闭自动更新。

**发布新版本(维护者):** 编辑 `VERSION`,运行 `python tools/make_manifest.py`,然后提交并推送。要添加新语言?添加 `locales/<code>.py`(复制 `locales/en.py`),在 `i18n.py` 中登记,然后运行 `python tools/check_locale.py <code>`。

## 许可证

- **代码**(`claudebar.py`、`claudepet.pyw`、`tray.py`、`updater.py`、`i18n.py`、`locales/`):MIT,见 [`LICENSE`](../LICENSE)。场景和动画改编自 [claude-desktop-pet](https://github.com/Harriszed/claude-desktop-pet)(MIT,© 2026 Harriszed)。
- **吉祥物美术**(`pet-assets/*.svg`):**不是** MIT。该角色属于 Anthropic,没有再分发许可;仅限个人使用。详情见 [`pet-assets/NOTICE.md`](../pet-assets/NOTICE.md)。如果你 fork 本项目,请替换美术素材或征求许可。
