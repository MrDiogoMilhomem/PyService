# PyService

> Gerenciador de serviços do Linux com interface estilo macOS (Activity Monitor).

Gerenciador visual de serviços do sistema escrito em **Python + customtkinter + ttk.Treeview virtualizado**, compilado com **Nuitka** (binário autocontido) e com suporte a **vários init systems** — não apenas o systemd.

## Recursos

- **Multi-init**: suporta `systemd`, `OpenRC`, `runit`, `SysVinit`, `s6` e `dinit` — o init ativo é **detectado automaticamente** em `src/backends.py` (PID 1 + binários disponíveis), e o rótulo do init aparece na barra de ferramentas.
- **Ícone sempre visível** na janela (embutido em `src/icon.py`, funciona inclusive no binário Nuitka sem arquivos externos).
- **Carregamento instantâneo** — no systemd a lista completa vem em ~15ms (`systemctl --output=json`).
- **Tabela virtualizada** — `ttk.Treeview` renderiza centenas de serviços sem travar.
- **Coluna Inicialização** preenchida em segundo plano (não bloqueia a UI).
- **Ações contextuais** — Iniciar, Parar, Reiniciar, Habilitar, Desabilitar (traduzidas para o comando do init ativo).
- **Busca em tempo real** + filtro segmentado (Todos / Ativos / Inativos / Falhas).
- **Menu de contexto** (botão direito) e atalhos: `Espaço` alterna start/stop, `Enter` mostra detalhes.
- **Detalhes sob demanda** — saída completa do comando de status do init ativo, com botão copiar.
- **Tema claro/escuro reativo** — acompanha o sistema (paleta macOS).
- **Criador de serviços** — gera arquivos `.service` do systemd a partir de formulário completo
  (disponível quando o init ativo é o systemd; o botão é desabilitado em outros inits).
- **pkexec/sudo** para elevação segura de privilégios (detecta `pkexec`, cai para `sudo`).

## Requisitos

### Usar (pacotes prontos)

- Linux com um dos: systemd, OpenRC, runit, SysVinit, s6 ou dinit
- `pkexec` (polkit) ou `sudo` para as ações que exigem root
- `tk` — dependência de runtime (resolvida automaticamente na instalação do pacote via `Depends`/`depend`)

### Compilar / desenvolver (do fonte)

`make`, `git` e o resto das ferramentas de build **não vêm por padrão** em nenhuma distro — instale antes:

**Ubuntu / Debian:**

```bash
sudo apt update && sudo apt install -y \
  build-essential git python3 python3-venv python3-pip \
  python3-tk fakeroot patchelf zstd libarchive-tools
```

**Arch Linux:**

```bash
sudo pacman -S --needed base-devel git python python-virtualenv tk patchelf zstd libarchive
```

| Pacote | Para quê |
|---|---|
| `build-essential` / `base-devel` | `make`, `gcc`, `fakeroot` e afins |
| `git` | clonar o repositório |
| `python3` + `python3-venv` / `python-virtualenv` | criar a `.venv` (o build cria sozinho) |
| `python3-tk` / `tk` | runtime do app (janela) |
| `patchelf` | **obrigatório p/ Nuitka onefile** (ajusta o ELF interpreter do binário) |
| `fakeroot` | empacotar o `.deb` e o `.pkg.tar.zst` |
| `zstd` + `libarchive-tools` / `libarchive` | compactar o `.pkg.tar.zst` (`bsdtar` + `zstd`) |

