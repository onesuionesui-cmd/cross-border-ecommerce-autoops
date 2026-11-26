# -*- coding: utf-8 -*-
"""Kaspi.kz Shop API v2：只读订单同步。

文档：https://kaspi.kz/merchantcabinet/support/pages/viewpage.action?pageId=917615
认证：X-Auth-Token；Content-Type: application/vnd.api+json
"""

from __future__ import annotations

import datetime as dt

from opsboard.connectors.http import get_json

BASE = "https://kaspi.kz/shop/api/v2"

STATES = ("NEW", "ACCEPTED_BY_MERCHANT", "DELIVERY", "KASPI_DELIVERY",
          "PICKUP", "ARCHIVE")

STATUS = {
    "COMPLETED": "delivered",
    "CANCELLED": "cancelled",
    "CANCELED": "cancelled",
    "RETURNED": "refunded",
    "DELIVERY": "shipped",
    "KASPI_DELIVERY": "shipped",
    "PICKUP": "shipped",
    "ACCEPTED_BY_MERCHANT": "paid",
    "APPROVED_BY_BANK": "paid",
    "NEW": "paid",
}


class KaspiClient:
    def __init__(self, token: str):
        self.token = (token or "").strip()
        self.warnings: list[str] = []

    def _get(self, path: str, params: dict | None = None) -> dict:
        return get_json(BASE + path, {
            "X-Auth-Token": self.token,
            "Content-Type": "application/vnd.api+json",
            "Accept": "application/vnd.api+json;charset=UTF-8",
        }, params)

    def ping(self) -> str:
        data = self._get("/orders", {
            "page[number]": 0,
            "page[size]": 1,
            "filter[orders][state]": "NEW",
        })
        return f"Kaspi 连接成功，可读订单（样本 {len(data.get('data') or [])} 单）"

    def orders(self, days: int = 30) -> list[dict]:
        self.warnings = []
        cutoff = dt.datetime.now() - dt.timedelta(days=max(1, min(days, 90)))
        rows: list[dict] = []
        seen: set[str] = set()
        for state in STATES:
            for page in range(3):
                data = self._get("/orders", {
                    "page[number]": page,
                    "page[size]": 100,
                    "filter[orders][state]": state,
                })
                batch = data.get("data") or []
                for order in batch:
                    oid = str(order.get("id") or "")
                    if not oid or oid in seen:
                        continue
                    seen.add(oid)
                    attrs = order.get("attributes") or {}
                    created = _parse_ms(attrs.get("creationDate"))
                    if _parse_dt(created) < cutoff:
                        continue
                    rows.extend(self._entries(oid, attrs, created))
                if len(batch) < 100:
                    break
        return rows

    def _entries(self, order_id: str, attrs: dict, created: str) -> list[dict]:
        code = str(attrs.get("code") or order_id)
        try:
            data = self._get(f"/orders/{order_id}/entries", {"page[size]": 100})
        except Exception as exc:  # noqa: BLE001 - 单条失败不拖垮整批
            self.warnings.append(f"订单 {code} 条目读取失败：{exc}")
            return []
        status = STATUS.get(str(attrs.get("status") or "").upper(), "paid")
        rows = []
        for entry in data.get("data") or []:
            eattrs = entry.get("attributes") or {}
            offer = (eattrs.get("offer") or {})
            sku = str(offer.get("code") or offer.get("name") or "")
            qty = int(eattrs.get("quantity") or 0)
            total = float(eattrs.get("totalPrice") or 0)
            base = float(eattrs.get("basePrice") or 0)
            price = base if base > 0 else (total / qty if qty else 0)
            if not sku or qty <= 0 or price <= 0:
                continue
            rows.append({
                "order_id": f"KSP-{code}-{eattrs.get('entryNumber') or entry.get('id') or sku}",
                "sku": sku,
                "qty": qty,
                "price": price,
                "status": status,
                "region": "",
                "category": str((eattrs.get("category") or {}).get("title") or ""),
                "created_at": created,
                "marketplace": "Kaspi.kz",
            })
        return rows


def _parse_ms(value) -> str:
    try:
        return dt.datetime.fromtimestamp(int(value) / 1000).strftime(
            "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError, OSError):
        return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _parse_dt(text: str) -> dt.datetime:
    try:
        return dt.datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return dt.datetime.now()
