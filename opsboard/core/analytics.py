# -*- coding: utf-8 -*-
"""指标计算层。全部按本地 SQLite 现算，不做缓存。"""

from __future__ import annotations

import datetime as dt
import sqlite3

from opsboard.core import db

MARGIN_FLOOR = 0.10
SLOW_DAYS = 30


def _finance(con: sqlite3.Connection) -> tuple[dict, float, float]:
    """成本档案 + 全局默认佣金 / 物流。档案优先，缺省回落到商品档案成本。"""
    profiles = db.costs_map(con)
    commission = float(db.get_setting(con, "finance.commission", "0.15") or 0.15)
    logistics = float(db.get_setting(con, "finance.logistics", "0") or 0)
    return profiles, commission, logistics


def _cutoff(days: int) -> str:
    return (dt.date.today() - dt.timedelta(days=days)).isoformat()


def overview(con: sqlite3.Connection) -> dict:
    """总览指标（近 30 天口径）。"""
    cut30 = _cutoff(30)
    cut14 = _cutoff(14)

    gmv_row = con.execute(
        "SELECT COALESCE(SUM(price*qty),0) gmv, COUNT(*) n, "
        "COALESCE(SUM(qty),0) units FROM orders "
        "WHERE created_at >= ? AND status NOT IN ('refunded','cancelled')", (cut30,)).fetchone()

    profit_row = con.execute(
        "SELECT COALESCE(SUM(o.price*o.qty - o.commission - o.logistics "
        "  - COALESCE(c.unit_cost, p.cost)*o.qty),0) profit "
        "FROM orders o JOIN products p ON p.sku = o.sku "
        "LEFT JOIN costs c ON c.sku = o.sku "
        "WHERE o.created_at >= ? AND o.status NOT IN ('refunded','cancelled')", (cut30,)).fetchone()

    ad_row = con.execute(
        "SELECT COALESCE(SUM(spend),0) spend, COALESCE(SUM(ad_sales),0) sales "
        "FROM ads WHERE date >= ? AND paused=0", (cut14,)).fetchone()

    stock_row = con.execute(
        "SELECT COALESCE(SUM(p.stock*COALESCE(c.unit_cost, p.cost)),0) value, "
        "COALESCE(SUM(p.stock),0) units FROM products p "
        "LEFT JOIN costs c ON c.sku = p.sku").fetchone()

    gmv = float(gmv_row["gmv"])
    profit = float(profit_row["profit"])
    spend = float(ad_row["spend"])
    ad_sales = float(ad_row["sales"])

    metrics = product_metrics(con)
    risk = [m for m in metrics if m["flag"] == "断货风险"]
    slow = [m for m in metrics if m["flag"] == "滞销"]
    low_margin = [m for m in metrics if m["flag"] == "低毛利"]

    covers = [m["cover"] for m in metrics if m["cover"] is not None]
    cover_avg = sum(covers) / len(covers) if covers else 0.0

    return {
        "gmv": gmv,
        "orders": int(gmv_row["n"]),
        "units": int(gmv_row["units"]),
        "profit": profit,
        "margin": (profit / gmv) if gmv else 0.0,
        "aov": (gmv / gmv_row["n"]) if gmv_row["n"] else 0.0,
        "spend": spend,
        "acos": (spend / ad_sales) if ad_sales else 0.0,
        "stock_value": float(stock_row["value"]),
        "stock_units": int(stock_row["units"]),
        "cover": cover_avg,
        "risk_count": len(metrics) - sum(1 for m in metrics if m["flag"] == "正常"),
        "stockout_count": len(risk),
        "slow_count": len(slow),
        "low_margin_count": len(low_margin),
        "sku_count": len(metrics),
    }


