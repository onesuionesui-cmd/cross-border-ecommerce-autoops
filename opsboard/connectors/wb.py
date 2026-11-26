# -*- coding: utf-8 -*-
"""Wildberries API 客户端（只读为主）。

已验证可用方向：统计接口拉订单、价格接口读商品价格。
未接入：改价 / 改库存 —— 两者都要 nmID 与仓库映射，且接口权限按账号开通，
本版不做半吊子实现，直接在执行器里报错并落审计，避免"看起来成功了"。

凭证：卖家后台 → 设置 → API 访问 → 创建 Token（需要"统计"与"价格"权限）。
"""

from __future__ import annotations

import datetime as dt
import json
import urllib.error
import urllib.parse
import urllib.request

STAT_BASE = "https://statistics-api.wildberries.ru"
PRICE_BASE = "https://discounts-prices-api.wildberries.ru"


class WBClient:
    platform = "Wildberries"

    def __init__(self, token: str, timeout: int = 30):
        self.token = token
        self.timeout = timeout

    def _get(self, url: str, params: dict) -> object:
        full = url + "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(full, method="GET")
        req.add_header("Authorization", self.token)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise RuntimeError(f"WB HTTP {exc.code}：{detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"WB 连接失败：{exc.reason}") from exc

    def ping(self) -> str:
        today = dt.date.today().isoformat()
        rows = self.orders(today)
        return f"连接成功，今日订单接口返回 {len(rows)} 条"

    def orders(self, date_from: str) -> list:
        """统计接口：/api/v1/supplier/orders，dateFrom 为 YYYY-MM-DD。"""
        data = self._get(STAT_BASE + "/api/v1/supplier/orders",
                         {"dateFrom": date_from, "flag": 0})
        return data if isinstance(data, list) else []

    def prices(self, limit: int = 1000, offset: int = 0) -> list:
        data = self._get(PRICE_BASE + "/api/v2/list/goods/filter",
                         {"limit": limit, "offset": offset})
        if isinstance(data, dict):
            return (data.get("data") or {}).get("listGoods") or []
        return []

    def set_price(self, offer_id: str, price: float) -> None:
        raise NotImplementedError(
            "Wildberries 改价需要 nmID 映射与价格接口写权限，本版未接入；请在 WB 后台手动调价"
        )

    def set_stock(self, offer_id: str, stock: int) -> None:
        raise NotImplementedError(
            "Wildberries 改库存需要仓库 ID 与 nmID 映射，本版未接入；请在 WB 后台手动调整"
        )
