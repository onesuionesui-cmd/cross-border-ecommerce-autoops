#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EcomAutoOps Console —— 跨境电商 AutoOps Skill 的本地控制面板

特性：
- 纯 Tkinter 原生窗口，零第三方依赖，不联网也能用
- 方案生成器：按 SKILL.md 的五要素拼标准输入块，可一键复制
- 规则库 / 开源清单 / 示例 / 子提示词：内置预览，不用来回开文件夹
- 可选接入任意 OpenAI 兼容接口，直接在窗口里跑出方案
- 历史记录存本地，不上传

用法：
    python ecom_console.py            启动窗口
    python ecom_console.py --selftest 构建界面后自动关闭，用于自检
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

APP_NAME = "EcomAutoOps Console"
VERSION = "1.0.0"

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "EcomAutoOps"
CONFIG_PATH = DATA_DIR / "config.json"
HISTORY_PATH = DATA_DIR / "history.jsonl"

REGIONS = ["欧洲", "俄罗斯", "日韩", "东南亚"]

MODULES = ["商品上架", "订单履约", "库存补货", "客服运营", "营销大促", "财务对账", "开源选型"]

MODULE_PROMPT = {
    "商品上架": "商品上架子提示词.md",
    "订单履约": "订单履约子提示词.md",
    "库存补货": "库存补货子提示词.md",
    "客服运营": "客服运营子提示词.md",
    "营销大促": "营销大促子提示词.md",
    "财务对账": "财务对账子提示词.md",
    "开源选型": "开源选型专项提示词.md",
}

PLATFORMS = {
    "欧洲": [
        "Amazon 德国站", "Amazon 法国站", "Amazon 英国站", "Amazon 意大利站", "Amazon 西班牙站",
        "eBay 欧洲", "OTTO", "About You", "Allegro（波兰）", "Bol.com", "Fnac Darty",
        "ManoMano", "Kaufland", "Shopify", "WooCommerce", "TikTok Shop 英欧",
    ],
    "俄罗斯": ["Ozon", "Wildberries", "Yandex Market", "AliExpress 俄站", "Shopify 俄语站"],
    "日韩": [
        "Amazon 日本站", "Rakuten 乐天", "Yahoo! Shopping", "Coupang", "Gmarket & Auction",
        "11st", "Naver Shopping", "TikTok Shop 日韩",
    ],
    "东南亚": [
        "Shopee 新加坡", "Shopee 马来西亚", "Shopee 泰国", "Shopee 越南", "Shopee 印尼",
        "Lazada", "TikTok Shop 东南亚", "Tokopedia", "Shopline", "Shopify 东南亚",
    ],
}

DEFAULT_CONFIG = {
    "base_url": "https://api.openai.com/v1",
    "model": "gpt-4o-mini",
    "api_key": "",
    "temperature": 0.3,
    "max_tokens": 2000,
}

DOC_TABS = [
    ("规则库 · 区域", "docs/region-rules"),
    ("开源清单", "awesome-list"),
    ("落地示例", "examples"),
]


# ---------------------------------------------------------------- 基础工具

def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return f"[读取失败] {exc}"


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    try:
        if CONFIG_PATH.exists():
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                cfg.update({k: saved[k] for k in saved if k in cfg})
    except (OSError, json.JSONDecodeError):
        pass
    return cfg


def save_config(cfg: dict) -> None:
    ensure_dirs()
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def append_history(record: dict) -> None:
    ensure_dirs()
    with HISTORY_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def load_history(limit: int = 80) -> list:
    if not HISTORY_PATH.exists():
        return []
    rows = []
    try:
        for line in HISTORY_PATH.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    except OSError:
        return []
    return rows[-limit:][::-1]


def build_input_block(region: str, platform: str, module: str, system: str,
                      data: str, goal: str, constraint: str) -> str:
    lines = [
        "【区域】" + (region or "未填写"),
        "【平台】" + (platform or "未填写"),
        "【模块】" + (module or "未填写"),
    ]
    if system.strip():
        lines.append("【现有系统】" + system.strip())
    if data.strip():
        lines.append("【数据】" + data.strip())
    lines.append("【目标】" + (goal.strip() or "未填写"))
    if constraint.strip():
        lines.append("【约束】" + constraint.strip())
    return "\n".join(lines)


