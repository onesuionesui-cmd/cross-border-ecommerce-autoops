# -*- coding: utf-8 -*-
"""配色与字体。整个界面只从这一处取色，避免后期改不动。"""

BG = "#f2f4f7"
CARD = "#ffffff"
TEXT = "#16181d"
MUTED = "#8b919b"
ACCENT = "#2f6fed"
GREEN = "#11875a"
AMBER = "#d98200"
RED = "#d93025"
BORDER = "#e4e7ec"
FONT = "Microsoft YaHei UI"


def font(size: int = 9, bold: bool = False):
    return (FONT, size, "bold" if bold else "normal")
