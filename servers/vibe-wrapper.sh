#!/usr/bin/env bash
# Uso: vibe-wrapper.sh <fichero-prompt> [variante]
# Vibe solo se ejecuta aislado: sin aislar podría leer las credenciales de OpenCode y el
# llavero del usuario.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/aislar.sh"

OPTIONS=()
if [ -n "${CORRAL_VIBE_MODEL:-}" ]; then OPTIONS+=(--model "$CORRAL_VIBE_MODEL"); fi
VARIANT="${2:-${CORRAL_VIBE_VARIANT:-}}"
if [ -n "$VARIANT" ]; then OPTIONS+=(--thinking "$VARIANT"); fi
READ="${CORRAL_VIBE_READ:-}"
PROMPT="$(cat "$1")"

[ "$(uname)" = Linux ] || { echo "Vibe solo está disponible en Linux: en otros sistemas no se puede aislar" >&2; exit 1; }

# El mismo contrato que OpenCode
CONTRACT="$HERE/opencode-config/AGENTS.md"
HOOKS="$HERE/git-hooks"
for f in "$CONTRACT" "$HOOKS/pre-commit" "$HOOKS/pre-push"; do
    [ -s "$f" ] || { echo "Falta $f. Ejecutar setup.sh" >&2; exit 1; }
done

# Clave propia de CORRAL: la sesión personal está en el llavero, al que el becario no llega
[ -s "$CORRAL_VIBE_KEY" ] || { echo "Falta la clave de Vibe en $CORRAL_VIBE_KEY. Ver «Añadir Vibe» en el README" >&2; exit 1; }

# Vibe tiene que estar en su propio entorno (uv tool, pipx): se le deja ver esa carpeta y
# ninguna otra. Si estuviera suelto en ~/.local/bin, habría que enseñarle ~/.local entero
BIN="$(readlink -f "$(command -v vibe || echo "$HOME/.local/bin/vibe")")"
ROOT="$(dirname "$(dirname "$BIN")")"
[ -x "$BIN" ] && [ -f "$ROOT/pyvenv.cfg" ] || { echo "No se encuentra Vibe en un entorno propio. Instalarlo con: uv tool install mistral-vibe" >&2; exit 1; }

allow_env "${CORRAL_VIBE_ENV:-}"

# Por defecto Vibe carga los conectores de la cuenta de Mistral (correo, ficheros...), y un
# .vibe/config.toml del repo puede activarlos. El entorno manda sobre los dos.
export VIBE_ENABLE_CONNECTORS=false VIBE_ENABLE_MCP=false
export VIBE_ENABLE_TELEMETRY=false VIBE_ENABLE_UPDATE_CHECKS=false

# git commit y git push los rechazan estos hooks. Con --auto-approve, Vibe no aplica su lista
# de órdenes denegadas, y sin él rechaza hasta un "echo hola > fichero". Es una red contra
# descuidos, no una barrera: --no-verify la salta
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0="$HOOKS"

box_start "Instalar bubblewrap"
see "$ROOT"
see "$HOOKS"
BOX+=(--ro-bind "$CONTRACT" "$HOME/.vibe/AGENTS.md")
BOX+=(--ro-bind "$CORRAL_VIBE_KEY" "$HOME/.vibe/.env")
box_end "$READ"

# --trust: sin él no lee el AGENTS.md del repo
"${BOX[@]}" "$BIN" --trust --auto-approve --output text ${OPTIONS[@]+"${OPTIONS[@]}"} --prompt="$PROMPT"
