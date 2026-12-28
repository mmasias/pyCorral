#!/usr/bin/env bash
# Uso: opencode-wrapper.sh <fichero-prompt> [variante]
set -euo pipefail

export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
[ -s "$NVM_DIR/nvm.sh" ] && source "$NVM_DIR/nvm.sh"

MODEL="${CORRAL_OPENCODE_MODEL:-opencode/deepseek-v4.1-flash-free}"

VARIANT="${2:-${CORRAL_OPENCODE_VARIANT:-low}}"

# El becario lee su contrato y las normas del repo donde trabaja (AGENTS.md, y CLAUDE.md
# por opencode.json), no las personales de ~/.claude/CLAUDE.md. Sin contrato no se ejecuta.
CONF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/opencode-config"
[ -s "$CONF/AGENTS.md" ] || { echo "Falta el contrato del becario: $CONF/AGENTS.md. Ejecutar setup.sh" >&2; exit 1; }
export OPENCODE_CONFIG_DIR="$CONF"
export OPENCODE_DISABLE_CLAUDE_CODE_PROMPT=1

# El becario solo recibe estas variables: en la terminal del usuario puede haber claves de
# otros servicios. CORRAL_OPENCODE_ENV permite añadir nombres, separados por :
for name in $(compgen -e); do
    case ":${CORRAL_OPENCODE_ENV:-}:" in *":$name:"*) continue ;; esac
    case "$name" in
        PATH|HOME|USER|LOGNAME|SHELL|TERM|TZ|LANG|LANGUAGE|LC_*|PWD|JAVA_HOME) ;;
        HTTP_PROXY|HTTPS_PROXY|NO_PROXY|http_proxy|https_proxy|no_proxy) ;;
        OPENCODE_*|CORRAL_*) ;;
        *) unset "$name" ;;
    esac
done

PROMPT="$(cat "$1")"

# --- Aislamiento: el becario solo ve su directorio de trabajo ---
# El sistema queda en solo lectura y las carpetas personales, vacías. Tampoco ve los
# procesos ni las sesiones de OpenCode de otros encargos. La red queda abierta.
BOX=()
if [ "${CORRAL_OPENCODE_SANDBOX:-}" = no ] || [ "$(uname)" != Linux ]; then
    echo "AVISO: encargo sin aislar, el becario puede leer fuera de su directorio de trabajo" >&2
else
    bwrap --unshare-pid --ro-bind / / --proc /proc true || {
        echo "bwrap no funciona y sin él no hay aislamiento. Instalar bubblewrap, o aceptar el riesgo con CORRAL_OPENCODE_SANDBOX=no" >&2
        exit 1
    }
    WORK="$(pwd -P)"
    BOX=(bwrap --die-with-parent --unshare-pid --ro-bind / / --dev /dev --proc /proc)
    for dir in /home /root /tmp /var/tmp /mnt /media /run "$HOME"; do
        if [ -d "$dir" ] || [ "$dir" = "$HOME" ]; then BOX+=(--tmpfs "$dir"); fi
    done
    see() { if [ -e "$1" ]; then BOX+=(--ro-bind "$1" "$1"); fi; }

    # Resolución de nombres: resolv.conf suele apuntar dentro de /run
    see "$(dirname "$(readlink -f /etc/resolv.conf)")"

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

    # Intérpretes que usan los entornos creados con uv, y lo que añada el usuario
    see "$HOME/.local/share/uv/python"
    IFS=: read -ra EXTRA <<<"${CORRAL_OPENCODE_READ:-}"
    for path in "${EXTRA[@]}"; do see "$path"; done

    BOX+=(--bind "$WORK" "$WORK" --chdir "$WORK")
fi

# (con el bash 3.2 de macOS, una lista vacía sin este + da error)
${BOX[@]+"${BOX[@]}"} opencode --print-logs --log-level ERROR -m "$MODEL" run --variant "$VARIANT" "$PROMPT"
