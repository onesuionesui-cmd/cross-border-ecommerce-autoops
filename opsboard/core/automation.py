# -*- coding: utf-8 -*-
"""规则引擎、执行器、回滚与调度。

设计原则：
1. 规则只负责"发现 + 生成动作"，不改数据；
2. 执行器负责"改数据 / 调接口"，每条动作写审计并保存反向操作；
3. 没有平台凭证时一律模拟执行，审计里明确标注，不谎报成功。
"""

from __future__ import annotations

import datetime as dt
import json
import math
import sqlite3
import threading
import time

from opsboard.core import db

MARGIN_TRIGGER = 0.10          # 毛利率低于 10% 触发提价
MARGIN_TARGET = 0.18           # 提价后目标毛利率
ACOS_MAX = 0.25
ACOS_MIN_SPEND = 3000.0
STUCK_HOURS = 24
REFUND_MAX = 0.03
REFUND_MIN_ORDERS = 10

RULES = [
    {"id": "R1", "name": "断货预警与自动补货", "kind": "replenish",
     "desc": "可售天数低于采购周期 + 5 天时，按 21 天安全库存补货"},
    {"id": "R2", "name": "毛利保卫", "kind": "price_up",
     "desc": "毛利率低于 10% 时提价至 18% 目标毛利，单次涨幅不超过护栏"},
    {"id": "R3", "name": "广告止损", "kind": "pause_ads",
     "desc": "14 天 ACOS 超过 25% 且花费超过 3000₽，暂停该 SKU 广告"},
    {"id": "R4", "name": "滞销清仓", "kind": "markdown",
     "desc": "30 天零销量且库存超过 30，降价 10%（不低于成本 1.15 倍）"},
    {"id": "R5", "name": "订单超时催发", "kind": "remind",
     "desc": "付款超过 24 小时未发货，生成催发任务"},
    {"id": "R6", "name": "退款异常标记", "kind": "flag",
     "desc": "SKU 退款率超过 3%（至少 10 单且至少 2 单退款）时标记待查"},
]

RULE_MAP = {r["id"]: r for r in RULES}


def rule_mode(con: sqlite3.Connection, rule_id: str) -> str:
    return db.get_setting(con, f"rule.{rule_id}.mode", "auto")


def _recent_same(con: sqlite3.Connection, rule_id: str, sku: str, hours: int = 24) -> bool:
    cut = (dt.datetime.now() - dt.timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
    row = con.execute(
        "SELECT 1 FROM actions WHERE rule_id=? AND sku=? AND status IN ('pending','done') "
        "AND ts >= ? LIMIT 1", (rule_id, sku, cut)).fetchone()
    return row is not None


def _insert_action(con: sqlite3.Connection, rule: dict, sku: str, kind: str,
                   payload: dict, mode: str, status: str = "pending") -> int:
    cur = con.execute(
        "INSERT INTO actions(ts, rule_id, rule_name, sku, kind, payload, status, mode) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (db.now(), rule["id"], rule["name"], sku, kind,
         json.dumps(payload, ensure_ascii=False), status, mode))
    return int(cur.lastrowid)


# ------------------------------------------------------------------ 扫描

