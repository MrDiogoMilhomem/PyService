#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# _common.sh — funções compartilhadas pelos scripts de build do PyService.
# Uso: source "$(dirname "${BASH_SOURCE[0]}")/_common.sh"
# ---------------------------------------------------------------------------
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="$ROOT_DIR/.venv"
VERSION_FILE="$ROOT_DIR/.version"

# Logging e helpers — definidos ANTES de qualquer uso (bash exige função
# definida para ser chamada).
log() { printf "\033[1;36m==> %s\033[0m\n" "$*"; }
warn() { printf "\033[0;33m(!) %s\033[0m\n" "$*" >&2; }
die() { printf "\033[0;31mERRO: %s\033[0m\n" "$*" >&2; exit 1; }

require_cmd() {
    command -v "$1" >/dev/null 2>&1 || die "comando '$1' não encontrado."
}

# Lê um campo do .version (formato chave=valor), como no neodiscover.
# Uso: vget VERSION
vget() { sed -n -E "s/^[[:space:]]*$1=(.*)$/\1/p" "$VERSION_FILE" | head -n1; }

# Versões e nomes configuráveis por env (APP_VERSION, APP_RELEASE, ...).
# Os padrões vêm do .version; os *nomes* têm fallback inline por segurança.
APP_NAME="${APP_NAME:-PyService}"
BIN_NAME="${BIN_NAME:-pyservice}"
APP_VERSION="${APP_VERSION:-$(vget VERSION)}"; APP_VERSION="${APP_VERSION:-1.0.0}"
APP_RELEASE="${APP_RELEASE:-$(vget RELEASE)}"; APP_RELEASE="${APP_RELEASE:-1}"

# Núcleos usados pelo Nuitka (--jobs). Padrão: todos os núcleos da máquina.
NUITKA_JOBS="${NUITKA_JOBS:-$(nproc 2>/dev/null || echo 4)}"

# PYTHON aponta sempre para a venv do projeto ($VENV_DIR), a menos que seja
# forçado por env (PYTHON=/outro/python). Se a venv não existir — ex.: clone
# git limpo — ela é criada automaticamente aqui.
PYTHON="${PYTHON:-}"
if [ -z "${PYTHON}" ]; then
    if [ ! -x "$VENV_DIR/bin/python3" ]; then
        warn "venv não encontrada ($VENV_DIR) — criando..."
        command -v python3 >/dev/null 2>&1 || die "python3 não encontrado no sistema."
        python3 -m venv "$VENV_DIR" || die "falha ao criar a venv em $VENV_DIR (instale o pacote de venv do sistema: python3-venv / python-virtualenv)."
    fi
    PYTHON="$VENV_DIR/bin/python3"
fi

OUT_DIR="$ROOT_DIR/dist"
BUILD_DIR="$ROOT_DIR/.nuitka-build"
ASSETS_DIR="$ROOT_DIR/assets/icons/hicolor"

ensure_python_deps() {
    log "Verificando dependências (runtime + build) na $VENV_DIR ..."
    # Instala tudo que o build precisa na venv (idempotente): runtime
    # (customtkinter, darkdetect) + build (nuitka, pillow).
    "$PYTHON" -m pip install --quiet \
        -r "$ROOT_DIR/requirements.txt" \
        -r "$ROOT_DIR/requirements-build.txt"
}

prepare_assets() {
    log "Gerando ícones dos pacotes e módulo icon.py"
    ensure_python_deps
    "$PYTHON" "$ROOT_DIR/tools/prepare_assets.py"
}

# Compila main.py com Nuitka em modo onefile e deixa em $OUT_DIR/$BIN_NAME
compile_nuitka() {
    ensure_python_deps
    mkdir -p "$OUT_DIR"

    log "Compilando com Nuitka (onefile, plugin tk-inter, $NUITKA_JOBS jobs)..."
    "$PYTHON" -m nuitka \
        --onefile \
        --enable-plugin=tk-inter \
        --include-package-data=customtkinter \
        --jobs="$NUITKA_JOBS" \
        --output-filename="$BIN_NAME" \
        --product-name="$APP_NAME" \
        --product-version="$APP_VERSION" \
        --file-description="Gerenciador de serviços do Linux (systemd, OpenRC, runit, SysVinit, s6, dinit)" \
        --company-name="PyService" \
        --output-dir="$BUILD_DIR" \
        --remove-output \
        --assume-yes-for-downloads \
        "$ROOT_DIR/src/main.py"

    local binary="$BUILD_DIR/$BIN_NAME"
    [ -f "$binary" ] || binary="$BUILD_DIR/main.bin"
    [ -f "$binary" ] || binary="$BUILD_DIR/main"
    [ -f "$binary" ] || die "binário Nuitka não encontrado em $BUILD_DIR"

    cp -f "$binary" "$OUT_DIR/$BIN_NAME"
    chmod +x "$OUT_DIR/$BIN_NAME"
    log "Binário pronto: $OUT_DIR/$BIN_NAME"
    du -h "$OUT_DIR/$BIN_NAME"
}

# True se o binário já existe e está mais novo que o código-fonte.
binary_is_up_to_date() {
    [ -f "$OUT_DIR/$BIN_NAME" ] &&
        [ "$OUT_DIR/$BIN_NAME" -nt "$ROOT_DIR/src/main.py" ] &&
        [ "$OUT_DIR/$BIN_NAME" -nt "$ROOT_DIR/src/backends.py" ]
}

# Compila apenas se necessário (FORCE_COMPILE=1 força recompilação).
ensure_binary() {
    if [ "${FORCE_COMPILE:-0}" = "1" ]; then
        compile_nuitka
        return
    fi
    if binary_is_up_to_date; then
        log "Binário já atualizado: $OUT_DIR/$BIN_NAME (use FORCE_COMPILE=1 para recompilar)"
        return
    fi
    compile_nuitka
}

# Instala os ativos em um root de pacote ($1 é a raiz).
# Layout: usr/share/applications/pyservice.desktop + ícones hicolor + docs
install_pkg_assets() {
    local pkgroot="$1"
    require_cmd install
    mkdir -p "$pkgroot/usr/share/applications"
    mkdir -p "$pkgroot/usr/share/doc/$BIN_NAME"
    mkdir -p "$pkgroot/usr/share/licenses/$BIN_NAME"

    install -Dm644 "$ROOT_DIR/pyservice.desktop" \
        "$pkgroot/usr/share/applications/$BIN_NAME.desktop"
    install -Dm644 "$ROOT_DIR/README.md" \
        "$pkgroot/usr/share/doc/$BIN_NAME/README.md"
    [ -f "$ROOT_DIR/LICENSE" ] &&
        install -Dm644 "$ROOT_DIR/LICENSE" \
            "$pkgroot/usr/share/licenses/$BIN_NAME/LICENSE"

    local size
    for dir in "$ASSETS_DIR"/*; do
        size="$(basename "$dir")"
        install -Dm644 "$dir/pyservice.png" \
            "$pkgroot/usr/share/icons/hicolor/$size/apps/$BIN_NAME.png"
    done
}

# Detecta arquitetura do pacote (.deb)
deb_arch() {
    local arch
    if command -v dpkg >/dev/null 2>&1; then
        arch="$(dpkg --print-architecture 2>/dev/null || true)"
        [ -n "$arch" ] && { echo "$arch"; return; }
    fi
    arch="$(uname -m)"
    case "$arch" in
        x86_64) echo "amd64" ;;
        aarch64|arm64) echo "arm64" ;;
        i686|i386) echo "i386" ;;
        *) echo "$arch" ;;
    esac
}
