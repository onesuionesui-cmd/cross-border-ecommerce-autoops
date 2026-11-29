# -*- coding: utf-8 -*-
"""1688 选品结果的 SQLite 读写。"""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
from typing import Any

from opsboard.core import db


def now_iso() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def save_run(con: sqlite3.Connection, category: str, keyword: str,
             status: str, items: int, detail_items: int, error: str = "") -> int:
    cur = con.execute(
        "INSERT INTO sourcing_runs (ts, category, keyword, status, items, detail_items, error) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (now_iso(), category, keyword, status, items, detail_items, error),
    )
    con.commit()
    return int(cur.lastrowid)


def upsert_candidate(con: sqlite3.Connection, row: dict[str, Any]) -> None:
    fields = [
        "item_id", "run_id", "category", "keyword", "title", "url", "image",
        "purchase_price", "freight", "sales_count", "sales_text", "repurchase_rate",
        "supplier", "shop_years", "supplier_rating", "quality_rate", "fulfillment_rate",
        "ship_48h_rate", "weight_kg", "moq", "sku_count", "score", "grade",
        "net_margin", "reasons", "missing", "collected_at",
    ]
    values = []
    for key in fields:
        value = row.get(key)
        if isinstance(value, (list, dict)):
            value = json.dumps(value, ensure_ascii=False)
        values.append(value)
    placeholders = ", ".join("?" for _ in fields)
    updates = ", ".join(f"{key}=excluded.{key}" for key in fields if key != "item_id")
    con.execute(
        f"INSERT INTO sourcing_candidates ({', '.join(fields)}) VALUES ({placeholders}) "
        f"ON CONFLICT(item_id) DO UPDATE SET {updates}",
        values,
    )
    con.commit()


def list_candidates(con: sqlite3.Connection, limit: int = 100) -> list[dict[str, Any]]:
    rows = con.execute(
        "SELECT * FROM sourcing_candidates ORDER BY "
        "CASE grade WHEN 'A' THEN 0 WHEN 'B' THEN 1 ELSE 2 END, score DESC, collected_at DESC "
        "LIMIT ?",
        (max(1, min(limit, 500)),),
    ).fetchall()
    return [dict(r) for r in rows]


def count_today(con: sqlite3.Connection, status: str = "completed") -> int:
    today = dt.date.today().isoformat()
    row = con.execute(
        "SELECT COUNT(*) AS n FROM sourcing_runs WHERE ts LIKE ? AND status = ?",
        (today + "%", status),
    ).fetchone()
    return int(row["n"] if row else 0)


def count_details_today(con: sqlite3.Connection) -> int:
    today = dt.date.today().isoformat()
    row = con.execute(
        "SELECT COALESCE(SUM(detail_items), 0) AS n FROM sourcing_runs "
        "WHERE ts LIKE ? AND status IN ('completed', 'running')",
        (today + "%",),
    ).fetchone()
    return int(row["n"] if row else 0)


def search_candidates(con: sqlite3.Connection, text: str, limit: int = 100) -> list[dict[str, Any]]:
    text = (text or "").strip()
    if not text:
        return list_candidates(con, limit)
    rows = con.execute(
        "SELECT * FROM sourcing_candidates WHERE title LIKE ? OR supplier LIKE ? "
        "ORDER BY score DESC LIMIT ?",
        (f"%{text}%", f"%{text}%", max(1, min(limit, 500))),
    ).fetchall()
    return [dict(r) for r in rows]


def ensure_db() -> None:
    db.init_db()
