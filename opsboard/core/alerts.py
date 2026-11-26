# -*- coding: utf-8 -*-
"""告警外发：把自动执行结果推到飞书群机器人 / 通用 webhook。

只发文字摘要，不发凭证、不发订单明细，避免把店铺数据散到外部群。
默认关闭；开启后同一条消息在 `alert.min_interval` 内不重复发送。
"""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
import urllib.request

from opsboard.core import db


def _is_feishu(url: str) -> bool:
    return "open.feishu.cn" in url or "/open-apis/bot" in url


def _payload(url: str, text: str) -> dict:
    if _is_feishu(url):
        return {"msg_type": "text", "content": {"text": text}}
    return {"text": text, "source": "OpsBoard"}


def send(con: sqlite3.Connection, text: str, force: bool = False) -> dict:
    """返回 {'ok','detail','skipped'}；未配置 / 未开启 / 节流中都算 skipped。"""
    enabled = db.get_setting(con, "alert.enabled", "0") == "1"
    url = db.get_setting(con, "alert.webhook", "").strip()
    if not force:
        if not enabled or not url:
            return {"ok": False, "detail": "未开启告警或未填 webhook", "skipped": True}
        gap = int(db.get_setting(con, "alert.min_interval", "900") or 900)
        last = db.get_setting(con, "last.alert", "")
        if last:
            try:
                delta = (dt.datetime.now() - dt.datetime.strptime(last, "%Y-%m-%d %H:%M:%S")
                         ).total_seconds()
                if delta < gap:
                    return {"ok": False, "detail": f"节流中（{int(gap - delta)} 秒后可再发）",
                            "skipped": True}
            except ValueError:
                pass
    if not url:
        return {"ok": False, "detail": "未填 webhook 地址", "skipped": True}

    body = json.dumps(_payload(url, text), ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw = resp.read().decode("utf-8", errors="replace")[:300]
        detail = f"HTTP {resp.status}"
        if _is_feishu(url) and raw:
            try:
                payload = json.loads(raw)
                if payload.get("code") not in (0, None):
                    db.add_audit(con, "system", "alert.failed", "webhook", raw)
                    return {"ok": False, "detail": f"飞书返回：{raw}"}
            except ValueError:
                pass
        db.set_setting(con, "last.alert", db.now())
        db.add_audit(con, "system", "alert.sent", "webhook", detail)
        con.commit()
        return {"ok": True, "detail": detail, "skipped": False}
    except Exception as exc:  # noqa: BLE001 - 网络错误只记录，不影响主流程
        db.add_audit(con, "system", "alert.failed", "webhook", str(exc)[:200])
        con.commit()
        return {"ok": False, "detail": str(exc), "skipped": False}


def tick_message(con: sqlite3.Connection, executed: int, new: int) -> str:
    cut = (dt.datetime.now() - dt.timedelta(minutes=3)).strftime("%Y-%m-%d %H:%M:%S")
    rows = con.execute(
        "SELECT rule_name, sku, result FROM actions "
        "WHERE executed_at >= ? ORDER BY id DESC LIMIT 5", (cut,)).fetchall()
    lines = [f"OpsBoard 自动执行 {executed} 条 · 新增待办 {new}"]
    for r in rows:
        lines.append(f"· {r['rule_name']} / {r['sku']}：{r['result'] or ''}")
    pending = con.execute(
        "SELECT COUNT(*) FROM actions WHERE status='pending'").fetchone()[0]
    lines.append(f"待处理 {pending} 条 · {db.now()}")
    return "\n".join(lines)
