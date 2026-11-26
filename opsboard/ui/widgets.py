# -*- coding: utf-8 -*-
"""通用控件：指标卡、折线图、条形图、表格。"""

from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk

from opsboard.ui import theme as C


def fmt_money(value: float, sign: bool = True) -> str:
    prefix = "₽" if sign else ""
    if abs(value) >= 10000:
        return f"{prefix}{value / 10000:,.1f}万"
    return f"{prefix}{value:,.0f}"


def fmt_pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def fmt_int(value: float) -> str:
    return f"{value:,.0f}"


def fmt_axis(value: float) -> str:
    if value >= 1000000:
        return f"{value / 1000000:.1f}M"
    if value >= 10000:
        return f"{value / 10000:.0f}万"
    return f"{value:.0f}"


def nice_max(value: float) -> float:
    if value <= 0:
        return 1.0
    exp = math.floor(math.log10(value))
    base = 10 ** exp
    for mult in (1, 2, 2.5, 5, 10):
        if value <= mult * base:
            return mult * base
    return 10 * base


class KpiCard(tk.Frame):
    """白底指标卡，左侧一条强调色竖线。"""

    def __init__(self, master, label: str, value: str = "—", sub: str = "",
                 accent: str = C.ACCENT):
        super().__init__(master, bg=C.CARD, highlightbackground=C.BORDER,
                         highlightthickness=1)
        bar = tk.Frame(self, bg=accent, width=3)
        bar.pack(side="left", fill="y")
        body = tk.Frame(self, bg=C.CARD)
        body.pack(side="left", fill="both", expand=True, padx=12, pady=10)

        self.accent_bar = bar
        self.label = tk.Label(body, text=label, bg=C.CARD, fg=C.MUTED,
                              font=C.font(9), anchor="w")
        self.label.pack(fill="x")
        self.value = tk.Label(body, text=value, bg=C.CARD, fg=C.TEXT,
                              font=C.font(18, True), anchor="w")
        self.value.pack(fill="x", pady=(4, 0))
        self.sub = tk.Label(body, text=sub, bg=C.CARD, fg=C.MUTED,
                            font=C.font(8), anchor="w")
        self.sub.pack(fill="x")

    def update_value(self, value: str, sub: str = "", accent: str | None = None) -> None:
        self.value.configure(text=value)
        self.sub.configure(text=sub)
        if accent:
            self.accent_bar.configure(bg=accent)


class Chart(tk.Canvas):
    def __init__(self, master, height: int = 190):
        super().__init__(master, bg=C.CARD, height=height, highlightthickness=0)
        self._data: list = []
        self.bind("<Configure>", lambda _e: self.redraw())

    def set_data(self, data: list) -> None:
        self._data = data
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 80 or h < 70 or not self._data:
            return
        self._draw(w, h)

    def _draw(self, w: int, h: int) -> None:
        raise NotImplementedError


