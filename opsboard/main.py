#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OpsBoard 入口。

    py -3 opsboard/main.py            启动
    py -3 opsboard/main.py --reset    重置演示数据后启动
    py -3 opsboard/main.py --tab automation  直接打开某个页签
    py -3 opsboard/main.py --selftest 构建界面后自动关闭（自检）
"""

from __future__ import annotations

import sys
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


def main() -> int:
    selftest = "--selftest" in sys.argv
    if "--reset" in sys.argv:
        db.init_db(reset=True)
    else:
        db.init_db()

    app = OpsApp(db.DB_PATH, start_scheduler=not selftest, selftest=selftest,
                 initial_tab=_arg_value("--tab"))
    if selftest:
        app.after(1600, app.destroy)
        app.mainloop()
        print("SELFTEST OK")
        return 0

    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
