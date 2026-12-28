#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# build-arch.sh — compila com Nuitka e empacota o PyService para Arch Linux.
# Resultado: dist/pyservice-<versão>-<release>-any.pkg.tar.zst
#
# - Monta o pacote diretamente (fakeroot + bsdtar/tar + zstd), sem precisar
#   de makepkg. Existe também build/arch/PKGBUILD para quem preferir makepkg.
# - INTEIRO recomenda-se instalar com:  sudo pacman -U dist/*.pkg.tar.zst
#
# Uso:  scripts/build-arch.sh
# Env:  APP_VERSION=1.0.0  APP_RELEASE=1  PACKAGER="Nome <email>"
# ---------------------------------------------------------------------------
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$DIR/_common.sh"

PACKAGER="${PACKAGER:-$(getent passwd "$(id -un)" | cut -d: -f5 | tr -d ',' || true)}"
PACKAGER="${PACKAGER:-$(vget MAINTAINER)}"
PACKAGER="${PACKAGER:-PyService Build <noreply@pyservice.local>}"
DESCRIPTION="$(vget DESCRIPTION)"
HOMEPAGE="$(vget HOMEPAGE)"
LICENSE="$(vget LICENSE)"; LICENSE="${LICENSE:-MIT}"

ARCHPKG="${BIN_NAME}-${APP_VERSION}-${APP_RELEASE}-any"
PKG_PATH="$OUT_DIR/$ARCHPKG.pkg.tar.zst"

log "Garantindo binário Nuitka atualizado"
ensure_binary
prepare_assets

require_cmd tar
command -v zstd >/dev/null 2>&1 || require_cmd gzip

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

log "Montando layout do pacote Arch ..."
mkdir -p "$STAGE/usr/bin"
install -Dm755 "$OUT_DIR/$BIN_NAME" "$STAGE/usr/bin/$BIN_NAME"
install_pkg_assets "$STAGE"

SIZE_BYTES="$(du -sb "$STAGE" | cut -f1)"
BUILD_DATE="$(date -u +%s)"

cat > "$STAGE/.PKGINFO" <<EOF
pkgname = $BIN_NAME
pkgbase = $BIN_NAME
pkgver = $APP_VERSION-$APP_RELEASE
pkgdesc = $DESCRIPTION
url = $HOMEPAGE
builddate = $BUILD_DATE
packager = $PACKAGER
size = $SIZE_BYTES
arch = any
license = $LICENSE
depend = tk
depend = polkit
optdepend = openrc: suporte a OpenRC
optdepend = runit: suporte a runit
optdepend = s6: suporte a s6
optdepend = dinit: suporte a dinit
optdepend = sysvinit: suporte a SysVinit
EOF

log "Compactando .pkg.tar.zst (zstd) ..."
rm -f "$PKG_PATH"
if command -v bsdtar >/dev/null 2>&1; then
    # bsdtar (libarchive) — o mesmo usado pelo makepkg (sem --sort=name,
    # que é opção exclusiva do GNU tar).
    ( cd "$STAGE" && fakeroot bsdtar \
        --format=posix --owner root --group root \
        -cf - usr .PKGINFO ) | zstd -19 -q -o "$PKG_PATH"
elif tar --help 2>&1 | grep -q -- "--sort"; then
    # GNU tar com ordenação determinística
    ( cd "$STAGE" && fakeroot tar --format=posix --sort=name \
        --owner=0 --group=0 -cf - usr .PKGINFO ) | zstd -19 -q -o "$PKG_PATH"
else
    ( cd "$STAGE" && fakeroot tar --format=posix \
        --owner=0 --group=0 -cf - usr .PKGINFO ) | zstd -19 -q -o "$PKG_PATH"
fi

# Sempre valida o pacote antes de terminar
test -s "$PKG_PATH" || die "Arquivo '$PKG_PATH' ficou vazio (compressão falhou?)."
if command -v bsdtar >/dev/null 2>&1; then
    bsdtar -tf "$PKG_PATH" >/dev/null 2>&1 ||
        die "Arquivo '$PKG_PATH' não é um arquivo tar válido."
    bsdtar -tf "$PKG_PATH" | grep -q '^\.PKGINFO$' ||
        die "Pacote '$PKG_PATH' sem .PKGINFO (metadados ausentes)."
fi

log "Pronto! Pacote: $PKG_PATH"
du -h "$PKG_PATH"
echo "Instale com:  sudo pacman -U '$PKG_PATH'"