def build_system_prompt(module: str, with_skill: bool, with_module_prompt: bool) -> str:
    parts = []
    if with_skill:
        skill_path = ROOT / "SKILL.md"
        if skill_path.exists():
            parts.append(read_text(skill_path))
        else:
            parts.append("[警告] 未找到 SKILL.md，请确认面板与仓库在同一目录。")
    if with_module_prompt:
        name = MODULE_PROMPT.get(module)
        if name:
            path = ROOT / "prompts" / name
            if path.exists():
                parts.append("\n\n---\n\n" + read_text(path))
    if not parts:
        parts.append("你是跨境电商自动化架构师，按 A/B/C 等级判定后给出开源选型与改造方案。")
    return "\n".join(parts)


def call_chat(cfg: dict, system_text: str, user_text: str, timeout: int = 240) -> str:
    base = (cfg.get("base_url") or "").strip().rstrip("/")
    if not base:
        raise ValueError("未配置 base_url")
    url = base + "/chat/completions"
    payload = {
        "model": cfg.get("model") or "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": system_text},
            {"role": "user", "content": user_text},
        ],
        "temperature": float(cfg.get("temperature") or 0.3),
        "max_tokens": int(cfg.get("max_tokens") or 2000),
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    key = (cfg.get("api_key") or "").strip()
    if key:
        req.add_header("Authorization", "Bearer " + key)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:800]
        raise RuntimeError(f"HTTP {exc.code}：{detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"连接失败：{exc.reason}") from exc
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("返回格式不符合 OpenAI 兼容规范：" + json.dumps(data)[:500]) from exc


def insert_markdown(widget: ScrolledText, text: str) -> None:
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.tag_configure("h1", font=("Microsoft YaHei UI", 14, "bold"), spacing1=10, spacing3=6)
    widget.tag_configure("h2", font=("Microsoft YaHei UI", 11, "bold"), spacing1=8, spacing3=4)
    widget.tag_configure("h3", font=("Microsoft YaHei UI", 10, "bold"), spacing1=6, spacing3=2)
    widget.tag_configure("code", font=("Consolas", 9), background="#f4f4f4")
    widget.tag_configure("muted", foreground="#777777")
    in_code = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
            widget.insert("end", line + "\n", "code")
            continue
        if in_code:
            widget.insert("end", line + "\n", "code")
        elif line.startswith("### "):
            widget.insert("end", line[4:] + "\n", "h3")
        elif line.startswith("## "):
            widget.insert("end", line[3:] + "\n", "h2")
        elif line.startswith("# "):
            widget.insert("end", line[2:] + "\n", "h1")
        elif line.startswith(">"):
            widget.insert("end", line + "\n", "muted")
        else:
            widget.insert("end", line + "\n")
    widget.configure(state="disabled")


# ---------------------------------------------------------------- 主窗口

class Console(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.cfg = load_config()
        self.current_output = ""
        self.busy = False

        self.title(f"{APP_NAME} v{VERSION}")
        self.geometry("1120x720")
        self.minsize(960, 600)
        self._center()

        self.status_var = tk.StringVar(value=f"工作目录：{ROOT}")
        self._build_style()
        self._build_body()
        self._build_status()

        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.after(400, self._check_workspace)

    # ---- 布局

    def _center(self) -> None:
        self.update_idletasks()
        w, h = 1120, 720
        x = max(0, (self.winfo_screenwidth() - w) // 2)
        y = max(0, (self.winfo_screenheight() - h) // 2 - 40)
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _build_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure("TLabel", font=("Microsoft YaHei UI", 9))
        style.configure("TButton", font=("Microsoft YaHei UI", 9))
        style.configure("Hint.TLabel", foreground="#777777", font=("Microsoft YaHei UI", 8))

    def _build_body(self) -> None:
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=8, pady=(8, 0))

        self.tab_generator = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(self.tab_generator, text="  方案生成器  ")
        self._build_generator(self.tab_generator)

        for title, rel in DOC_TABS:
            frame = ttk.Frame(self.notebook, padding=10)
            self.notebook.add(frame, text="  " + title + "  ")
            self._build_browser(frame, rel)

        self.tab_prompts = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(self.tab_prompts, text="  子提示词  ")
        self._build_browser(self.tab_prompts, "prompts", with_copy=True)

        self.tab_history = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(self.tab_history, text="  历史  ")
        self._build_history(self.tab_history)

        self.tab_settings = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(self.tab_settings, text="  设置  ")
        self._build_settings(self.tab_settings)

        self.tab_about = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(self.tab_about, text="  自检  ")
        self._build_about(self.tab_about)

    def _build_status(self) -> None:
        bar = ttk.Frame(self)
        bar.pack(fill="x", side="bottom", padx=8, pady=6)
        ttk.Label(bar, textvariable=self.status_var, style="Hint.TLabel").pack(side="left")
        ttk.Button(bar, text="打开项目文件夹", command=self._open_folder).pack(side="right")

    # ---- 方案生成器

    def _build_generator(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=0, minsize=380)
        parent.columnconfigure(1, weight=1)
        parent.rowconfigure(0, weight=1)

        form = ttk.LabelFrame(parent, text="输入（对应 SKILL.md 的五要素）", padding=10)
        form.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        row = 0
        ttk.Label(form, text="区域").grid(row=row, column=0, sticky="w", pady=3)
        self.var_region = tk.StringVar(value=REGIONS[0])
        cb_region = ttk.Combobox(form, textvariable=self.var_region, values=REGIONS,
                                 state="readonly", width=12)
        cb_region.grid(row=row, column=1, sticky="w", pady=3)
        cb_region.bind("<<ComboboxSelected>>", self._on_region)

        row += 1
        ttk.Label(form, text="平台 / 站点").grid(row=row, column=0, sticky="w", pady=3)
        self.var_platform = tk.StringVar(value=", ".join(PLATFORMS[REGIONS[0]][:3]))
        cb_platform = ttk.Combobox(form, textvariable=self.var_platform,
                                   values=PLATFORMS[REGIONS[0]], width=34)
        cb_platform.grid(row=row, column=1, sticky="we", pady=3)
        self.cb_platform = cb_platform

        row += 1
        ttk.Label(form, text="模块").grid(row=row, column=0, sticky="w", pady=3)
        self.var_module = tk.StringVar(value=MODULES[1])
        ttk.Combobox(form, textvariable=self.var_module, values=MODULES,
                     state="readonly", width=12).grid(row=row, column=1, sticky="w", pady=3)

        row += 1
        self.var_system = tk.StringVar()
        self._entry_row(form, row, "现有系统", self.var_system, "如 Odoo 17 + PostgreSQL，2 个店铺")

        row += 1
        self.var_data = tk.StringVar()
        self._entry_row(form, row, "数据", self.var_data, "如订单表、SKU 成本表、广告报表")

        row += 1
        self.var_goal = tk.StringVar()
        self._entry_row(form, row, "目标", self.var_goal, "如订单 15 分钟内进 ERP")

        row += 1
        self.var_constraint = tk.StringVar()
        self._entry_row(form, row, "约束", self.var_constraint, "如预算 5 万、周期 2 个月")

        row += 1
        ttk.Separator(form, orient="horizontal").grid(row=row, column=0, columnspan=2,
                                                      sticky="we", pady=8)
        row += 1
        self.var_with_skill = tk.BooleanVar(value=True)
        self.var_with_module = tk.BooleanVar(value=True)
        ttk.Checkbutton(form, text="附带 SKILL.md 全文（推荐）",
                        variable=self.var_with_skill).grid(row=row, column=0, columnspan=2, sticky="w")
        row += 1
        ttk.Checkbutton(form, text="附带模块子提示词",
                        variable=self.var_with_module).grid(row=row, column=0, columnspan=2, sticky="w")

        row += 1
        btns = ttk.Frame(form)
        btns.grid(row=row, column=0, columnspan=2, sticky="we", pady=(10, 0))
        ttk.Button(btns, text="生成输入块", command=self._gen_input).pack(side="left")
        ttk.Button(btns, text="生成完整指令", command=self._gen_full).pack(side="left", padx=6)
        ttk.Button(btns, text="复制", command=self._copy_output).pack(side="left")

        row += 1
        btns2 = ttk.Frame(form)
        btns2.grid(row=row, column=0, columnspan=2, sticky="we", pady=(6, 0))
        self.btn_run = ttk.Button(btns2, text="调用模型生成方案", command=self._run_model)
        self.btn_run.pack(side="left")
        ttk.Button(btns2, text="保存为 md", command=self._save_output).pack(side="left", padx=6)

        row += 1
        ttk.Label(form, text="说明：调用模型需要在「设置」里填 OpenAI 兼容的 base_url 与 Key；不填也可以只用复制功能。",
                  style="Hint.TLabel", wraplength=340, justify="left").grid(
            row=row, column=0, columnspan=2, sticky="w", pady=(8, 0))

        right = ttk.LabelFrame(parent, text="输出", padding=6)
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)
        self.out = ScrolledText(right, wrap="word", font=("Microsoft YaHei UI", 9),
                                undo=True, state="normal")
        self.out.grid(row=0, column=0, sticky="nsew")
        self.out.insert("end", "在左侧填好信息后点「生成输入块」。\n\n"
                                "生成的文本可以直接贴给任何支持该 Skill 的 Agent；\n"
                                "也可以在「设置」配好接口后点「调用模型生成方案」。\n")

    def _entry_row(self, parent, row: int, label: str, var: tk.StringVar, hint: str) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=3)
        entry = ttk.Entry(parent, textvariable=var, width=36)
        entry.grid(row=row, column=1, sticky="we", pady=3)
        entry.insert(0, "")
        entry.configure(foreground="#333333")

    def _on_region(self, _event=None) -> None:
        region = self.var_region.get()
        values = PLATFORMS.get(region, [])
        self.cb_platform.configure(values=values)
        if values:
            self.var_platform.set(values[0])

    # ---- 生成 / 复制 / 保存

    def _collect(self) -> tuple:
        region = self.var_region.get().strip()
        platform = self.var_platform.get().strip()
        module = self.var_module.get().strip()
        if not platform:
            messagebox.showwarning("缺少信息", "请填写平台或站点。")
            return None
        block = build_input_block(
            region, platform, module,
            self.var_system.get(), self.var_data.get(),
            self.var_goal.get(), self.var_constraint.get(),
        )
        return region, platform, module, block

    def _gen_input(self) -> None:
        got = self._collect()
        if not got:
            return
        _, _, _, block = got
        self.current_output = block
        self._set_output(block)
        self.status_var.set("已生成输入块，可直接复制")

    def _gen_full(self) -> None:
        got = self._collect()
        if not got:
            return
        region, platform, module, block = got
        system_text = build_system_prompt(
            module, self.var_with_skill.get(), self.var_with_module.get())
        full = (
            "以下是本次任务的完整指令。请按其中的等级判定、选型与输出模板作答。\n\n"
            "===== 角色与规则 =====\n" + system_text +
            "\n\n===== 本次任务 =====\n" + block
        )
        self.current_output = full
        self._set_output(full)
        self.status_var.set(f"已生成完整指令（{len(full)} 字符）")

    def _set_output(self, text: str) -> None:
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        self.out.insert("end", text)
        self.out.configure(state="normal")

    def _copy_output(self) -> None:
        text = self.out.get("1.0", "end").strip()
        if not text:
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status_var.set(f"已复制到剪贴板（{len(text)} 字符）")

    def _save_output(self) -> None:
        text = self.out.get("1.0", "end").strip()
        if not text:
            messagebox.showinfo("没有内容", "先生成内容再保存。")
            return
        default = f"autoops-{time.strftime('%Y%m%d-%H%M')}.md"
        path = filedialog.asksaveasfilename(
            title="保存方案", defaultextension=".md", initialfile=default,
            filetypes=[("Markdown", "*.md"), ("文本", "*.txt")])
        if not path:
            return
        Path(path).write_text(text, encoding="utf-8")
        self.status_var.set("已保存：" + path)

    def _run_model(self) -> None:
        if self.busy:
            return
        got = self._collect()
        if not got:
            return
        region, platform, module, block = got
        if not (self.cfg.get("base_url") or "").strip():
            messagebox.showwarning("未配置接口", "请先在「设置」里填写 base_url 与模型名。")
            return
        system_text = build_system_prompt(
            module, self.var_with_skill.get(), self.var_with_module.get())
        self.busy = True
        self.btn_run.configure(state="disabled")
        self.status_var.set("正在请求模型……")
        thread = threading.Thread(
            target=self._run_model_worker,
            args=(system_text, block, region, platform, module),
            daemon=True)
        thread.start()

    def _run_model_worker(self, system_text: str, block: str,
                          region: str, platform: str, module: str) -> None:
        try:
            answer = call_chat(self.cfg, system_text, block)
        except Exception as exc:  # noqa: BLE001 - 统一回传到 UI 展示
            self.after(0, lambda e=exc: self._on_model_error(str(e)))
            return
        self.after(0, lambda: self._on_model_ok(answer, region, platform, module, block))

    def _on_model_ok(self, answer: str, region: str, platform: str,
                     module: str, block: str) -> None:
        self.busy = False
        self.btn_run.configure(state="normal")
        self.current_output = answer
        self._set_output(answer)
        append_history({
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "region": region, "platform": platform, "module": module,
            "model": self.cfg.get("model", ""),
            "input": block, "output": answer,
        })
        self._refresh_history()
        self.status_var.set(f"方案已生成（{len(answer)} 字符），已写入历史")

    def _on_model_error(self, message: str) -> None:
        self.busy = False
        self.btn_run.configure(state="normal")
        self.status_var.set("调用失败")
        messagebox.showerror("调用失败", message)

    # ---- 文档浏览器

    def _build_browser(self, parent: ttk.Frame, rel_dir: str, with_copy: bool = False) -> None:
        parent.columnconfigure(1, weight=1)
        parent.rowconfigure(0, weight=1)

        left = ttk.Frame(parent)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.rowconfigure(1, weight=1)

        base = ROOT / rel_dir
        ttk.Label(left, text=f"{rel_dir}/").grid(row=0, column=0, sticky="w", pady=(0, 4))
        listbox = tk.Listbox(left, width=30, activestyle="none",
                             font=("Microsoft YaHei UI", 9), exportselection=False)
        listbox.grid(row=1, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(left, orient="vertical", command=listbox.yview)
        scroll.grid(row=1, column=1, sticky="ns")
        listbox.configure(yscrollcommand=scroll.set)

        right = ttk.Frame(parent)
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)
        preview = ScrolledText(right, wrap="word", font=("Microsoft YaHei UI", 9),
                               state="disabled")
        preview.grid(row=0, column=0, sticky="nsew")

        files: list[Path] = []
        if base.exists():
            files = sorted([p for p in base.rglob("*.md") if p.is_file()],
                           key=lambda p: (p.parent.name, p.name))
        for p in files:
            label = p.name if p.parent == base else f"{p.parent.name}/{p.name}"
            listbox.insert("end", label)

        def on_select(_event=None):
            sel = listbox.curselection()
            if not sel:
                return
            path = files[sel[0]]
            insert_markdown(preview, read_text(path))
            self.status_var.set(f"{path.relative_to(ROOT)}  ·  {path.stat().st_size} 字节")

        listbox.bind("<<ListboxSelect>>", on_select)

        if with_copy:
            ttk.Button(right, text="复制此提示词到剪贴板",
                       command=lambda: self._copy_file(listbox, files)).grid(
                row=1, column=0, sticky="e", pady=(6, 0))

        if files:
            listbox.selection_set(0)
            on_select()

    def _copy_file(self, listbox: tk.Listbox, files: list) -> None:
        sel = listbox.curselection()
        if not sel:
            return
        text = read_text(files[sel[0]])
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status_var.set("子提示词已复制")

    # ---- 历史

    def _build_history(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(1, weight=1)
        parent.rowconfigure(0, weight=1)
        self.hist_list = tk.Listbox(parent, width=36, activestyle="none",
                                    font=("Microsoft YaHei UI", 9), exportselection=False)
        self.hist_list.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.hist_preview = ScrolledText(parent, wrap="word",
                                         font=("Microsoft YaHei UI", 9), state="disabled")
        self.hist_preview.grid(row=0, column=1, sticky="nsew")
        self.hist_list.bind("<<ListboxSelect>>", self._on_history_select)
        self._history_rows = []
        self._refresh_history()

    def _refresh_history(self) -> None:
        if not hasattr(self, "hist_list"):
            return
        self._history_rows = load_history()
        self.hist_list.delete(0, "end")
        for row in self._history_rows:
            self.hist_list.insert(
                "end", f"{row.get('ts', '')}  {row.get('region', '')}/{row.get('module', '')}")
        if self._history_rows:
            self.hist_list.selection_set(0)

    def _on_history_select(self, _event=None) -> None:
        sel = self.hist_list.curselection()
        if not sel or sel[0] >= len(self._history_rows):
            return
        row = self._history_rows[sel[0]]
        body = (
            "【输入】\n" + row.get("input", "") +
            "\n\n【输出】\n" + row.get("output", "") +
            f"\n\n【模型】{row.get('model', '')}"
        )
        self.hist_preview.configure(state="normal")
        self.hist_preview.delete("1.0", "end")
        self.hist_preview.insert("end", body)
        self.hist_preview.configure(state="disabled")

    # ---- 设置

    def _build_settings(self, parent: ttk.Frame) -> None:
        frame = ttk.LabelFrame(parent, text="模型接入（OpenAI 兼容接口，可选）", padding=12)
        frame.pack(fill="x")

        self.var_base = tk.StringVar(value=self.cfg.get("base_url", ""))
        self.var_model = tk.StringVar(value=self.cfg.get("model", ""))
        self.var_key = tk.StringVar(value=self.cfg.get("api_key", ""))
        self.var_temp = tk.StringVar(value=str(self.cfg.get("temperature", 0.3)))
        self.var_tokens = tk.StringVar(value=str(self.cfg.get("max_tokens", 2000)))

        rows = [
            ("Base URL", self.var_base, "如 https://api.openai.com/v1 或本地 Ollama 的 http://127.0.0.1:11434/v1"),
            ("模型名", self.var_model, "如 gpt-4o-mini、qwen-plus、llama3.1"),
            ("API Key", self.var_key, "只保存在本机 %APPDATA%\\EcomAutoOps\\config.json，不上传"),
            ("temperature", self.var_temp, "0–1，方案类建议 0.2–0.4"),
            ("max_tokens", self.var_tokens, "建议 1500–3000"),
        ]
        for idx, (label, var, hint) in enumerate(rows):
            ttk.Label(frame, text=label).grid(row=idx * 2, column=0, sticky="w", pady=(6, 0))
            if label == "API Key":
                entry = ttk.Entry(frame, textvariable=var, width=60, show="*")
            else:
                entry = ttk.Entry(frame, textvariable=var, width=60)
            entry.grid(row=idx * 2, column=1, sticky="we", pady=(6, 0))
            ttk.Label(frame, text=hint, style="Hint.TLabel").grid(
                row=idx * 2 + 1, column=1, sticky="w")
        frame.columnconfigure(1, weight=1)

        btns = ttk.Frame(parent)
        btns.pack(fill="x", pady=12)
        ttk.Button(btns, text="保存设置", command=self._save_settings).pack(side="left")
        ttk.Button(btns, text="测试连接", command=self._test_connection).pack(side="left", padx=8)

        tip = ttk.Label(
            parent,
            text="不配置模型也可以正常使用：生成输入块 → 复制 → 贴到任何支持 Agent Skills 的客户端。\n"
                 "本地模型可选 Ollama（base_url 填 http://127.0.0.1:11434/v1，Key 留空，模型名填 llama3.1 之类）。",
            style="Hint.TLabel", justify="left")
        tip.pack(anchor="w")

    def _save_settings(self) -> None:
        self.cfg.update({
            "base_url": self.var_base.get().strip(),
            "model": self.var_model.get().strip(),
            "api_key": self.var_key.get().strip(),
            "temperature": self._as_float(self.var_temp.get(), 0.3),
            "max_tokens": self._as_int(self.var_tokens.get(), 2000),
        })
        try:
            save_config(self.cfg)
        except OSError as exc:
            messagebox.showerror("保存失败", str(exc))
            return
        self.status_var.set("设置已保存到 " + str(CONFIG_PATH))

    @staticmethod
    def _as_float(value: str, fallback: float) -> float:
        try:
            return float(value)
        except (TypeError, ValueError):
            return fallback

    @staticmethod
    def _as_int(value: str, fallback: int) -> int:
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return fallback

    def _test_connection(self) -> None:
        cfg = dict(self.cfg)
        cfg.update({
            "base_url": self.var_base.get().strip(),
            "model": self.var_model.get().strip(),
            "api_key": self.var_key.get().strip(),
        })
        self.status_var.set("正在测试连接……")

        def worker():
            try:
                reply = call_chat(cfg, "你是测试助手。", "回复两个字：可用", timeout=60)
            except Exception as exc:  # noqa: BLE001
                self.after(0, lambda e=exc: messagebox.showerror("连接失败", str(e)))
                self.after(0, lambda: self.status_var.set("连接失败"))
                return
            self.after(0, lambda r=reply: messagebox.showinfo("连接成功", "模型返回：" + r[:200]))
            self.after(0, lambda: self.status_var.set("连接成功"))

        threading.Thread(target=worker, daemon=True).start()

    # ---- 自检

    def _build_about(self, parent: ttk.Frame) -> None:
        top = ttk.Frame(parent)
        top.pack(fill="x")
        ttk.Button(top, text="运行自检", command=self._run_selfcheck).pack(side="left")
        ttk.Label(top, text=f"{APP_NAME} v{VERSION} · Python {sys.version.split()[0]}",
                  style="Hint.TLabel").pack(side="left", padx=10)

        self.about_text = ScrolledText(parent, wrap="word",
                                       font=("Consolas", 9), state="disabled")
        self.about_text.pack(fill="both", expand=True, pady=(8, 0))
        self._run_selfcheck()

    def _run_selfcheck(self) -> None:
        checks = []
        checks.append(("SKILL.md", (ROOT / "SKILL.md").exists()))
        checks.append(("README.md", (ROOT / "README.md").exists()))
        rules = list((ROOT / "docs" / "region-rules").glob("*.md")) if (ROOT / "docs" / "region-rules").exists() else []
        lists = list((ROOT / "awesome-list").glob("*.md")) if (ROOT / "awesome-list").exists() else []
        examples = list((ROOT / "examples").rglob("*.md")) if (ROOT / "examples").exists() else []
        prompts = list((ROOT / "prompts").glob("*.md")) if (ROOT / "prompts").exists() else []
        checks.append((f"区域规则（{len(rules)}）", len(rules) == 4))
        checks.append((f"开源清单（{len(lists)}）", len(lists) == 6))
        checks.append((f"示例（{len(examples)}）", len(examples) >= 4))
        checks.append((f"子提示词（{len(prompts)}）", len(prompts) >= 7))
        checks.append(("配置文件目录", True))

        lines = ["工作目录：" + str(ROOT), "", "文件检查："]
        ok = True
        for name, passed in checks:
            lines.append(("  [OK]   " if passed else "  [缺失] ") + name)
            ok = ok and passed
        lines += [
            "",
            "配置目录：" + str(DATA_DIR),
            "配置文件：" + ("已存在" if CONFIG_PATH.exists() else "未创建（保存设置后生成）"),
            "历史记录：" + (f"{len(load_history())} 条" if HISTORY_PATH.exists() else "无"),
            "",
            "结论：" + ("结构完整，面板可用。" if ok else "有文件缺失，请确认面板放在仓库根目录下的 app/ 内。"),
        ]
        self.about_text.configure(state="normal")
        self.about_text.delete("1.0", "end")
        self.about_text.insert("end", "\n".join(lines))
        self.about_text.configure(state="disabled")

    def _check_workspace(self) -> None:
        if not (ROOT / "SKILL.md").exists():
            messagebox.showwarning(
                "目录可能不对",
                "没有在上级目录找到 SKILL.md。\n请确认 app/ 目录位于仓库根目录下。")
        else:
            self.status_var.set(f"工作目录：{ROOT}")

    def _open_folder(self) -> None:
        try:
            os.startfile(str(ROOT))  # type: ignore[attr-defined]
        except OSError:
            messagebox.showinfo("提示", str(ROOT))


def main() -> int:
    selftest = "--selftest" in sys.argv
    app = Console()
    if selftest:
        app.after(1200, app.destroy)
        app.mainloop()
        print("SELFTEST OK")
        return 0
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
