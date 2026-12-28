#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# install-deb.sh — instala o .deb gerado, resolvendo dependências via apt.
#
# Por que existe: `dpkg -i` NÃO resolve dependências (libxft2, libtcl8.6,
# libtk8.6...) e, se falhar no meio, deixa o pacote "half-installed", quebrando
# as instalações seguintes. Este script usa apt (que resolve tudo) e, se o
# apt reclamar de estado quebrado, roda `apt --fix-broken install` antes.
#
# Uso:  scripts/install-deb.sh     (ou)    make install-deb
# ---------------------------------------------------------------------------
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$DIR/_common.sh"

command -v apt-get >/dev/null 2>&1 || die "apt-get não encontrado — este script é exclusivo para Debian/Ubuntu."

DEB="$(ls -1t "$OUT_DIR/${BIN_NAME}"_*.deb 2>/dev/null | head -n1 || true)"
[ -n "$DEB" ] || die "nenhum .deb encontrado em $OUT_DIR — rode 'make deb' antes."

log "Instalando $DEB (resolvendo dependências com apt)..."
warn "Atualizando índices do apt ($(basename "$DEB"))..."
sudo apt-get update || warn "apt update falhou — tentando com os índices atuais."

if sudo apt-get install -y "$DEB"; then
    log "Instalado! Rode: pyservice"
    exit 0
fi

warn "apt falhou na primeira tentativa (estado quebrado?). Reparando com --fix-broken..."
sudo apt-get --fix-broken install -y
sudo apt-get install -y "$DEB"
log "Instalado! Rode: pyservice"