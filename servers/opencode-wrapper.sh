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

PROMPT="$(cat "$1")"
rm -f "$1"

opencode --log-level ERROR -m "$MODEL" run --variant "$VARIANT" "$PROMPT"
