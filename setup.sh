#!/usr/bin/env bash
# Instala o actualiza CORRAL: copia servers/ en ~/mcp-servers, prepara su entorno
# Python y registra en Claude Code los servidores de los agentes que encuentre: OpenCode, si
# está instalado, y Vibe, si además tiene su clave en ~/.config/corral/vibe.env.
# Sin preguntas y se puede repetir. No modifica ~/.bashrc. Un registro existente solo
# se rehace si no usa este entorno Python, y entonces conserva su modelo.
#
# CORRAL_OPENCODE_MODEL y CORRAL_VIBE_MODEL, si están definidas, quedan fijadas en el
# registro. Para cambiarlas: claude mcp remove <agente> -s user   y volver a ejecutar este script.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$HOME/mcp-servers"
PY="$DEST/.venv/bin/python"
FILES=(base.py job_runner.py aislar.sh opencode_mcp.py opencode-wrapper.sh opencode-config/AGENTS.md
    opencode-config/opencode.json vibe_mcp.py vibe-wrapper.sh git-hooks/pre-commit git-hooks/pre-push)
VIBE_KEY="$HOME/.config/corral/vibe.env"

# Puede ejecutarse desde una shell sin nvm cargado. nvm.sh no admite set -eu.
export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
if [ -s "$NVM_DIR/nvm.sh" ]; then
    set +euo pipefail
    . "$NVM_DIR/nvm.sh"
    set -euo pipefail
fi

for cmd in python3 claude; do
    command -v "$cmd" >/dev/null 2>&1 || { echo "[ERROR] Falta '$cmd'" >&2; exit 1; }
done
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' \
    || { echo "[ERROR] Hace falta Python 3.10 o posterior: $(python3 --version)" >&2; exit 1; }

if [ "$(uname)" = Linux ] && ! bwrap --unshare-pid --unshare-ipc --ro-bind / / --proc /proc true; then
    echo "[ERROR] bwrap no funciona: hace falta para aislar los encargos (paquete bubblewrap)" >&2; exit 1
fi

# --- Agentes disponibles ---
AGENTS=()
if command -v opencode >/dev/null 2>&1; then
    AGENTS+=(opencode)
else
    echo "[INFO] OpenCode no está instalado: se omite"
fi
if ! command -v vibe >/dev/null 2>&1; then
    echo "[INFO] Vibe no está instalado: se omite"
elif [ "$(uname)" != Linux ]; then
    echo "[INFO] Vibe solo se puede usar en Linux, porque hay que aislarlo: se omite"
elif [ ! -s "$VIBE_KEY" ]; then
    echo "[INFO] Vibe se omite: falta su clave en $VIBE_KEY (ver \"Añadir Vibe\" en el README)"
else
    chmod 600 "$VIBE_KEY"
    AGENTS+=(vibe)
fi
[ ${#AGENTS[@]} -gt 0 ] || { echo "[ERROR] No hay ningún agente que registrar" >&2; exit 1; }

# --- Copia desplegada ---
mkdir -p "$DEST/opencode-config" "$DEST/git-hooks" "$HOME/misRepos/corral/tasks"
for agent in "${AGENTS[@]}"; do mkdir -p "$HOME/misRepos/corral/$agent"; done
for f in "${FILES[@]}"; do
    if [ -f "$DEST/$f" ] && ! cmp -s "$SRC/servers/$f" "$DEST/$f"; then
        cp -p "$DEST/$f" "$DEST/$f.bak-$(date +%Y%m%d-%H%M%S)"
        echo "[INFO] $f difería: copia anterior guardada junto a él, en $DEST"
    fi
    cp "$SRC/servers/$f" "$DEST/$f"
done
chmod +x "$DEST"/{opencode,vibe}-wrapper.sh "$DEST"/git-hooks/pre-{commit,push}
# OpenCode lo crea en su carpeta de configuración y falla si no puede: aislado, la ve en solo lectura
[ -e "$DEST/opencode-config/.gitignore" ] || printf '%s\n' node_modules package.json package-lock.json bun.lock .gitignore > "$DEST/opencode-config/.gitignore"

# --- Entorno Python propio ---
# Se comprueba pip y no solo el intérprete: un entorno a medias también arranca
if ! "$PY" -m pip --version >/dev/null 2>&1; then
    python3 -m venv --clear "$DEST/.venv" \
        || { echo "[ERROR] No se pudo crear el entorno (Debian/Ubuntu: sudo apt install python3-venv)" >&2; exit 1; }
fi
"$PY" -m pip install --quiet --disable-pip-version-check -r "$SRC/requirements.txt"
for agent in "${AGENTS[@]}"; do
    (cd "$DEST" && "$PY" -c "import ${agent}_mcp") || { echo "[ERROR] ${agent}_mcp.py no carga" >&2; exit 1; }
done
echo "[OK]   Servidor desplegado en $DEST"

# --- Registro en Claude Code ---
# Sin modelo explícito no se fija ninguno: manda el valor por defecto del wrapper.
# register <agente>: usa y actualiza MODEL
register() {
    local agent="$1" variable registered options=()
    variable="CORRAL_$(tr '[:lower:]' '[:upper:]' <<<"$agent")_MODEL"
    MODEL="${!variable:-}"
    if registered="$(claude mcp get "$agent" 2>/dev/null)"; then
        local current
        current="$(printf '%s\n' "$registered" | sed -n "s/^ *$variable=//p")"
        MODEL="${current:-$MODEL}"
        case "$registered" in
            *"$PY"*) echo "[OK]   MCP $agent ya registrado (no se modifica)"; return ;;
        esac
        claude mcp remove "$agent" -s user >/dev/null
        echo "[INFO] MCP $agent usaba otro Python: se registra de nuevo"
    fi
    if [ -n "$MODEL" ]; then options=(-e "$variable=$MODEL"); fi
    claude mcp add "$agent" --scope user ${options[@]+"${options[@]}"} -- "$PY" "$DEST/${agent}_mcp.py" >/dev/null
    echo "[OK]   MCP $agent registrado (reiniciar Claude Code)"
}
for agent in "${AGENTS[@]}"; do
    register "$agent"
    if [ "$agent" = opencode ]; then OPENCODE_MODEL="$MODEL"; fi
done
for old in gemini kiro ollama qwen gemma; do
    if [ -f "$DEST/${old}_mcp.py" ]; then
        echo "[WARN] $old ya no se mantiene. Para retirarlo: claude mcp remove $old -s user; rm $DEST/${old}_mcp.py"
    fi
done

# --- Vigencia del modelo de OpenCode: los proveedores los retiran sin aviso ---
[ -n "${OPENCODE_MODEL+x}" ] || exit 0
MODEL="$OPENCODE_MODEL"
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