def product_metrics(con: sqlite3.Connection) -> list:
    """每个 SKU 的销量、可售天数、毛利与状态标记。

    毛利优先用成本档案（成本 / 佣金 / 物流），没有档案才回落到商品表成本 +
    全局默认佣金，避免"没填档案的 SKU 算出虚高毛利"。
    """
    cut30 = _cutoff(SLOW_DAYS)
    profiles, def_commission, def_logistics = _finance(con)
    rows = [dict(r) for r in con.execute("SELECT * FROM products ORDER BY platform, sku")]
    sold = {r["sku"]: r for r in con.execute(
        "SELECT sku, COALESCE(SUM(qty),0) units, COALESCE(SUM(price*qty),0) revenue "
        "FROM orders WHERE created_at >= ? AND status NOT IN ('refunded','cancelled') "
        "GROUP BY sku", (cut30,))}

    result = []
    for row in rows:
        s = sold.get(row["sku"])
        units = int(s["units"]) if s else 0
        revenue = float(s["revenue"]) if s else 0.0
        daily = units / 30.0 if units else 0.0
        cover = (row["stock"] / daily) if daily > 0 else None

        p = profiles.get(row["sku"], {})
        unit_cost = p.get("unit_cost")
        if unit_cost is None:
            unit_cost = float(row["cost"])
        commission = p.get("commission")
        if commission is None:
            commission = def_commission
        logistics = p.get("logistics")
        if logistics is None:
            logistics = def_logistics

        unit_profit = row["price"] * (1 - commission) - float(logistics) - float(unit_cost)
        margin = unit_profit / row["price"] if row["price"] else 0.0

        if cover is not None and cover < row["lead_time"] + 5:
            flag = "断货风险"
        elif margin < MARGIN_FLOOR:
            flag = "低毛利"
        elif units == 0 and row["stock"] > 30:
            flag = "滞销"
        else:
            flag = "正常"

        result.append({
            **row,
            "units30": units,
            "revenue30": revenue,
            "daily": daily,
            "cover": cover,
            "unit_cost": float(unit_cost),
            "commission_rate": float(commission),
            "logistics_cost": float(logistics),
            "unit_profit": unit_profit,
            "margin": margin,
            "flag": flag,
            "has_profile": bool(p),
        })
    return result


def daily_gmv(con: sqlite3.Connection, days: int = 14) -> list:
    cut = _cutoff(days - 1)
    rows = {r["d"]: float(r["v"]) for r in con.execute(
        "SELECT substr(created_at,1,10) d, SUM(price*qty) v FROM orders "
        "WHERE created_at >= ? AND status NOT IN ('refunded','cancelled') GROUP BY d", (cut,))}
    out = []
    for back in range(days - 1, -1, -1):
        day = (dt.date.today() - dt.timedelta(days=back)).isoformat()
        out.append((day[5:], rows.get(day, 0.0)))
    return out


def top_skus(con: sqlite3.Connection, n: int = 8, days: int = 30) -> list:
    cut = _cutoff(days)
    rows = con.execute(
        "SELECT o.sku, p.title, SUM(o.qty) units FROM orders o "
        "JOIN products p ON p.sku=o.sku "
        "WHERE o.created_at >= ? AND o.status NOT IN ('refunded','cancelled') "
        "GROUP BY o.sku ORDER BY units DESC LIMIT ?", (cut, n)).fetchall()
    return [(r["sku"], r["title"], int(r["units"])) for r in rows]


def platform_split(con: sqlite3.Connection, days: int = 30) -> list:
    cut = _cutoff(days)
    rows = con.execute(
        "SELECT platform, SUM(price*qty) v, COUNT(*) n FROM orders "
        "WHERE created_at >= ? AND status NOT IN ('refunded','cancelled') "
        "GROUP BY platform", (cut,)).fetchall()
    total = sum(float(r["v"]) for r in rows) or 1.0
    return [(r["platform"], float(r["v"]), float(r["v"]) / total) for r in rows]


def order_stats(con: sqlite3.Connection) -> dict:
    rows = con.execute("SELECT status, COUNT(*) n FROM orders GROUP BY status").fetchall()
    return {r["status"]: int(r["n"]) for r in rows}


# ------------------------------------------------------------------ 品类

CAT_EXPR = "COALESCE(NULLIF(o.category, ''), p.category, '未分类')"


