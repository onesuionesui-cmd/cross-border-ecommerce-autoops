# -*- coding: utf-8 -*-
"""Yandex Market Partner API：只读订单同步。

文档：https://yandex.ru/dev/market/partner-api/doc/ru/reference/orders/getOrders
认证：Authorization: Bearer <Api-Key>
"""

from __future__ import annotations

import datetime as dt

from opsboard.connectors.http import get_json

BASE = "https://api.partner.market.yandex.ru"

STATUS = {
    "DELIVERED": "delivered",
    "CANCELLED": "cancelled",
    "RETURNED": "refunded",
    "DELIVERY": "shipped",
    "PICKUP": "shipped",
    "PROCESSING": "paid",
    "RESERVED": "paid",
    "UNPAID": "paid",
    "PENDING": "paid",
}


class YandexClient:
    def __init__(self, api_key: str, campaign_id: str):
        self.api_key = (api_key or "").strip()
        self.campaign_id = (campaign_id or "").strip()
        self.warnings: list[str] = []

    def _get(self, path: str, params: dict | None = None) -> dict:
        return get_json(BASE + path, {"Authorization": f"Bearer {self.api_key}"},
                        params)

    def ping(self) -> str:
        data = self._get(f"/v2/campaigns/{self.campaign_id}/orders", {"limit": 1})
        count = len(data.get("orders") or [])
        return f"Yandex Market 连接成功，活动 {self.campaign_id} 可读（样本 {count} 单）"

    def orders(self, days: int = 30) -> list[dict]:
        self.warnings = []
        rows: list[dict] = []
        end = dt.date.today()
        start = end - dt.timedelta(days=max(1, min(days, 365)))
        cursor = start
        while cursor < end:
            chunk_end = min(cursor + dt.timedelta(days=29), end)
            rows.extend(self._chunk(cursor, chunk_end))
            cursor = chunk_end + dt.timedelta(days=1)
        return rows

    def _chunk(self, start: dt.date, end: dt.date) -> list[dict]:
        rows: list[dict] = []
        page_token = ""
        for _ in range(40):
            params = {
                "fromDate": start.strftime("%d-%m-%Y"),
                "toDate": end.strftime("%d-%m-%Y"),
                "limit": 50,
            }
            if page_token:
                params["pageToken"] = page_token
            data = self._get(f"/v2/campaigns/{self.campaign_id}/orders", params)
            for order in data.get("orders") or []:
                rows.extend(self._order_rows(order))
            page_token = str((data.get("paging") or {}).get("nextPageToken") or "")
            if not page_token:
                break
        return rows

    def _order_rows(self, order: dict) -> list[dict]:
        order_id = str(order.get("id") or "")
        if not order_id:
            return []
        status = STATUS.get(str(order.get("status") or "").upper(), "paid")
        region = str(((order.get("delivery") or {}).get("region") or {}).get("name") or "")
        created = _parse_date(order.get("creationDate"))
        rows = []
        for item in order.get("items") or []:
            sku = str(item.get("offerId") or item.get("offerName") or "")
            qty = int(item.get("count") or 0)
            price = float(item.get("buyerPrice") or item.get("price") or 0)
            if not sku or qty <= 0 or price <= 0:
                continue
            rows.append({
                "order_id": f"YM-{order_id}-{sku}",
                "sku": sku,
                "qty": qty,
                "price": price,
                "status": status,
                "region": region,
                "category": "",
                "created_at": created,
                "marketplace": "Yandex Market",
            })
        return rows


def _parse_date(value) -> str:
    text = str(value or "").strip()
    for fmt in ("%d-%m-%Y %H:%M:%S", "%d-%m-%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return dt.datetime.strptime(text, fmt).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
