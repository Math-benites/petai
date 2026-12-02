<p align="center"><img src="petai-logo.png" width="160" alt="PETAI"></p>

<h1 align="center">PETAI</h1>

<p align="center">Ein Pixel-Maskottchen, das deine Nutzungslimits von <b>Claude Code</b> und <b>Codex</b> unter Windows immer im Vordergrund anzeigt und auf deren Aktivität reagiert.</p>

<p align="center"><a href="../README.md">English</a> · <a href="README.pt.md">Português</a> · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a> · <b>Deutsch</b> · <a href="README.zh.md">简体中文</a> · <a href="README.ja.md">日本語</a> · <a href="README.ru.md">Русский</a></p>

> Inoffizielles Projekt, nicht mit Anthropic oder OpenAI verbunden.

## Vorschau

![PETAI](img/de/preview.gif)

![PETAI-Leistenmodus mit arbeitenden Claude und Codex](img/de/bar.png)

![Die beiden Maskottchen erzählen sich gegenseitig einen Witz](img/de/joke.png)

## Was angezeigt wird

| | Claude Code | Codex |
|---|---|---|
| Erscheint, wenn | du bei `claude` angemeldet bist | du bei `codex` angemeldet bist |
| Nutzung | 5-Stunden-Sitzungslimit und Wochenlimit (7 Tage), mit Zeit bis zum Zurücksetzen | 5-Stunden-Sitzungslimit und Wochenlimit (7 Tage), mit Zeit bis zum Zurücksetzen |
| Balken | orange | blau |
| Maskottchen | orange, reagiert darauf, was Claude gerade tut | dasselbe Maskottchen, schwarz mit blauen Augen, reagiert auf Codex |

- **Nur einer angemeldet:** zeigt nur diesen an. **Keiner angemeldet:** zeigt keine Nutzung an und fordert dich auf: „Melde dich in der CLI an: führe `claude` oder `codex` aus“.
- **Beide angemeldet:** Claude in der oberen Zeile, Codex darunter. Die Maskottchen teilen sich die Szene, begrüßen sich, feiern, wenn der andere fertig ist, und erzählen sich Witze. Allein erzählt das Maskottchen dir den Witz („Einen Witz erzählen“ im Menü).
- Szene mit Sonne, Mond und Sternen in Echtzeit, **echtes Wetter** (bei Regen kommt ein Regenschirm in die Hand) und visuelle Effekte. Alles lässt sich im Menü ausschalten.
- **Kulisse passend zum Ort:** Land (Scheune, Windmühle), Kleinstadt (Häuser, Kirche) oder Großstadt (Skyline mit erleuchteten Fenstern bei Nacht), jeweils mit oder ohne Meer (Strand, Palmen, Boot). Wird per Standort erkannt oder im Menü > *Kulisse* gewählt.
- **100 % des Limits erreicht?** Das Maskottchen macht Kurzurlaub: Es verlässt die Szene, nur ein hängendes „bin gleich zurück“-Schild bleibt, mit festem „bin bald zurück“ in seiner Zeile, bis das Limit zurückgesetzt wird.
- Modus **Leiste** (oben am Bildschirm, in Breite und Höhe veränderbar) oder Modus **Karte**.
- Nur die Python-Standardbibliothek (tkinter). Kein `pip`, kein Electron.

## Sprachen

PETAI erkennt deine Windows-Sprache automatisch und fällt auf Englisch zurück. Du kannst sie im Rechtsklickmenü unter **Sprache** ändern: English, Português, Español, Français, Deutsch, 简体中文, 日本語, Русский. Jede Sprache hat eigene Witze des Maskottchens.

## Installation

Doppelklick auf **`Instalar.cmd`** (oder `setup.pyw`). Der Assistent fragt nach Ordner, Verknüpfungen, Start mit Windows und Aussehen und installiert nur für deinen Benutzer, ohne Administratorrechte (`%LOCALAPPDATA%\Programs\ClaudePet`). Zum Deinstallieren: Einstellungen > Apps oder `setup.pyw --uninstall`.

Stille Installation:

```powershell
pythonw setup.pyw --silent --no-launch
pythonw setup.pyw --uninstall --silent --purge
```

Erfordert Windows 10/11 und Python 3 mit tkinter. Ohne Python bietet `Instalar.cmd` an, 3.12 über `winget` zu installieren.

## Benutzung

Ohne Installation: **`Abrir.cmd`** (oder `pythonw claudepet.pyw`; `pythonw claudebar.py` öffnet nur die Leiste, ohne Maskottchen).

