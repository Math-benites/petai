<p align="center"><img src="petai-logo.png" width="160" alt="PETAI"></p>

<h1 align="center">PETAI</h1>

<p align="center">Una mascota pixelada que muestra los límites de uso de <b>Claude Code</b> y <b>Codex</b> en Windows, siempre visible y que reacciona a lo que están haciendo.</p>

<p align="center"><a href="../README.md">English</a> · <a href="README.pt.md">Português</a> · <b>Español</b> · <a href="README.fr.md">Français</a> · <a href="README.de.md">Deutsch</a> · <a href="README.zh.md">简体中文</a> · <a href="README.ja.md">日本語</a> · <a href="README.ru.md">Русский</a></p>

> Proyecto no oficial, sin relación con Anthropic ni OpenAI.

## Vista previa

![PETAI](img/es/preview.gif)

![Modo barra de PETAI con Claude y Codex trabajando](img/es/bar.png)

![Las dos mascotas contándose un chiste](img/es/joke.png)

## Qué muestra

| | Claude Code | Codex |
|---|---|---|
| Aparece cuando | has iniciado sesión en `claude` | has iniciado sesión en `codex` |
| Uso | límites de sesión de 5 horas y semanal (7d), con el tiempo hasta el reinicio | límites de sesión de 5 horas y semanal (7d), con el tiempo hasta el reinicio |
| Barras | naranja | azul |
| Mascota | naranja, reacciona a lo que hace Claude | la misma mascota, negra con ojos azules, reacciona a Codex |

- **Solo uno con sesión iniciada:** muestra solo ese. **Ninguno con sesión iniciada:** no muestra uso y te indica: "Inicia sesión en la CLI: ejecuta `claude` o `codex`".
- **Ambos con sesión iniciada:** Claude en la fila superior, Codex debajo. Las mascotas comparten la escena, se saludan, celebran cuando la otra termina y se cuentan chistes. Si está sola, la mascota te cuenta el chiste a ti ("Contar un chiste" en el menú).
- Escena con sol, luna y estrellas en tiempo real, **clima real** (la lluvia llega con paraguas en mano) y efectos visuales. Todo se puede desactivar desde el menú.
- **Escenario según dónde estés:** campo (granero, molino), pueblo (casas, iglesia) o gran ciudad (edificios con ventanas encendidas de noche), con o sin mar (playa, palmeras, barquito). Se detecta por tu ubicación o se elige en el menú > *Escenario*.
- **¿Llegó al 100% del límite?** Esa mascota se toma unas vacaciones rápidas: sale de escena y queda solo un cartel colgado "vuelvo enseguida", con un mensaje fijo de "vuelvo pronto" en su fila, hasta que el límite se renueve.
- Modo **barra** (parte superior de la pantalla, con ancho y alto ajustables) o modo **tarjeta**.
- Solo biblioteca estándar de Python (tkinter). Sin `pip`, sin Electron.

## Idiomas

PETAI detecta automáticamente el idioma de Windows y, si no lo tiene, usa inglés. Puedes cambiarlo desde el menú del clic derecho > **Idioma**: English, Português, Español, Français, Deutsch, 简体中文, 日本語, Русский. Cada idioma tiene sus propios chistes de la mascota.

## Instalación

Haz doble clic en **`Instalar.cmd`** (o `setup.pyw`). El asistente pregunta la carpeta, los accesos directos, si se inicia con Windows y el aspecto, e instala solo para tu usuario, sin necesidad de administrador (`%LOCALAPPDATA%\Programs\ClaudePet`). Para desinstalar: Configuración > Aplicaciones, o `setup.pyw --uninstall`.

Instalación silenciosa:

```powershell
pythonw setup.pyw --silent --no-launch
pythonw setup.pyw --uninstall --silent --purge
```

Requiere Windows 10/11 y Python 3 con tkinter. Sin Python, `Instalar.cmd` ofrece instalar la versión 3.12 mediante `winget`.

## Uso

Sin instalar: **`Abrir.cmd`** (o `pythonw claudepet.pyw`; `pythonw claudebar.py` abre solo la barra, sin la mascota).

