# Makefile — PyService
# Gerenciador de serviços do Linux (interface estilo macOS), Python + Nuitka.
#
# O alvo `build` compila o binário autocontido com Nuitka (onefile).
# Também há alvos para empacotar: `deb` (Debian/Ubuntu) e `arch` (Arch).
#
# Metadados de versão lidos do .version (chave=valor) e repassados aos
# scripts de build via env (APP_VERSION, APP_RELEASE).

NAME       := $(shell sed -n -E 's/^[[:space:]]*NAME=(.*)$$/\1/p' .version | head -n1)
VERSION    := $(shell sed -n -E 's/^[[:space:]]*VERSION=(.*)$$/\1/p' .version | head -n1)
RELEASE    := $(shell sed -n -E 's/^[[:space:]]*RELEASE=(.*)$$/\1/p' .version | head -n1)

SCRIPTS := ./scripts
BINARY  := $(NAME)

APP_VERSION := $(VERSION)
APP_RELEASE := $(RELEASE)
export APP_VERSION APP_RELEASE

# Núcleos usados pelo Nuitka (--jobs). Default: todos os núcleos da máquina.
# Customize com:  make deb NUITKA_JOBS=4
NUITKA_JOBS ?= $(shell nproc 2>/dev/null || echo 4)
export NUITKA_JOBS

.PHONY: all build deb arch run dev clean help

## all: compila o binário Nuitka (padrão)
all: build

## build: gera dist/pyservice (onefile) — use FORCE_COMPILE=1 para recompilar
build:
	@echo "==> compilando $(BINARY) (v$(VERSION)-$(RELEASE))"
	$(SCRIPTS)/build-nuitka.sh

## deb: gera o .deb NATIVO p/ Debian e derivados (build em container com glibc mínima)
deb:
	$(SCRIPTS)/build-deb.sh

## arch: compila e empacota o .pkg.tar.zst (Arch Linux)
arch:
	$(SCRIPTS)/build-arch.sh

## install-deb: gera (se preciso) e instala o .deb (resolve dependências via apt)
install-deb: deb
	$(SCRIPTS)/install-deb.sh

## run: garante o binário e o executa
run: build
	@echo "==> executando ./dist/$(BINARY)"
	./dist/$(BINARY)

## dev: executa a partir do fonte (venv + python src/main.py)
dev:
	./$(BINARY)

## clean: remove artefatos de build (dist, .nuitka-build, icon.py e ícones gerados)
clean:
	rm -rf dist .nuitka-build dist-build
	rm -f src/icon.py
	rm -rf assets/icons/hicolor
	@echo "==> artefatos de build removidos"

## help: mostra os alvos disponíveis
help:
	@echo "Alvos disponíveis ($(BINARY) v$(VERSION)-$(RELEASE), lido de .version):"
	@grep -hE '^##' $(MAKEFILE_LIST) | sed 's/## //'