#!/usr/bin/env bash
# Instala o actualiza CORRAL: copia servers/ en ~/mcp-servers, prepara su entorno
# Python y registra el servidor de OpenCode en Claude Code.
# Sin preguntas y se puede repetir. No modifica ~/.bashrc. Un registro existente solo
# se rehace si no usa este entorno Python, y entonces conserva su modelo.
#
# CORRAL_OPENCODE_MODEL, si está definida, queda fijada en el registro. Para cambiarla:
#   claude mcp remove opencode -s user   y volver a ejecutar este script.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$HOME/mcp-servers"
PY="$DEST/.venv/bin/python"
FILES=(base.py job_runner.py opencode_mcp.py opencode-wrapper.sh opencode-config/AGENTS.md opencode-config/opencode.json)

# Puede ejecutarse desde una shell sin nvm cargado. nvm.sh no admite set -eu.
export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
if [ -s "$NVM_DIR/nvm.sh" ]; then
    set +euo pipefail
    . "$NVM_DIR/nvm.sh"
    set -euo pipefail
fi

for cmd in python3 opencode claude; do
    command -v "$cmd" >/dev/null 2>&1 || { echo "[ERROR] Falta '$cmd'" >&2; exit 1; }
done
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' \
    || { echo "[ERROR] Hace falta Python 3.10 o posterior: $(python3 --version)" >&2; exit 1; }

if [ "$(uname)" = Linux ] && ! bwrap --unshare-pid --ro-bind / / --proc /proc true; then
    echo "[ERROR] bwrap no funciona: hace falta para aislar los encargos (paquete bubblewrap)" >&2; exit 1
fi

# --- Copia desplegada ---
mkdir -p "$DEST/opencode-config" "$HOME/misRepos/corral/opencode" "$HOME/misRepos/corral/tasks"
for f in "${FILES[@]}"; do
    if [ -f "$DEST/$f" ] && ! cmp -s "$SRC/servers/$f" "$DEST/$f"; then
        cp -p "$DEST/$f" "$DEST/$f.bak-$(date +%Y%m%d-%H%M%S)"
        echo "[INFO] $f difería: copia anterior guardada junto a él, en $DEST"
    fi
    cp "$SRC/servers/$f" "$DEST/$f"
done
chmod +x "$DEST/opencode-wrapper.sh"
# OpenCode lo crea en su carpeta de configuración y falla si no puede: aislado, la ve en solo lectura
[ -e "$DEST/opencode-config/.gitignore" ] || printf '%s\n' node_modules package.json package-lock.json bun.lock .gitignore > "$DEST/opencode-config/.gitignore"

# --- Entorno Python propio ---
# Se comprueba pip y no solo el intérprete: un entorno a medias también arranca
if ! "$PY" -m pip --version >/dev/null 2>&1; then
    python3 -m venv --clear "$DEST/.venv" \
        || { echo "[ERROR] No se pudo crear el entorno (Debian/Ubuntu: sudo apt install python3-venv)" >&2; exit 1; }
fi
"$PY" -m pip install --quiet --disable-pip-version-check -r "$SRC/requirements.txt"
(cd "$DEST" && "$PY" -c 'import opencode_mcp') || { echo "[ERROR] opencode_mcp.py no carga" >&2; exit 1; }
echo "[OK]   Servidor desplegado en $DEST"

# --- Registro en Claude Code ---
# Sin modelo explícito no se fija ninguno: manda el valor por defecto del wrapper.
MODEL="${CORRAL_OPENCODE_MODEL:-}"
register() {
    if [ -n "$MODEL" ]; then
        claude mcp add opencode --scope user -e CORRAL_OPENCODE_MODEL="$MODEL" -- "$PY" "$DEST/opencode_mcp.py"
    else
        claude mcp add opencode --scope user -- "$PY" "$DEST/opencode_mcp.py"
    fi
}
if registered="$(claude mcp get opencode 2>/dev/null)"; then
    current="$(printf '%s\n' "$registered" | sed -n 's/^ *CORRAL_OPENCODE_MODEL=//p')"
    MODEL="${current:-$MODEL}"
    case "$registered" in
        *"$PY"*) echo "[OK]   MCP opencode ya registrado (no se modifica)" ;;
        *)
            claude mcp remove opencode -s user >/dev/null
            register >/dev/null
            echo "[INFO] MCP opencode usaba otro Python: registrado de nuevo (reiniciar Claude Code)" ;;
    esac
else
    register >/dev/null
    echo "[OK]   MCP opencode registrado (reiniciar Claude Code)"
fi
for old in gemini kiro ollama qwen gemma; do
    if [ -f "$DEST/${old}_mcp.py" ]; then
        echo "[WARN] $old ya no se mantiene. Para retirarlo: claude mcp remove $old -s user; rm $DEST/${old}_mcp.py"
    fi
done

# --- Vigencia del modelo: los proveedores los retiran sin aviso ---
# --refresh: en una instalación nueva el catálogo inicial está sin actualizar
[ -n "$MODEL" ] || MODEL="$(sed -n 's/^MODEL=.*:-\(.*\)}"$/\1/p' "$SRC/servers/opencode-wrapper.sh")"
models="$(opencode models --refresh 2>/dev/null || true)"
if [ -z "$models" ]; then
    echo "[WARN] No se pudo consultar 'opencode models': modelo $MODEL sin comprobar"
elif grep -xF -- "$MODEL" <<<"$models" >/dev/null; then
    echo "[OK]   Modelo disponible: $MODEL"
else
    echo "[WARN] El modelo $MODEL no figura en 'opencode models': retirado, o falta 'opencode auth login'"
fi
