#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# build-deb.sh — compila e empacota o PyService em um .deb.
#
# Uso:  scripts/build-deb.sh [--native|--local]
#         --native (padrão): .deb NATIVO, compatível com Debian e derivados.
#              Compila dentro de um container com glibc mínima (ubuntu:20.04,
#              glibc 2.31) — o pacote roda em Debian e derivados antigos e novos.
#         --local: .deb com o glibc da máquina atual (apenas teste rápido).
#
# Env:  APP_VERSION  APP_RELEASE  MAINTAINER  DEB_NATIVE_IMAGE
# ---------------------------------------------------------------------------
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$DIR/_common.sh"

# ---------------------------------------------------------------------------
# Build NATIVO (padrão): dentro de um container com glibc antiga.
# ---------------------------------------------------------------------------
# Variável GLOBAL para o trap EXIT: com `set -u`, `local` morre no retorno da
# função e o trap rodaria "stage: variável não associada".
STAGE_NATIVE=""

build_deb_native() {
    local container image deb
    if command -v docker >/dev/null 2>&1; then
        container="docker"
    elif command -v podman >/dev/null 2>&1; then
        container="podman"
    else
        die "nem docker nem podman encontrados — necessários para o build nativo."
    fi
    $container info >/dev/null 2>&1 || die "$container não está acessível (grupo docker/permissão?)."

    image="${DEB_NATIVE_IMAGE:-ubuntu:20.04}"
    STAGE_NATIVE="$(mktemp -d)"
    trap 'rm -rf "$STAGE_NATIVE"' EXIT

    log "Copiando o projeto (sem .venv/.git/dist) para um stage limpo..."
    tar \
        --exclude=".git" --exclude=".venv" --exclude="dist" \
        --exclude=".nuitka-build" --exclude="__pycache__" --exclude="*.pyc" \
        -C "$ROOT_DIR" -cf - . | tar -C "$STAGE_NATIVE" -xf -

    log "Compilando o .deb em container (glibc mínima → Debian e derivados)..."
    $container run --rm -v "$STAGE_NATIVE:/build" -w /build "$image" bash -euxo pipefail -c '
        apt-get update -qq
        DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
            build-essential python3 python3-venv python3-pip python3-tk fakeroot patchelf
        python3 -m venv .venv
        # Nuitka pinado: compatível com o Python 3.8 da imagem (não deixar o
        # requirements-build puxar uma versão que exija Python >= 3.10).
        ./.venv/bin/pip install --quiet "nuitka==4.4.2" pillow customtkinter darkdetect zstandard
        FORCE_COMPILE=1 ./scripts/build-deb.sh --local
    '

    mkdir -p "$OUT_DIR"
    cp -f "$STAGE_NATIVE"/dist/${BIN_NAME}_*.deb "$OUT_DIR"/ 2>/dev/null || die "nenhum .deb foi gerado dentro do container."
    deb="$(ls -1t "$OUT_DIR/${BIN_NAME}"_*.deb | head -n1)"
    log "Pronto! .deb nativo (Debian e derivados): $deb"
    du -h "$deb"
}

case "${1:-}" in
    ""|--native) build_deb_native; exit 0 ;;
    --local) ;;
    *) die "opção desconhecida: $1 (use --native ou --local)" ;;
esac

# ------------------------------- build local -------------------------------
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