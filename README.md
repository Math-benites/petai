<p align="center"><img src="docs/petai-logo.png" width="160" alt="PETAI"></p>

<h1 align="center">PETAI</h1>

<p align="center">Two tiny always-on-top pills for Windows: your <b>Claude Code</b> and <b>Codex</b> usage limits next to an animated pixel mascot that reacts to what each tool is doing.</p>

<p align="center"><b>English</b> · <a href="docs/README.pt.md">Português</a></p>

> Unofficial project, not affiliated with Anthropic or OpenAI.

## What it is

A small pill per tool, meant to be tucked over your window title bar or system bar:

```
[mascot] ● 2h 14m · 37% | ● 4d 5h · 63%
```

- **Claude pill:** orange mascot. **Codex pill:** blue mascot with black eyes. The Codex pill only shows up if you are signed in to `codex` (and can be turned off in the menu).
- Each value is the time left until the reset (5-hour session, then the week) and the usage. The dot is **green up to 60%**, **yellow above 60%** and **red above 80%**. Estimates (no real data from the API) are marked with `~`.
- The mascot reacts to what the tool is doing (working, idle, done, asleep at 100% of the limit) by reading the local transcripts. **No hook is installed** and no Claude Code or Codex setting is changed.
- Python standard library only (tkinter). No `pip`, no Electron.

## Install

Double-click **`Instalar.cmd`** (or `setup.pyw`). The wizard asks for the folder, shortcuts and whether to start with Windows, and installs for your user only, no administrator needed (`%LOCALAPPDATA%\Programs\ClaudePet`). To uninstall: Settings > Apps, or `setup.pyw --uninstall`.

```powershell
pythonw setup.pyw --silent --no-launch
pythonw setup.pyw --uninstall --silent --purge
```

Requires Windows 10/11 and Python 3 with tkinter. Without Python, `Instalar.cmd` offers to install 3.12 through `winget`. Without installing: **`Abrir.cmd`** (or `pythonw claudepet.pyw`).

## Use

- Drag a pill to move it (each one remembers its place). Right-click: size (tiny / small / medium), reset times on/off (shows `5h: 37% | W: 63%` instead), refresh, tell a joke, jokes on/off, show Codex, updates, minimize to tray, quit.
- The tray icon hides/shows the pills; only one instance runs at a time. Settings live in `%APPDATA%\ClaudeBar\`.
- Languages: picked from Windows, changeable in the menu (English, Português, Español, Français, Deutsch, 简体中文, 日本語, Русский).

## Where the numbers come from

- **Claude:** `GET api.anthropic.com/api/oauth/usage` with the Claude Code login (`~\.claude\.credentials.json`). Undocumented endpoint, may change. Polled every 5 min; on failure it keeps the last real value; without the API it falls back to a local estimate (`~`) from `~\.claude\projects`. If the token expires, run `/login` in `claude`.
- **Codex:** reads the `rate_limits` field from the session files in `~\.codex\sessions`, locally only, no network. The limit shows up once Codex records its first use of the window.

## Security and privacy

- The Claude token is read from the local file and sent **only** to `api.anthropic.com` (HTTPS). It is never stored or logged. The Codex login is only checked (exists or not), never sent anywhere.
- No telemetry and no downloads at runtime besides the update check. The app only reads `~\.claude` and `~\.codex` and writes to `%APPDATA%\ClaudeBar`.
- Shipped as Python code, no `.exe`, so it does not trigger antivirus blocks.

## Automatic updates

Checks the repository 20 s after start and every 6 h. If there is a newer version, it downloads, validates and restarts in the same place. Menu: on/off, "Check for updates now" and "Revert last update".

Security ([`updater.py`](updater.py)): only accepts `Math-benites/petai` and GitHub hosts; every file must match `MANIFEST.sha256`; only installs `.py`, `.pyw`, `.svg`, `.md`, `.txt`, `LICENSE` and `VERSION`; syntax is checked first; any failure leaves everything as it was; a folder with `.git` is never updated.

**Publishing a version (maintainer):** edit `VERSION`, run `python tools/make_manifest.py`, commit and push.

## License

- **Code** (`claudebar.py`, `claudepet.pyw`, `minipill.py`, `tray.py`, `updater.py`, `i18n.py`, `locales/`): MIT, see [`LICENSE`](LICENSE). Animations adapted from [claude-desktop-pet](https://github.com/Harriszed/claude-desktop-pet) (MIT, © 2026 Harriszed).
- **Mascot art** (`pet-assets/*.svg`): **not** MIT. The character belongs to Anthropic and there is no redistribution license; personal use only. Details in [`pet-assets/NOTICE.md`](pet-assets/NOTICE.md). If you fork, replace the art or ask for permission.