Depois disso, `make deb`/`make arch` cuidam do resto sozinhos (criam a venv e instalam as dependências Python dentro dela — veja [Desenvolvimento](#desenvolvimento)).

## Instalação (pacotes prontos)

### Debian/Ubuntu (.deb)

```bash
make deb                                  # gera dist/pyservice_<v>-<rel>_<arch>.deb
make install-deb                          # instala (resolve dependências via apt)
```

Ou manualmente — repare no `./` antes do caminho (sem ele o apt trata `dist` como
pacote e falha):

```bash
sudo apt update
sudo apt install ./dist/pyservice_*.deb
```

> **Use `apt install`, não `dpkg -i`.** O `dpkg -i` **não resolve dependências**
> (`libxft2`, `libtcl8.6`, `libtk8.6`...) e, se falhar no meio, deixa o pacote
> "half-installed", quebrando instalações seguintes. Se isso acontecer, repare com:
> `sudo apt --fix-broken install` antes do `apt install` de novo.
>
> **Importante (compatibilidade de glibc):** o binário onefile do Nuitka "congela" o
> glibc do sistema onde foi compilado. Um `.deb` gerado no **Arch (glibc 2.44+)** só
> roda em distros com glibc igual ou mais nova — **compilado no Arch não roda num
> Ubuntu com glibc antiga** (`GLIBC_2.44 not found`). Gere o pacote sempre **na
> distro-alvo** (ou na mais antiga que você quer suportar).

### Arch Linux (.pkg.tar.zst)

```bash
make arch                                 # gera dist/pyservice-<v>-<rel>-any.pkg.tar.zst
sudo pacman -U dist/pyservice-*.pkg.tar.zst
```

Ou via `makepkg` (build a partir do fonte):

```bash
makepkg -f -p scripts/arch/PKGBUILD       # na raiz do repositório
sudo pacman -U pyservice-*.pkg.tar.zst
```

Após instalar, o aplicativo fica em **Aplicativos → Sistema** (ícone `pyservice`), e o ícone aparece sempre na janela ao abrir.

## Uso

### Rodar a partir do fonte (desenvolvimento)

```bash
make dev                                  # cria a venv se preciso e abre o app
```

ou manualmente:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python src/main.py
```

### Atalhos

| Tecla / Ação | Resultado |
|---|---|
| `Espaço` | Iniciar/Parar serviço selecionado |
| `Enter` ou duplo clique | Detalhes (status do init ativo) |
| Botão direito | Menu de contexto com ações |
| Clique no cabeçalho | Ordenar por coluna |

Atalho de menu local (sem instalar): copie `pyservice.desktop` para
`~/.local/share/applications/` e ajuste `Exec=`/`Icon=` conforme o caminho usado.

## Desenvolvimento

### Alvos do Makefile

```bash
make                 # = make build
make build           # compila com Nuitka (onefile) → dist/pyservice
make run             # garante o binário e o executa
make deb             # gera o pacote .deb
make arch            # gera o pacote .pkg.tar.zst (Arch)
make dev             # executa a partir do fonte (venv + src/main.py)
make clean           # remove dist/, .nuitka-build/, src/icon.py e hicolor
make help            # lista os alvos
```

### Versão: `.version` (chave=valor)

A versão do pacote **não fica hardcoded nos scripts** — vem do arquivo `.version`
na raiz, no mesmo padrão do projeto neodiscover:

```ini
NAME=pyservice
VERSION=1.0.0
RELEASE=1

MAINTAINER=Diogo Sa <diogomilhomem908@gmail.com>
DESCRIPTION=Gerenciador de serviços do Linux com interface estilo macOS
HOMEPAGE=https://github.com/MrDiogoMilhomem/PyService
LICENSE=GPLv3
DEPENDS=...
SECTION=admin
PRIORITY=optional
```

O `Makefile` e os scripts (`scripts/*.sh`) fazem `vget <CAMPO>` (via `sed`) para ler
esses valores. Para gerar pacotes de uma versão diferente, basta bumpar o `.version`
ou sobrescrever por env:

```bash
make deb APP_VERSION=1.1.0 APP_RELEASE=2
```

### Compilação manual com Nuitka

```bash
make build
```

O build **cria a venv automaticamente** se ela não existir (`python3 -m venv .venv`) e
**instala as dependências nela sozinho** (runtime+build: `customtkinter`, `darkdetect`,
`nuitka`, `pillow`) — funciona num clone git limpo, sem preparar nada antes. O binário
é autocontido (não precisa de Python instalado). Variáveis de build:

| Variável | Padrão | Descrição |
|---|---|---|
| `APP_VERSION` | `VERSION` do `.version` | Versão do pacote |
| `APP_RELEASE` | `RELEASE` do `.version` | Release do pacote (deb/arch) |
| `NUITKA_JOBS` | `nproc` (todos os núcleos) | Núcleos usados pelo Nuitka (`--jobs`) — ex.: `make deb NUITKA_JOBS=4` |
| `PYTHON` | `.venv/bin/python3` | Intérprete usado no build |
| `FORCE_COMPILE` | `0` | `1` força recompilar o binário Nuitka |

> **Nota:** o primeiro build Nuitka onefile é lento (+10 min); o binário fica em
> `dist/pyservice` e é reaproveitado pelos scripts (`ensure_binary`).

## Arquitetura

```
PyService/
├── Makefile               # Alvos de build: make build|deb|arch|run|dev|clean|help
├── .version               # Versão em chave=valor (NAME, VERSION, RELEASE, ...)
├── src/                   # Código-fonte
│   ├── main.py            # App completo (dados + UI)
│   ├── backends.py        # Camada de inits (systemd, OpenRC, runit, SysVinit, s6, dinit)
│   └── icon.py            # Ícone embutido (base64) — gerado automaticamente
├── scripts/               # Scripts de build
│   ├── _common.sh         # Funções compartilhadas (vget/.version, compile_nuitka, ...)
│   ├── build-nuitka.sh    # Compila com Nuitka (onefile)
│   ├── build-deb.sh       # Gera pacote .deb
│   ├── build-arch.sh      # Gera pacote .pkg.tar.zst (Arch)
│   └── arch/PKGBUILD      # PKGBUILD alternativo (makepkg)
├── assets/
│   └── icons/             # Ícones
│       ├── pyservice.png  # Fonte do ícone (256px+)
│       ├── pyservice.ico  # Ícone Windows (reserva)
│       └── hicolor/       # Tam. 32/48/64/128/256 — gerados pelo prepare_assets
├── tools/prepare_assets.py  # Gera src/icon.py e ícones hicolor (Pillow)
├── pyservice              # Launcher de desenvolvimento (venv + src/main.py)
├── pyservice.desktop      # Entrada de menu (layout instalado)
├── requirements.txt       # Runtime (customtkinter, darkdetect)
├── requirements-build.txt # Build (nuitka, pillow)
├── LICENSE                # GPLv3
└── README.md
```

### Camada de dados (2 fases)

1. **Fase 1 (~15ms no systemd):** lista rápida de serviços do backend ativo → renderiza imediatamente.
2. **Fase 2 (background):** mapa de inicialização (enabled/disabled) → preenche a coluna sem bloquear.

### Backends de init

| Backend | Comandos (iniciar/parar/habilitar) | Listagem |
|---|---|---|
| `systemd` | `systemctl [start\|stop\|restart\|enable\|disable]` | `systemctl list-units --json` |
| `OpenRC` | `rc-service [start\|stop\|restart]` / `rc-update [add\|del]` | `/etc/init.d/*` + `rc-status` |
| `runit` | `sv [up\|down\|restart]` / simlink em runsvdir | `/etc/sv/*` + `sv status` |
| `SysVinit` | `init.d <action>` / `update-rc.d` ou `insserv` | `/etc/init.d/*` |
| `s6` | `s6-rc -u/-d change` | `/run/service` + `s6-rc -l list` |
| `dinit` | `dinitctl [start\|stop\|restart\|enable\|disable]` | `/etc/dinit.d/*.d` |

A criação de serviços (`+ Criar Serviço`) gera unidades **systemd** e fica disponível somente quando o systemd é o init ativo.

### License

> Este projeto está licenciado sob a GNU License v3.0 (GPL-3.0). Consulte o arquivo LICENSE para obter detalhes.

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)