# Zed dentro de Rex

Esta rama (`rex-terminal-platform`) hace que el Zed completo se ejecute **dentro de un panel de Rex**, en lugar de
abrir su propia ventana. Zed dibuja cada fotograma sin ventana, en memoria, y lo envía al terminal como imagen; el
teclado y el ratón llegan como secuencias del terminal.

- **Actualizar a la última versión de Zed:** `rex/update` (ver [Actualizar](#actualizar)).
- **Abrir Zed en Rex:** `Ctrl+Cmd+Z` en cualquier panel, o `rex block new dev.local.zed.editor '{"path":"<carpeta>"}'`.
  Dentro de un terminal sigue funcionando `zed-rex [carpeta]`.

Estado a 26 de diciembre de 2026: Zed `653d9b9fb1` (main del 25 de diciembre) y GPUI `ae35287678`, más los commits
de esta rama.

## Piezas

| Pieza | Dónde | Versionado |
|---|---|---|
| Fork de Zed | Este repo, rama `rex-terminal-platform` | Git, remoto `fork` |
| Fork de GPUI | `../gpui`, rama `rex-terminal-platform` | Git, remoto `fork` |
| WebRTC precompilado | `../webrtc-<versión>` (por ejemplo `../webrtc-0001d84-4`) | No; lo descarga `rex/update` |
| Plugin de Rex | `rex/zed_plugin.py` | Git |
| Atajos de Rex y declaración del plugin | `rex/zed.lua`, enlazado desde `~/.config/rex/zed.lua` | Git |
| Lanzador | `rex/bin/zed-rex`, enlazado desde `~/.local/bin` | Git |
| Abrir archivos y acciones | `rex/bin/zed-rex-open`, enlazado desde `~/.local/bin` | Git |
| Clics de Amp | `rex/bin/zed` (envuelve el Zed instalado), enlazado desde `~/.local/bin` | Git |
| Clics de Claude | `~/Applications/Zed en Rex.app`, compilada desde `rex/opener` | Git (el código) |
| Carga de los atajos | `~/.config/rex/init.lua`, bloque `>>> zed`: `require("zed")` | No |
| Perfil de este Zed | `~/.local/share/zed-rex` | No |

En los dos repos, `origin` es el repositorio oficial, de donde `rex/update` trae los cambios, y `fork` es el tuyo,
donde se guarda la rama `rex-terminal-platform`.

Las rutas relativas lo son a la raíz de este repo: los repos de Zed y GPUI y WebRTC van juntos en la misma carpeta.
Las piezas con `~` van en las carpetas estándar de la cuenta de usuario.

Los enlaces de `~/.local/bin` y `~/.config/rex` apuntan a este repo, así que los cambios en `rex/` se aplican sin
copiar nada. Los scripts encuentran el repo a partir de su propia ruta real. Lo único sin versionar es el perfil y la
línea de `init.lua`; ver [Empezar de cero](#empezar-de-cero) para volver a crearlos.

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
| `gpui_renderer_metal: Add offscreen rendering to memory` | Añade la feature `offscreen` y `MetalRenderer::render_scene_to_pixels`, que dibuja una escena con Metal en una textura reutilizable y copia los píxeles BGRA a memoria. |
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
1. `Ctrl+Cmd+Z` ejecuta la acción `zed_open` de `rex/zed.lua`, que llama a
   `zed-rex-open --block <panel> --cwd <carpeta>`.
2. `zed-rex-open` busca un Zed de este proyecto en la misma pestaña de Rex. Si no lo hay, abre a la derecha (60 %)
   un bloque `dev.local.zed.editor` con la raíz del repositorio Git como `path` (ver [Plugin de Rex](#plugin-de-rex)).
3. El plugin arranca `zed-rex <path>` en un pseudoterminal, con un shell de login para que Zed tenga el `PATH` de
   siempre y con `REX_BLOCK` apuntando al bloque.
4. `zed-rex` arranca `target/release-fast/zed` con `ZED_IN_TERMINAL=1`, el perfil `~/.local/share/zed-rex` y
   `ZED_TERMINAL_SOCKET=~/.local/share/zed-rex/run/<panel>.sock`. Guarda la raíz del proyecto en `<panel>.root`, que
   es como `zed-rex-open` encuentra después ese Zed.
5. Las órdenes (`open ...`, `action ...`) se envían por ese socket, directamente o con los métodos del bloque.

### Atajos

| Atajo | Dónde se define | Qué hace |
|---|---|---|
| `Ctrl+Cmd+Z` | `rex/zed.lua` | Abre o enfoca el Zed del proyecto en la pestaña actual |
| `Cmd+K` | `rex/zed.lua` | `git_panel::FocusEditor` en ese Zed |
| `Cmd+9` | `rex/zed.lua` | `git_graph::Open` en ese Zed |
| `Cmd+1`, `Cmd+2` | `rex/zed.lua` (`zed_or_tab`) | Con Zed enfocado, se los pasa a Zed como teclas Kitty; en otro panel, cambian de pestaña de Rex |
| `Cmd+1` en Zed | `~/.local/share/zed-rex/config/keymap.json` | Project Panel |
| `Cmd+2` en Zed | El mismo keymap | Git Panel, pestaña History |

### Abrir archivos al hacer clic
- **Amp:** `EDITOR=zed` en `~/.zshrc`, y `~/.local/bin/zed` (enlace a `rex/bin/zed`) va antes que Homebrew en el
  `PATH`. Si lo llama Amp dentro de Rex, pasa los archivos a `zed-rex-open`; en otro caso, al Zed instalado.
- **Claude:** Rex abre los archivos con la aplicación predeterminada de macOS. «Zed en Rex.app» es la predeterminada
  para `php`, `twig`, `neon`, `md`, `js`, `ts`, `json`, `yaml` y `css`. Si el archivo lo abre Rex, lo pasa a
  `zed-rex-open --focused`; si lo abre otra aplicación, a la que era la predeterminada antes, guardada en
  `~/.local/share/zed-rex/earlier-apps.plist`.
  - Más tipos: `"Zed en Rex" --install EXT...`.
  - Ver el estado: `--status`.
  - Devolverlo todo a como estaba: `--uninstall`.
  - Recompilar la app: `rex/opener/build.sh`.

### Perfil aparte
El Zed de Rex usa `--user-data-dir ~/.local/share/zed-rex`, así que puede estar abierto a la vez que el Zed
instalado. Sus ajustes, atajos y temas están en `config/` y empezaron como copia de `~/.config/zed`; los cambios no
pasan de uno a otro. El registro está en `~/.local/share/zed-rex/Zed.log`.

### Plugin de Rex
Desde Rex 1.1 (probado con `1.1.0-preview.4`, API revisión 69), un programa puede ofrecer tipos de bloque propios.
`rex/zed_plugin.py` ofrece `dev.local.zed.editor`, y `rex/zed.lua` lo declara:

```lua
rex.plugin{
  name    = "zed",
  command = { "/opt/homebrew/bin/python3", "-I", repo .. "/rex/zed_plugin.py" },
}
```

Cada bloque es un Zed. El plugin lo arranca cuando Rex abre el terminal del bloque, y lo para (`SIGTERM`) cuando se
cierra el panel. Si Zed sale por su cuenta, por ejemplo con «zed: quit», el plugin cierra el bloque.

| Método | Qué hace |
|---|---|
| `open {"paths": ["RUTA[:LÍNEA[:COLUMNA]]", ...]}` | Abre archivos en ese Zed |
| `action {"name": "git_graph::Open"}` | Ejecuta una acción de Zed |
| `path` | Devuelve la carpeta con la que se abrió. `zed_or_tab` lo usa para saber si el panel es un Zed |

Por ejemplo, `rex block call -b <bloque> action '{"name":"git_graph::Open"}'`. Rex añade además a estos bloques los
métodos de cualquier terminal, como `capture`, `pwd` o `write`.

Al reiniciar el plugin o el servidor, Rex guarda los bloques y los restaura: el plugin vuelve a arrancar Zed con el
mismo `path`, y Zed recupera su espacio de trabajo. Cerrar la app de Rex no para los Zed.

Tras cambiar `zed_plugin.py`: `rex api call server.plugin_restart '{"name":"zed"}'`. Reinicia también los Zed
abiertos.

#### Protocolo
Rex no lo documenta y no hay SDK público. Esto es lo observado el 26 de diciembre de 2026, y puede cambiar antes de
la versión final de Rex 1.1:

- Rex pasa dos descriptores en `REX_PLUGIN_PIPES=LECTURA,ESCRITURA`. Por ellos van objetos JSON, uno por línea, cada
  uno con `"type"`. El `PATH` del plugin es mínimo, así que las rutas tienen que ser absolutas.
- Rex empieza con `hello` (trae `data_endpoint`, un socket Unix) y el plugin responde `welcome` con sus tipos de
  bloque y métodos.
- Las peticiones llevan `id` y se contestan con `{"type":"reply","id":N}`, con `result` si hace falta: `block.create`
  y `block.restore` (ambas con `options`), `terminal.open`, `block.call`, `block.snapshot` (con una carpeta `dir`
  donde guardar estado), `block.close` y `ping`. Los `block.event` se confirman con `ack` y su `seq`.
  `data.cancel` se contesta con `data.closed`. `shutdown` pide al plugin que salga.
- Después de `terminal.open`, el plugin conecta con `data_endpoint` y envía el byte `0x01` y los 16 bytes del `token`.
  A partir de ahí escribe la salida del terminal tal cual, incluidas las imágenes del protocolo de Kitty. Rex manda
  tramas de tipo (`u8`), longitud (`u32` big-endian) y datos: 1 es entrada, 2 es el tamaño (columnas, filas, ancho y
  alto de celda en píxeles, cada uno `u32` big-endian), 3 es un indicador que llega antes de cerrar y 4 es un JSON que
  dice quién envía la entrada siguiente.

Sin probar: que un plugin reclame tipos de archivo (`open` en `block_creator.list`), lo que permitiría que Rex le
mandase los archivos que se abren desde su explorador. Los tipos de bloque de Lua no pueden.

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
  métodos obligatorios. Normalmente basta con copiar lo que hace `gpui_platform_macos` para ese método, o dejarlo vacío si no
  tiene sentido en un terminal. Arréglalo en el fork de GPUI, con un commit o un `fixup`.
- **`gpui_renderer_metal/src/metal_renderer.rs`** es lo más delicado: si GPUI cambia `render_frame` o la forma de crear texturas, hay que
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
- **Si GPUI renombra o divide crates**, como pasó el 26 de diciembre de 2026 (`gpui_apple` y `gpui_macos` pasaron a
  `gpui_platform_apple`, `gpui_renderer_metal` y `gpui_platform_macos`), hay que actualizar los nombres en el
  `[patch]`, que usa el nombre de paquete (por ejemplo `"gpui-macros"`), y en `gpui_terminal/Cargo.toml`. Los nombres
  y carpetas de cada revisión salen de los `Cargo.toml` del repositorio de GPUI.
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
| Registro del plugin | `~/.local/share/zed-rex/plugin.log`: los mensajes de Rex y cada Zed que arranca o sale |
| Estado del plugin | `rex api call server.status \| jq .plugins`, y `rex server logs` para lo que dice el servidor |
| Qué teclas manda el terminal | `GPUI_TERMINAL_INPUT_LOG=/tmp/teclas.log zed-rex`. Guarda todo lo que se teclea; no escribas nada privado. |
| Escala de la imagen | `GPUI_TERMINAL_SCALE` (2 por defecto) |
| Probar sin compilar Zed | En `../gpui`: `cargo run --profile release-fast -p gpui_terminal --example rex_spike`, y para medir, `-- --bench SEGUNDOS INFORME`. Se sale con `Ctrl+Q`. |
| Registro de «Zed en Rex.app» | Crea `~/.local/share/zed-rex/opener.log`: mientras exista, anota cada archivo que recibe y quién lo envía |
| Zed en marcha | Hay un `run/<panel>.sock` y un `.root` por cada Zed abierto en Rex. Los que quedan de Zed cerrados no molestan. |

## Limitaciones conocidas
- **Acentos:** las teclas muertas no componen bien. Rex manda `´` y `a` por separado, y falta unirlos en
  `gpui_terminal/src/input.rs`.
- **Atajos que se queda Rex:** `Cmd+W`, `Cmd+F`, `Cmd+D` o `Cmd+/`, entre otros, no llegan a Zed. **`Cmd+W` cierra el
  panel y con él Zed entero.** Para pasarle uno a Zed, haz como `zed_or_tab` en `rex/zed.lua`. `Cmd+Q` cierra la app
  de Rex, no Zed; los Zed siguen en marcha y reaparecen al abrir Rex. Se deja así porque Rex no tiene una acción de
  salir a la que volver fuera de Zed.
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

`rex/update` descarga WebRTC y compila. Después, desde la raíz de este repo, crea los enlaces y compila «Zed en
Rex.app»:

```sh
mkdir -p ~/.local/bin
for script in zed zed-rex zed-rex-open; do ln -sfn "$PWD/rex/bin/$script" ~/.local/bin/$script; done
ln -sfn "$PWD/rex/zed.lua" ~/.config/rex/zed.lua
rex/opener/build.sh
```

Añade a `~/.config/rex/init.lua` el bloque que carga los atajos y el plugin, y recarga con `rex config reload`:

```lua
-- >>> zed: Zed in Rex (Ctrl+Cmd+Z, Cmd+K, Cmd+9, Cmd+1, Cmd+2). zed.lua links to rex/zed.lua in the Zed repo.
require("zed")
-- <<< zed
```

El perfil (`~/.local/share/zed-rex`) empieza vacío. Los atajos de Zed que usa `Cmd+1` y `Cmd+2` están en
[Atajos](#atajos). Para que Claude abra archivos en este Zed:

```sh
"$HOME/Applications/Zed en Rex.app/Contents/MacOS/Zed en Rex" --install php twig neon md js ts json yaml css
```
