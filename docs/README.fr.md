<p align="center"><img src="petai-logo.png" width="160" alt="PETAI"></p>

<h1 align="center">PETAI</h1>

<p align="center">Une mascotte en pixel art qui affiche vos limites d'usage de <b>Claude Code</b> et <b>Codex</b> sous Windows, toujours au premier plan, et réagit à ce qu'ils font.</p>

<p align="center"><a href="../README.md">English</a> · <a href="README.pt.md">Português</a> · <a href="README.es.md">Español</a> · <b>Français</b> · <a href="README.de.md">Deutsch</a> · <a href="README.zh.md">简体中文</a> · <a href="README.ja.md">日本語</a> · <a href="README.ru.md">Русский</a></p>

> Projet non officiel, sans lien avec Anthropic ni OpenAI.

## Aperçu

![PETAI](img/fr/preview.gif)

![PETAI en mode barre avec Claude et Codex au travail](img/fr/bar.png)

![Les deux mascottes se racontent une blague](img/fr/joke.png)

## Ce qu'il affiche

| | Claude Code | Codex |
|---|---|---|
| Apparaît quand | vous êtes connecté à `claude` | vous êtes connecté à `codex` |
| Usage | limites de session de 5 heures et hebdomadaire (7j), avec le temps avant réinitialisation | limites de session de 5 heures et hebdomadaire (7j), avec le temps avant réinitialisation |
| Barres | orange | bleu |
| Mascotte | orange, réagit à ce que fait Claude | la même mascotte, noire aux yeux bleus, réagit à Codex |

