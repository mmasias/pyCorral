# Vibe

Mistral Vibe es la segunda gallina del corral, junto a OpenCode o en su lugar. Se instala con `uv tool install mistral-vibe`.

## Guardar la clave

Vibe necesita una clave de API solo para CORRAL. La sesión personal no sirve: está en el llavero del sistema, y abrírselo al becario le daría acceso a todo lo que hay en él. La clave se crea en la consola de Mistral; el becario puede leerla y usarla para todo lo que permita, así que conviene ponerle un límite de gasto y crearla, si se puede, en un espacio de trabajo sin conectores. Para guardarla sin que quede en el historial de la terminal:

```bash
mkdir -p ~/.config/corral
read -rsp 'Clave de Mistral: ' clave; echo
(umask 077; printf 'MISTRAL_API_KEY=%s\n' "$clave" > ~/.config/corral/vibe.env); unset clave
./setup.sh
```

Después, reiniciar Claude Code. Aparecen `vibe_run`, `vibe_run_async`, `vibe_done` y `vibe_cancel`, iguales que las de OpenCode. El modelo es el que Vibe use por defecto; para fijar otro, `CORRAL_VIBE_MODEL="alias" ./setup.sh` antes de registrarlo.

## Diferencias con OpenCode

- **Solo se ejecuta aislado,** así que no está disponible en macOS. Donde esté su clave, OpenCode tampoco se ejecuta sin aislar.
- **Sin conectores ni servidores MCP:** por defecto Vibe carga los de la cuenta de Mistral, y un repo podría activarlos con su configuración. CORRAL los apaga, pero no es una barrera: el becario tiene la clave y podría lanzar otro Vibe con ellos encendidos.
- **No carga solo el `CLAUDE.md` del repo,** únicamente el `AGENTS.md`. El contrato le pide que lo lea.
- **Tiene que estar en su propio entorno** (`uv tool` o `pipx`), que es la única carpeta de programas personales que se le deja ver.
