# -*- coding: utf-8 -*-
"""成本与费率档案：按 SKU 填真实成本、佣金比例、单均物流。

没填档案的 SKU 回落到商品表成本 + 全局默认佣金（设置页可改），
所以填了档案的 SKU 毛利才算得准。
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from opsboard.core import analytics, db
from opsboard.ui import theme as C
from opsboard.ui.widgets import Table, fmt_money, fmt_pct


class CostDialog(tk.Toplevel):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.con = app.con
        self.title("成本与费率档案")
        self.geometry("940x620")
        self.configure(bg=C.BG)
        self.transient(master)
        self._metrics: list = []
        self._build()
        self._load()

    def _build(self) -> None:
        top = tk.Frame(self, bg=C.BG)
        top.pack(fill="x", padx=14, pady=(12, 6))
        tk.Label(top, text="成本与费率档案", bg=C.BG, fg=C.TEXT,
                 font=C.font(11, True)).pack(side="left")
        tk.Label(top, text="档案优先于商品表成本；佣金按成交额百分比填（15 表示 15%）",
                 bg=C.BG, fg=C.MUTED, font=C.font(8)).pack(side="left", padx=10)

        self.var_search = tk.StringVar()
        search = ttk.Entry(top, textvariable=self.var_search, width=20)
        search.pack(side="right")
        search.bind("<KeyRelease>", lambda _e: self._load())
        tk.Label(top, text="搜索", bg=C.BG, fg=C.MUTED, font=C.font(8)).pack(
            side="right", padx=6)

        _, body = self._panel(self, "SKU 成本档案（点击行编辑）")
        body.master.pack(fill="both", expand=True, padx=14, pady=(0, 6))
        self.tbl = Table(body, [
            ("sku", "SKU", 92, "w"), ("title", "商品", 220, "w"),
            ("platform", "平台", 90, "w"),
            ("list_cost", "商品表成本", 96, "e"), ("unit_cost", "档案成本", 92, "e"),
            ("commission", "佣金", 70, "e"), ("logistics", "物流", 74, "e"),
            ("margin", "毛利率", 76, "e"), ("source", "来源", 74, "w"),
        ], height=14)
        self.tbl.pack(fill="both", expand=True)
        self.tbl.tree.bind("<<TreeviewSelect>>", self._on_select)

        form = tk.Frame(self, bg=C.CARD, highlightbackground=C.BORDER, highlightthickness=1)
        form.pack(fill="x", padx=14, pady=(0, 12))

        row1 = tk.Frame(form, bg=C.CARD)
        row1.pack(fill="x", padx=12, pady=(10, 4))
        self.var_sku = tk.StringVar(value="未选择")
        tk.Label(row1, text="选中 SKU", bg=C.CARD, fg=C.MUTED,
                 font=C.font(8)).pack(side="left")
        tk.Label(row1, textvariable=self.var_sku, bg=C.CARD, fg=C.TEXT,
                 font=C.font(9, True), width=12, anchor="w").pack(side="left", padx=(4, 10))

        self.entries = {}
        for key, label, width in [
            ("unit_cost", "成本 ₽", 9), ("commission", "佣金 %", 7),
            ("logistics", "物流 ₽/单", 9),
        ]:
            tk.Label(row1, text=label, bg=C.CARD, fg=C.MUTED,
                     font=C.font(8)).pack(side="left", padx=(6, 3))
            var = tk.StringVar()
            self.entries[key] = var
            ttk.Entry(row1, textvariable=var, width=width).pack(side="left")

        ttk.Button(row1, text="保存档案", style="Accent.TButton",
                   command=self._save).pack(side="right", padx=(6, 0))
        ttk.Button(row1, text="清除", command=self._clear).pack(side="right")

        row2 = tk.Frame(form, bg=C.CARD)
        row2.pack(fill="x", padx=12, pady=(0, 10))
        tk.Label(row2, text="备注", bg=C.CARD, fg=C.MUTED, font=C.font(8)).pack(side="left")
        note = tk.StringVar()
        self.entries["note"] = note
        ttk.Entry(row2, textvariable=note).pack(side="left", fill="x", expand=True, padx=(8, 0))

    def _panel(self, parent, title: str):
        wrap = tk.Frame(parent, bg=C.CARD, highlightbackground=C.BORDER, highlightthickness=1)
        tk.Label(wrap, text=title, bg=C.CARD, fg=C.TEXT, font=C.font(10, True),
                 anchor="w").pack(fill="x", padx=12, pady=(10, 4))
        body = tk.Frame(wrap, bg=C.CARD)
        body.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        return wrap, body

    def _load(self) -> None:
        query = self.var_search.get().strip().lower()
        metrics = analytics.product_metrics(self.con)
        if query:
            metrics = [m for m in metrics
                       if query in m["sku"].lower() or query in m["title"].lower()]
        self._metrics = metrics
        rows = []
        for m in metrics:
            rows.append({
                "sku": m["sku"], "title": m["title"], "platform": m["platform"],
                "list_cost": fmt_money(float(m["cost"])),
                "unit_cost": fmt_money(m["unit_cost"]),
                "commission": fmt_pct(m["commission_rate"]),
                "logistics": fmt_money(m["logistics_cost"]),
                "margin": fmt_pct(m["margin"]),
                "source": "档案" if m["has_profile"] else "默认",
                "_tag": "done" if m["has_profile"] else "",
            })
        self.tbl.set_rows(rows)

    def _on_select(self, _event=None) -> None:
        iid = self.tbl.selected_id()
        if not iid:
            return
        for m in self._metrics:
            if m["sku"] == iid:
                self.var_sku.set(m["sku"])
                self.entries["unit_cost"].set(f"{m['unit_cost']:.0f}")
                self.entries["commission"].set(f"{m['commission_rate'] * 100:.1f}")
                self.entries["logistics"].set(f"{m['logistics_cost']:.0f}")
                profile = db.costs_map(self.con).get(m["sku"], {})
                self.entries["note"].set(profile.get("note") or "")
                break

    def _parse(self, key: str) -> float | None:
        text = self.entries[key].get().strip().replace(",", "")
        if not text:
            return None
        value = float(text)
        if value < 0:
            raise ValueError("不能为负数")
        if key == "commission":
            if value > 1:
                value /= 100
            if value >= 1:
                raise ValueError("佣金比例必须小于 100%")
        return value

    def _save(self) -> None:
        sku = self.var_sku.get().strip()
        if not sku or sku == "未选择":
            messagebox.showinfo("未选择", "先在表格里选一个 SKU。", parent=self)
            return
        try:
            unit_cost = self._parse("unit_cost")
            commission = self._parse("commission")
            logistics = self._parse("logistics")
        except ValueError as exc:
            messagebox.showerror("数值不合法", str(exc), parent=self)
            return
        if unit_cost is None and commission is None and logistics is None:
            messagebox.showinfo("没有内容", "至少填一项再保存。", parent=self)
            return
        db.save_cost(self.con, sku, unit_cost, commission, logistics,
                     self.entries["note"].get().strip())
        self.con.commit()
        db.add_audit(self.con, "user", "cost.save", sku, "成本档案已更新")
        self.app.refresh_all()
        self._load()

    def _clear(self) -> None:
        sku = self.var_sku.get().strip()
        if not sku or sku == "未选择":
            return
        if not messagebox.askyesno("确认", f"清除 {sku} 的成本档案？", parent=self):
            return
        db.clear_cost(self.con, sku)
        self.con.commit()
        db.add_audit(self.con, "user", "cost.clear", sku, "成本档案已清除")
        for var in self.entries.values():
            var.set("")
        self.app.refresh_all()
        self._load()