def scan(db_path=None) -> list:
    """跑一遍规则，返回新生成的动作 id 列表。"""
    con = db.connect() if db_path is None else _connect(db_path)
    new_ids: list = []
    try:
        cut30 = (dt.date.today() - dt.timedelta(days=30)).isoformat()
        cut14 = (dt.date.today() - dt.timedelta(days=14)).isoformat()

        from opsboard.core import analytics
        metrics = analytics.product_metrics(con)
        mode_map = {rid: rule_mode(con, rid) for rid in RULE_MAP}

        # R1 断货
        if mode_map["R1"] != "off":
            for m in metrics:
                if m["cover"] is None or m["units30"] == 0:
                    continue
                if m["cover"] >= m["lead_time"] + 5:
                    continue
                if _recent_same(con, "R1", m["sku"], hours=36):
                    continue
                need = math.ceil(m["daily"] * (m["lead_time"] + 21)) - m["stock"]
                qty = max(10, int(round(need / 10) * 10))
                new_ids.append(_insert_action(
                    con, RULE_MAP["R1"], m["sku"], "replenish",
                    {"qty": qty, "cover": round(m["cover"], 1),
                     "daily": round(m["daily"], 2), "lead_time": m["lead_time"]},
                    mode_map["R1"]))

        # R2 低毛利
        if mode_map["R2"] != "off":
            for m in metrics:
                if m["margin"] >= MARGIN_TRIGGER or m["units30"] == 0:
                    continue
                if _recent_same(con, "R2", m["sku"], hours=72):
                    continue
                denom = 1 - MARGIN_TARGET - m["commission_rate"]
                if denom <= 0:
                    continue
                target = (m["unit_cost"] + m["logistics_cost"]) / denom
                new_price = float(round(target / 10) * 10)
                if new_price <= m["price"]:
                    continue
                delta_cap = float(db.get_setting(con, "auto.max_price_delta", "0.15"))
                new_price = min(new_price, round(m["price"] * (1 + delta_cap) / 10) * 10)
                new_ids.append(_insert_action(
                    con, RULE_MAP["R2"], m["sku"], "price_up",
                    {"old_price": m["price"], "new_price": new_price,
                     "margin": round(m["margin"], 3)},
                    mode_map["R2"]))

        # R3 广告止损
        if mode_map["R3"] != "off":
            rows = con.execute(
                "SELECT sku, SUM(spend) spend, SUM(ad_sales) sales FROM ads "
                "WHERE date >= ? AND paused=0 GROUP BY sku", (cut14,)).fetchall()
            for r in rows:
                spend, sales = float(r["spend"]), float(r["sales"])
                acos = (spend / sales) if sales else 1.0
                if acos <= ACOS_MAX or spend < ACOS_MIN_SPEND:
                    continue
                if _recent_same(con, "R3", r["sku"], hours=48):
                    continue
                new_ids.append(_insert_action(
                    con, RULE_MAP["R3"], r["sku"], "pause_ads",
                    {"acos": round(acos, 3), "spend": round(spend, 2)},
                    mode_map["R3"]))

        # R4 滞销
        if mode_map["R4"] != "off":
            for m in metrics:
                if m["units30"] != 0 or m["stock"] <= 30:
                    continue
                floor = m["unit_cost"] * 1.15
                new_price = max(float(round(m["price"] * 0.9)), floor)
                if new_price <= floor + 0.01:
                    continue
                if _recent_same(con, "R4", m["sku"], hours=120):
                    continue
                new_ids.append(_insert_action(
                    con, RULE_MAP["R4"], m["sku"], "markdown",
                    {"old_price": m["price"], "new_price": round(new_price),
                     "stock": m["stock"]},
                    mode_map["R4"]))

        # R5 卡单（只看最近 7 天，避免把陈年演示订单翻出来）
        if mode_map["R5"] != "off":
            cut = (dt.datetime.now() - dt.timedelta(hours=STUCK_HOURS)).strftime("%Y-%m-%d %H:%M:%S")
            cut_low = (dt.datetime.now() - dt.timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
            rows = con.execute(
                "SELECT order_id, sku, created_at FROM orders "
                "WHERE status='paid' AND created_at <= ? AND created_at >= ? LIMIT 5",
                (cut, cut_low)).fetchall()
            for r in rows:
                if _recent_same(con, "R5", r["order_id"], hours=48):
                    continue
                age = (dt.datetime.now() - dt.datetime.strptime(r["created_at"], "%Y-%m-%d %H:%M:%S")
                       ).total_seconds() / 3600
                new_ids.append(_insert_action(
                    con, RULE_MAP["R5"], r["order_id"], "remind",
                    {"order_id": r["order_id"], "sku": r["sku"],
                     "age_hours": round(age, 1)},
                    mode_map["R5"]))

        # R6 退款
        if mode_map["R6"] != "off":
            rows = con.execute(
                "SELECT sku, COUNT(*) n, SUM(CASE WHEN status='refunded' THEN 1 ELSE 0 END) r "
                "FROM orders WHERE created_at >= ? GROUP BY sku", (cut30,)).fetchall()
            for r in rows:
                n, rn = int(r["n"]), int(r["r"])
                if n < REFUND_MIN_ORDERS or rn < 2:
                    continue
                rate = rn / n
                if rate < REFUND_MAX:
                    continue
                if _recent_same(con, "R6", r["sku"], hours=72):
                    continue
                new_ids.append(_insert_action(
                    con, RULE_MAP["R6"], r["sku"], "flag",
                    {"refund_rate": round(rate, 3), "refunded": rn, "orders": n},
                    mode_map["R6"]))

        db.set_setting(con, "last.scan", db.now())
        if new_ids:
            db.add_audit(con, "scheduler", "scan", "-", f"扫描完成，新增 {len(new_ids)} 条待办")
        else:
            con.commit()
    finally:
        con.close()
    return new_ids


def _connect(path):
    import sqlite3 as _s
    con = _s.connect(str(path), timeout=15)
    con.row_factory = _s.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


# ------------------------------------------------------------------ 执行

def execute_action(db_path, action_id: int) -> dict:
    """执行单条动作。返回 {'ok':bool,'status':str,'detail':str}。"""
    con = _connect(db_path)
    try:
        row = con.execute("SELECT * FROM actions WHERE id=?", (action_id,)).fetchone()
        if row is None:
            return {"ok": False, "status": "missing", "detail": "动作不存在"}
        if row["status"] not in ("pending", "failed"):
            return {"ok": False, "status": row["status"], "detail": "该动作不是待执行状态"}

        payload = json.loads(row["payload"] or "{}")
        live = db.get_setting(con, "data.mode", "demo") == "live"
        client, client_note = _client_for(con, row["sku"], live)

        try:
            detail, inverse = _apply(con, row, payload, client)
        except Exception as exc:  # noqa: BLE001 - 接口失败要落日志而不是崩
            con.execute("UPDATE actions SET status='failed', result=? WHERE id=?",
                        (f"执行失败：{exc}", action_id))
            db.add_audit(con, "auto", "action.failed", f"#{action_id}", f"{row['rule_name']}：{exc}")
            con.commit()
            return {"ok": False, "status": "failed", "detail": str(exc)}

        mode_note = "真实接口" if client is not None else "模拟执行"
        stamp = db.now()
        con.execute(
            "UPDATE actions SET status='done', result=?, inverse=?, executed_at=?, mode=? WHERE id=?",
            (f"{mode_note}：{detail}", json.dumps(inverse, ensure_ascii=False), stamp,
             "live" if client is not None else "sim", action_id))
        db.add_audit(con, "auto", "action.executed", f"#{action_id}",
                     f"{row['rule_name']} / {row['sku']}：{mode_note}，{detail}{client_note}")
        con.commit()
        return {"ok": True, "status": "done", "detail": detail}
    finally:
        con.close()


def _client_for(con: sqlite3.Connection, sku: str, live: bool):
    if not live:
        return None, ""
    row = con.execute("SELECT platform FROM products WHERE sku=?", (sku,)).fetchone()
    if row is None:
        return None, ""
    from opsboard.connectors import factory
    client, note = factory.for_platform(con, row["platform"])
    return client, note


def _apply(con: sqlite3.Connection, row, payload: dict, client):
    """改本地库 + 可选调真实接口；返回 (描述, 反向操作)。"""
    kind = row["kind"]
    sku = row["sku"]
    prod = con.execute("SELECT * FROM products WHERE sku=?", (sku,)).fetchone()

    if kind == "replenish":
        qty = int(payload.get("qty", 0))
        if qty <= 0:
            raise ValueError("补货数量为 0")
        if client is not None:
            client.set_stock(sku, int(prod["stock"]) + qty)
        con.execute("UPDATE products SET stock = stock + ?, updated_at=? WHERE sku=?",
                    (qty, db.now(), sku))
        con.execute("INSERT INTO inventory_moves(ts, sku, delta, reason) VALUES(?,?,?,?)",
                    (db.now(), sku, qty, f"自动补货 #{row['id']}"))
        return f"库存 +{qty}（原 {prod['stock']}）", {"kind": "stock", "sku": sku, "delta": -qty}

    if kind in ("price_up", "markdown"):
        old = float(prod["price"])
        new = float(payload.get("new_price", old))
        if new <= 0:
            raise ValueError("新价格非法")
        if client is not None:
            client.set_price(sku, new)
        con.execute("UPDATE products SET price=?, updated_at=? WHERE sku=?",
                    (new, db.now(), sku))
        tag = "提价" if kind == "price_up" else "降价"
        return (f"{tag} {old:.0f} → {new:.0f}₽（{((new - old) / old * 100):+.1f}%）",
                {"kind": "price", "sku": sku, "price": old})

    if kind == "pause_ads":
        con.execute("UPDATE ads SET paused=1 WHERE sku=?", (sku,))
        n = con.execute("SELECT COUNT(*) FROM ads WHERE sku=? AND paused=1", (sku,)).fetchone()[0]
        return f"广告已暂停（{n} 条广告记录）", {"kind": "ads", "sku": sku, "paused": 0}

    if kind == "remind":
        order_id = payload.get("order_id", "")
        age = payload.get("age_hours", 0)
        return f"已生成催发任务：{order_id}（已等待 {age} 小时）", {"kind": "none"}

    if kind == "flag":
        rate = payload.get("refund_rate", 0)
        return f"退款率 {rate:.1%}，已标记待查", {"kind": "none"}

    raise ValueError(f"未知动作类型：{kind}")


def rollback_action(db_path, action_id: int) -> dict:
    con = _connect(db_path)
    try:
        row = con.execute("SELECT * FROM actions WHERE id=?", (action_id,)).fetchone()
        if row is None or row["status"] != "done":
            return {"ok": False, "detail": "只有已执行的动作能撤销"}
        inverse = json.loads(row["inverse"] or "{}")
        kind = inverse.get("kind")
        if kind == "price":
            con.execute("UPDATE products SET price=?, updated_at=? WHERE sku=?",
                        (inverse["price"], db.now(), inverse["sku"]))
            detail = f"价格已恢复为 {inverse['price']:.0f}₽"
        elif kind == "stock":
            con.execute("UPDATE products SET stock = stock + ?, updated_at=? WHERE sku=?",
                        (inverse["delta"], db.now(), inverse["sku"]))
            con.execute("INSERT INTO inventory_moves(ts, sku, delta, reason) VALUES(?,?,?,?)",
                        (db.now(), inverse["sku"], inverse["delta"], f"撤销 #{action_id}"))
            detail = f"库存已回退 {inverse['delta']}"
        elif kind == "ads":
            con.execute("UPDATE ads SET paused=? WHERE sku=?", (inverse["paused"], inverse["sku"]))
            detail = "广告暂停已解除"
        else:
            detail = "该动作无可回写的数据，仅记录撤销"
        con.execute("UPDATE actions SET status='rolled_back', result=? WHERE id=?",
                    (f"已撤销：{detail}", action_id))
        db.add_audit(con, "user", "action.rolled_back", f"#{action_id}", detail)
        con.commit()
        return {"ok": True, "detail": detail}
    finally:
        con.close()


# ------------------------------------------------------------------ 调度

def tick(db_path=None) -> dict:
    """一次自动循环：扫描 + 按规则模式自动执行。"""
    path = db_path or db.DB_PATH
    con = _connect(path)
    try:
        if db.get_setting(con, "auto.enabled", "1") != "1":
            return {"skipped": True, "new": 0, "executed": 0}
        cap = int(db.get_setting(con, "auto.max_per_scan", "20") or 20)
    finally:
        con.close()

    new_ids = scan(path)
    executed = 0
    con = _connect(path)
    try:
        rows = [r for r in con.execute(
            "SELECT * FROM actions WHERE status='pending' ORDER BY id ASC LIMIT 400")
            if r["mode"] == "auto" and rule_mode(con, r["rule_id"]) == "auto"]
        rows = rows[:cap]
        daily_cap = 200
        today = dt.date.today().isoformat()
        used = con.execute(
            "SELECT COUNT(*) FROM actions WHERE executed_at >= ?", (today,)).fetchone()[0]
        rows = rows[: max(0, daily_cap - used)]
    finally:
        con.close()

    for r in rows:
        res = execute_action(path, r["id"])
        if res["ok"]:
            executed += 1

    if executed:
        from opsboard.core import alerts
        con = _connect(path)
        try:
            alerts.send(con, alerts.tick_message(con, executed, len(new_ids)))
        except Exception:  # noqa: BLE001 - 告警失败不能影响自动化
            pass
        finally:
            con.close()
    return {"new": len(new_ids), "executed": executed, "ts": db.now()}


class Scheduler:
    """后台定时线程。UI 关闭时 stop()。"""

    def __init__(self, db_path, on_tick=None):
        self.db_path = db_path
        self.on_tick = on_tick
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="opsboard-scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _interval(self) -> int:
        con = _connect(self.db_path)
        try:
            return max(30, int(db.get_setting(con, "auto.interval", "180") or 180))
        finally:
            con.close()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                result = tick(self.db_path)
                if self.on_tick:
                    self.on_tick(result)
            except Exception as exc:  # noqa: BLE001 - 调度线程不能死
                if self.on_tick:
                    self.on_tick({"error": str(exc)})
            self._stop.wait(self._interval())


def pending_count(con: sqlite3.Connection) -> int:
    return int(con.execute("SELECT COUNT(*) FROM actions WHERE status='pending'").fetchone()[0])
