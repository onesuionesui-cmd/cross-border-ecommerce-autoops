# -*- coding: utf-8 -*-
"""Ozon Seller API 客户端。

只覆盖本工具用到的四个端点：
- 商品列表      POST /v1/product/list
- 改价          POST /v1/product/import/prices
- 改库存        POST /v1/product/import/stocks
- FBS 订单列表  POST /v3/posting/fbs/list

凭证：Client-Id + Api-Key（卖家后台 → 设置 → API 密钥）。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

BASE = "https://api-seller.ozon.ru"


class OzonClient:
    platform = "Ozon"

    def __init__(self, client_id: str, api_key: str, warehouse_id: str = "", timeout: int = 25):
        self.client_id = client_id
        self.api_key = api_key
        self.warehouse_id = (warehouse_id or "").strip()
        self.timeout = timeout

    def _post(self, path: str, payload: dict) -> dict:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(BASE + path, data=body, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("Client-Id", self.client_id)
        req.add_header("Api-Key", self.api_key)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise RuntimeError(f"Ozon HTTP {exc.code}：{detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Ozon 连接失败：{exc.reason}") from exc

    def ping(self) -> str:
        data = self._post("/v1/product/list",
                          {"filter": {"visibility": "ALL"}, "last_id": "", "limit": 1})
        n = len((data.get("result") or {}).get("items") or [])
        return f"连接成功，返回 {n} 条商品"

    def list_products(self, limit: int = 1000) -> list:
        data = self._post("/v1/product/list",
                          {"filter": {"visibility": "ALL"}, "last_id": "", "limit": limit})
        return (data.get("result") or {}).get("items") or []

    def set_price(self, offer_id: str, price: float) -> None:
        data = self._post("/v1/product/import/prices", {"prices": [{
            "offer_id": offer_id,
            "price": f"{price:.2f}",
            "old_price": "0",
            "min_price": "0",
            "currency_code": "RUB",
            "auto_action_enabled": "UNKNOWN",
        }]})
        result = (data.get("result") or {}).get("prices") or []
        if result and not result[0].get("updated", True):
            raise RuntimeError(f"Ozon 拒绝改价：{result[0]}")

    def set_stock(self, offer_id: str, stock: int) -> None:
        if not self.warehouse_id:
            raise RuntimeError("未配置仓库 ID（ozon.warehouse_id），Ozon 改库存必须指定仓库")
        data = self._post("/v1/product/import/stocks", {"stocks": [{
            "offer_id": offer_id,
            "stock": int(stock),
            "warehouse_id": int(self.warehouse_id),
        }]})
        result = (data.get("result") or {}).get("stocks") or []
        if result and not result[0].get("updated", True):
            raise RuntimeError(f"Ozon 拒绝改库存：{result[0]}")

    def postings_fbs(self, since: str, to: str, limit: int = 1000) -> list:
        payload = {
            "dir": "ASC",
            "filter": {"since": since, "to": to},
            "limit": limit,
            "offset": 0,
            "with": {"analytics_data": False, "financial_data": False},
        }
        data = self._post("/v3/posting/fbs/list", payload)
        return (data.get("result") or {}).get("postings") or []
