#!/usr/bin/env bash
# Uso: opencode-wrapper.sh <fichero-prompt> [variante]
set -euo pipefail

export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
[ -s "$NVM_DIR/nvm.sh" ] && source "$NVM_DIR/nvm.sh"

MODEL="${CORRAL_OPENCODE_MODEL:-opencode/deepseek-v4.1-flash-free}"

VARIANT="${2:-${CORRAL_OPENCODE_VARIANT:-low}}"

PROMPT="$(cat "$1")"
rm -f "$1"

opencode --log-level ERROR -m "$MODEL" run --variant "$VARIANT" "$PROMPT"
