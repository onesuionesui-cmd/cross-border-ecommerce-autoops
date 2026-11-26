# -*- coding: utf-8 -*-
"""连接器工厂：按平台返回可用客户端；没有凭证就返回 None（走模拟执行）。"""

from __future__ import annotations

import sqlite3

from opsboard.core import db


def for_platform(con: sqlite3.Connection, platform: str):
    name = (platform or "").lower()
    if "ozon" in name:
        client_id = db.get_setting(con, "ozon.client_id")
        api_key = db.get_setting(con, "ozon.api_key")
        if client_id and api_key:
            from opsboard.connectors.ozon import OzonClient
            return OzonClient(client_id, api_key, db.get_setting(con, "ozon.warehouse_id")), ""
        return None, "（Ozon 凭证未配置）"
    if "wildberries" in name:
        token = db.get_setting(con, "wb.token")
        if token:
            from opsboard.connectors.wb import WBClient
            return WBClient(token), ""
        return None, "（Wildberries Token 未配置）"
    return None, f"（{platform} 暂无连接器）"
