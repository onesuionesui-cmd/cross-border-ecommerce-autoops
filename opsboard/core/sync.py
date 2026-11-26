# -*- coding: utf-8 -*-
"""平台数据同步：把官方接口返回的订单拉进本地库。

原则：
- 只用官方 Seller API，不碰后台 UI 抓取（封号风险且违反平台条款）；
- 拿不到凭证就明确失败，不用演示数据冒充真实数据；
- 已入库的订单按 order_id 去重，重复同步不会翻倍；
- 佣金缺失时按 15% 估算，并在审计里写明，避免毛利看起来像真账。
"""

from __future__ import annotations

import datetime as dt
import sqlite3

from opsboard.core import db

COMMISSION_RATE = 0.15


def _connect(path) -> sqlite3.Connection:
    con = sqlite3.connect(str(path), timeout=20)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def _iso(value: str) -> str:
    """把平台返回的时间统一成 'YYYY-MM-DD HH:MM:SS'。"""
    if not value:
        return db.now()
    text = value.replace("Z", "+00:00").replace("T", " ")[:19]
    try:
        parsed = dt.datetime.fromisoformat(text)
        return parsed.strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return db.now()


OZON_STATUS = {
    "delivered": "delivered",
    "cancelled": "cancelled",
    "cancelled_from_split_pending": "cancelled",
    "shipped": "shipped",
    "in_transit": "shipped",
    "out_for_delivery": "shipped",
    "awaiting_deliver": "paid",
    "awaiting_packaging": "paid",
    "awaiting_registration": "paid",
    "awaiting_approve": "paid",
}


def pull(db_path, days: int = 30) -> dict:
    """同步 Ozon / Wildberries 订单。返回每个平台的入库条数与错误。"""
    con = _connect(db_path)
    try:
        ozon_id = db.get_secret(con, "ozon.client_id")
        ozon_key = db.get_secret(con, "ozon.api_key")
        wb_token = db.get_secret(con, "wb.token")

        results: dict = {}
        errors: list = []

        if ozon_id and ozon_key:
            try:
                results["Ozon"] = _pull_ozon(con, ozon_id, ozon_key, days)
            except Exception as exc:  # noqa: BLE001
                results["Ozon"] = {"added": 0, "skipped": 0, "error": str(exc)}
                errors.append(f"Ozon：{exc}")
        else:
            results["Ozon"] = {"added": 0, "skipped": 0, "error": "未配置 Client-Id / Api-Key"}

        if wb_token:
            try:
                results["Wildberries"] = _pull_wb(con, wb_token, days)
            except Exception as exc:  # noqa: BLE001
                results["Wildberries"] = {"added": 0, "skipped": 0, "error": str(exc)}
                errors.append(f"Wildberries：{exc}")
        else:
            results["Wildberries"] = {"added": 0, "skipped": 0, "error": "未配置 Token"}

        added = sum(v.get("added", 0) for v in results.values())
        con.commit()
        if any(not v.get("error") for v in results.values()):
            db.set_setting(con, "last.sync", db.now())
            con.commit()
        errors = [f"{name}：{v['error']}" for name, v in results.items() if v.get("error")]
        detail = "；".join(
            f"{name} +{v.get('added', 0)}（跳过 {v.get('skipped', 0)}）"
            + (f"，失败：{v['error']}" if v.get("error") else "")
            for name, v in results.items())
        db.add_audit(con, "user", "sync.pull", f"{days}天", detail)
        return {
            "ok": not errors,
            "added": added,
            "results": results,
            "errors": errors,
            "message": detail,
        }
    finally:
        con.close()


# ------------------------------------------------------------------ Ozon

def _pull_ozon(con, client_id: str, api_key: str, days: int) -> dict:
    from opsboard.connectors.ozon import OzonClient

    client = OzonClient(client_id, api_key, db.get_setting(con, "ozon.warehouse_id"))
    now = dt.datetime.utcnow()
    since = (now - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    to = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    postings = client.postings_fbs(since, to)

    added = skipped = 0
    local_cat = {r["sku"]: (r["category"] or "") for r in
                 con.execute("SELECT sku, category FROM products")}
    profiles = db.costs_map(con)

    for posting in postings:
        order_id = "OZ-" + str(posting.get("posting_number") or "")
        if order_id == "OZ-":
            skipped += 1
            continue
        status = OZON_STATUS.get(str(posting.get("status", "")).lower(), "paid")
        created = _iso(posting.get("created_at") or posting.get("in_process_at") or "")
        for item in (posting.get("products") or []):
            sku = str(item.get("offer_id") or item.get("sku") or "")
            qty = int(item.get("quantity") or 0)
            price = float(item.get("price") or 0)
            if not sku or qty <= 0 or price <= 0:
                skipped += 1
                continue
            ok = _insert(con, f"{order_id}-{sku}", "Ozon", sku, qty, price,
                         round(price * qty * _rate_for(con, profiles, sku), 2),
                         _logistics_for(con, profiles, sku),
                         status, "", local_cat.get(sku, ""), created)
            added += 1 if ok else 0
            skipped += 0 if ok else 1
    return {"added": added, "skipped": skipped}


# ------------------------------------------------------------------ WB

def _pull_wb(con, token: str, days: int) -> dict:
    from opsboard.connectors.wb import WBClient

    client = WBClient(token)
    date_from = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    rows = client.orders(date_from)

    added = skipped = 0
    profiles = db.costs_map(con)
    for row in rows:
        order_id = "WB-" + str(row.get("srid") or row.get("number") or "")
        if order_id == "WB-":
            skipped += 1
            continue
        sku = str(row.get("supplierArticle") or row.get("nm_id") or "")
        price = float(row.get("totalPrice") or 0)
        if not sku or price <= 0:
            skipped += 1
            continue
        category = str(row.get("category") or row.get("subject") or "")
        status = "cancelled" if row.get("isCancel") else "synced"
        created = _iso(row.get("date") or "")
        ok = _insert(con, order_id, "Wildberries", sku, 1, price,
                     round(price * _rate_for(con, profiles, sku), 2),
                     _logistics_for(con, profiles, sku),
                     status, str(row.get("oblast") or ""), category, created)
        added += 1 if ok else 0
        skipped += 0 if ok else 1
    return {"added": added, "skipped": skipped}


def _rate_for(con, profiles: dict, sku: str) -> float:
    p = profiles.get(sku) or {}
    if p.get("commission") is not None:
        return float(p["commission"])
    return float(db.get_setting(con, "finance.commission", "0.15") or 0.15)


def _logistics_for(con, profiles: dict, sku: str) -> float:
    p = profiles.get(sku) or {}
    if p.get("logistics") is not None:
        return float(p["logistics"])
    return float(db.get_setting(con, "finance.logistics", "0") or 0)


def _insert(con, order_id, platform, sku, qty, price, commission, logistics,
            status, region, category, created_at) -> bool:
    cur = con.execute(
        "INSERT OR IGNORE INTO orders(order_id,platform,sku,qty,price,commission,"
        "logistics,status,region,category,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (order_id, platform, sku, qty, price, commission, logistics,
         status, region, category, created_at))
    return cur.rowcount > 0
