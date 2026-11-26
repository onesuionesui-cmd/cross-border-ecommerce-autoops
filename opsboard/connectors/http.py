# -*- coding: utf-8 -*-
"""极简 JSON HTTP 客户端：只用标准库，避免给面板再加一个依赖。"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

UA = "OpsBoard/1.0 (local seller console)"


class ApiError(RuntimeError):
    """把平台返回的错误压成一行人话，不把整段 HTML 抛给界面。"""


def get_json(url: str, headers: dict | None = None,
             params: dict | None = None, timeout: int = 30) -> dict:
    query = urllib.parse.urlencode(params or {}, doseq=True)
    if query:
        url = f"{url}{'&' if '?' in url else '?'}{query}"

    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:240]
        raise ApiError(f"HTTP {exc.code}：{detail}") from exc
    except urllib.error.URLError as exc:
        raise ApiError(f"网络不可达：{exc.reason}") from exc
    except TimeoutError as exc:
        raise ApiError("请求超时") from exc

    try:
        data = json.loads(body)
    except json.JSONDecodeError as exc:
        raise ApiError(f"返回不是 JSON：{body[:120]}") from exc
    if not isinstance(data, dict):
        raise ApiError("返回结构异常：顶层不是对象")
    return data
