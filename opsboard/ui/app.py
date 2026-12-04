# -*- coding: utf-8 -*-
"""主窗口：总览、商品、订单、自动化、审计、设置。"""

from __future__ import annotations

import csv
import json
import os
import queue
import re
import threading
import time
import tkinter as tk
import traceback
import webbrowser
from tkinter import filedialog, messagebox, ttk

from opsboard.connectors import registry
from opsboard.core import alerts, analytics, automation, db, sync
from opsboard.sourcing import store
from opsboard.sourcing.service import CATEGORIES, SourcingService
from opsboard.ui import theme as C
from opsboard.ui.cost_dialog import CostDialog
from opsboard.ui.widgets import (BarChart, KpiCard, LineChart, Table,
                                 fmt_int, fmt_money, fmt_pct)

STATUS_LABEL = {
    "delivered": "已签收", "shipped": "已发货", "paid": "待发货",
    "refunded": "已退款", "cancelled": "已取消", "synced": "平台同步",
}
ACTION_LABEL = {
    "replenish": "补货", "price_up": "提价", "markdown": "降价",
    "pause_ads": "停广告", "remind": "催发", "flag": "标记",
}
ACTION_STATUS = {
    "pending": "待执行", "done": "已执行", "failed": "失败",
    "rolled_back": "已撤销", "skipped": "已跳过",
}
MODE_LABEL = {"auto": "自动", "manual": "手动", "off": "关闭"}


