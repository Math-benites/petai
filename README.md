<p align="center"><img src="docs/petai-logo.png" width="160" alt="PETAI"></p>

<h1 align="center">PETAI</h1>

<p align="center">A pixel mascot that shows your <b>Claude Code</b> and <b>Codex</b> usage limits on Windows, always on top, and reacts to what they are doing.</p>

<p align="center"><b>English</b> · <a href="docs/README.pt.md">Português</a> · <a href="docs/README.es.md">Español</a> · <a href="docs/README.fr.md">Français</a> · <a href="docs/README.de.md">Deutsch</a> · <a href="docs/README.zh.md">简体中文</a> · <a href="docs/README.ja.md">日本語</a> · <a href="docs/README.ru.md">Русский</a></p>

> Unofficial project, not affiliated with Anthropic or OpenAI.

## Preview

![PETAI](docs/img/en/preview.gif)

![PETAI bar mode with Claude and Codex working](docs/img/en/bar.png)

![The two mascots telling each other a joke](docs/img/en/joke.png)

## What it shows

| | Claude Code | Codex |
|---|---|---|
| Appears when | you are signed in to `claude` | you are signed in to `codex` |
| Usage | 5-hour session and weekly (7d) limits, with time to reset | 5-hour session and weekly (7d) limits, with time to reset |
| Bars | orange | blue |
| Mascot | orange, reacts to what Claude is doing | the same mascot, black with blue eyes, reacts to Codex |

- **Only one signed in:** shows only that one. **Neither signed in:** shows no usage and tells you to run `claude` or `codex` in the CLI.
- **Both signed in:** Claude on the top row, Codex below. The mascots share the scene, greet each other, celebrate when the other finishes and tell each other jokes. Alone, the mascot tells the joke to you ("Tell a joke" in the menu).
- Scene with sun, moon and stars in real time, **real weather** (rain comes with an umbrella in hand) and visual effects. All of it can be turned off from the menu.
- **Scenery that matches where you are:** countryside (barn, windmill), small town (houses, church) or a big city (skyline with lit windows at night), each with or without the sea (beach, palms, boat). Detected from your location, or pick it in the menu > *Scenery*.
- **Hit 100% of a limit?** That mascot takes a quick vacation: it leaves the scene and only a hanging "be right back" sign stays, with a permanent "back soon" message in its row, until the limit resets.
- **Bar** mode (top of the screen, resizable in width and height) or **card** mode.
- Python standard library only (tkinter). No `pip`, no Electron.

## Languages

PETAI picks your Windows language automatically and falls back to English. You can change it from the right-click menu > **Language**: English, Português, Español, Français, Deutsch, 简体中文, 日本語, Русский. Every language has its own mascot jokes.

## Install

Double-click **`Instalar.cmd`** (or `setup.pyw`). The wizard asks for the folder, shortcuts, whether to start with Windows and the look, and installs for your user only, no administrator needed (`%LOCALAPPDATA%\Programs\ClaudePet`). To uninstall: Settings > Apps, or `setup.pyw --uninstall`.

Silent install:

```powershell
pythonw setup.pyw --silent --no-launch
pythonw setup.pyw --uninstall --silent --purge
```

Requires Windows 10/11 and Python 3 with tkinter. Without Python, `Instalar.cmd` offers to install 3.12 through `winget`.

## Use

Without installing: **`Abrir.cmd`** (or `pythonw claudepet.pyw`; `pythonw claudebar.py` opens just the bar, without the mascot).

- Drag to move; drag the **right edge** to change the width or the **bottom edge** to change the height (it scales the scene and the mascots, in bar and card mode; the bar goes down to a tiny **mini bar** with just the mascot, the 5h/7d numbers and the time to reset); click the usage to open the panel.
- Right-click: menu (bar/card, calibrate, joke, show Codex, language, updates, always on top).
- **Mini pill:** right-click the mascot > **Mini pill** swaps the bar for a tiny always-on-top pill with the animated mascot and `5h: 37% | W: 63%`, to tuck over your system bar. Each value has its own dot: green up to 60%, yellow above 60%, red above 80%. Drag to move, right-click for the size (tiny / small / medium) or **Back to the bar**, double-click also goes back.
- `–` minimizes to the tray; only one instance runs at a time.
- Settings live in `%APPDATA%\ClaudeBar\`.

## Where the numbers come from

- **Claude:** `GET api.anthropic.com/api/oauth/usage` with the Claude Code login (`~\.claude\.credentials.json`). Undocumented endpoint, may change. Polled every 5 min; on failure it keeps the last real value. Without the API it falls back to a local estimate (marked `~`) from `~\.claude\projects`. If the token expires, run `/login` in `claude`.
- **Codex:** reads the `rate_limits` field from the session files in `~\.codex\sessions`, locally only, no network. The limit shows up once Codex records its first use of the window.
- The mascot infers the state by reading the transcripts. **No hook is installed** and no Claude Code or Codex setting is changed.

## Security and privacy

- The Claude token is read from the local file and sent **only** to `api.anthropic.com` (HTTPS). It is never stored or logged. The Codex login is only checked (exists or not), never sent anywhere.
- **Weather (optional, on by default):** queries `ipwho.is` (your public IP) and `api.open-meteo.com` (lat/lon rounded to ~11 km). To avoid the IP lookup use "Set weather location..."; to turn it off, untick "Real weather in the scene".
- **Scenery (same switch as weather):** once in a while it asks `nominatim.openstreetmap.org` (place type/population) and `marine-api.open-meteo.com` (is there sea nearby) with the same rounded lat/lon (~11 km). Or set it by hand in the menu and nothing is queried.
- Apart from weather: no telemetry and no downloads at runtime. The app only reads `~\.claude` and `~\.codex` and writes to `%APPDATA%\ClaudeBar`.
- Shipped as Python code, no `.exe`, so it does not trigger antivirus blocks.

## Automatic updates

Checks the repository 20 s after start and every 6 h. If there is a newer version, it downloads, validates and restarts in the same place. Menu: on/off, "Check for updates now" and "Revert last update".

Security ([`updater.py`](updater.py)): only accepts `Math-benites/petai` and GitHub hosts; every file must match `MANIFEST.sha256`; only installs `.py`, `.pyw`, `.svg`, `.md`, `.txt`, `LICENSE` and `VERSION`; syntax is checked first; any failure leaves everything as it was; a folder with `.git` is never updated. Authenticity comes from GitHub's HTTPS and the repository owner's account; if that is not enough for you, turn automatic updates off.

**Publishing a version (maintainer):** edit `VERSION`, run `python tools/make_manifest.py`, commit and push. New language? Add `locales/<code>.py` (copy `locales/en.py`), list it in `i18n.py`, run `python tools/check_locale.py <code>`.

## License

- **Code** (`claudebar.py`, `claudepet.pyw`, `tray.py`, `updater.py`, `i18n.py`, `locales/`): MIT, see [`LICENSE`](LICENSE). Scene and animations adapted from [claude-desktop-pet](https://github.com/Harriszed/claude-desktop-pet) (MIT, © 2026 Harriszed).
- **Mascot art** (`pet-assets/*.svg`): **not** MIT. The character belongs to Anthropic and there is no redistribution license; personal use only. Details in [`pet-assets/NOTICE.md`](pet-assets/NOTICE.md). If you fork, replace the art or ask for permission.