- Ziehen zum Verschieben; den **rechten Rand** ziehen, um die Breite zu ändern, oder den **unteren Rand** für die Höhe (skaliert Szene und Maskottchen); auf die Nutzung klicken, um das Panel zu öffnen.
- Rechtsklick: Menü (Leiste/Karte, kalibrieren, Witz, Codex anzeigen, Sprache, Updates, immer im Vordergrund).
- `–` minimiert in den Infobereich; es läuft immer nur eine Instanz.
- Die Einstellungen liegen in `%APPDATA%\ClaudeBar\`.

## Woher die Zahlen stammen

- **Claude:** `GET api.anthropic.com/api/oauth/usage` mit der Claude-Code-Anmeldung (`~\.claude\.credentials.json`). Undokumentierter Endpunkt, kann sich ändern. Abfrage alle 5 Min.; bei einem Fehler bleibt der letzte echte Wert erhalten. Ohne die API wird auf eine lokale Schätzung (mit `~` markiert) aus `~\.claude\projects` zurückgegriffen. Wenn das Token abläuft, führe `/login` in `claude` aus.
- **Codex:** liest das Feld `rate_limits` aus den Sitzungsdateien in `~\.codex\sessions`, nur lokal, ohne Netzwerk. Das Limit erscheint, sobald Codex die erste Nutzung des Zeitfensters erfasst hat.
- Das Maskottchen erkennt den Zustand durch Lesen der Transkripte. **Es wird kein Hook installiert** und keine Einstellung von Claude Code oder Codex geändert.

## Sicherheit und Datenschutz

- Das Claude-Token wird aus der lokalen Datei gelesen und **nur** an `api.anthropic.com` (HTTPS) gesendet. Es wird nie gespeichert oder protokolliert. Die Codex-Anmeldung wird nur geprüft (vorhanden oder nicht) und nie irgendwohin gesendet.
- **Wetter (optional, standardmäßig an):** fragt `ipwho.is` (deine öffentliche IP) und `api.open-meteo.com` (Breite/Länge auf ca. 11 km gerundet) ab. Um die IP-Abfrage zu vermeiden, nutze „Wetterstandort festlegen...“; zum Ausschalten deaktiviere „Echtes Wetter in der Szene (nutzt ungefähren Standort)“.
- **Kulisse (gleicher Schalter wie das Wetter):** fragt gelegentlich `nominatim.openstreetmap.org` (Ortstyp/Einwohner) und `marine-api.open-meteo.com` (Meer in der Nähe?) mit denselben gerundeten Koordinaten (~11 km). Oder im Menü von Hand einstellen, dann wird nichts abgefragt.
- Abgesehen vom Wetter: keine Telemetrie und keine Downloads zur Laufzeit. Die App liest nur `~\.claude` und `~\.codex` und schreibt nach `%APPDATA%\ClaudeBar`.
- Wird als Python-Code ausgeliefert, ohne `.exe`, und löst daher keine Virenscanner-Sperren aus.

## Automatische Updates

Prüft das Repository 20 s nach dem Start und danach alle 6 h. Gibt es eine neuere Version, wird sie heruntergeladen, validiert und an derselben Stelle neu gestartet. Menü: an/aus, „Jetzt nach Updates suchen“ und „Letztes Update rückgängig“.

Sicherheit ([`updater.py`](../updater.py)): akzeptiert nur `Math-benites/petai` und GitHub-Hosts; jede Datei muss zu `MANIFEST.sha256` passen; installiert nur `.py`, `.pyw`, `.svg`, `.md`, `.txt`, `LICENSE` und `VERSION`; die Syntax wird vorher geprüft; bei jedem Fehler bleibt alles unverändert; ein Ordner mit `.git` wird nie aktualisiert. Die Authentizität beruht auf dem HTTPS von GitHub und dem Konto des Repository-Eigentümers; wenn dir das nicht reicht, schalte die automatischen Updates aus.

**Eine Version veröffentlichen (Maintainer):** `VERSION` bearbeiten, `python tools/make_manifest.py` ausführen, committen und pushen. Neue Sprache? `locales/<code>.py` hinzufügen (`locales/en.py` kopieren), in `i18n.py` eintragen, `python tools/check_locale.py <code>` ausführen.

## Lizenz

- **Code** (`claudebar.py`, `claudepet.pyw`, `tray.py`, `updater.py`, `i18n.py`, `locales/`): MIT, siehe [`LICENSE`](../LICENSE). Szene und Animationen angepasst von [claude-desktop-pet](https://github.com/Harriszed/claude-desktop-pet) (MIT, © 2026 Harriszed).
- **Maskottchen-Grafik** (`pet-assets/*.svg`): **nicht** MIT. Die Figur gehört Anthropic und es gibt keine Weiterverbreitungslizenz; nur für den persönlichen Gebrauch. Details in [`pet-assets/NOTICE.md`](../pet-assets/NOTICE.md). Wenn du forkst, ersetze die Grafik oder bitte um Erlaubnis.