- Arrastra para mover; arrastra el **borde derecho** para cambiar el ancho o el **borde inferior** para cambiar el alto (escala la escena y las mascotas); haz clic en el uso para abrir el panel.
- Clic derecho: menú (barra/tarjeta, calibrar, chiste, mostrar Codex, idioma, actualizaciones, siempre visible).
- `–` minimiza a la bandeja; solo se ejecuta una instancia a la vez.
- La configuración está en `%APPDATA%\ClaudeBar\`.

## De dónde vienen los números

- **Claude:** `GET api.anthropic.com/api/oauth/usage` con la sesión de Claude Code (`~\.claude\.credentials.json`). Endpoint no documentado, puede cambiar. Se consulta cada 5 min; si falla, conserva el último valor real. Sin la API, recurre a una estimación local (marcada con `~`) a partir de `~\.claude\projects`. Si el token expira, ejecuta `/login` en `claude`.
- **Codex:** lee el campo `rate_limits` de los archivos de sesión en `~\.codex\sessions`, solo en local, sin red. El límite aparece cuando Codex registra su primer uso de la ventana.
- La mascota infiere el estado leyendo las transcripciones. **No se instala ningún hook** y no se modifica ninguna configuración de Claude Code ni de Codex.

## Seguridad y privacidad

- El token de Claude se lee del archivo local y se envía **solo** a `api.anthropic.com` (HTTPS). Nunca se guarda ni se registra. De la sesión de Codex solo se comprueba si existe, nunca se envía a ninguna parte.
- **Clima (opcional, activado por defecto):** consulta `ipwho.is` (tu IP pública) y `api.open-meteo.com` (lat/lon redondeadas a ~11 km). Para evitar la consulta de IP usa "Definir ubicación del clima..."; para desactivarlo, desmarca "Clima real en la escena (usa ubicación aproximada)".
- **Escenario (mismo interruptor que el clima):** de vez en cuando consulta `nominatim.openstreetmap.org` (tipo/población del lugar) y `marine-api.open-meteo.com` (¿hay mar cerca?) con la misma lat/lon redondeada (~11 km). O defínelo a mano en el menú y no se consulta nada.
- Salvo el clima: sin telemetría y sin descargas en ejecución. La aplicación solo lee `~\.claude` y `~\.codex` y escribe en `%APPDATA%\ClaudeBar`.
- Se distribuye como código Python, sin `.exe`, por lo que no activa bloqueos del antivirus.

## Actualizaciones automáticas

Revisa el repositorio 20 s después de iniciar y cada 6 h. Si hay una versión más reciente, la descarga, la valida y se reinicia en el mismo lugar. Menú: activar/desactivar, "Buscar actualizaciones ahora" y "Revertir última actualización".

Seguridad ([`updater.py`](../updater.py)): solo acepta `Math-benites/petai` y hosts de GitHub; cada archivo debe coincidir con `MANIFEST.sha256`; solo instala `.py`, `.pyw`, `.svg`, `.md`, `.txt`, `LICENSE` y `VERSION`; primero se verifica la sintaxis; cualquier fallo deja todo como estaba; una carpeta con `.git` nunca se actualiza. La autenticidad proviene del HTTPS de GitHub y de la cuenta del propietario del repositorio; si eso no te basta, desactiva las actualizaciones automáticas.

**Publicar una versión (mantenedor):** edita `VERSION`, ejecuta `python tools/make_manifest.py`, haz commit y push. ¿Un idioma nuevo? Añade `locales/<code>.py` (copia `locales/en.py`), inclúyelo en `i18n.py` y ejecuta `python tools/check_locale.py <code>`.

## Licencia

- **Código** (`claudebar.py`, `claudepet.pyw`, `tray.py`, `updater.py`, `i18n.py`, `locales/`): MIT, consulta [`LICENSE`](../LICENSE). Escena y animaciones adaptadas de [claude-desktop-pet](https://github.com/Harriszed/claude-desktop-pet) (MIT, © 2026 Harriszed).
- **Arte de la mascota** (`pet-assets/*.svg`): **no** es MIT. El personaje pertenece a Anthropic y no hay licencia de redistribución; solo uso personal. Detalles en [`pet-assets/NOTICE.md`](../pet-assets/NOTICE.md). Si haces un fork, reemplaza el arte o pide permiso.
