# Aislamiento del becario

![Qué ve un agente aislado](../images/modelosUML/aislamiento.svg)

En Linux, cada encargo se ejecuta dentro de `bwrap` (paquete `bubblewrap`) y lo impone el sistema, no una instrucción:

- lee y escribe en su `workdir`;
- parte de un sistema vacío y solo ve lo que se le nombra: `/usr` y `/etc`, en solo lectura, y lo que necesita el agente, que es su programa, su configuración, su credencial, los intérpretes de `uv` y, en OpenCode, una copia de su catálogo de modelos;
- su carpeta personal, `/tmp` y `/run` son propias, temporales y sin lo del usuario;
- no ve otros procesos, su memoria compartida, otros encargos, las sesiones personales ni las credenciales del otro agente, y no puede ganar privilegios;
- de las variables de entorno solo recibe las básicas (como `PATH`, `HOME`, idioma, proxy o `JAVA_HOME`) y, en OpenCode, las `OPENCODE_*`.

La parte común está en `servers/aislar.sh`; cada wrapper añade solo lo de su agente. Las variables que siguen existen también con `VIBE` en lugar de `OPENCODE`, salvo `CORRAL_OPENCODE_SANDBOX`.

## Consecuencias

- El `workdir` no puede estar en una carpeta oculta de la personal (`~/.config`, `~/.claude`, `~/.local`...) ni contener `~/mcp-servers`: ahí hay credenciales y programas que se ejecutan sin aislar.
- El `workdir` tiene que contener todo lo necesario. Un worktree o un subdirectorio de un repo no ven el `.git` ni los `AGENTS.md` y `CLAUDE.md` de más arriba.
- `CORRAL_OPENCODE_READ` añade rutas en solo lectura, separadas por `:`. Hace falta si el proyecto usa herramientas instaladas en `/opt`, o herramientas y cachés de la carpeta personal, como un JDK de SDKMAN, `~/.m2`, `~/.npm` o `~/.cargo`. Sin ellas, se descargan en cada encargo o fallan.
- **Las claves de proveedor en variables de entorno ya no llegan** (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`...): el encargo falla por falta de autenticación. Guardarla con `opencode auth login`, o dejar pasar la variable con `CORRAL_OPENCODE_ENV`, que admite varios nombres separados por `:`.
- Estas variables `CORRAL_*` se leen al arrancar el servidor: después de cambiarlas hay que reiniciar Claude Code.
- `git` por ssh no funciona dentro de un encargo: no ve las claves ni el agente de ssh. Descargar antes lo que haga falta.
- Si `XDG_CONFIG_HOME` o `XDG_DATA_HOME` apuntan a otro sitio, el encargo falla: OpenCode tiene que estar en las rutas por defecto, `~/.config/opencode` y `~/.local/share/opencode`.
- Sin `bwrap`, el encargo no se ejecuta. `CORRAL_OPENCODE_SANDBOX=no` desactiva el aislamiento y deja un aviso en el `log`, salvo si existe la clave de Vibe: OpenCode podría leerla y no se ejecuta.

## Límites conocidos

- **Salida a internet:** la red está abierta porque el becario necesita llegar a su proveedor, así que puede enviar fuera lo que lee.
- **Servicios en `localhost`:** alcanza cualquiera que esté escuchando en la máquina, como una base de datos de desarrollo.
- **El socket abstracto de X11** (`@/tmp/.X11-unix/X0`) sigue visible, porque va con la red. Lo protege la autorización del servidor X, cuya clave el becario no ve; con `xhost +` quedaría abierto.
- **Lee lo que `/usr` y `/etc` dejan leer a cualquiera.** El resto del sistema, como `/opt`, `/srv` o `/var`, no lo ve.
- **Puede leer su propia credencial y su configuración:** están en ficheros que necesita para funcionar. En OpenCode son las de todos sus proveedores.
- **Recibe la dirección del proxy completa** (`HTTPS_PROXY` y similares), con su usuario y su clave si los lleva: sin ella no podría salir a internet.
- **En macOS no hay aislamiento:** OpenCode se ejecuta igual, con el aviso en el `log`, si no existe la clave de Vibe; Vibe no se ejecuta.