class LineChart(Chart):
    def __init__(self, master, height: int = 190, color: str = C.ACCENT):
        self.color = color
        super().__init__(master, height)

    def _draw(self, w: int, h: int) -> None:
        pad_l, pad_r, pad_t, pad_b = 46, 14, 16, 26
        plot_w, plot_h = w - pad_l - pad_r, h - pad_t - pad_b
        if plot_w <= 10 or plot_h <= 10:
            return

        values = [float(v) for _, v in self._data]
        top = nice_max(max(values))
        n = len(values)

        for i in range(5):
            y = pad_t + plot_h * i / 4
            self.create_line(pad_l, y, w - pad_r, y, fill="#eff1f5")
            self.create_text(pad_l - 8, y, text=fmt_axis(top * (1 - i / 4)),
                             anchor="e", fill=C.MUTED, font=C.font(8))

        xs = [pad_l + (plot_w * i / (n - 1) if n > 1 else plot_w / 2) for i in range(n)]
        ys = [pad_t + plot_h * (1 - min(v / top, 1.0)) for v in values]

        if n > 1:
            coords = []
            for x, y in zip(xs, ys):
                coords += [x, y]
            self.create_polygon(*coords, xs[-1], pad_t + plot_h, xs[0], pad_t + plot_h,
                                fill="#eaf0fe", outline="")
            self.create_line(*coords, fill=self.color, width=2, joinstyle="round")

        self.create_oval(xs[-1] - 3, ys[-1] - 3, xs[-1] + 3, ys[-1] + 3,
                         fill=self.color, outline=C.CARD)
        self.create_text(xs[-1], ys[-1] - 12, text=fmt_money(values[-1]), anchor="s",
                         fill=C.TEXT, font=C.font(8, True))

        step = max(1, n // 6)
        last_x = -999.0
        for i in range(0, n, step):
            self.create_text(xs[i], h - 10, text=self._data[i][0], fill=C.MUTED,
                             font=C.font(8))
            last_x = xs[i]
        if xs[-1] - last_x >= 34:
            self.create_text(xs[-1], h - 10, text=self._data[-1][0], fill=C.MUTED,
                             font=C.font(8))


class BarChart(Chart):
    def __init__(self, master, height: int = 190, color: str = "#5b8def"):
        self.color = color
        super().__init__(master, height)

    def _draw(self, w: int, h: int) -> None:
        pad_l, pad_r, pad_t, pad_b = 118, 46, 12, 12
        plot_w, plot_h = w - pad_l - pad_r, h - pad_t - pad_b
        if plot_w < 30 or plot_h < 20:
            return

        data = self._data
        top = max(float(v) for _, v in data) or 1.0
        row_h = plot_h / len(data)

        for i, (label, value) in enumerate(data):
            y = pad_t + row_h * i + row_h / 2
            bar_h = max(6, min(16, row_h - 8))
            label = label if len(label) <= 13 else label[:12] + "…"
            self.create_text(pad_l - 10, y, text=label, anchor="e",
                             fill=C.TEXT, font=C.font(8))
            self.create_rectangle(pad_l, y - bar_h / 2, pad_l + plot_w,
                                  y + bar_h / 2, fill="#f3f5f9", outline="")
            width = max(3, plot_w * float(value) / top)
            self.create_rectangle(pad_l, y - bar_h / 2, pad_l + width,
                                  y + bar_h / 2, fill=self.color, outline="")
            self.create_text(pad_l + plot_w + 8, y, text=fmt_int(value), anchor="w",
                             fill=C.MUTED, font=C.font(8))


def _sort_key(text):
    """把展示文本还原成可比较的值：₽1.2万 / 13.5% / 1,234 / 已签收。"""
    raw = str(text).strip()
    if not raw or raw == "—":
        return (2, 0.0, "")
    cleaned = raw.replace("₽", "").replace(",", "").replace(" ", "")
    try:
        if cleaned.endswith("%"):
            return (0, float(cleaned[:-1]), "")
        if cleaned.endswith("万"):
            return (0, float(cleaned[:-1]) * 10000, "")
        return (0, float(cleaned), "")
    except ValueError:
        return (1, 0.0, cleaned.lower())


class Table(ttk.Frame):
    """带滚动条的只读表格，点列头排序。列定义 (key, 标题, 宽度, 对齐)。"""

    def __init__(self, master, columns: list, height: int = 8, sortable: bool = True):
        super().__init__(master)
        self.columns = columns
        self._titles = {c[0]: c[1] for c in columns}
        self._rows: list = []
        self._row_id_key = ""
        self._tag_key = ""
        self._sort_col: str | None = None
        self._sort_desc = False
        keys = [c[0] for c in columns]
        self.tree = ttk.Treeview(self, columns=keys, show="headings", height=height,
                                 selectmode="browse")
        for idx, (key, title, width, anchor) in enumerate(columns):
            self.tree.heading(
                key, text=title, anchor=anchor,
                command=(lambda k=key: self.sort_by(k)) if sortable else "")
            self.tree.column(key, width=width, minwidth=48, anchor=anchor,
                             stretch=(idx == len(columns) - 1))

        vsb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        self.tree.tag_configure("risk", background="#fdecea", foreground="#8f1d16")
        self.tree.tag_configure("warn", background="#fff7e6", foreground="#7a4b00")
        self.tree.tag_configure("done", foreground=C.MUTED)
        self.tree.tag_configure("alt", background="#fbfcfd")

    def set_rows(self, rows: list, tag_key: str = "", row_id_key: str = "") -> None:
        self._rows = list(rows)
        self._tag_key = tag_key
        self._row_id_key = row_id_key
        self._render()

    def _render(self) -> None:
        self.tree.delete(*self.tree.get_children())
        rows = self._sorted_rows()
        for idx, row in enumerate(rows):
            tags = [row.get("_tag", "alt" if idx % 2 else "")]
            if self._tag_key and row.get(self._tag_key):
                tags.append(str(row[self._tag_key]))
            values = [row.get(c[0], "") for c in self.columns]
            iid = str(row.get(self._row_id_key)) if self._row_id_key and row.get(self._row_id_key) else ""
            if iid:
                self.tree.insert("", "end", iid=iid, values=values,
                                 tags=[t for t in tags if t])
            else:
                self.tree.insert("", "end", values=values, tags=[t for t in tags if t])

    def _sorted_rows(self) -> list:
        if not self._sort_col:
            return self._rows
        return sorted(self._rows, key=lambda r: _sort_key(r.get(self._sort_col, "")),
                      reverse=self._sort_desc)

    def sort_by(self, key: str) -> None:
        if self._sort_col == key:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_col, self._sort_desc = key, False
        for col in self._titles:
            mark = ""
            if col == self._sort_col:
                mark = " ▼" if self._sort_desc else " ▲"
            self.tree.heading(col, text=self._titles[col] + mark)
        self._render()

    def selected_id(self) -> str | None:
        sel = self.tree.selection()
        return sel[0] if sel else None
