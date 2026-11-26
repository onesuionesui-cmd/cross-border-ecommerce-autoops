# -*- coding: utf-8 -*-
"""凭证加密：Windows DPAPI，密文只能被当前 Windows 账户解开。

存储格式 `dpapi:v1:<base64>`。换机器或换账户后旧密文解不开，读出来是空字符串，
需要在设置页重新填一次——这是本机绑定的代价，换来的是数据库被拷走也读不到 Key。

非 Windows 环境（或 CryptoAPI 调用失败）直接返回原文，不阻断使用。
"""

from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes as wt

PREFIX = "dpapi:v1:"


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _make_blob(data: bytes):
    buf = ctypes.create_string_buffer(data, len(data))
    blob = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    return blob, buf


def is_protected(value: str) -> bool:
    return bool(value) and value.startswith(PREFIX)


def protect(text: str) -> str:
    """明文 → dpapi:v1:...；失败或非 Windows 时原样返回。"""
    if not text or is_protected(text):
        return text or ""
    if not hasattr(ctypes, "windll"):
        return text
    try:
        blob_in, _keep = _make_blob(text.encode("utf-8"))
        blob_out = _Blob()
        ok = ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out))
        if not ok:
            return text
        raw = ctypes.string_at(blob_out.pbData, blob_out.cbData)
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)
        return PREFIX + base64.b64encode(raw).decode("ascii")
    except Exception:  # noqa: BLE001 - 加密失败不该让程序起不来
        return text


def unprotect(value: str) -> str:
    """dpapi:v1:... → 明文；解不开返回空字符串，避免把密文当 Key 发出去。"""
    if not value:
        return ""
    if not is_protected(value):
        return value
    if not hasattr(ctypes, "windll"):
        return ""
    try:
        raw = base64.b64decode(value[len(PREFIX):])
        blob_in, _keep = _make_blob(raw)
        blob_out = _Blob()
        ok = ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out))
        if not ok:
            return ""
        data = ctypes.string_at(blob_out.pbData, blob_out.cbData)
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)
        return data.decode("utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        return ""
