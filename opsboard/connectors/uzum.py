# -*- coding: utf-8 -*-
"""Uzum Market Seller OpenAPI：只读财务订单同步。

文档：https://api-seller.uzum.uz/api/seller-openapi/swagger/api-docs
认证：Authorization: <API Key>，不加 Bearer；shopIds 必填。
"""

from __future__ import annotations

import datetime as dt

from opsboard.connectors.http import ApiError, get_json

BASE = "https://api-seller.uzum.uz/api/seller-openapi"

STATUS = {
    "TO_WITHDRAW": "delivered",
    "PROCESSING": "paid",
    "CANCELED": "cancelled",
    "PARTIALLY_CANCELLED": "paid",
}


class UzumClient:
    def __init__(self, token: str, shop_ids: str):
        self.token = (token or "").strip()
        self.shop_ids = (shop_ids or "").replace(" ", "")
        self.warnings: list[str] = []

    def _get(self, path: str, params: dict | None = None) -> dict:
        return get_json(BASE + path, {
            "Authorization": self.token,
            "Accept": "application/json",
        }, params)

    def ping(self) -> str:
        data = self._get("/v1/shops")
        shops = data.get("payload")
        if isinstance(shops, dict):
            shops = shops.get("shops") or shops.get("items") or []
        if not isinstance(shops, list):
            shops = data.get("shops") or []
        return f"Uzum 连接成功，可见店铺 {len(shops)} 个"

    def orders(self, days: int = 30) -> list[dict]:
        self.warnings = []
        rows: list[dict] = []
        end = dt.datetime.now()
        start = end - dt.timedelta(days=max(1, min(days, 365)))
        # finance 接口的日期单位文档没写死；先按毫秒，空结果或参数报错再按秒试一次。
        last_error: Exception | None = None
        for unit in (1000, 1):
            try:
                rows = self._fetch(int(start.timestamp() * unit),
                                   int(end.timestamp() * unit))
            except ApiError as exc:
                last_error = exc
                continue
            if rows:
                break
        if last_error and not rows:
            raise last_error
        return rows

    def _fetch(self, date_from: int, date_to: int) -> list[dict]:
        rows: list[dict] = []
        for page in range(20):
            data = self._get("/v1/finance/orders", {
                "page": page,
                "size": 100,
                "group": "false",
                "shopIds": self.shop_ids,
                "dateFrom": date_from,
                "dateTo": date_to,
            })
            payload = _payload(data)
            items = payload.get("orderItems") or []
            for item in items:
                row = _row(item)
                if row:
                    rows.append(row)
            total = int(payload.get("totalElements") or 0)
            if len(items) < 100 or (total and len(rows) >= total):
                break
        return rows


def _payload(data: dict) -> dict:
    value = data.get("payload")
    if isinstance(value, dict):
        return value
    if isinstance(value, list):
        return {"orderItems": value}
    return data


def _row(item: dict) -> dict | None:
    order_id = str(item.get("orderId") or "")
    sku = str(item.get("sellerSkuCode") or item.get("productId") or "")
    qty = int(item.get("amount") or 0)
    price = float(item.get("sellerPrice") or 0)
    if not order_id or not sku or qty <= 0 or price <= 0:
        return None
    status = STATUS.get(str(item.get("status") or "").upper(), "paid")
    return {
        "order_id": f"UZ-{order_id}-{item.get('id') or sku}",
        "sku": sku,
        "qty": qty,
        "price": price,
        "status": status,
        "region": "",
        "category": str(item.get("skuCharValue") or ""),
        "created_at": _parse_ms(item.get("date")),
        "marketplace": "Uzum Market",
    }


def _parse_ms(value) -> str:
    try:
        return dt.datetime.fromtimestamp(int(value) / 1000).strftime(
            "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError, OSError):
        return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
