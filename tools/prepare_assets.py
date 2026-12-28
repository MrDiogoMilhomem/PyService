#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Prepara os ativos do PyService:
  1. Gera ícones quadrados (32/48/64/128/256px) para instalação em
     /usr/share/icons/hicolor/<size>x<size>/apps/.
  2. Gera o módulo `icon.py` com o ícone de 256px embutido em base64,
     usado para exibir o ícone sempre na janela (funciona também no
     binário compilado com Nuitka, sem depender de arquivos externos).
"""

import base64
import io
import os
import sys

try:
    from PIL import Image
except ImportError as exc:  # pragma: no cover
    sys.exit(f"Pillow é necessário: python -m pip install pillow ({exc})")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_ICON = os.path.join(ROOT, "assets", "icons", "pyservice.png")
ASSETS_DIR = os.path.join(ROOT, "assets", "icons", "hicolor")
OUT_ICON_MODULE = os.path.join(ROOT, "src", "icon.py")
SIZES = (256, 128, 64, 48, 32)

ICON_MODULE_TEMPLATE = '''\
# -*- coding: utf-8 -*-
"""Ícone do PyService embutido (PNG {size}x{size}, base64).

Gerado automaticamente por tools/prepare_assets.py — NÃO edite à mão.
Usado para que o ícone apareça sempre na janela, inclusive no binário
compilado com Nuitka (sem depender de arquivos externos em runtime).
"""

import base64
import os
import tempfile

ICON_B64 = "{b64}"

# Ícone de reserva caso algo falhe ao decodificar (sentinelas).
# src/.. = raiz do projeto -> assets/icons/pyservice.png
_ICON_FALLBACK_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets", "icons", "pyservice.png")


def _decode() -> str:
    """Decodifica o ícone embutido para um arquivo PNG temporário."""
    raw = base64.b64decode(ICON_B64)
    fd, path = tempfile.mkstemp(suffix=".png", prefix="pyservice_icon_")
    with os.fdopen(fd, "wb") as fh:
        fh.write(raw)
    return path


def load_window_icon():
    """Retorna um tk.PhotoImage com o ícone do app (ou None em falha)."""
    import tkinter as tk

    path = _decode()
    try:
        return tk.PhotoImage(file=path)
    except Exception:
        try:
            return tk.PhotoImage(file=_ICON_FALLBACK_PATH)
        except Exception:
            return None
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
'''


def square_icon(path: str, size: int) -> Image.Image:
    """Centraliza e corta o ícone em um quadrado do tamanho pedido."""
    img = Image.open(path).convert("RGBA")
    w, h = img.size
    side = min(w, h)
    left, top = (w - side) // 2, (h - side) // 2
    img = img.crop((left, top, left + side, top + side))
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    if not os.path.isfile(SRC_ICON):
        sys.exit(f"Ícone não encontrado: {SRC_ICON}")

    os.makedirs(ASSETS_DIR, exist_ok=True)
    for size in SIZES:
        out_dir = os.path.join(ASSETS_DIR, f"{size}x{size}")
        os.makedirs(out_dir, exist_ok=True)
        out_file = os.path.join(out_dir, "pyservice.png")
        square_icon(SRC_ICON, size).save(out_file, format="PNG")
        print(f"[ok] {out_file}")

    buf = io.BytesIO()
    square_icon(SRC_ICON, 256).save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    with open(OUT_ICON_MODULE, "w", encoding="utf-8") as fh:
        fh.write(ICON_MODULE_TEMPLATE.format(size=256, b64=b64))
    print(f"[ok] {OUT_ICON_MODULE} ({len(b64)} bytes base64)")


if __name__ == "__main__":
    main()
