# -*- coding: utf-8 -*-
"""Trendyol Seller API：只读订单同步。

文档：https://developers.trendyol.com/docs/tr/entegrasyon/order-integration
认证：Authorization: Basic base64(apiKey:apiSecret)
User-Agent 必须带 sellerId，格式 "<sellerId> - SelfIntegration"。
"""

from __future__ import annotations

import base64
import datetime as dt

from opsboard.connectors.http import get_json

BASE = "https://apigw.trendyol.com/integration/order/sellers"

STATUS = {
    "delivered": "delivered",
    "cancelled": "cancelled",
    "unsupplied": "cancelled",
    "shipped": "shipped",
    "atcollectionpoint": "shipped",
    "created": "paid",
    "picking": "paid",
    "invoiced": "paid",
}


class TrendyolClient:
    def __init__(self, seller_id: str, api_key: str, api_secret: str):
        self.seller_id = (seller_id or "").strip()
        self.api_key = (api_key or "").strip()
        self.api_secret = (api_secret or "").strip()
        self.warnings: list[str] = []

    def _headers(self) -> dict:
        token = base64.b64encode(
            f"{self.api_key}:{self.api_secret}".encode("utf-8")).decode("ascii")
        return {
            "Authorization": f"Basic {token}",
            "User-Agent": f"{self.seller_id} - SelfIntegration",
            "Accept": "application/json",
        }

    def _get(self, params: dict) -> dict:
        return get_json(f"{BASE}/{self.seller_id}/v2/orders", self._headers(), params)

    def ping(self) -> str:
        now = dt.datetime.now()
        data = self._get({
            "startDate": int((now - dt.timedelta(days=7)).timestamp() * 1000),
            "endDate": int(now.timestamp() * 1000),
            "page": 0,
            "size": 1,
        })
        count = len(data.get("content") or [])
        return f"Trendyol 连接成功，卖家 {self.seller_id} 可读（样本 {count} 单）"

    def orders(self, days: int = 30) -> list[dict]:
        self.warnings = []
        rows: list[dict] = []
        end = dt.datetime.now()
        start = end - dt.timedelta(days=max(1, min(days, 365)))
        cursor = start
        while cursor < end:
            chunk_end = min(cursor + dt.timedelta(days=13), end)
            rows.extend(self._chunk(cursor, chunk_end))
            cursor = chunk_end + dt.timedelta(seconds=1)
        return rows

    def _chunk(self, start: dt.datetime, end: dt.datetime) -> list[dict]:
        rows: list[dict] = []
        for page in range(50):
            data = self._get({
                "startDate": int(start.timestamp() * 1000),
                "endDate": int(end.timestamp() * 1000),
                "page": page,
                "size": 200,
                "orderByField": "CreatedDate",
                "orderByDirection": "DESC",
            })
            content = data.get("content") or []
            for package in content:
                rows.extend(self._package_rows(package))
            if len(content) < 200:
                break
        return rows

    def _package_rows(self, package: dict) -> list[dict]:
        number = str(package.get("orderNumber") or "")
        if not number:
            return []
        region = str(((package.get("shipmentAddress") or {}).get("city")) or "")
        created = _parse_ms(package.get("orderDate"))
        status = STATUS.get(str(package.get("status") or "").lower(), "paid")
        rows = []
        for line in package.get("lines") or []:
            sku = str(line.get("stockCode") or line.get("barcode") or "")
            qty = int(line.get("quantity") or 0)
            price = float(line.get("lineUnitPrice") or 0)
            if not price and qty:
                price = float(line.get("lineGrossAmount") or 0) / qty
            if not sku or qty <= 0 or price <= 0:
                continue
            line_status = str(line.get("orderLineItemStatusName") or "").lower()
            row_status = STATUS.get(line_status, status)
            rows.append({
                "order_id": f"TR-{number}-{line.get('lineId') or sku}",
                "sku": sku,
                "qty": qty,
                "price": price,
                "status": row_status,
                "region": region,
                "category": str(line.get("productCategoryId") or ""),
                "created_at": created,
                "marketplace": "Trendyol",
            })
        return rows


def _parse_ms(value) -> str:
    try:
        stamp = int(value) / 1000
        tz = dt.timezone(dt.timedelta(hours=3))
        return dt.datetime.fromtimestamp(stamp, tz).strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError, OSError):
        return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
