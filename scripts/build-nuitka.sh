#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# build-nuitka.sh — compila o PyService com Nuitka (onefile).
# Resultado: dist/pyservice (binário autocontido, sem dependências Python).
#
# Uso:  scripts/build-nuitka.sh
# Env:  APP_VERSION=1.0.0  PYTHON=/caminho/python3
# ---------------------------------------------------------------------------
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$DIR/_common.sh"

log "Compilando ${APP_NAME} v${APP_VERSION} com Nuitka"
compile_nuitka

log "Pronto! Binário: $OUT_DIR/$BIN_NAME"
