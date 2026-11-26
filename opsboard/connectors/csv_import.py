# -*- coding: utf-8 -*-
"""CSV 导入：把卖家后台导出的订单报表灌进本地库。

没有接口权限时，这是最靠谱的数据来源。列名用别名匹配，中英俄三种表头都认。
"""

from __future__ import annotations

import csv
import datetime as dt
import sqlite3
from pathlib import Path

from opsboard.core import db

COLUMN_ALIASES = {
    "order_id": ["order_id", "订单号", "订单编号", "номер заказа", "posting_number", "order number"],
    "sku": ["sku", "offer_id", "артикул", "商品编码", "商品sku", "seller_sku"],
    "qty": ["qty", "quantity", "数量", "количество", "шт"],
    "price": ["price", "金额", "价格", "цена", "total_price", "商品金额"],
    "status": ["status", "状态", "статус"],
    "created_at": ["created_at", "date", "下单时间", "日期", "дата"],
    "region": ["region", "地区", "регион", "城市"],
}


def _norm(value: str) -> str:
    return (value or "").strip().lower().replace(" ", "").replace("_", "")


def _detect(headers: list) -> dict:
    """返回 {字段: 列索引}。"""
    mapping = {}
    normalized = [_norm(h) for h in headers]
    for field, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            key = _norm(alias)
            if key in normalized:
                mapping[field] = normalized.index(key)
                break
    return mapping


def _to_float(value: str, default: float = 0.0) -> float:
    text = (value or "").replace("₽", "").replace(" ", "").replace(",", ".").replace("RUB", "")
    try:
        return float(text)
    except ValueError:
        return default


def import_orders_csv(path: str | Path, platform: str, con: sqlite3.Connection) -> dict:
    """导入订单，返回 {'rows': 成功, 'skipped': 跳过, 'errors': [...]}。"""
    path = Path(path)
    rows_added = 0
    skipped = 0
    errors: list = []

    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    if not raw.strip():
        return {"rows": 0, "skipped": 0, "errors": ["文件为空"]}
    sample = raw.splitlines()[0]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","

    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as fh:
        reader = csv.reader(fh, delimiter=delimiter)
        headers = next(reader, None)
        if not headers:
            return {"rows": 0, "skipped": 0, "errors": ["没有表头"]}
        mapping = _detect(headers)
        missing = [f for f in ("sku", "qty", "price") if f not in mapping]
        if missing:
            return {"rows": 0, "skipped": 0,
                    "errors": [f"缺少必要列：{', '.join(missing)}（已识别表头：{headers[:6]}…）"]}

        for idx, line in enumerate(reader, start=2):
            if not any((c or "").strip() for c in line):
                continue
            try:
                sku = line[mapping["sku"]].strip()
                qty = int(float(line[mapping["qty"]].replace(",", ".") or 0))
                price = _to_float(line[mapping["price"]])
            except (IndexError, ValueError) as exc:
                errors.append(f"第 {idx} 行解析失败：{exc}")
                skipped += 1
                continue
            if not sku or qty <= 0 or price <= 0:
                skipped += 1
                continue

            order_id = (line[mapping["order_id"]].strip()
                        if "order_id" in mapping and mapping["order_id"] < len(line) else "")
            order_id = order_id or f"CSV-{platform[:3].upper()}-{idx}"
            status = (line[mapping["status"]].strip().lower()
                      if "status" in mapping and mapping["status"] < len(line) else "delivered") or "delivered"
            created = (line[mapping["created_at"]].strip()
                       if "created_at" in mapping and mapping["created_at"] < len(line) else "")
            created = _normalize_date(created)
            region = (line[mapping["region"]].strip()
                      if "region" in mapping and mapping["region"] < len(line) else "")

            exists = con.execute("SELECT 1 FROM orders WHERE order_id=?", (order_id,)).fetchone()
            if exists:
                skipped += 1
                continue

            con.execute(
                "INSERT INTO orders(order_id,platform,sku,qty,price,commission,logistics,"
                "status,region,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (order_id, platform, sku, qty, price, round(price * 0.15, 2), 240.0,
                 status, region, created))
            rows_added += 1

    con.commit()
    db.add_audit(con, "user", "csv.import", path.name,
                 f"{platform} 导入 {rows_added} 行，跳过 {skipped} 行")
    return {"rows": rows_added, "skipped": skipped, "errors": errors[:10]}


def _normalize_date(value: str) -> str:
    if not value:
        return db.now()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d.%m.%Y", "%d.%m.%Y %H:%M"):
        try:
            parsed = dt.datetime.strptime(value, fmt)
            return parsed.strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    return db.now()