class OpsApp(tk.Tk):
    CAT_RANGES = {"近 7 天": 7, "近 30 天": 30, "近 90 天": 90}
    REFRESH_CHOICES = {"关闭": 0, "30 秒": 30, "60 秒": 60, "5 分钟": 300, "15 分钟": 900}
    SECRET_KEYS = registry.secret_keys()

    def __init__(self, db_path, start_scheduler: bool = True, selftest: bool = False,
                 initial_tab: str = ""):
        super().__init__()
        self.db_path = db_path
        self.con = db.connect()
        self.selftest = selftest
        self.queue: queue.Queue = queue.Queue()
        self.busy = False

        self.title("欧亚电商运营台 · OpsBoard")
        self.geometry("1280x820")
        self.minsize(1120, 720)
        self.configure(bg=C.BG)
        self._center()
        self._init_style()
        self._restore_geometry()

        self.status_var = tk.StringVar(value="就绪")
        self._build_header()
        self._build_tabs()
        if initial_tab in self._tab_order:
            self.nb.select(self._tab_order.index(initial_tab))
        self._build_status()
        self._refresh_header()

        self.scheduler = automation.Scheduler(self.db_path, on_tick=self._on_scheduler_tick)
        if start_scheduler and not selftest:
            if db.get_setting(self.con, "auto.enabled", "1") == "1":
                self.scheduler.start()

        self.after(400, self.refresh_all)
        self.after(900, self._poll_queue)
        self._refresh_job = None
        self._schedule_auto_refresh()
        self.lift()
        self.attributes("-topmost", True)
        self.after(900, lambda: self.attributes("-topmost", False))
        self.bind("<F5>", lambda _e: self.refresh_all())
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------------------------------------------------------- 骨架

    def _center(self) -> None:
        self.update_idletasks()
        x = max(0, (self.winfo_screenwidth() - 1280) // 2)
        y = max(0, (self.winfo_screenheight() - 820) // 2 - 30)
        self.geometry(f"1280x820+{x}+{y}")

    def _restore_geometry(self) -> None:
        saved = db.get_setting(self.con, "ui.geometry", "")
        match = re.match(r"^(\d+)x(\d+)([+-]\d+)([+-]\d+)$", saved or "")
        if not match:
            return
        width, height, x, y = (int(g) for g in match.groups())
        if width < 1000 or height < 640:
            return
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{width}x{height}+{max(0, min(x, sw - width))}+{max(0, min(y, sh - height))}")

    def _init_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(".", font=C.font(9), background=C.BG, foreground=C.TEXT)
        style.configure("TFrame", background=C.BG)
        style.configure("TLabel", background=C.BG, foreground=C.TEXT)
        style.configure("Muted.TLabel", foreground=C.MUTED)
        style.configure("Title.TLabel", font=C.font(16, True))
        style.configure("TNotebook", background=C.BG, borderwidth=0)
        style.configure("TNotebook.Tab", padding=(20, 9), font=C.font(10))
        style.map("TNotebook.Tab",
                  background=[("selected", C.CARD)],
                  foreground=[("selected", C.ACCENT)])
        style.configure("Treeview", rowheight=27, font=C.font(9),
                        background=C.CARD, fieldbackground=C.CARD, borderwidth=0)
        style.configure("Treeview.Heading", font=C.font(9, True), background="#f7f8fa",
                        relief="flat", padding=(6, 6))
        style.configure("TButton", padding=(12, 5), font=C.font(9))
        style.configure("Accent.TButton", background=C.ACCENT, foreground="#ffffff")
        style.map("Accent.TButton", background=[("active", "#255fd0")])
        style.configure("TEntry", padding=4)
        style.configure("TCombobox", padding=3)

    def _build_header(self) -> None:
        header = tk.Frame(self, bg=C.CARD, height=70)
        header.pack(fill="x")
        header.pack_propagate(False)

        left = tk.Frame(header, bg=C.CARD)
        left.pack(side="left", padx=18, pady=12)
        tk.Label(left, text="欧亚电商运营台", bg=C.CARD, fg=C.TEXT,
                 font=C.font(17, True)).pack(anchor="w")
        tk.Label(left, text="Ozon / Wildberries · 本地 SQLite · 数据不出本机",
                 bg=C.CARD, fg=C.MUTED, font=C.font(9)).pack(anchor="w")

        right = tk.Frame(header, bg=C.CARD)
        right.pack(side="right", padx=16)

        self.chip_mode = tk.Label(right, text="演示数据", bg="#eef2ff", fg=C.ACCENT,
                                  font=C.font(8, True), padx=10, pady=3)
        self.chip_mode.pack(side="left", padx=4)
        self.chip_auto = tk.Label(right, text="自动执行 运行中", bg="#e8f6ee", fg=C.GREEN,
                                  font=C.font(8, True), padx=10, pady=3)
        self.chip_auto.pack(side="left", padx=4)

        self.btn_auto = ttk.Button(right, text="暂停自动执行", command=self._toggle_auto)
        self.btn_auto.pack(side="left", padx=(10, 6))
        ttk.Button(right, text="立即扫描", style="Accent.TButton",
                   command=self.run_scan).pack(side="left")

        tk.Frame(self, bg=C.BORDER, height=1).pack(fill="x")

    def _build_tabs(self) -> None:
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=12, pady=(10, 0))

        frames = {}
        self._tab_order = []
        for key, title in [("overview", "  总览  "), ("categories", "  品类  "),
                           ("products", "  商品  "), ("sourcing", "  选品  "),
                           ("orders", "  订单  "),
                           ("platforms", "  平台  "),
                           ("automation", "  自动化  "),
                           ("audit", "  审计日志  "), ("settings", "  设置  ")]:
            frame = tk.Frame(self.nb, bg=C.BG)
            self.nb.add(frame, text=title)
            frames[key] = frame
            self._tab_order.append(key)

        self._build_overview(frames["overview"])
        self._build_categories(frames["categories"])
        self._build_products(frames["products"])
        self._build_sourcing(frames["sourcing"])
        self._build_orders(frames["orders"])
        self._build_platforms(frames["platforms"])
        self._build_automation(frames["automation"])
        self._build_audit(frames["audit"])
        self._build_settings(frames["settings"])

    def _build_status(self) -> None:
        bar = tk.Frame(self, bg=C.CARD, height=42)
        bar.pack(fill="x", side="bottom")
        bar.pack_propagate(False)
        tk.Frame(bar, bg=C.BORDER, height=1).pack(fill="x", side="top")
        tk.Label(bar, textvariable=self.status_var, bg=C.CARD, fg=C.MUTED,
                 font=C.font(9), anchor="w").pack(side="left", padx=14)
        self.lbl_refresh = tk.Label(bar, text="", bg=C.CARD, fg=C.MUTED, font=C.font(8))
        self.lbl_refresh.pack(side="right", padx=(0, 10))
        self.lbl_scan = tk.Label(bar, text="", bg=C.CARD, fg=C.MUTED, font=C.font(8))
        self.lbl_scan.pack(side="right", padx=14)

    def _panel(self, parent, title: str):
        wrap = tk.Frame(parent, bg=C.CARD, highlightbackground=C.BORDER, highlightthickness=1)
        tk.Label(wrap, text=title, bg=C.CARD, fg=C.TEXT, font=C.font(10, True),
                 anchor="w").pack(fill="x", padx=12, pady=(10, 4))
        body = tk.Frame(wrap, bg=C.CARD)
        body.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        return wrap, body

    # ---------------------------------------------------------- 总览

    def _build_overview(self, parent: tk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(2, weight=1)

        cards = tk.Frame(parent, bg=C.BG)
        cards.grid(row=0, column=0, sticky="ew")
        for col in range(6):
            cards.columnconfigure(col, weight=1, uniform="kpi")

        self.cards = {}
        specs = [
            ("gmv", "近 30 天 GMV", C.ACCENT),
            ("profit", "毛利额", C.GREEN),
            ("aov", "客单价", "#6b5bd2"),
            ("acos", "广告 ACOS（14 天）", C.AMBER),
            ("cover", "平均可售天数", "#0e8ea6"),
            ("risk", "风险 SKU", C.RED),
        ]
        for idx, (key, label, color) in enumerate(specs):
            card = KpiCard(cards, label, "—", "", color)
            card.grid(row=0, column=idx, sticky="nsew", padx=(0 if idx == 0 else 6, 0))
            self.cards[key] = card

        charts = tk.Frame(parent, bg=C.BG)
        charts.grid(row=1, column=0, sticky="ew", pady=8)
        charts.columnconfigure(0, weight=3)
        charts.columnconfigure(1, weight=2)

        wrap_l, body_l = self._panel(charts, "GMV 走势（近 14 天）")
        wrap_l.grid(row=0, column=0, sticky="nsew")
        self.chart_line = LineChart(body_l, height=176)
        self.chart_line.pack(fill="both", expand=True)

        wrap_r, body_r = self._panel(charts, "销量 Top 8（近 30 天）")
        wrap_r.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self.chart_bar = BarChart(body_r, height=176)
        self.chart_bar.pack(fill="both", expand=True)

        bottom = tk.Frame(parent, bg=C.BG)
        bottom.grid(row=2, column=0, sticky="nsew")
        bottom.columnconfigure(0, weight=3)
        bottom.columnconfigure(1, weight=2)
        bottom.rowconfigure(0, weight=1)

        wrap_risk, body_risk = self._panel(bottom, "需要处理")
        wrap_risk.grid(row=0, column=0, sticky="nsew")
        self.tbl_risk = Table(body_risk, [
            ("sku", "SKU", 96, "w"), ("title", "商品", 230, "w"),
            ("platform", "平台", 88, "w"), ("stock", "库存", 64, "e"),
            ("cover", "可售天数", 74, "e"), ("flag", "标记", 84, "w"),
        ], height=7)
        self.tbl_risk.pack(fill="both", expand=True)

        wrap_act, body_act = self._panel(bottom, "最近动作")
        wrap_act.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self.tbl_recent = Table(body_act, [
            ("ts", "时间", 128, "w"), ("rule_name", "规则", 130, "w"),
            ("sku", "SKU", 92, "w"), ("status", "状态", 74, "w"),
        ], height=7)
        self.tbl_recent.pack(fill="both", expand=True)

    # ---------------------------------------------------------- 品类

    def _build_categories(self, parent: tk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(2, weight=3)
        parent.rowconfigure(3, weight=2)

        bar = tk.Frame(parent, bg=C.BG)
        bar.grid(row=0, column=0, sticky="ew")
        tk.Label(bar, text="统计区间", bg=C.BG, fg=C.MUTED, font=C.font(8)).pack(side="left")
        self.var_cat_range = tk.StringVar(value="近 30 天")
        cb = ttk.Combobox(bar, textvariable=self.var_cat_range, width=10,
                          state="readonly", values=list(self.CAT_RANGES))
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda _e: self._refresh_categories())
        ttk.Button(bar, text="同步平台数据", style="Accent.TButton",
                   command=self._sync_data).pack(side="left", padx=(10, 6))
        ttk.Button(bar, text="刷新", command=self.refresh_all).pack(side="left")
        ttk.Button(bar, text="导出品类表", command=self._export_categories).pack(side="left", padx=6)
        self.lbl_sync = tk.Label(bar, text="", bg=C.BG, fg=C.MUTED, font=C.font(8))
        self.lbl_sync.pack(side="right")

        cards = tk.Frame(parent, bg=C.BG)
        cards.grid(row=1, column=0, sticky="ew", pady=8)
        for col in range(4):
            cards.columnconfigure(col, weight=1, uniform="cat")
        self.cat_cards = {}
        for idx, (key, label, color) in enumerate([
            ("count", "在售品类", C.ACCENT),
            ("gmv", "区间 GMV", C.GREEN),
            ("top", "头部品类", "#6b5bd2"),
            ("skus", "覆盖 SKU", "#0e8ea6"),
        ]):
            card = KpiCard(cards, label, "—", "", color)
            card.grid(row=0, column=idx, sticky="nsew",
                      padx=(0 if idx == 0 else 6, 0))
            self.cat_cards[key] = card

        mid = tk.Frame(parent, bg=C.BG)
        mid.grid(row=2, column=0, sticky="nsew")
        mid.columnconfigure(0, weight=3)
        mid.columnconfigure(1, weight=2)
        mid.rowconfigure(0, weight=1)

        wrap_t, body_t = self._panel(mid, "品类表现（点击行查看明细）")
        wrap_t.grid(row=0, column=0, sticky="nsew")
        self.tbl_cat = Table(body_t, [
            ("cat", "品类", 96, "w"), ("gmv", "GMV", 92, "e"),
            ("share", "占比", 68, "e"), ("orders", "订单", 62, "e"),
            ("units", "件数", 62, "e"), ("aov", "客单价", 82, "e"),
            ("growth", "环比", 74, "e"), ("skus", "SKU", 54, "e"),
        ], height=8)
        self.tbl_cat.pack(fill="both", expand=True)
        self.tbl_cat.tree.bind("<<TreeviewSelect>>", self._on_category_select)
        self._cat_rows: list = []

        right = tk.Frame(mid, bg=C.BG)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)

        wrap_b, body_b = self._panel(right, "品类 GMV 排行")
        wrap_b.grid(row=0, column=0, sticky="nsew")
        self.chart_cat_bar = BarChart(body_b, height=150)
        self.chart_cat_bar.pack(fill="both", expand=True)

        wrap_l, body_l = self._panel(right, "选中品类 14 天走势")
        wrap_l.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        self.chart_cat_line = LineChart(body_l, height=140)
        self.chart_cat_line.pack(fill="both", expand=True)

        wrap_s, body_s = self._panel(parent, "品类内 SKU")
        wrap_s.grid(row=3, column=0, sticky="nsew", pady=(8, 0))
        self.lbl_cat_mix = tk.Label(body_s, text="选中品类后显示平台构成",
                                    bg=C.CARD, fg=C.MUTED, font=C.font(8), anchor="w")
        self.lbl_cat_mix.pack(fill="x", pady=(0, 4))
        self.tbl_cat_sku = Table(body_s, [
            ("sku", "SKU", 92, "w"), ("title", "商品", 220, "w"),
            ("gmv", "GMV", 92, "e"), ("units", "件数", 62, "e"),
            ("orders", "订单", 62, "e"), ("profit", "毛利", 84, "e"),
            ("margin", "毛利率", 74, "e"),
        ], height=5)
        self.tbl_cat_sku.pack(fill="both", expand=True)

    def _cat_days(self) -> int:
        return self.CAT_RANGES.get(self.var_cat_range.get(), 30)

    def _refresh_categories(self) -> None:
        days = self._cat_days()
        prev = self.tbl_cat.selected_id()
        prev_name = ""
        if prev and prev.isdigit() and int(prev) < len(self._cat_rows):
            prev_name = self._cat_rows[int(prev)]["cat"]
        cats = analytics.categories(self.con, days)
        self._cat_rows = cats
        total = sum(c["gmv"] for c in cats)
        orders = sum(c["orders"] for c in cats)

        self.cat_cards["count"].update_value(str(len(cats)), f"统计区间 {days} 天")
        self.cat_cards["gmv"].update_value(fmt_money(total), f"{fmt_int(orders)} 单")
        if cats:
            top = cats[0]
            self.cat_cards["top"].update_value(top["cat"][:5],
                                               f"占比 {fmt_pct(top['share'])}")
        else:
            self.cat_cards["top"].update_value("—", "")
        self.cat_cards["skus"].update_value(str(sum(c["skus"] for c in cats)), "各品类累加")

        self.chart_cat_bar.set_data([(c["cat"], c["gmv"]) for c in cats[:8]])

        rows = []
        for idx, c in enumerate(cats):
            rows.append({
                "cat": c["cat"], "gmv": fmt_money(c["gmv"]),
                "share": fmt_pct(c["share"]), "orders": fmt_int(c["orders"]),
                "units": fmt_int(c["units"]), "aov": fmt_money(c["aov"]),
                "growth": "—" if c["growth"] is None else f"{c['growth'] * 100:+.1f}%",
                "skus": c["skus"], "_idx": str(idx),
            })
        self.tbl_cat.set_rows(rows, row_id_key="_idx")

        if cats:
            keep_idx = next((i for i, c in enumerate(cats) if c["cat"] == prev_name), 0)
            self.tbl_cat.tree.selection_set(str(keep_idx))
            self._show_category(cats[keep_idx])
        else:
            self.tbl_cat_sku.set_rows([])
            self.chart_cat_line.set_data([])
            self.lbl_cat_mix.configure(text="当前区间没有成交数据")

        last_sync = db.get_setting(self.con, "last.sync") or "—"
        mode = "真实接口" if db.get_setting(self.con, "data.mode", "demo") == "live" else "演示数据"
        self.lbl_sync.configure(text=f"数据来源：{mode} · 最后同步：{last_sync}")

    def _on_category_select(self, _event=None) -> None:
        iid = self.tbl_cat.selected_id()
        if not iid:
            return
        try:
            idx = int(iid)
        except ValueError:
            return
        if 0 <= idx < len(self._cat_rows):
            self._show_category(self._cat_rows[idx])

    def _show_category(self, row: dict) -> None:
        detail = analytics.category_detail(self.con, row["cat"], self._cat_days())
        self.chart_cat_line.set_data(detail["daily"])

        sku_rows = []
        for item in detail["skus"]:
            profit = item["profit"]
            margin = (float(profit) / float(item["gmv"])) if profit and item["gmv"] else None
            sku_rows.append({
                "sku": item["sku"], "title": item["title"],
                "gmv": fmt_money(float(item["gmv"])),
                "units": fmt_int(item["units"]), "orders": fmt_int(item["orders"]),
                "profit": "—" if profit is None else fmt_money(float(profit)),
                "margin": "—" if margin is None else fmt_pct(margin),
            })
        self.tbl_cat_sku.set_rows(sku_rows)

        mix = " · ".join(f"{p['platform']} {p['share'] * 100:.0f}%"
                         for p in detail["platforms"]) or "—"
        self.lbl_cat_mix.configure(
            text=f"{row['cat']} · 平台构成：{mix} · SKU {len(detail['skus'])} 个")

    def _export_categories(self) -> None:
        if not self._cat_rows:
            messagebox.showinfo("没有数据", "当前区间没有可导出的品类数据。")
            return
        path = filedialog.asksaveasfilename(
            title="导出品类表", defaultextension=".csv",
            initialfile=f"categories-{time.strftime('%Y%m%d')}.csv",
            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(["品类", "GMV", "占比", "订单数", "件数",
                                 "客单价", "环比", "SKU数"])
                for c in self._cat_rows:
                    writer.writerow([
                        c["cat"], round(c["gmv"], 2), f"{c['share'] * 100:.2f}%",
                        c["orders"], c["units"], round(c["aov"], 2),
                        "" if c["growth"] is None else f"{c['growth'] * 100:.2f}%",
                        c["skus"],
                    ])
        except OSError as exc:
            messagebox.showerror("导出失败", str(exc))
            return
        self.status_var.set("已导出：" + path)

    def _sync_data(self) -> None:
        days = self._cat_days()
        self.status_var.set("正在同步平台订单…")

        def worker():
            try:
                result = sync.pull(self.db_path, days=days)
            except Exception as exc:  # noqa: BLE001
                self.queue.put({"sync_error": str(exc)})
                return
            self.queue.put({"sync": result})

        threading.Thread(target=worker, daemon=True).start()

    # ---------------------------------------------------------- 商品

    def _build_products(self, parent: tk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        bar = tk.Frame(parent, bg=C.BG)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        tk.Label(bar, text="全部 SKU（状态按库存与毛利自动标记）", bg=C.BG, fg=C.MUTED,
                 font=C.font(9)).pack(side="left")
        self.var_prod_search = tk.StringVar()
        tk.Label(bar, text="搜索 SKU / 名称", bg=C.BG, fg=C.MUTED,
                 font=C.font(8)).pack(side="left", padx=(14, 6))
        search = ttk.Entry(bar, textvariable=self.var_prod_search, width=24)
        search.pack(side="left")
        search.bind("<KeyRelease>", lambda _e: self._refresh_products())
        ttk.Button(bar, text="成本档案", command=self._open_costs).pack(side="left", padx=(10, 0))
        self.var_prod_filter = tk.StringVar(value="全部")
        cb = ttk.Combobox(bar, textvariable=self.var_prod_filter, width=10, state="readonly",
                          values=["全部", "断货风险", "低毛利", "滞销", "正常"])
        cb.pack(side="right")
        cb.bind("<<ComboboxSelected>>", lambda _e: self._refresh_products())
        tk.Label(bar, text="筛选", bg=C.BG, fg=C.MUTED, font=C.font(8)).pack(side="right", padx=6)

        _, body = self._panel(parent, "商品明细")
        body.master.grid(row=1, column=0, sticky="nsew")
        self.tbl_products = Table(body, [
            ("sku", "SKU", 92, "w"), ("title", "商品", 236, "w"),
            ("platform", "平台", 88, "w"), ("price", "售价", 78, "e"),
            ("cost", "成本", 72, "e"), ("commission", "佣金", 58, "e"),
            ("logistics", "物流", 58, "e"), ("margin", "毛利率", 72, "e"),
            ("stock", "库存", 58, "e"), ("cover", "可售天数", 70, "e"),
            ("units30", "30 天销量", 78, "e"), ("flag", "标记", 82, "w"),
        ], height=14)
        self.tbl_products.pack(fill="both", expand=True)

    # ---------------------------------------------------------- 1688 选品

    def _build_sourcing(self, parent: tk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(3, weight=1)

        bar = tk.Frame(parent, bg=C.BG)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        tk.Label(bar, text="类目", bg=C.BG, fg=C.MUTED, font=C.font(8)).pack(side="left")
        self.var_sourcing_cat = tk.StringVar(value="家居收纳")
        cb_cat = ttk.Combobox(bar, textvariable=self.var_sourcing_cat, width=10,
                              state="readonly", values=list(CATEGORIES))
        cb_cat.pack(side="left", padx=(6, 14))
        cb_cat.bind("<<ComboboxSelected>>", lambda _e: self._on_sourcing_category())

        tk.Label(bar, text="关键词", bg=C.BG, fg=C.MUTED, font=C.font(8)).pack(side="left")
        self.var_sourcing_kw = tk.StringVar(value=CATEGORIES["家居收纳"]["keywords"][0])
        cb_kw = ttk.Combobox(bar, textvariable=self.var_sourcing_kw, width=18, state="normal",
                             values=CATEGORIES["家居收纳"]["keywords"])
        cb_kw.pack(side="left", padx=(6, 12))

        ttk.Button(bar, text="开始采集", style="Accent.TButton",
                   command=self.run_sourcing).pack(side="left")
        ttk.Button(bar, text="刷新列表", command=self._refresh_sourcing).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="打开 Ego Lite", command=self._open_ego).pack(side="left", padx=(8, 0))
        self.lbl_sourcing = tk.Label(bar, text="", bg=C.BG, fg=C.MUTED, font=C.font(8))
        self.lbl_sourcing.pack(side="right")

        note = tk.Frame(parent, bg=C.BG)
        note.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        tk.Label(
            note,
            text="一次登录后复用 Ego Lite 的 1688 登录态；只取少量搜索结果，详情页限量；"
                 "评分按类目加价、汇率和国际物流假设计算，结果用于筛选，不直接上架。",
            bg=C.BG, fg=C.MUTED, font=C.font(8), anchor="w",
        ).pack(side="left")

        # 按类目链接采集：贴 1688 搜索/类目链接，按原排序翻页
        link_bar = tk.Frame(parent, bg=C.BG)
        link_bar.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        tk.Label(link_bar, text="类目链接", bg=C.BG, fg=C.MUTED, font=C.font(8)).pack(side="left")
        self.var_sourcing_url = tk.StringVar(value="")
        ent_url = ttk.Entry(link_bar, textvariable=self.var_sourcing_url)
        ent_url.pack(side="left", fill="x", expand=True, padx=(6, 8))
        tk.Label(link_bar, text="页数", bg=C.BG, fg=C.MUTED, font=C.font(8)).pack(side="left")
        self.var_sourcing_pages = tk.StringVar(value="1")
        ttk.Spinbox(link_bar, from_=1, to=20, width=4,
                    textvariable=self.var_sourcing_pages).pack(side="left", padx=(4, 8))
        ttk.Button(link_bar, text="按链接采集",
                   command=self.run_sourcing_url).pack(side="left")
        self.lbl_link = tk.Label(link_bar, text="", bg=C.BG, fg=C.MUTED, font=C.font(8))
        self.lbl_link.pack(side="right")

        _, body = self._panel(parent, "1688 候选品（A 安排样品核实 · B 补字段再比价 · C 暂缓/放弃）")
        body.master.grid(row=3, column=0, sticky="nsew")
        self.tbl_sourcing = Table(body, [
            ("grade", "评级", 48, "center"), ("score", "分数", 50, "e"),
            ("title", "商品", 250, "w"),
            ("pack_qty", "建议打包", 68, "center"), ("landed_unit", "到手/件", 72, "e"),
            ("break_even_unit", "保本价", 68, "e"), ("net_margin", "净利率", 62, "e"),
            ("sales_count", "销量", 72, "e"), ("evidence", "数据", 52, "center"),
            ("action", "下一步", 128, "w"), ("reasons", "风险/缺口", 220, "w"),
        ], height=14)
        self.tbl_sourcing.pack(fill="both", expand=True)
        self.tbl_sourcing.tree.bind("<Double-1>", self._open_sourcing_url)

    def _on_sourcing_category(self) -> None:
        cat = self.var_sourcing_cat.get()
        values = CATEGORIES.get(cat, {}).get("keywords", [])
        if values:
            self.var_sourcing_kw.set(values[0])

    @staticmethod
    def _open_ego() -> None:
        program_files = os.environ.get("PROGRAMFILES", "")
        local_app = os.environ.get("LOCALAPPDATA", "")
        paths = []
        if program_files:
            paths.append(os.path.join(program_files, "Citro Labs", "ego lite", "Application", "ego.exe"))
        if local_app:
            paths.append(os.path.join(local_app, "Programs", "ego lite", "ego.exe"))
        for path in paths:
            if os.path.isfile(path):
                try:
                    os.startfile(path)  # type: ignore[attr-defined]
                    return
                except OSError:
                    break
        messagebox.showinfo("Ego Lite", "未找到 Ego Lite，请先完成安装。")

    def run_sourcing_url(self) -> None:
        if self.busy:
            messagebox.showinfo("选品", "当前还有任务在跑，请稍等。")
            return
        url = self.var_sourcing_url.get().strip()
        if not url:
            messagebox.showwarning("选品", "请先粘贴 1688 类目或搜索链接。")
            return
        try:
            pages = max(1, min(int(self.var_sourcing_pages.get()), 20))
        except ValueError:
            pages = 1
        try:
            detail_limit = int(db.get_setting(self.con, "sourcing.detail_limit", "5"))
        except ValueError:
            detail_limit = 5
        self.busy = True
        self.status_var.set("正在按类目链接采集 1688")
        self.lbl_link.configure(text="采集中…")
        self.lbl_sourcing.configure(text="采集中…")

        def worker() -> None:
            try:
                result = SourcingService(self.db_path).collect_url(
                    url, pages=pages, detail_limit=detail_limit)
                self.queue.put({"sourcing_url": result})
            except Exception as exc:  # noqa: BLE001
                self.queue.put({"sourcing_error": str(exc)})

        threading.Thread(target=worker, daemon=True).start()

    def run_sourcing(self) -> None:
        if self.busy:
            messagebox.showinfo("选品", "当前还有任务在跑，请稍等。")
            return
        category = self.var_sourcing_cat.get().strip()
        keyword = self.var_sourcing_kw.get().strip()
        if category not in CATEGORIES:
            messagebox.showwarning("选品", "请选择实验类目。")
            return
        if not keyword:
            messagebox.showwarning("选品", "请填写关键词。")
            return
        try:
            search_limit = int(db.get_setting(self.con, "sourcing.search_limit", "50"))
            detail_limit = int(db.get_setting(self.con, "sourcing.detail_limit", "5"))
        except ValueError:
            search_limit, detail_limit = 50, 5
        self.busy = True
        self.status_var.set(f"正在采集 1688：{category} / {keyword}")
        self.lbl_sourcing.configure(text="采集中…")

        def worker() -> None:
            try:
                result = SourcingService(self.db_path).collect(
                    category, keyword, search_limit=search_limit, detail_limit=detail_limit)
                self.queue.put({"sourcing": result})
            except Exception as exc:  # noqa: BLE001
                self.queue.put({"sourcing_error": str(exc)})

        threading.Thread(target=worker, daemon=True).start()

    def _refresh_sourcing(self) -> None:
        try:
            rows = store.list_candidates(self.con, 300)
        except Exception as exc:  # noqa: BLE001
            self.lbl_sourcing.configure(text=f"读取失败：{exc}")
            return
        view = []
        for r in rows:
            try:
                reasons = json.loads(r.get("reasons") or "[]")
            except (TypeError, ValueError):
                reasons = []
            try:
                missing = json.loads(r.get("missing") or "[]")
            except (TypeError, ValueError):
                missing = []
            note = "；".join(reasons[:2])
            if not note and missing:
                note = "待补：" + "、".join(missing[:3])
            if note and missing:
                note += "｜待补：" + "、".join(missing[:2])
            rep = r.get("repurchase_rate")
            sales_text = str(r.get("sales_text") or "")
            sales_view = fmt_int(float(r.get("sales_count") or 0))
            if "万" in sales_text:
                sales_view = "≈" + sales_view        # 展示近似值，不写成精确销量
            pack_qty = r.get("pack_qty")
            landed = r.get("landed_unit")
            break_even = r.get("break_even_unit")
            evidence = {"complete": "完整", "partial": "部分", "insufficient": "不足"}
            view.append({
                "item_id": r.get("item_id"),
                "grade": r.get("grade") or "C",
                "score": f"{float(r.get('score') or 0):.0f}",
                "title": r.get("title") or "",
                "pack_qty": f"{int(pack_qty)} 件" if pack_qty else "—",
                "landed_unit": f"¥{float(landed):.2f}" if landed is not None else "—",
                "break_even_unit": f"¥{float(break_even):.2f}" if break_even is not None else "—",
                "net_margin": fmt_pct(float(r.get("net_rate")))
                if r.get("net_rate") is not None else "—",
                "sales_count": sales_view,
                "evidence": evidence.get(str(r.get("evidence") or ""), "—"),
                "action": r.get("action") or "—",
                "reasons": note or "—",
                "_tag": "" if r.get("grade") == "A" else ("warn" if r.get("grade") == "B" else "risk"),
            })
        self.tbl_sourcing.set_rows(view, "", "item_id")
        # 每次刷新回到顶部，否则新排序后视口会停在中间，看不到 A 级
        self.tbl_sourcing.tree.yview_moveto(0)
        counts = {g: sum(1 for x in view if x["grade"] == g) for g in ("A", "B", "C")}
        self.lbl_sourcing.configure(
            text=f"共 {len(view)} 条 · A {counts['A']} / B {counts['B']} / C {counts['C']}"
            if view else "还没有候选，点“开始采集”或粘贴类目链接")
        if not self.lbl_link.cget("text"):
            last = store.last_run(self.con)
            if last and last.get("source_url"):
                self.lbl_link.configure(
                    text=f"上次：{last.get('keyword') or ''} · {last.get('pages') or 0} 页 · "
                         f"停止：{last.get('stop_reason') or '—'} · {last.get('status')}")

    def _open_sourcing_url(self, _event=None) -> None:
        item_id = self.tbl_sourcing.selected_id()
        if not item_id:
            return
        row = self.con.execute(
            "SELECT url FROM sourcing_candidates WHERE item_id=?", (item_id,)).fetchone()
        if row and row["url"]:
            webbrowser.open(row["url"])

    # ---------------------------------------------------------- 订单

    def _build_orders(self, parent: tk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(2, weight=1)

        chips = tk.Frame(parent, bg=C.BG)
        chips.grid(row=0, column=0, sticky="ew")
        self.order_chips = {}
        for idx, (key, label, color) in enumerate([
            ("delivered", "已签收", C.GREEN), ("shipped", "已发货", "#6b5bd2"),
            ("paid", "待发货", C.AMBER), ("refunded", "已退款", C.RED),
            ("cancelled", "已取消", C.MUTED),
        ]):
            chip = tk.Frame(chips, bg=C.CARD, highlightbackground=C.BORDER,
                            highlightthickness=1)
            chip.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 6, 0))
            chips.columnconfigure(idx, weight=1, uniform="ord")
            tk.Label(chip, text=label, bg=C.CARD, fg=color, font=C.font(9)).pack(
                side="left", padx=10, pady=8)
            value = tk.Label(chip, text="0", bg=C.CARD, fg=C.TEXT, font=C.font(12, True))
            value.pack(side="right", padx=10)
            self.order_chips[key] = value

        bar = tk.Frame(parent, bg=C.BG)
        bar.grid(row=1, column=0, sticky="ew", pady=6)
        self.var_order_filter = tk.StringVar(value="全部")
        cb = ttk.Combobox(bar, textvariable=self.var_order_filter, width=10, state="readonly",
                          values=["全部", "待发货", "已发货", "已签收", "平台同步", "已退款", "已取消"])
        cb.pack(side="right")
        cb.bind("<<ComboboxSelected>>", lambda _e: self._refresh_orders())
        tk.Label(bar, text="状态", bg=C.BG, fg=C.MUTED, font=C.font(8)).pack(side="right", padx=6)

        _, body = self._panel(parent, "订单流水（最近 500 条）")
        body.master.grid(row=2, column=0, sticky="nsew")
        self.tbl_orders = Table(body, [
            ("order_id", "订单号", 150, "w"), ("platform", "平台", 94, "w"),
            ("sku", "SKU", 92, "w"), ("qty", "数量", 54, "e"),
            ("price", "金额", 88, "e"), ("commission", "佣金", 82, "e"),
            ("status", "状态", 74, "w"), ("created_at", "下单时间", 140, "w"),
            ("region", "地区", 92, "w"),
        ], height=14)
        self.tbl_orders.pack(fill="both", expand=True)

    # ---------------------------------------------------------- 平台

    def _build_platforms(self, parent: tk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(2, weight=1)

        head = tk.Frame(parent, bg=C.BG)
        head.grid(row=0, column=0, sticky="ew")
        self.lbl_platform_summary = tk.Label(
            head, text="正在读取平台状态…", bg=C.BG, fg=C.TEXT,
            font=C.font(11, True), anchor="w")
        self.lbl_platform_summary.pack(side="left")
        tk.Label(head, text="只接官方 Seller API；没有官方接口的平台不硬接",
                 bg=C.BG, fg=C.MUTED, font=C.font(8)).pack(side="right")

        bar = tk.Frame(parent, bg=C.BG)
        bar.grid(row=1, column=0, sticky="ew", pady=6)
        ttk.Button(bar, text="刷新状态", command=self._refresh_platforms).pack(side="left")
        ttk.Button(bar, text="测试选中平台", command=self._test_selected_platform).pack(
            side="left", padx=6)
        ttk.Button(bar, text="去设置填凭证", command=lambda: self._select_tab("settings")).pack(
            side="left")
        tk.Label(bar, text="订单同步会跳过未配置平台，不会用演示数据顶替",
                 bg=C.BG, fg=C.MUTED, font=C.font(8)).pack(side="right")

        _, body = self._panel(parent, "欧亚平台接入与数据能力")
        body.master.grid(row=2, column=0, sticky="nsew")
        self.tbl_platforms = Table(body, [
            ("name", "平台", 104, "w"), ("region", "区域", 150, "w"),
            ("api", "官方接口", 100, "w"), ("own", "自有销售数据", 170, "w"),
            ("selection", "选品可用数据", 330, "w"), ("status", "状态", 74, "e"),
        ], height=8)
        self.tbl_platforms.pack(fill="both", expand=True)
        self.tbl_platforms.tree.bind("<<TreeviewSelect>>", self._on_platform_select)

        _, detail = self._panel(parent, "选中平台")
        detail.master.grid(row=3, column=0, sticky="nsew", pady=(8, 0))
        self.platform_detail = tk.Text(detail, height=5, bg=C.CARD, fg=C.TEXT,
                                       font=C.font(9), relief="flat", wrap="word")
        self.platform_detail.pack(fill="both", expand=True)
        self.platform_detail.configure(state="disabled")

        self._platform_specs = {s.key: s for s in registry.specs()}

    def _refresh_platforms(self) -> None:
        configured = sum(1 for s in registry.specs()
                         if s.implemented and registry.configured(self.con, s.key))
        implemented = sum(1 for s in registry.specs() if s.implemented)
        self.lbl_platform_summary.configure(
            text=f"已接入 {implemented} 个官方接口平台 · 已配置 {configured} 个")

        rows = []
        for spec in registry.specs():
            if not spec.implemented:
                status, tag = "规划中", ""
            elif registry.configured(self.con, spec.key):
                status, tag = "已配置", "done"
            else:
                status, tag = "未配置", "warn"
            rows.append({
                "key": spec.key, "name": spec.name, "region": spec.region,
                "api": spec.api, "own": spec.own_data,
                "selection": spec.selection_data, "status": status, "_tag": tag,
            })
        self.tbl_platforms.set_rows(rows, row_id_key="key")
        if not self.tbl_platforms.tree.selection() and rows:
            self.tbl_platforms.tree.selection_set(rows[0]["key"])
            self._on_platform_select()

    def _on_platform_select(self, _event=None) -> None:
        key = self.tbl_platforms.selected_id()
        spec = self._platform_specs.get(key or "")
        if not spec:
            return
        text = (f"{spec.name} · {spec.region}\n"
                f"接口：{spec.api}    {spec.note}\n"
                f"自有数据：{spec.own_data}\n"
                f"选品数据：{spec.selection_data}\n"
                f"文档：{spec.docs}")
        self.platform_detail.configure(state="normal")
        self.platform_detail.delete("1.0", "end")
        self.platform_detail.insert("1.0", text)
        self.platform_detail.configure(state="disabled")

    def _test_selected_platform(self) -> None:
        key = self.tbl_platforms.selected_id()
        if not key:
            self.status_var.set("先选一个平台")
            return
        self._test(key)

    def _select_tab(self, key: str) -> None:
        if key in self._tab_order:
            self.nb.select(self._tab_order.index(key))

    # ---------------------------------------------------------- 自动化

    def _build_automation(self, parent: tk.Frame) -> None:
        parent.columnconfigure(1, weight=1)
        parent.rowconfigure(0, weight=1)

        side = tk.Frame(parent, bg=C.BG, width=372)
        side.grid(row=0, column=0, sticky="nsew")
        side.grid_propagate(False)

        tk.Label(side, text="规则与执行方式", bg=C.BG, fg=C.TEXT,
                 font=C.font(11, True)).pack(anchor="w", pady=(0, 6))
        tk.Label(side, text="自动 = 扫描到即执行；手动 = 进待办等你点；关闭 = 不检测",
                 bg=C.BG, fg=C.MUTED, font=C.font(8)).pack(anchor="w", pady=(0, 8))

        self.rule_vars = {}
        for rule in automation.RULES:
            card = tk.Frame(side, bg=C.CARD, highlightbackground=C.BORDER,
                            highlightthickness=1)
            card.pack(fill="x", pady=4)
            head = tk.Frame(card, bg=C.CARD)
            head.pack(fill="x", padx=10, pady=(8, 0))
            tk.Label(head, text=f"{rule['id']}  {rule['name']}", bg=C.CARD, fg=C.TEXT,
                     font=C.font(9, True)).pack(side="left")
            var = tk.StringVar(value=MODE_LABEL[automation.rule_mode(self.con, rule["id"])])
            self.rule_vars[rule["id"]] = var
            combo = ttk.Combobox(head, textvariable=var, width=6, state="readonly",
                                 values=["自动", "手动", "关闭"])
            combo.pack(side="right")
            combo.bind("<<ComboboxSelected>>",
                       lambda _e, rid=rule["id"], v=var: self._set_rule_mode(rid, v.get()))
            tk.Label(card, text=rule["desc"], bg=C.CARD, fg=C.MUTED, font=C.font(8),
                     wraplength=330, justify="left", anchor="w").pack(
                fill="x", padx=10, pady=(2, 8))

        right = tk.Frame(parent, bg=C.BG)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        right.rowconfigure(2, weight=1)
        right.columnconfigure(0, weight=1)

        bar = tk.Frame(right, bg=C.BG)
        bar.grid(row=0, column=0, sticky="ew")
        ttk.Button(bar, text="执行选中", style="Accent.TButton",
                   command=self._execute_selected).pack(side="left")
        ttk.Button(bar, text="撤销选中", command=self._rollback_selected).pack(side="left", padx=6)
        ttk.Button(bar, text="执行全部待办", command=self._execute_all).pack(side="left")
        ttk.Button(bar, text="刷新", command=self.refresh_all).pack(side="right")

        self.lbl_pending = tk.Label(right, text="", bg=C.BG, fg=C.MUTED, font=C.font(8))
        self.lbl_pending.grid(row=1, column=0, sticky="w", pady=(6, 4))

        _, body = self._panel(right, "待办与执行记录")
        body.master.grid(row=2, column=0, sticky="nsew")
        self.tbl_actions = Table(body, [
            ("id", "#", 46, "e"), ("ts", "生成时间", 136, "w"),
            ("rule_name", "规则", 130, "w"), ("sku", "对象", 110, "w"),
            ("kind", "动作", 70, "w"), ("payload", "依据", 220, "w"),
            ("status", "状态", 76, "w"),
        ], height=14)
        self.tbl_actions.pack(fill="both", expand=True)

    # ---------------------------------------------------------- 审计

    def _build_audit(self, parent: tk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=3)
        parent.rowconfigure(3, weight=1)

        tk.Label(parent, text="所有自动执行、撤销与导入都会留痕", bg=C.BG, fg=C.MUTED,
                 font=C.font(9)).grid(row=0, column=0, sticky="w", pady=(0, 6))

        _, body = self._panel(parent, "审计流水")
        body.master.grid(row=1, column=0, sticky="nsew")
        self.tbl_audit = Table(body, [
            ("id", "#", 46, "e"), ("ts", "时间", 146, "w"), ("actor", "触发方", 74, "w"),
            ("event", "事件", 130, "w"), ("ref", "对象", 90, "w"),
            ("detail", "明细", 520, "w"),
        ], height=10)
        self.tbl_audit.pack(fill="both", expand=True)
        self.tbl_audit.tree.bind("<<TreeviewSelect>>", self._on_audit_select)

        _, detail = self._panel(parent, "选中记录")
        detail.master.grid(row=3, column=0, sticky="nsew", pady=(8, 0))
        self.audit_detail = tk.Text(detail, height=5, bg=C.CARD, fg=C.TEXT,
                                    font=C.font(9), relief="flat", wrap="word")
        self.audit_detail.pack(fill="both", expand=True)
        self.audit_detail.configure(state="disabled")

    # ---------------------------------------------------------- 设置

    def _build_settings(self, parent: tk.Frame) -> None:
        canvas = tk.Canvas(parent, bg=C.BG, highlightthickness=0)
        scroll = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=C.BG)
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        inner.columnconfigure(0, weight=1)
        inner.columnconfigure(1, weight=1)

        self.set_vars = {}
        left = tk.LabelFrame(inner, text="数据源与凭证", bg=C.BG, fg=C.TEXT,
                             font=C.font(10, True), padx=12, pady=10)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=(0, 8))
        right = tk.LabelFrame(inner, text="自动化护栏", bg=C.BG, fg=C.TEXT,
                              font=C.font(10, True), padx=12, pady=10)
        right.grid(row=0, column=1, sticky="nsew", pady=(0, 8))

        def field(master, row, label, key, show=None, hint=""):
            tk.Label(master, text=label, bg=C.BG, fg=C.TEXT, font=C.font(9)).grid(
                row=row, column=0, sticky="w", pady=(6, 0))
            current = (db.get_secret(self.con, key) if key in self.SECRET_KEYS
                       else db.get_setting(self.con, key, ""))
            var = tk.StringVar(value=current)
            self.set_vars[key] = var
            entry = ttk.Entry(master, textvariable=var, width=34, show=show or "")
            entry.grid(row=row, column=1, sticky="w", pady=(6, 0))
            if hint:
                tk.Label(master, text=hint, bg=C.BG, fg=C.MUTED, font=C.font(8)).grid(
                    row=row + 1, column=1, sticky="w")
            return entry

        self.var_mode = tk.StringVar(value=db.get_setting(self.con, "data.mode", "demo"))
        mode_row = tk.Frame(left, bg=C.BG)
        mode_row.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        tk.Label(mode_row, text="数据模式", bg=C.BG, font=C.font(9)).pack(side="left")
        ttk.Radiobutton(mode_row, text="演示数据", value="demo",
                        variable=self.var_mode).pack(side="left", padx=8)
        ttk.Radiobutton(mode_row, text="真实接口", value="live",
                        variable=self.var_mode).pack(side="left")

        field(left, 1, "Ozon Client-Id", "ozon.client_id")
        field(left, 3, "Ozon Api-Key", "ozon.api_key", show="*")
        field(left, 5, "Ozon 仓库 ID", "ozon.warehouse_id",
              hint="改库存必须指定仓库，留空则改库存动作会失败并留痕")
        field(left, 7, "Wildberries Token", "wb.token", show="*")

        btn_row = tk.Frame(left, bg=C.BG)
        btn_row.grid(row=9, column=0, columnspan=2, sticky="w", pady=(10, 0))
        ttk.Button(btn_row, text="测试 Ozon", command=lambda: self._test("ozon")).pack(side="left")
        ttk.Button(btn_row, text="测试 WB", command=lambda: self._test("wb")).pack(side="left", padx=6)

        tk.Label(left, text="凭证用 Windows DPAPI 加密后存本机，绑定当前账户；\n"
                             "换机器或换账户需重新填一次。", bg=C.BG, fg=C.MUTED,
                 font=C.font(8), justify="left").grid(
            row=10, column=0, columnspan=2, sticky="w", pady=(8, 0))

        platform_box = tk.LabelFrame(inner, text="欧亚平台凭证（官方 Seller API）",
                                     bg=C.BG, fg=C.TEXT, font=C.font(10, True),
                                     padx=10, pady=8)
        platform_box.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        platform_box.columnconfigure(0, weight=1, uniform="plat")
        platform_box.columnconfigure(1, weight=1, uniform="plat")
        new_specs = [s for s in registry.specs()
                     if s.implemented and s.key not in ("ozon", "wb")]
        for idx, spec in enumerate(new_specs):
            box = tk.LabelFrame(platform_box, text=spec.name, bg=C.BG, fg=C.TEXT,
                                font=C.font(9, True), padx=8, pady=6)
            box.grid(row=idx // 2, column=idx % 2, sticky="nsew", padx=4, pady=4)
            box.columnconfigure(1, weight=1)
            row = 0
            for f in spec.fields:
                field(box, row, f.label, f.key,
                      show="*" if f.secret else None, hint=f.hint)
                row += 2
            ttk.Button(box, text="测试连接",
                       command=lambda k=spec.key: self._test(k)).grid(
                row=row, column=0, columnspan=2, sticky="w", pady=(6, 0))

        self.var_auto = tk.BooleanVar(value=db.get_setting(self.con, "auto.enabled", "1") == "1")
        ttk.Checkbutton(right, text="启用自动执行（关闭后只扫描不执行）",
                        variable=self.var_auto).grid(row=0, column=0, columnspan=2, sticky="w")
        field(right, 1, "扫描间隔（秒）", "auto.interval", hint="最小 30 秒，默认 180")
        field(right, 3, "单次扫描最多执行", "auto.max_per_scan")
        field(right, 5, "单次调价上限", "auto.max_price_delta", hint="0.15 表示单次最多涨/降 15%")

        refresh_sec = int(db.get_setting(self.con, "ui.refresh", "0") or 0)
        refresh_label = next((k for k, v in self.REFRESH_CHOICES.items() if v == refresh_sec), "关闭")
        self.var_refresh = tk.StringVar(value=refresh_label)
        tk.Label(right, text="界面自动刷新", bg=C.BG, fg=C.TEXT, font=C.font(9)).grid(
            row=7, column=0, sticky="w", pady=(6, 0))
        ttk.Combobox(right, textvariable=self.var_refresh, width=10, state="readonly",
                     values=list(self.REFRESH_CHOICES)).grid(row=7, column=1, sticky="w",
                                                             pady=(6, 0))

        self.var_commission = tk.StringVar(
            value=f"{float(db.get_setting(self.con, 'finance.commission', '0.15') or 0.15) * 100:.1f}")
        tk.Label(right, text="默认佣金（%）", bg=C.BG, fg=C.TEXT, font=C.font(9)).grid(
            row=9, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(right, textvariable=self.var_commission, width=12).grid(
            row=9, column=1, sticky="w", pady=(6, 0))
        tk.Label(right, text="没有成本档案的 SKU 用这个默认值", bg=C.BG, fg=C.MUTED,
                 font=C.font(8)).grid(row=10, column=1, sticky="w")

        self.var_logistics = tk.StringVar(
            value=db.get_setting(self.con, "finance.logistics", "0") or "0")
        tk.Label(right, text="默认物流（₽/单）", bg=C.BG, fg=C.TEXT, font=C.font(9)).grid(
            row=11, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(right, textvariable=self.var_logistics, width=12).grid(
            row=11, column=1, sticky="w", pady=(6, 0))

        tk.Label(right, text="护栏兜底：价格调整被限制在区间内；\n"
                             "每日执行上限 200 条；每条动作都能撤销。",
                 bg=C.BG, fg=C.MUTED, font=C.font(8), justify="left").grid(
            row=13, column=0, columnspan=2, sticky="w", pady=(10, 0))

        alert_box = tk.LabelFrame(inner, text="告警通知", bg=C.BG, fg=C.TEXT,
                                  font=C.font(10, True), padx=12, pady=10)
        alert_box.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 8))

        self.var_alert = tk.BooleanVar(
            value=db.get_setting(self.con, "alert.enabled", "0") == "1")
        ttk.Checkbutton(alert_box, text="自动执行后推送摘要（只发规则、SKU、结果，不发凭证与订单明细）",
                        variable=self.var_alert).grid(row=0, column=0, columnspan=3, sticky="w")
        tk.Label(alert_box, text="Webhook", bg=C.BG, fg=C.TEXT, font=C.font(9)).grid(
            row=1, column=0, sticky="w", pady=(6, 0))
        self.var_webhook = tk.StringVar(value=db.get_setting(self.con, "alert.webhook", ""))
        ttk.Entry(alert_box, textvariable=self.var_webhook, width=64).grid(
            row=1, column=1, sticky="w", padx=(8, 0), pady=(6, 0))
        tk.Label(alert_box, text="飞书群机器人地址，或任意接受 JSON 的 webhook", bg=C.BG,
                 fg=C.MUTED, font=C.font(8)).grid(row=2, column=1, sticky="w")

        tk.Label(alert_box, text="最小间隔（秒）", bg=C.BG, fg=C.TEXT, font=C.font(9)).grid(
            row=3, column=0, sticky="w", pady=(6, 0))
        self.var_alert_gap = tk.StringVar(
            value=db.get_setting(self.con, "alert.min_interval", "900") or "900")
        ttk.Entry(alert_box, textvariable=self.var_alert_gap, width=12).grid(
            row=3, column=1, sticky="w", padx=(8, 0), pady=(6, 0))
        ttk.Button(alert_box, text="发送测试消息",
                   command=self._test_alert).grid(row=1, column=2, padx=(10, 0))

        save_row = tk.Frame(inner, bg=C.BG)
        save_row.grid(row=3, column=0, columnspan=2, sticky="w", pady=6)
        ttk.Button(save_row, text="保存设置", style="Accent.TButton",
                   command=self._save_settings).pack(side="left")
        tk.Label(save_row, text="CSV 平台", bg=C.BG, fg=C.MUTED,
                 font=C.font(8)).pack(side="left", padx=(14, 4))
        self.var_import_platform = tk.StringVar(value="Ozon")
        ttk.Combobox(save_row, textvariable=self.var_import_platform, width=14,
                     state="readonly",
                     values=[s.name for s in registry.specs()]).pack(side="left")
        ttk.Button(save_row, text="导入订单 CSV", command=self._import_csv).pack(side="left", padx=8)
        ttk.Button(save_row, text="打开数据目录", command=self._open_data_dir).pack(side="left")
        ttk.Button(save_row, text="重置演示数据", command=self._reset_demo).pack(side="left", padx=8)

        tk.Label(inner, text=f"数据库：{self.db_path}", bg=C.BG, fg=C.MUTED,
                 font=C.font(8)).grid(row=4, column=0, columnspan=2, sticky="w")

    # ---------------------------------------------------------- 刷新

    def refresh_all(self) -> None:
        try:
            self._refresh_overview()
            self._refresh_categories()
            self._refresh_products()
            self._refresh_sourcing()
            self._refresh_orders()
            self._refresh_platforms()
            self._refresh_automation()
            self._refresh_audit()
            self._refresh_header()
        except Exception as exc:  # noqa: BLE001 - 刷新失败不应炸窗口
            self.status_var.set(f"刷新失败：{exc}")

    def _schedule_auto_refresh(self) -> None:
        if self._refresh_job:
            try:
                self.after_cancel(self._refresh_job)
            except tk.TclError:
                pass
            self._refresh_job = None
        if self.selftest:
            return
        try:
            seconds = int(db.get_setting(self.con, "ui.refresh", "0") or 0)
        except ValueError:
            seconds = 0
        if seconds > 0:
            self._refresh_job = self.after(seconds * 1000, self._auto_refresh)

    def _auto_refresh(self) -> None:
        self._refresh_job = None
        if not self.busy:
            self.refresh_all()
        self._schedule_auto_refresh()

    def _refresh_header(self) -> None:
        mode = db.get_setting(self.con, "data.mode", "demo")
        if mode == "live":
            self.chip_mode.configure(text="真实接口", bg="#e8f6ee", fg=C.GREEN)
        else:
            self.chip_mode.configure(text="演示数据", bg="#eef2ff", fg=C.ACCENT)

        enabled = db.get_setting(self.con, "auto.enabled", "1") == "1"
        if enabled:
            self.chip_auto.configure(text="自动执行 运行中", bg="#e8f6ee", fg=C.GREEN)
            self.btn_auto.configure(text="暂停自动执行")
        else:
            self.chip_auto.configure(text="自动执行 已暂停", bg="#fff1f0", fg=C.RED)
            self.btn_auto.configure(text="恢复自动执行")
        self.lbl_scan.configure(text="最后扫描：" + (db.get_setting(self.con, "last.scan") or "—"))
        try:
            seconds = int(db.get_setting(self.con, "ui.refresh", "0") or 0)
        except ValueError:
            seconds = 0
        self.lbl_refresh.configure(
            text=f"自动刷新 {seconds} 秒" if seconds else "自动刷新 关闭")

    def _refresh_overview(self) -> None:
        con = self.con
        m = analytics.overview(con)
        self.cards["gmv"].update_value(fmt_money(m["gmv"]),
                                       f"{fmt_int(m['orders'])} 单 · {fmt_int(m['units'])} 件")
        self.cards["profit"].update_value(fmt_money(m["profit"]),
                                          f"毛利率 {fmt_pct(m['margin'])}",
                                          accent=C.GREEN if m["profit"] >= 0 else C.RED)
        self.cards["aov"].update_value(fmt_money(m["aov"]), "近 30 天")
        self.cards["acos"].update_value(fmt_pct(m["acos"]), f"花费 {fmt_money(m['spend'])}")
        self.cards["cover"].update_value(f"{m['cover']:.0f} 天",
                                         f"库存货值 {fmt_money(m['stock_value'])}")
        self.cards["risk"].update_value(str(m["risk_count"]),
                                        f"断货 {m['stockout_count']} · 滞销 {m['slow_count']} · 低毛利 {m['low_margin_count']}")

        self.chart_line.set_data(analytics.daily_gmv(con, 14))
        self.chart_bar.set_data([(title, units) for _sku, title, units
                                 in analytics.top_skus(con, 8)])

        metrics = analytics.product_metrics(con)
        risk = [x for x in metrics if x["flag"] != "正常"]
        risk.sort(key=lambda x: (x["cover"] if x["cover"] is not None else 999))
        self.tbl_risk.set_rows([{
            "sku": x["sku"], "title": x["title"], "platform": x["platform"],
            "stock": fmt_int(x["stock"]),
            "cover": f"{x['cover']:.0f}" if x["cover"] is not None else "—",
            "flag": x["flag"],
            "_tag": "risk" if x["flag"] == "断货风险" else "warn",
        } for x in risk[:40]])

        recent = db.actions(con, limit=10)
        self.tbl_recent.set_rows([{
            "ts": a["ts"][5:16], "rule_name": a["rule_name"], "sku": a["sku"],
            "status": ACTION_STATUS.get(a["status"], a["status"]),
            "_tag": "done" if a["status"] == "done" else "",
        } for a in recent])

    def _refresh_products(self) -> None:
        metrics = analytics.product_metrics(self.con)
        query = self.var_prod_search.get().strip().lower() if hasattr(self, "var_prod_search") else ""
        if query:
            metrics = [m for m in metrics
                       if query in m["sku"].lower() or query in m["title"].lower()]
        flt = self.var_prod_filter.get()
        if flt != "全部":
            metrics = [m for m in metrics if m["flag"] == flt]
        self.tbl_products.set_rows([{
            "sku": m["sku"], "title": m["title"], "platform": m["platform"],
            "price": fmt_int(m["price"]), "cost": fmt_int(m["unit_cost"]),
            "commission": fmt_pct(m["commission_rate"]),
            "logistics": fmt_int(m["logistics_cost"]),
            "margin": fmt_pct(m["margin"]), "stock": fmt_int(m["stock"]),
            "cover": f"{m['cover']:.0f}" if m["cover"] is not None else "—",
            "units30": fmt_int(m["units30"]), "flag": m["flag"],
            "_tag": "risk" if m["flag"] == "断货风险" else ("warn" if m["flag"] != "正常" else ""),
        } for m in metrics])

    def _open_costs(self) -> None:
        CostDialog(self, self)

    def _refresh_orders(self) -> None:
        stats = analytics.order_stats(self.con)
        for key, label in self.order_chips.items():
            label.configure(text=fmt_int(stats.get(key, 0)))
        flt = self.var_order_filter.get()
        status = "" if flt == "全部" else {v: k for k, v in STATUS_LABEL.items()}.get(flt, "")
        rows = db.orders(self.con, status=status, limit=500)
        self.tbl_orders.set_rows([{
            "order_id": r["order_id"], "platform": r["platform"], "sku": r["sku"],
            "qty": r["qty"], "price": fmt_int(r["price"]), "commission": fmt_int(r["commission"]),
            "status": STATUS_LABEL.get(r["status"], r["status"]),
            "created_at": r["created_at"][5:16], "region": r["region"] or "—",
        } for r in rows])

    def _refresh_automation(self) -> None:
        con = self.con
        rows = db.actions(con, limit=200)
        self.tbl_actions.set_rows([{
            "id": r["id"], "ts": r["ts"][5:16], "rule_name": r["rule_name"],
            "sku": r["sku"], "kind": ACTION_LABEL.get(r["kind"], r["kind"]),
            "payload": self._payload_hint(r), "status": ACTION_STATUS.get(r["status"], r["status"]),
            "_tag": "done" if r["status"] in ("done", "rolled_back") else (
                "risk" if r["status"] == "failed" else ""),
        } for r in rows])
        pending = automation.pending_count(con)
        self.lbl_pending.configure(
            text=f"待执行 {pending} 条 · 规则每 "
                 f"{db.get_setting(con, 'auto.interval', '180')} 秒自动扫描一次")

    def _payload_hint(self, row: dict) -> str:
        import json
        try:
            payload = json.loads(row["payload"] or "{}")
        except ValueError:
            return ""
        if row["kind"] == "replenish":
            return f"补 {payload.get('qty')} 件，可售 {payload.get('cover')} 天"
        if row["kind"] in ("price_up", "markdown"):
            return f"{payload.get('old_price', 0):.0f} → {payload.get('new_price', 0):.0f}₽"
        if row["kind"] == "pause_ads":
            return f"ACOS {payload.get('acos', 0):.0%}，花费 {payload.get('spend', 0):,.0f}₽"
        if row["kind"] == "remind":
            return f"已等待 {payload.get('age_hours', 0)} 小时"
        if row["kind"] == "flag":
            return f"退款率 {payload.get('refund_rate', 0):.1%}"
        return ""

    def _refresh_audit(self) -> None:
        rows = db.recent_audit(self.con, limit=400)
        self.tbl_audit.set_rows([{
            "id": r["id"], "ts": r["ts"][5:], "actor": r["actor"], "event": r["event"],
            "ref": r["ref"], "detail": r["detail"],
        } for r in rows])

    def _on_audit_select(self, _event=None) -> None:
        iid = self.tbl_audit.selected_id()
        if not iid:
            return
        values = self.tbl_audit.tree.item(iid, "values")
        self.audit_detail.configure(state="normal")
        self.audit_detail.delete("1.0", "end")
        self.audit_detail.insert("end", " | ".join(str(v) for v in values))
        self.audit_detail.configure(state="disabled")

    # ---------------------------------------------------------- 交互

    def _set_rule_mode(self, rule_id: str, mode_label: str) -> None:
        mode = {"自动": "auto", "手动": "manual", "关闭": "off"}[mode_label]
        db.set_setting(self.con, f"rule.{rule_id}.mode", mode)
        self.con.commit()
        db.add_audit(self.con, "user", "rule.mode", rule_id, f"改为 {mode_label}")
        self.status_var.set(f"{rule_id} 已设为 {mode_label}")

    def _toggle_auto(self) -> None:
        enabled = db.get_setting(self.con, "auto.enabled", "1") == "1"
        new = "0" if enabled else "1"
        db.set_setting(self.con, "auto.enabled", new)
        self.con.commit()
        db.add_audit(self.con, "user", "auto.toggle", "-", "暂停" if new == "0" else "恢复")
        if new == "1":
            self.scheduler.start()
            self.status_var.set("自动执行已恢复")
        else:
            self.scheduler.stop()
            self.status_var.set("自动执行已暂停，只扫描不执行")
        self._refresh_header()

    def run_scan(self) -> None:
        if self.busy:
            return
        auto_on = db.get_setting(self.con, "auto.enabled", "1") == "1"
        self.busy = True
        self.status_var.set("正在扫描规则…")

        def worker():
            try:
                if auto_on:
                    result = automation.tick(self.db_path)
                else:
                    result = {"new": len(automation.scan(self.db_path)), "executed": 0,
                              "ts": db.now()}
            except Exception as exc:  # noqa: BLE001
                self.queue.put({"error": str(exc)})
                return
            self.queue.put({"scan": result})

        threading.Thread(target=worker, daemon=True).start()

    def _execute_selected(self) -> None:
        iid = self.tbl_actions.selected_id()
        if not iid:
            messagebox.showinfo("未选择", "先在表格里选中一条待办。")
            return
        self._run_action(int(iid), rollback=False)

    def _rollback_selected(self) -> None:
        iid = self.tbl_actions.selected_id()
        if not iid:
            messagebox.showinfo("未选择", "先选中一条已执行的动作。")
            return
        self._run_action(int(iid), rollback=True)

    def _execute_all(self) -> None:
        pending = [a["id"] for a in db.actions(self.con, status="pending")]
        if not pending:
            messagebox.showinfo("没有待办", "当前没有待执行动作。")
            return
        if not messagebox.askyesno("确认", f"将执行 {len(pending)} 条动作，是否继续？"):
            return

        self.status_var.set(f"正在执行 {len(pending)} 条动作…")

        def worker():
            ok = 0
            fails = []
            for action_id in pending:
                res = automation.execute_action(self.db_path, action_id)
                if res["ok"]:
                    ok += 1
                else:
                    fails.append(str(res["detail"]))
            self.queue.put({"manual": {"ok": ok, "failed": len(fails),
                                       "detail": fails[:3]}})

        threading.Thread(target=worker, daemon=True).start()

    def _run_action(self, action_id: int, rollback: bool) -> None:
        self.status_var.set("处理中…")

        def worker():
            res = (automation.rollback_action(self.db_path, action_id) if rollback
                   else automation.execute_action(self.db_path, action_id))
            self.queue.put({"action": res, "rollback": rollback})

        threading.Thread(target=worker, daemon=True).start()

    # ---------------------------------------------------------- 设置动作

    def _save_settings(self) -> None:
        for key, var in self.set_vars.items():
            if key in self.SECRET_KEYS:
                db.set_secret(self.con, key, var.get())
            else:
                db.set_setting(self.con, key, var.get().strip())
        db.set_setting(self.con, "data.mode", self.var_mode.get())
        db.set_setting(self.con, "auto.enabled", "1" if self.var_auto.get() else "0")
        db.set_setting(self.con, "ui.refresh",
                       str(self.REFRESH_CHOICES.get(self.var_refresh.get(), 0)))
        try:
            commission = float(self.var_commission.get().strip() or "15")
            if commission > 1:
                commission /= 100
            if not 0 <= commission < 1:
                raise ValueError
            db.set_setting(self.con, "finance.commission", f"{commission:.4f}")
        except ValueError:
            self.status_var.set("默认佣金不合法，未保存该项")
        try:
            db.set_setting(self.con, "finance.logistics", f"{float(self.var_logistics.get().strip() or '0'):.2f}")
        except ValueError:
            self.status_var.set("默认物流不合法，未保存该项")
        db.set_setting(self.con, "alert.enabled", "1" if self.var_alert.get() else "0")
        db.set_setting(self.con, "alert.webhook", self.var_webhook.get().strip())
        try:
            gap = max(60, int(self.var_alert_gap.get().strip() or "900"))
            db.set_setting(self.con, "alert.min_interval", str(gap))
        except ValueError:
            pass
        self.con.commit()
        db.add_audit(self.con, "user", "settings.save", "-", "设置已更新")
        if self.var_auto.get():
            self.scheduler.start()
        else:
            self.scheduler.stop()
        self._schedule_auto_refresh()
        self._refresh_header()
        self.status_var.set("设置已保存")

    def _test_alert(self) -> None:
        self._save_settings()
        self.status_var.set("正在发送测试消息…")

        def worker():
            con = db.connect()
            try:
                res = alerts.send(con, f"OpsBoard 测试消息 · {db.now()}", force=True)
            except Exception as exc:  # noqa: BLE001
                self.queue.put({"alert_test": {"ok": False, "detail": str(exc)}})
                return
            finally:
                con.close()
            self.queue.put({"alert_test": res})

        threading.Thread(target=worker, daemon=True).start()

    def _test(self, which: str) -> None:
        self._save_settings()
        self.status_var.set("正在测试连接…")

        def worker():
            con = db.connect()
            try:
                text = registry.ping(which, con)
            except Exception as exc:  # noqa: BLE001
                self.queue.put({"test_error": str(exc)})
                return
            finally:
                con.close()
            self.queue.put({"test_ok": text})

        threading.Thread(target=worker, daemon=True).start()

    def _import_csv(self) -> None:
        path = filedialog.askopenfilename(
            title="选择订单 CSV",
            filetypes=[("CSV", "*.csv"), ("所有文件", "*.*")])
        if not path:
            return
        platform = self.var_platform_import()
        try:
            from opsboard.connectors.csv_import import import_orders_csv
            result = import_orders_csv(path, platform, self.con)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("导入失败", str(exc))
            return
        messagebox.showinfo("导入完成",
                            f"成功 {result['rows']} 行，跳过 {result['skipped']} 行\n"
                            + ("\n".join(result["errors"]) if result["errors"] else ""))
        self.refresh_all()

    def var_platform_import(self) -> str:
        if hasattr(self, "var_import_platform"):
            return self.var_import_platform.get()
        return "Ozon"

    def _open_data_dir(self) -> None:
        try:
            os.startfile(str(db.APP_DIR))
        except OSError:
            messagebox.showinfo("数据目录", str(db.APP_DIR))

    def _reset_demo(self) -> None:
        if not messagebox.askyesno("确认", "会清空当前库并重新生成演示数据，确定吗？"):
            return
        db.init_db(reset=True)
        self.after(200, self._reload_after_reset)

    def _reload_after_reset(self) -> None:
        self.con.close()
        self.con = db.connect()
        self.refresh_all()
        self.status_var.set("演示数据已重置")

    # ---------------------------------------------------------- 事件循环

    def _on_scheduler_tick(self, result: dict) -> None:
        if "error" in result:
            self.queue.put({"error": result["error"]})
        else:
            self.queue.put({"auto_tick": result})

    def _poll_queue(self) -> None:
        try:
            while True:
                event = self.queue.get_nowait()
                self._handle_event(event)
        except queue.Empty:
            pass
        self.after(900, self._poll_queue)

    def _handle_event(self, event: dict) -> None:
        if "sourcing" in event:
            self.busy = False
            res = event["sourcing"]
            self.status_var.set(
                f"选品完成：搜索 {res.get('searched', 0)}，入库 {res.get('kept', 0)}，"
                f"详情 {res.get('detailed', 0)}")
            self._refresh_sourcing()
            return
        if "sourcing_url" in event:
            self.busy = False
            res = event["sourcing_url"]
            self.lbl_link.configure(
                text=f"{res.get('keyword', '')} · {res.get('sort', '')} · "
                     f"{res.get('pages_done', 0)}/{res.get('pages_requested', 0)} 页 · "
                     f"停止：{res.get('stop_reason') or '—'}")
            self.status_var.set(
                f"按链接采集：{res.get('searched', 0)} 条，入库 {res.get('kept', 0)}，"
                f"详情 {res.get('detailed', 0)}，状态 {res.get('status', '')}")
            self._refresh_sourcing()
            return
        if "sourcing_error" in event:
            self.busy = False
            msg = event["sourcing_error"]
            self.lbl_sourcing.configure(text="采集失败")
            self.status_var.set("选品失败：" + msg)
            messagebox.showwarning("1688 选品未完成", msg)
            return
        if "error" in event:
            self.busy = False
            self.status_var.set("扫描失败：" + event["error"])
            return
        if "scan" in event:
            self.busy = False
            result = event["scan"]
            self.status_var.set(
                f"扫描完成：新增 {result.get('new', 0)} 条待办，自动执行 {result.get('executed', 0)} 条")
            self.refresh_all()
            return
        if "auto_tick" in event:
            result = event["auto_tick"]
            if result.get("executed"):
                self.status_var.set(
                    f"自动执行：新增 {result.get('new', 0)}，执行 {result.get('executed')} 条")
                self.refresh_all()
            elif result.get("new"):
                self.refresh_all()
            return
        if "action" in event:
            res = event["action"]
            self.refresh_all()
            if res["ok"]:
                self.status_var.set(("已撤销：" if event["rollback"] else "已执行：") + res["detail"])
            else:
                self.status_var.set("未执行：" + res["detail"])
                messagebox.showwarning("动作未完成", res["detail"])
            return
        if "manual" in event:
            res = event["manual"]
            self.refresh_all()
            self.status_var.set(f"批量执行完成：成功 {res['ok']}，失败 {res['failed']}")
            if res["failed"]:
                messagebox.showwarning("部分失败", "\n".join(res["detail"]))
            return
        if "test_ok" in event:
            self.status_var.set("连接成功")
            messagebox.showinfo("连接成功", event["test_ok"])
            return
        if "test_error" in event:
            self.status_var.set("连接失败")
            messagebox.showerror("连接失败", event["test_error"])
            return
        if "sync" in event:
            res = event["sync"]
            lines = []
            for name, info in res["results"].items():
                if info.get("error"):
                    lines.append(f"{name}：失败（{info['error']}）")
                else:
                    lines.append(f"{name}：新增 {info.get('added', 0)} 条，跳过 {info.get('skipped', 0)} 条")
            text = "\n".join(lines)
            self.refresh_all()
            if res.get("added"):
                self.status_var.set(f"同步完成：新增 {res['added']} 条订单")
                messagebox.showinfo("同步完成", text)
            else:
                self.status_var.set("同步未获取到新订单")
                messagebox.showwarning(
                    "同步结果",
                    text + "\n\n订单同步走平台官方 API，需要先在设置里填凭证；"
                           "没有凭证时演示库仍可查品类结构。")
            return
        if "sync_error" in event:
            self.status_var.set("同步失败")
            messagebox.showerror("同步失败", event["sync_error"])
            return
        if "alert_test" in event:
            res = event["alert_test"]
            if res.get("ok"):
                self.status_var.set("告警测试已发送")
                messagebox.showinfo("告警测试", "已发送，去群里看一下。")
            else:
                self.status_var.set("告警测试失败")
                messagebox.showerror("告警测试", res.get("detail", "未知错误"))

    def report_callback_exception(self, exc, val, tb) -> None:
        """界面回调里的异常不能只打到 stdout（pythonw 下没有控制台）。"""
        text = "".join(traceback.format_exception(exc, val, tb))
        try:
            (db.APP_DIR / "last_error.log").write_text(text, encoding="utf-8")
        except OSError:
            pass
        try:
            self.status_var.set("发生异常，详情见 last_error.log")
        except Exception:  # noqa: BLE001
            pass

    def _on_close(self) -> None:
        try:
            if self._refresh_job:
                self.after_cancel(self._refresh_job)
        except Exception:  # noqa: BLE001
            pass
        try:
            db.set_setting(self.con, "ui.geometry", self.geometry())
            self.con.commit()
        except Exception:  # noqa: BLE001 - 关窗时不该因为记尺寸失败而卡住
            pass
        try:
            self.scheduler.stop()
        finally:
            self.con.close()
            self.destroy()
