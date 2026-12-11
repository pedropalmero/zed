# Zed dentro de Rex

Esta rama (`rex-terminal-platform`) hace que el Zed completo se ejecute **dentro de un panel de Rex**, en lugar de
abrir su propia ventana. Zed dibuja cada fotograma sin ventana, en memoria, y lo envía al terminal como imagen; el
teclado y el ratón llegan como secuencias del terminal.

- **Actualizar a la última versión de Zed:** `rex/update` (ver [Actualizar](#actualizar)).
- **Abrir Zed en Rex:** `Ctrl+Cmd+Z` en cualquier panel, o `zed-rex [carpeta]`.

Estado a 11 de diciembre de 2026: Zed `1e20d4d9d8` (main del 11 de diciembre) y GPUI `72729192ef`, más los commits
de esta rama.

## Piezas

| Pieza | Dónde | Versionado |
|---|---|---|
| Fork de Zed | Este repo, rama `rex-terminal-platform` | Git, remoto `fork` |
| Fork de GPUI | `../gpui`, rama `rex-terminal-platform` | Git, remoto `fork` |
| WebRTC precompilado | `../webrtc-<versión>` (por ejemplo `../webrtc-0001d84-4`) | No; lo descarga `rex/update` |
| Lanzador | `~/.local/bin/zed-rex` | No |
| Abrir archivos y acciones | `~/.local/bin/zed-rex-open` | No |
| Clics de Amp | `~/.local/bin/zed` (envuelve el Zed instalado) | No |
| Clics de Claude | `~/Applications/Zed en Rex.app`, código en `../rex-opener` | No |
| Atajos de Rex | `~/.config/rex/init.lua`, bloque `>>> zed` | No |
| Perfil de este Zed | `~/.local/share/zed-rex` | No |

En los dos repos, `origin` es el repositorio oficial, de donde `rex/update` trae los cambios, y `fork` es el tuyo,
donde se guarda la rama `rex-terminal-platform`.

Las rutas relativas lo son a la raíz de este repo: los repos de Zed y GPUI, WebRTC y `rex-opener` van juntos en la
misma carpeta. Las piezas con `~` van en las carpetas estándar de la cuenta de usuario.

Las piezas sin versionar son pequeñas, pero no tienen copia. Si se pierden, este documento describe qué hacía cada
una.

### Fork de GPUI

Desde el 9 de diciembre de 2026 (commit `2b464f8cac` de Zed), GPUI, la librería de interfaz de Zed, vive en su propio
repositorio, [zed-industries/gpui](https://github.com/zed-industries/gpui). Zed lo descarga en una revisión fija, que
aparece en `Cargo.toml` (`gpui = { git = "...", rev = "..." }`).

Nuestros cambios a GPUI van en un fork local con la misma revisión de base. El commit «Build GPUI from the local fork»
añade a `Cargo.toml` de Zed un `[patch."https://github.com/zed-industries/gpui"]` que sustituye **todos** los crates de
ese repositorio por los de `../gpui`. Tienen que ser todos: si se sustituyera solo uno, habría dos copias de `gpui`
con tipos incompatibles.

## Commits propios

**Fork de GPUI** (`../gpui`, sobre la revisión que fija Zed):

| Commit | Qué hace |
|---|---|
| `gpui_apple: Add offscreen rendering to memory` | Añade la feature `offscreen` y `MetalRenderer::render_scene_to_pixels`, que dibuja una escena con Metal en una textura reutilizable y copia los píxeles BGRA a memoria. |
| `gpui_terminal: Add platform to run GPUI apps in a terminal` | Crate nuevo `gpui_terminal`, una `Platform` de GPUI que muestra las ventanas en el terminal desde el que se arranca. Delega en `MacPlatform` todo lo que no son ventanas, como el portapapeles, las fuentes o el menú. |
| `gpui_terminal: Add example to measure terminal rendering` | Ejemplo `rex_spike`, para probar y medir el rendimiento sin compilar Zed. |

**Fork de Zed** (sobre `main`):

| Commit | Qué hace |
|---|---|
| `Build GPUI from the local fork` | El `[patch]` hacia `../gpui`, la dependencia `gpui_terminal` y **todo** el `Cargo.lock` propio. |
| `zed: Add support for running in a terminal` | Con `ZED_IN_TERMINAL=1`, Zed usa `TerminalPlatform` en lugar de la plataforma de macOS. Escribe el registro en su carpeta de datos, para no mezclarlo con el del Zed instalado. |
| `zed: Add control socket when running in a terminal` | Si existe `ZED_TERMINAL_SOCKET`, escucha en ese socket Unix líneas `open RUTA[:LÍNEA[:COLUMNA]]` y `action NOMBRE` (por ejemplo `action git_graph::Open`). Reintenta durante 15 s las acciones que aún no existen al arrancar, como las de Git. |
| `rex: Add documentation and update script` | Este documento y `rex/update`. |

Casi todo el código son archivos nuevos. En los archivos de Zed solo se añaden unas pocas decenas de líneas, por eso
los conflictos al actualizar son raros.

## Cómo funciona

### Imagen
1. `TerminalPlatform` pone el terminal en modo raw y en pantalla alternativa, y activa los protocolos de teclado
   Kitty, ratón SGR-Pixels, foco y pegado entre corchetes (`gpui_terminal/src/terminal.rs`).
2. GPUI dibuja cada fotograma con Metal, sin ventana, mediante `render_scene_to_pixels`.
3. `presenter.rs` divide el fotograma en teselas, envía solo las que han cambiado, comprimidas y en memoria
   compartida, con el protocolo gráfico de Kitty. Espera a que el terminal confirme cada fotograma antes de mandar el
   siguiente.
4. Al salir, o si hay un pánico, restaura el terminal.

Rendimiento medido el 6 de diciembre con `rex_spike` en un panel grande: unos 52 fps haciendo scroll (unos 14 ms por
fotograma) y unos 11 ms por fotograma al escribir.

### Arranque desde Rex
1. `Ctrl+Cmd+Z` ejecuta la acción `zed_open` de `~/.config/rex/init.lua`, que llama a
   `zed-rex-open --block <panel> --cwd <carpeta>`.
2. `zed-rex-open` busca un Zed de este proyecto en la misma pestaña de Rex. Si no lo hay, abre un panel a la derecha
   (60 %) con `rex run ... zed-rex <raíz del repositorio Git>`.
3. `zed-rex` arranca `target/release-fast/zed` con `ZED_IN_TERMINAL=1`, el perfil `~/.local/share/zed-rex` y
   `ZED_TERMINAL_SOCKET=~/.local/share/zed-rex/run/<panel>.sock`. Guarda la raíz del proyecto en `<panel>.root`, que
   es como `zed-rex-open` encuentra después ese Zed.
4. Las órdenes (`open ...`, `action ...`) se envían por ese socket.

### Atajos

| Atajo | Dónde se define | Qué hace |
|---|---|---|
| `Ctrl+Cmd+Z` | `init.lua` | Abre o enfoca el Zed del proyecto en la pestaña actual |
| `Cmd+K` | `init.lua` | `git_panel::FocusEditor` en ese Zed |
| `Cmd+9` | `init.lua` | `git_graph::Open` en ese Zed |
| `Cmd+1`, `Cmd+2` | `init.lua` (`zed_or_tab`) | Con Zed enfocado, se los pasa a Zed como teclas Kitty; en otro panel, cambian de pestaña de Rex |
| `Cmd+1` en Zed | `~/.local/share/zed-rex/config/keymap.json` | Project Panel |
| `Cmd+2` en Zed | El mismo keymap | Git Panel, pestaña History |

### Abrir archivos al hacer clic
- **Amp:** `EDITOR=zed` en `~/.zshrc`, y `~/.local/bin/zed` va antes que Homebrew en el `PATH`. Si lo llama Amp dentro
  de Rex, pasa los archivos a `zed-rex-open`; en otro caso, al Zed instalado.
- **Claude:** Rex abre los archivos con la aplicación predeterminada de macOS. «Zed en Rex.app» es la predeterminada
  para `php`, `twig`, `neon`, `md`, `js`, `ts`, `json`, `yaml` y `css`. Si el archivo lo abre Rex, lo pasa a
  `zed-rex-open --focused`; si lo abre otra aplicación, a la que era la predeterminada antes, guardada en
  `~/.local/share/zed-rex/earlier-apps.plist`.
  - Más tipos: `"Zed en Rex" --install EXT...`.
  - Ver el estado: `--status`.
  - Devolverlo todo a como estaba: `--uninstall`.
  - Recompilar la app: `../rex-opener/build.sh`.

### Perfil aparte
El Zed de Rex usa `--user-data-dir ~/.local/share/zed-rex`, así que puede estar abierto a la vez que el Zed
instalado. Sus ajustes, atajos y temas están en `config/` y empezaron como copia de `~/.config/zed`; los cambios no
pasan de uno a otro. El registro está en `~/.local/share/zed-rex/Zed.log`.

## Actualizar

Desde la raíz de este repo:

```sh
rex/update
```

Hazlo cada dos a cuatro semanas: cuanto más se espera, más conflictos y cambios internos se acumulan.

El script:
1. Comprueba que los dos repos estén en `rex-terminal-platform`, sin cambios pendientes y sin un rebase a medias.
2. Trae `main` de Zed. Si hay commits nuevos, crea una rama de respaldo `backup/rex-terminal-platform-<fecha>` y
   rebasa encima.
3. Lee de `Cargo.toml` la revisión de GPUI que usa ese Zed. Si ha cambiado, hace respaldo y rebasa el fork de GPUI
   sobre ella.
4. Los conflictos que estén **solo** en `Cargo.lock` los resuelve tomando la versión de Zed; el archivo se regenera al
   compilar.
5. Descarga WebRTC si la versión ha cambiado.
6. Compila `target/release-fast/zed` y pasa los tests de `gpui_terminal`.
7. Si `Cargo.lock` ha cambiado, lo integra en el commit «Build GPUI from the local fork».

Se puede volver a ejecutar en cualquier momento: si ya está todo al día, solo compila y pasa los tests.

El script no sube nada. Después de comprobar que funciona, guarda las ramas en tus forks. Hace falta
`--force-with-lease` porque el rebase reescribe la rama:

```sh
git -C ../gpui push --force-with-lease fork rex-terminal-platform
git push --force-with-lease fork rex-terminal-platform
```

### Conflictos
Si el script se para en un conflicto que no está en `Cargo.lock`:

1. Resuélvelo en el repo que indique, con `git add` y `git rebase --continue`.
2. Vuelve a ejecutar `rex/update`.

Para dejarlo todo como estaba: `git rebase --abort`.

Lo más probable no es un conflicto de Git, sino que **deje de compilar**:
- **`gpui_terminal`** implementa los traits internos `Platform` y `PlatformWindow` de GPUI, y GPUI a veces les añade
  métodos obligatorios. Normalmente basta con copiar lo que hace `gpui_macos` para ese método, o dejarlo vacío si no
  tiene sentido en un terminal. Arréglalo en el fork de GPUI, con un commit o un `fixup`.
- **`metal_renderer.rs`** es lo más delicado: si GPUI cambia `render_frame` o la forma de crear texturas, hay que
  adaptar `render_scene_to_pixels`.
- **`crates/zed/src/main.rs`**: si cambia el arranque (`build_application`, `zlog`), recoloca los bloques
  `IN_TERMINAL`.

Compilar a mano, igual que el script, desde la raíz de este repo:

```sh
LK_CUSTOM_WEBRTC="$(cd .. && pwd)/webrtc-0001d84-4/mac-arm64-release" \
  cargo build --profile release-fast -p zed --bin zed
```

`LK_CUSTOM_WEBRTC` evita que la compilación descargue WebRTC por su cuenta, que la primera vez falló por tiempo de
espera. La versión de WebRTC la fija `WEBRTC_TAG` en el crate `webrtc-sys-build` de `livekit-rust-sdks`, en la
revisión que aparece en `Cargo.lock`.

### Cuando Zed cambia GPUI
- **Si Zed deja de usar `git = "https://github.com/zed-industries/gpui", rev = ...`** (por ejemplo, para pasar a
  crates.io), el script no encontrará la revisión. Habrá que cambiar el `[patch]` a `[patch.crates-io]` y basar el
  fork en la etiqueta de la versión publicada.
- **GPUI ya ha renombrado crates para publicarlos** (commit `f775af31` de GPUI, «Rename platform, renderer and
  scheduler crates»). Cuando Zed adopte esa versión, hay que actualizar los nombres en el `[patch]` y en
  `gpui_terminal/Cargo.toml`.
- **Si GPUI añade un crate**, Cargo avisa de que hay dos copias de un paquete o da errores de tipos incompatibles.
  Añádelo al `[patch]`: tiene que incluir todos los crates del repositorio de GPUI que aparezcan en `Cargo.lock`.

### Volver a la versión anterior
Cada actualización deja ramas `backup/...` en los dos repos. Desde la raíz de este repo:

```sh
git reset --hard backup/rex-terminal-platform-<fecha>
git -C ../gpui reset --hard backup/rex-terminal-platform-<fecha>
```

Después compila a mano con el comando de [Conflictos](#conflictos). No uses `rex/update`, porque volvería a rebasar
sobre el último `main`. Si solo has actualizado un repo, restaura solo ese. Las ramas de respaldo antiguas se borran
con `git branch -D`.

### Después de actualizar
Los Zed abiertos siguen con la versión anterior hasta que se cierran. Ábrelo de nuevo con `Ctrl+Cmd+Z` y comprueba:
- Escribir, incluidos `@`, `|`, `#` y los acentos.
- Clic, selección y scroll con el trackpad.
- Copiar y pegar.
- `Cmd+K`, `Cmd+9`, `Cmd+1` y `Cmd+2`.
- Abrir un archivo con un clic en Claude o en Amp.

## Depurar

| Qué | Cómo |
|---|---|
| Registro de Zed | `~/.local/share/zed-rex/Zed.log` |
| Qué teclas manda el terminal | `GPUI_TERMINAL_INPUT_LOG=/tmp/teclas.log zed-rex`. Guarda todo lo que se teclea; no escribas nada privado. |
| Escala de la imagen | `GPUI_TERMINAL_SCALE` (2 por defecto) |
| Probar sin compilar Zed | En `../gpui`: `cargo run --profile release-fast -p gpui_terminal --example rex_spike`, y para medir, `-- --bench SEGUNDOS INFORME`. Se sale con `Ctrl+Q`. |
| Registro de «Zed en Rex.app» | Crea `~/.local/share/zed-rex/opener.log`: mientras exista, anota cada archivo que recibe y quién lo envía |
| Zed en marcha | Hay un `run/<panel>.sock` y un `.root` por cada Zed abierto en Rex. Los que quedan de Zed cerrados no molestan. |

## Limitaciones conocidas
- **Acentos:** las teclas muertas no componen bien. Rex manda `´` y `a` por separado, y falta unirlos en
  `gpui_terminal/src/input.rs`.
- **Atajos que se queda Rex:** `Cmd+W`, `Cmd+F`, `Cmd+D` o `Cmd+/`, entre otros, no llegan a Zed. **`Cmd+W` cierra el
  panel y con él Zed entero.** Para pasarle uno a Zed, haz como `zed_or_tab` en `init.lua`.
- **Scroll:** avanza línea a línea, porque el terminal solo informa así.
- **Cursor del ratón:** no cambia de forma (`set_cursor_style` no hace nada).
- **Clics de Claude:** abren el archivo, pero no saltan a la línea: a la app no le llega.
- **Ventanas:** cada ventana de Zed ocupa todo el panel; por eso `open` añade los archivos a la ventana existente.

## Opciones descartadas (6 de diciembre de 2026)
- **Extensión de Zed o plugin de Rex:** sus APIs no permiten decidir dónde se dibuja Zed.
- **Acoplar la ventana del Zed instalado sobre un panel de Rex:** se probó con un prototipo y se borró. macOS no deja
  que Zed quede por encima mientras Rex está activo.
- **Sin fork de GPUI, con el renderizado sin ventana para tests (`test-support`):** evitaría el segundo repo, pero crea
  una textura por fotograma y convierte los colores. No se ha medido.

## Empezar de cero
En otra máquina, o si se pierden los repos locales, clona tus forks uno al lado del otro en una misma carpeta,
porque Zed busca GPUI en `../gpui`. Cambia `<URL de tu fork ...>` por la de cada fork:

```sh
git clone -b rex-terminal-platform <URL de tu fork de GPUI> gpui
git clone -b rex-terminal-platform <URL de tu fork de Zed> zed
for repo in gpui zed; do
  git -C "$repo" remote rename origin fork
  git -C "$repo" remote add origin "https://github.com/zed-industries/$repo"
  git -C "$repo" fetch origin
done
git -C zed branch -f main origin/main
cd zed && rex/update
```

`rex/update` descarga WebRTC y compila. Las piezas de fuera de los repos (ver [Piezas](#piezas)) hay que volver a
crearlas a mano.
