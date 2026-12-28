#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# build-deb.sh — compila com Nuitka e empacota o PyService em um .deb.
# Resultado: dist/pyservice_<versão>-<release>_<arch>.deb
#
# Uso:  scripts/build-deb.sh
# Env:  APP_VERSION=1.0.0  APP_RELEASE=1  MAINTAINER="Nome <email>"
# ---------------------------------------------------------------------------
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$DIR/_common.sh"

MAINTAINER="${MAINTAINER:-$(vget MAINTAINER)}"
MAINTAINER="${MAINTAINER:-PyService Developers <noreply@pyservice.local>}"
DESCRIPTION="$(vget DESCRIPTION)"
DEPENDS="$(vget DEPENDS)"
HOMEPAGE="$(vget HOMEPAGE)"
SECTION="$(vget SECTION)"; SECTION="${SECTION:-admin}"
PRIORITY="$(vget PRIORITY)"; PRIORITY="${PRIORITY:-optional}"

log "Garantindo binário Nuitka atualizado"
ensure_binary
prepare_assets

ARCH="$(deb_arch)"
DEB_NAME="${BIN_NAME}_${APP_VERSION}-${APP_RELEASE}_${ARCH}.deb"
DEB_PATH="$OUT_DIR/$DEB_NAME"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

# ---- conteúdo -------------------------------------------------------------
make_deb_content() {
    local root="$1"
    mkdir -p "$root/DEBIAN" "$root/usr/bin"
    install -Dm755 "$OUT_DIR/$BIN_NAME" "$root/usr/bin/$BIN_NAME"
    install_pkg_assets "$root"

    local size
    size="$(du -sk "$root" | cut -f1)"

    cat > "$root/DEBIAN/control" <<EOF
Package: $BIN_NAME
Version: $APP_VERSION-$APP_RELEASE
Architecture: $ARCH
Maintainer: $MAINTAINER
Depends: $DEPENDS
Recommends: policykit-1
Section: $SECTION
Priority: $PRIORITY
Installed-Size: $size
Homepage: $HOMEPAGE
Description: $DESCRIPTION
 Interface estilo macOS (Activity Monitor) para gerenciar serviços do Linux.
 Suporta systemd, OpenRC, runit, SysVinit, s6 e dinit com detecção
 automática do init ativo: listar, iniciar, parar, reiniciar, habilitar
 e desabilitar serviços, buscar, filtrar e visualizar detalhes.
EOF
}

build_with_dpkg_deb() {
    local root="$1"
    make_deb_content "$root"
    log "Empacotando .deb com dpkg-deb ..."
    fakeroot dpkg-deb --build --root-owner-group "$root" "$DEB_PATH"
}

# Fallback sem dpkg-deb: monta o .deb manualmente com ar + tar + fakeroot.
build_with_ar() {
    require_cmd ar
    local root="$1" work
    make_deb_content "$root"
    work="$(dirname "$DEB_PATH")/.deb-work-$$"
    mkdir -p "$work/control" "$work/data"
    cp -r "$root/DEBIAN/." "$work/control/"
    rm -rf "$root/DEBIAN"
    cp -r "$root/." "$work/data/"

    ( cd "$work/control" && tar -czf ../control.tar.gz . )
    ( cd "$work/data" && fakeroot tar -czf ../data.tar.gz --owner=0 --group=0 . )
    printf '2.0\n' > "$work/debian-binary"

    log "Empacotando .deb manualmente (ar) ..."
    fakeroot ar rcs "$DEB_PATH" \
        "$work/debian-binary" "$work/control.tar.gz" "$work/data.tar.gz"
    rm -rf "$work"
}

mkdir -p "$OUT_DIR"
if command -v dpkg-deb >/dev/null 2>&1; then
    build_with_dpkg_deb "$STAGE"
else
    warn "dpkg-deb não encontrado — usando fallback manual (ar + tar)."
    build_with_ar "$STAGE"
fi

log "Pronto! Pacote: $DEB_PATH"
du -h "$DEB_PATH"
