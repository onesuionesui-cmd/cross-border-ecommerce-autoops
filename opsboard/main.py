#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OpsBoard 入口。

    py -3 opsboard/main.py            启动
    py -3 opsboard/main.py --reset    重置演示数据后启动
    py -3 opsboard/main.py --tab automation  直接打开某个页签
    py -3 opsboard/main.py --selftest 构建界面后自动关闭（自检）
    py -3 opsboard/main.py --sourcing-url "https://s.1688.com/selloffer/offer_search.htm?..." --pages 2
                                      不开界面，按类目链接采集并打印结果
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from opsboard.core import db            # noqa: E402
from opsboard.ui.app import OpsApp      # noqa: E402


def _arg_value(flag: str) -> str:
    if flag in sys.argv:
        idx = sys.argv.index(flag)
        if idx + 1 < len(sys.argv):
            return sys.argv[idx + 1]
    return ""


def _int_arg(flag: str, default: int) -> int:
    try:
        return int(_arg_value(flag) or default)
    except ValueError:
        return default


def run_sourcing_cli(url: str) -> int:
    """命令行采集：给链接 + 页数，直接落库并打印覆盖说明。"""
    from opsboard.sourcing.service import SourcingService

    db.init_db()
    service = SourcingService(str(db.DB_PATH))
    try:
        result = service.collect_url(
            url,
            pages=_int_arg("--pages", 1),
            detail_limit=_int_arg("--details", 0),
            page_gap=_int_arg("--gap", 0) or None,
        )
    except Exception as exc:  # noqa: BLE001 - CLI 只要一行原因
        print(f"FAILED: {exc}")
        return 1

    print(json.dumps({k: v for k, v in result.items() if k != "candidates"},
                     ensure_ascii=False, indent=2))
    for row in result.get("candidates", []):
        print(f"{row['grade']} {row['score']:>5} {row['purchase_price']:>9.2f} "
              f"{str(row.get('sales_count') or '-'):>7} {row['title'][:38]}")
    return 0


def _report_crash(text: str) -> None:
    """pythonw 没有控制台，异常要落盘并弹窗，否则就是"点了没反应"。"""
    try:
        db.APP_DIR.mkdir(parents=True, exist_ok=True)
        log = db.APP_DIR / "last_error.log"
        log.write_text(text, encoding="utf-8", errors="replace")
    except OSError:
        log = Path("opsboard-error.log")
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "OpsBoard 启动失败",
            f"错误日志：\n{log}\n\n{text.strip()[-700:]}")
        root.destroy()
    except Exception:  # noqa: BLE001 - 连弹窗都起不来时只能靠日志
        pass


def main() -> int:
    try:
        selftest = "--selftest" in sys.argv
        if "--reset" in sys.argv:
            db.init_db(reset=True)
        else:
            db.init_db()

        sourcing_url = _arg_value("--sourcing-url")
        if sourcing_url:
            return run_sourcing_cli(sourcing_url)

        app = OpsApp(db.DB_PATH, start_scheduler=not selftest, selftest=selftest,
                     initial_tab=_arg_value("--tab"))
        if selftest:
            app.after(1600, app.destroy)
            app.mainloop()
            print("SELFTEST OK")
            return 0

        app.mainloop()
        return 0
    except Exception:  # noqa: BLE001
        _report_crash(traceback.format_exc())
        return 1


if __name__ == "__main__":
    sys.exit(main())
