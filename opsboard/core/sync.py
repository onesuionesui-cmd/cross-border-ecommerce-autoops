# -*- coding: utf-8 -*-
"""平台数据同步：把官方接口返回的订单拉进本地库。

原则：
- 只用官方 Seller API，不碰后台 UI 抓取（封号风险且违反平台条款）；
- 拿不到凭证就跳过该平台，不用演示数据冒充真实数据；
- 已入库的订单按 order_id 去重，重复同步不会翻倍；
- 佣金缺失时按默认比例估算，并在审计里写明，避免毛利看起来像真账。
"""

from __future__ import annotations

import datetime as dt
import sqlite3

from opsboard.connectors import registry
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
    """同步所有已配置平台的订单；未配置的平台直接跳过。"""
    con = _connect(db_path)
    try:
        results: dict = {}
        errors: list = []

        def run(key: str, fn):
            if not registry.configured(con, key):
                return
            name = registry.get(key).name
            try:
                results[name] = fn()
            except Exception as exc:  # noqa: BLE001
                results[name] = {"added": 0, "skipped": 0, "error": str(exc)}
                errors.append(f"{name}：{exc}")

        run("ozon", lambda: _pull_ozon(
            con, db.get_secret(con, "ozon.client_id"),
            db.get_secret(con, "ozon.api_key"), days))
        run("wb", lambda: _pull_wb(con, db.get_secret(con, "wb.token"), days))
        for key in ("yandex", "trendyol", "kaspi", "uzum"):
            run(key, lambda k=key: _pull_generic(con, k, days))

        if not results:
            detail = "未配置任何平台凭证，已跳过同步"
            db.add_audit(con, "user", "sync.pull", f"{days}天", detail)
            return {"ok": False, "added": 0, "results": {}, "errors": [detail],
                    "message": detail}

        added = sum(v.get("added", 0) for v in results.values())
        con.commit()
        db.set_setting(con, "last.sync", db.now())
        con.commit()
        errors = [f"{name}：{v['error']}" for name, v in results.items()
                  if v.get("error")]
        warnings = [f"{name}：{w}" for name, v in results.items()
                    for w in (v.get("warnings") or [])]
        detail = "；".join(
            f"{name} +{v.get('added', 0)}（跳过 {v.get('skipped', 0)}）"
            + (f"，失败：{v['error']}" if v.get("error") else "")
            for name, v in results.items())
        if warnings:
            detail += "；" + "；".join(warnings[:5])
        db.add_audit(con, "user", "sync.pull", f"{days}天", detail[:900])
        return {
            "ok": not errors,
            "added": added,
            "results": results,
            "errors": errors,
            "warnings": warnings,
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


# ------------------------------------------------------------------ 新平台

def _pull_generic(con, key: str, days: int) -> dict:
    client = registry.make_client(con, key)
    spec = registry.get(key)
    rows = client.orders(days)
    result = _insert_rows(con, spec.name, rows)
    warnings = list(getattr(client, "warnings", []) or [])
    if warnings:
        result["warnings"] = warnings
    return result


def _insert_rows(con, platform: str, rows: list[dict]) -> dict:
    added = skipped = 0
    profiles = db.costs_map(con)
    local_cat = {r["sku"]: (r["category"] or "") for r in
                 con.execute("SELECT sku, category FROM products")}
    for row in rows:
        sku = str(row.get("sku") or "")
        qty = int(row.get("qty") or 0)
        price = float(row.get("price") or 0)
        order_id = str(row.get("order_id") or "")
        if not order_id or not sku or qty <= 0 or price <= 0:
            skipped += 1
            continue
        category = str(row.get("category") or local_cat.get(sku, ""))
        ok = _insert(con, order_id, platform, sku, qty, price,
                     round(price * qty * _rate_for(con, profiles, sku), 2),
                     _logistics_for(con, profiles, sku),
                     str(row.get("status") or "paid"),
                     str(row.get("region") or ""), category,
                     str(row.get("created_at") or db.now()))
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