- **Un seul connecté :** n'affiche que celui-là. **Aucun connecté :** n'affiche aucun usage et vous invite à lancer `claude` ou `codex` dans la CLI.
- **Les deux connectés :** Claude sur la ligne du haut, Codex en dessous. Les mascottes partagent la scène, se saluent, fêtent la fin de la tâche de l'autre et se racontent des blagues. Seule, la mascotte vous raconte la blague à vous (« Raconter une blague » dans le menu).
- Scène avec soleil, lune et étoiles en temps réel, **météo réelle** (quand il pleut, la mascotte sort un parapluie) et effets visuels. Tout peut être désactivé depuis le menu.
- **Décor selon l'endroit où vous êtes :** campagne (grange, moulin), petite ville (maisons, église) ou grande ville (immeubles aux fenêtres allumées la nuit), avec ou sans mer (plage, palmiers, voilier). Détecté d'après votre position, ou à choisir dans le menu > *Décor*.
- **100 % du quota atteint ?** La mascotte part en vacances express : elle quitte la scène et il ne reste qu'un panneau suspendu « je reviens vite », avec un message fixe « je reviens vite » sur sa ligne, jusqu'au renouvellement.
- Mode **barre** (en haut de l'écran, largeur et hauteur ajustables) ou mode **carte**.
- Bibliothèque standard de Python uniquement (tkinter). Pas de `pip`, pas d'Electron.

## Langues

PETAI détecte automatiquement la langue de Windows et revient à l'anglais par défaut. Vous pouvez la changer via le menu du clic droit > **Langue** : English, Português, Español, Français, Deutsch, 简体中文, 日本語, Русский. Chaque langue a ses propres blagues de mascotte.

## Installation

Double-cliquez sur **`Instalar.cmd`** (ou `setup.pyw`). L'assistant demande le dossier, les raccourcis, s'il faut démarrer avec Windows et l'apparence, puis installe pour votre utilisateur uniquement, sans droits d'administrateur (`%LOCALAPPDATA%\Programs\ClaudePet`). Pour désinstaller : Paramètres > Applications, ou `setup.pyw --uninstall`.

Installation silencieuse :

```powershell
pythonw setup.pyw --silent --no-launch
pythonw setup.pyw --uninstall --silent --purge
```

Nécessite Windows 10/11 et Python 3 avec tkinter. Sans Python, `Instalar.cmd` propose d'installer la version 3.12 via `winget`.

## Utilisation

Sans installer : **`Abrir.cmd`** (ou `pythonw claudepet.pyw` ; `pythonw claudebar.py` n'ouvre que la barre, sans la mascotte).

- Faites glisser pour déplacer ; faites glisser le **bord droit** pour changer la largeur ou le **bord inférieur** pour changer la hauteur (cela redimensionne la scène et les mascottes) ; cliquez sur l'usage pour ouvrir le panneau.
- Clic droit : menu (barre/carte, calibrage, blague, afficher Codex, langue, mises à jour, toujours au premier plan).
- `–` réduit dans la zone de notification ; une seule instance s'exécute à la fois.
- Les réglages se trouvent dans `%APPDATA%\ClaudeBar\`.

## D'où viennent les chiffres

- **Claude :** `GET api.anthropic.com/api/oauth/usage` avec la connexion de Claude Code (`~\.claude\.credentials.json`). Point d'accès non documenté, susceptible de changer. Interrogé toutes les 5 min ; en cas d'échec, il conserve la dernière valeur réelle. Sans l'API, il se rabat sur une estimation locale (marquée `~`) à partir de `~\.claude\projects`. Si le jeton expire, lancez `/login` dans `claude`.
- **Codex :** lit le champ `rate_limits` des fichiers de session dans `~\.codex\sessions`, uniquement en local, sans réseau. La limite apparaît dès que Codex enregistre sa première utilisation de la fenêtre.
- La mascotte déduit l'état en lisant les transcriptions. **Aucun hook n'est installé** et aucun réglage de Claude Code ou de Codex n'est modifié.

## Sécurité et confidentialité

- Le jeton de Claude est lu depuis le fichier local et envoyé **uniquement** à `api.anthropic.com` (HTTPS). Il n'est jamais stocké ni journalisé. La connexion de Codex est seulement vérifiée (existe ou non), jamais envoyée nulle part.
- **Météo (facultative, activée par défaut) :** interroge `ipwho.is` (votre IP publique) et `api.open-meteo.com` (lat/lon arrondies à ~11 km). Pour éviter la recherche par IP, utilisez « Définir le lieu météo... » ; pour la désactiver, décochez « Météo réelle dans la scène (position approximative) ».
- **Décor (même interrupteur que la météo) :** de temps en temps, interroge `nominatim.openstreetmap.org` (type/population du lieu) et `marine-api.open-meteo.com` (mer à proximité ?) avec les mêmes lat/lon arrondies (~11 km). Ou réglez-le à la main dans le menu et rien n'est interrogé.
- Hors météo : aucune télémétrie et aucun téléchargement à l'exécution. L'application ne lit que `~\.claude` et `~\.codex` et n'écrit que dans `%APPDATA%\ClaudeBar`.
- Distribué sous forme de code Python, sans `.exe`, donc sans blocage par les antivirus.

## Mises à jour automatiques

Vérifie le dépôt 20 s après le démarrage, puis toutes les 6 h. S'il existe une version plus récente, il la télécharge, la valide et redémarre au même endroit. Menu : activer/désactiver, « Rechercher des mises à jour » et « Annuler la dernière mise à jour ».

Sécurité ([`updater.py`](../updater.py)) : n'accepte que `Math-benites/petai` et les hôtes GitHub ; chaque fichier doit correspondre à `MANIFEST.sha256` ; n'installe que `.py`, `.pyw`, `.svg`, `.md`, `.txt`, `LICENSE` et `VERSION` ; la syntaxe est vérifiée d'abord ; tout échec laisse tout en l'état ; un dossier contenant `.git` n'est jamais mis à jour. L'authenticité repose sur le HTTPS de GitHub et le compte du propriétaire du dépôt ; si cela ne vous suffit pas, désactivez les mises à jour automatiques.

**Publier une version (mainteneur) :** modifiez `VERSION`, lancez `python tools/make_manifest.py`, puis commit et push. Nouvelle langue ? Ajoutez `locales/<code>.py` (copie de `locales/en.py`), déclarez-la dans `i18n.py`, lancez `python tools/check_locale.py <code>`.

## Licence

- **Code** (`claudebar.py`, `claudepet.pyw`, `tray.py`, `updater.py`, `i18n.py`, `locales/`) : MIT, voir [`LICENSE`](../LICENSE). Scène et animations adaptées de [claude-desktop-pet](https://github.com/Harriszed/claude-desktop-pet) (MIT, © 2026 Harriszed).
- **Illustrations de la mascotte** (`pet-assets/*.svg`) : **pas** sous MIT. Le personnage appartient à Anthropic et il n'existe aucune licence de redistribution ; usage personnel uniquement. Détails dans [`pet-assets/NOTICE.md`](../pet-assets/NOTICE.md). Si vous faites un fork, remplacez les illustrations ou demandez l'autorisation.
