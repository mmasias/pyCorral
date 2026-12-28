#!/usr/bin/env bash
# Uso: opencode-wrapper.sh <fichero-prompt> [variante]
set -euo pipefail

export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
[ -s "$NVM_DIR/nvm.sh" ] && source "$NVM_DIR/nvm.sh"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/aislar.sh"

MODEL="${CORRAL_OPENCODE_MODEL:-opencode/deepseek-v4.1-flash-free}"
VARIANT="${2:-${CORRAL_OPENCODE_VARIANT:-low}}"
SANDBOX="${CORRAL_OPENCODE_SANDBOX:-}"
READ="${CORRAL_OPENCODE_READ:-}"
PROMPT="$(cat "$1")"

# El becario lee su contrato y las normas del repo donde trabaja (AGENTS.md, y CLAUDE.md
# por opencode.json), no las personales de ~/.claude/CLAUDE.md. Sin contrato no se ejecuta.
CONF="$HERE/opencode-config"
[ -s "$CONF/AGENTS.md" ] || { echo "Falta el contrato del becario: $CONF/AGENTS.md. Ejecutar setup.sh" >&2; exit 1; }
export OPENCODE_CONFIG_DIR="$CONF"
export OPENCODE_DISABLE_CLAUDE_CODE_PROMPT=1

allow_env "${CORRAL_OPENCODE_ENV:-}" 'OPENCODE_*'

if [ "$SANDBOX" = no ] || [ "$(uname)" != Linux ]; then
    [ ! -e "$CORRAL_VIBE_KEY" ] || {
        echo "OpenCode no se ejecuta sin aislar en una máquina con Vibe: podría leer su clave, $CORRAL_VIBE_KEY" >&2
        exit 1
    }
    echo "AVISO: encargo sin aislar, el becario puede leer fuera de su directorio de trabajo" >&2
else
    box_start "Instalar bubblewrap, o aceptar el riesgo con CORRAL_OPENCODE_SANDBOX=no"

    # OpenCode, su credencial y su configuración. Sin ~/.config/opencode completa, OpenCode
    # se queda en un bucle cuando el proveedor responde 429
    BIN="$(command -v opencode)"
    REAL="$(readlink -f "$BIN")"
    see "$(dirname "$BIN")"
    case "$REAL" in
        */node_modules/*) see "${REAL%%/node_modules/*}/node_modules" ;;
        *) see "$(dirname "$REAL")" ;;
    esac
    see "$CONF"
    see "$HOME/.local/share/opencode/auth.json"
    [ -d "$HOME/.config/opencode" ] || { echo "Falta ~/.config/opencode: abrir opencode una vez para que la cree" >&2; exit 1; }
    see "$HOME/.config/opencode"

    # Copia del catálogo de modelos. Sin ella solo conoce los que trae incorporados hasta que
    # descarga el resto, y el encargo falla a ratos con ProviderModelNotFoundError
    for f in models.json version; do
        if [ -s "$HOME/.cache/opencode/$f" ]; then
            exec {fd}<"$HOME/.cache/opencode/$f"
            BOX+=(--file "$fd" "$HOME/.cache/opencode/$f")
        fi
    done

    box_end "$READ"
fi

# (con el bash 3.2 de macOS, una lista vacía sin este + da error)
${BOX[@]+"${BOX[@]}"} opencode --print-logs --log-level ERROR -m "$MODEL" run --variant "$VARIANT" "$PROMPT"