def categories(con: sqlite3.Connection, days: int = 30) -> list:
    """按品类聚合 GMV、单量、件数，并给出环比与占比。"""
    cut = _cutoff(days)
    prev_cut = _cutoff(days * 2)

    cur_rows = con.execute(
        "SELECT " + CAT_EXPR + " AS cat, "
        "SUM(o.price*o.qty) gmv, COUNT(*) orders, SUM(o.qty) units, "
        "COUNT(DISTINCT o.sku) skus "
        "FROM orders o LEFT JOIN products p ON p.sku=o.sku "
        "WHERE o.created_at >= ? AND o.status NOT IN ('refunded','cancelled') "
        "GROUP BY cat ORDER BY gmv DESC", (cut,)).fetchall()

    prev_rows = con.execute(
        "SELECT " + CAT_EXPR + " AS cat, SUM(o.price*o.qty) gmv "
        "FROM orders o LEFT JOIN products p ON p.sku=o.sku "
        "WHERE o.created_at >= ? AND o.created_at < ? "
        "AND o.status NOT IN ('refunded','cancelled') "
        "GROUP BY cat", (prev_cut, cut)).fetchall()
    prev = {r["cat"]: float(r["gmv"]) for r in prev_rows}

    total = sum(float(r["gmv"]) for r in cur_rows) or 1.0
    result = []
    for r in cur_rows:
        gmv = float(r["gmv"])
        before = prev.get(r["cat"], 0.0)
        result.append({
            "cat": r["cat"],
            "gmv": gmv,
            "orders": int(r["orders"]),
            "units": int(r["units"]),
            "skus": int(r["skus"]),
            "share": gmv / total,
            "aov": gmv / r["orders"] if r["orders"] else 0.0,
            "growth": ((gmv - before) / before) if before > 0 else None,
        })
    return result


def category_detail(con: sqlite3.Connection, cat: str, days: int = 30) -> dict:
    """单个品类：SKU 明细、平台构成、近 14 天走势。"""
    cut = _cutoff(days)
    cat_filter = CAT_EXPR + " = ?"

    sku_rows = con.execute(
        "SELECT o.sku, COALESCE(MAX(p.title), o.sku) title, "
        "SUM(o.price*o.qty) gmv, SUM(o.qty) units, COUNT(*) orders, "
        "SUM(CASE WHEN p.cost IS NOT NULL THEN "
        "    o.price*o.qty - o.commission - o.logistics "
        "    - COALESCE(c.unit_cost, p.cost)*o.qty END) profit "
        "FROM orders o LEFT JOIN products p ON p.sku=o.sku "
        "LEFT JOIN costs c ON c.sku=o.sku "
        "WHERE o.created_at >= ? AND o.status NOT IN ('refunded','cancelled') "
        "AND " + cat_filter + " "
        "GROUP BY o.sku ORDER BY gmv DESC", (cut, cat)).fetchall()

    platform_rows = con.execute(
        "SELECT o.platform, SUM(o.price*o.qty) gmv, COUNT(*) orders "
        "FROM orders o LEFT JOIN products p ON p.sku=o.sku "
        "WHERE o.created_at >= ? AND o.status NOT IN ('refunded','cancelled') "
        "AND " + cat_filter + " GROUP BY o.platform ORDER BY gmv DESC",
        (cut, cat)).fetchall()

    daily_rows = {r["d"]: float(r["v"]) for r in con.execute(
        "SELECT substr(o.created_at,1,10) d, SUM(o.price*o.qty) v "
        "FROM orders o LEFT JOIN products p ON p.sku=o.sku "
        "WHERE o.created_at >= ? AND o.status NOT IN ('refunded','cancelled') "
        "AND " + cat_filter + " GROUP BY d", (_cutoff(13), cat))}

    daily = []
    for back in range(13, -1, -1):
        day = (dt.date.today() - dt.timedelta(days=back)).isoformat()
        daily.append((day[5:], daily_rows.get(day, 0.0)))

    total = sum(float(r["gmv"]) for r in platform_rows) or 1.0
    return {
        "skus": [dict(r) for r in sku_rows],
        "platforms": [{"platform": r["platform"], "gmv": float(r["gmv"]),
                       "orders": int(r["orders"]), "share": float(r["gmv"]) / total}
                      for r in platform_rows],
        "daily": daily,
    }
