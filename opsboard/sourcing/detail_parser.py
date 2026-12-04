# -*- coding: utf-8 -*-
"""1688 详情页文本解析（纯函数，不联网）。

详情页正文会被空格和换行打散，价格可能长这样：

    券后
    ¥
    0
    .
    20

所以先做“把被拆开的数字粘回去”的预处理，再做正则。字段缺失一律返回 None，
不用 0 冒充，缺失原因由上层记录。
"""

from __future__ import annotations

import re
from typing import Any


def _flatten(text: str) -> str:
    t = (text or "").replace("\u00a0", " ")
    # "0 . 20" / "1 . 5" -> "0.20" / "1.5"
    t = re.sub(r"(\d)\s*\.\s*(\d)", r"\1.\2", t)
    return re.sub(r"\s+", " ", t)


def _grab(text: str, pattern: str) -> str | None:
    m = re.search(pattern, text)
    return m.group(1).strip() if m else None


def _pieces_from_name(name: str) -> int | None:
    """从 SKU 名推断一个包装里含几件。

    “片装/散装”= 1 件；“盒装25ml*5片”= 5；“12支1打庄”= 12。
    拿不到返回 None，不用 1 兜底（1 和“未知”在选品里含义完全不同）。
    """
    if not name:
        return None
    if re.search(r"片装|单片|散装|单支|裸装", name):
        return 1
    for pat in (r"(\d+)\s*[支个片]\s*[1一]\s*打", r"[*×x]\s*(\d+)\s*(?:片|支|个|粒|包|袋)",
                r"盒装\s*[（(]\s*(\d+)", r"(\d+)\s*(?:片|支|个|粒|包|袋)\s*装"):
        m = re.search(pat, name)
        if m:
            n = int(m.group(1))
            if 2 <= n <= 500:
                return n
    return None


def _pack_sizes(flat: str) -> list[int]:
    """从“产品规格”里取盒装/袋装/瓶装的每件数量。

    1688 没有独立的“箱规”字段，但规格名里常写“盒装25ml*5片”或
    “盒装（10片）”，可作为“一盒几片”的依据；拿不到就返回空列表，不猜。
    """
    sizes: list[int] = []
    for pat in (r"盒装[^\t，,、]{0,20}?[*×x]\s*(\d+)\s*(?:片|支|个|粒|包|袋)",
                r"盒装\s*[（(]\s*(\d+)\s*(?:片|支|个|粒|包|袋)\s*[）)]",
                r"箱装\s*[（(]\s*(\d+)\s*(?:片|支|个|粒|包|袋)\s*[）)]",
                r"\s(\d+)\s*片\s*装\s*[，,、]"):
        for value in re.findall(pat, flat):
            n = int(value)
            if 2 <= n <= 500 and n not in sizes:
                sizes.append(n)
    return sorted(sizes)


_COL_KEYS = ("length_cm", "width_cm", "height_cm", "volume_cm3", "weight_g")


def _parse_sku_table(text: str) -> list[dict[str, Any]]:
    """解析「包装信息」里的“商品件重尺”块。

    实测有三种形态，都要认（\\t 分隔）：

    单值（多数商品，只有一个 SKU）::

        包装信息
        商品件重尺
        重量(g)
        40

    表格（多 SKU）::

        产品规格\\t重量(g)
        某面膜-片装25ml\\t30

    带尺寸的表格（首列可能叫“颜色”）::

        颜色\\t长(cm)\\t宽(cm)\\t高(cm)\\t体积(cm³)\\t重量(g)
        2974(12支1打庄）\\t1.50\\t1.50\\t7\\t15.750\\t18

    缺失值用全角“－”占位。解析不出就返回空列表。
    """
    raw = text or ""
    # 页面顶部 tab 栏也会出现“包装信息 / 商品详情”这两个词且紧挨着，
    # 必须用区块标题“商品件重尺”锚定，否则会切出一个空块。
    start = raw.find("商品件重尺")
    if start >= 0:
        block = raw[start + 5:]
    else:
        start = raw.rfind("包装信息")
        if start < 0:
            return []
        block = raw[start + 4:]
    end = block.find("商品详情")
    if end > 0:
        block = block[:end]
    lines = [line.strip() for line in block.split("\n") if line.strip()]

    hi = None
    for idx, line in enumerate(lines):
        if re.search(r"重量\s*[(（]g[)）]", line):
            hi = idx
            break
    if hi is None:
        return []

    header = [c.strip() for c in lines[hi].split("\t") if c.strip()]
    value_cols = max(1, len(header) - 1) if len(header) > 1 else 1

    skus: list[dict[str, Any]] = []
    for line in lines[hi + 1:]:
        cells = [c.strip() for c in line.split("\t") if c.strip()]
        if not cells:
            continue
        if value_cols == 1 and len(cells) == 1:
            # 单值形态：这一行就是重量
            weight = _num(cells[0])
            if weight:
                skus.append(
                    {
                        "name": "",
                        "weight_g": weight,
                        "pieces_per_pack": 1,
                        "is_pack": False,
                    }
                )
            continue
        if len(cells) < 2:
            continue
        name, values = cells[0], cells[1:]
        if len(values) > value_cols:
            values = values[-value_cols:]
        if len(values) < value_cols:
            continue
        keys = _COL_KEYS[-value_cols:]
        row: dict[str, Any] = {"name": name}
        for key, value in zip(keys, values):
            row[key] = _num(value)
        if not row.get("weight_g"):
            continue
        row["pieces_per_pack"] = _pieces_from_name(name)
        row["is_pack"] = bool(re.search(r"盒装|箱装|瓶装|袋装|\d+\s*[支个片]\s*[1一]\s*打", name))
        skus.append(row)
    return skus



def _num(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None


def parse_detail(text: str) -> dict[str, Any]:
    """把详情页正文解析成结构化字段；解析不出来的留 None。"""
    flat = _flatten(text)

    skus = _parse_sku_table(text)
    weights = [s["weight_g"] for s in skus if s.get("weight_g")]
    singles = [s["weight_g"] for s in skus if s.get("pieces_per_pack") == 1 and s.get("weight_g")]
    packs = [s for s in skus if s.get("is_pack") and s.get("weight_g")]
    lightest = min(skus, key=lambda s: s["weight_g"]) if skus else {}

    weight_g = min(weights) if weights else None
    weight_kg = _num(_grab(flat, r"重量\s*\(\s*kg\s*\)\s*([\d.]+)"))
    # 只认「商品件重尺」表里的值：彩妆类不填该表，页面上别处的“重量”字样
    # 会给出 1g、2974g 这类明显不可信的数，宁可判缺失也不猜。

    # 单价：页面主价多为阶梯区间“¥0.20 ~ ¥1.59”，其次券后价、起批价。
    # 注意“下游售价¥9起”是平台给的建议零售价，不能当拿货价。
    price = None
    price_max = None
    m = re.search(r"¥\s*([\d.]+)\s*~\s*¥\s*([\d.]+)", flat)
    if m:
        price, price_max = float(m.group(1)), float(m.group(2))
    if price is None:
        price = _num(_grab(flat, r"券后\s*¥\s*([\d.]+)"))
    if price is None:
        price = _num(_grab(flat, r"¥\s*([\d.]+)\s+[\d]+\s*[\u4e00-\u9fa5]{1,2}\s*起批"))
    if price is None:
        price = _num(_grab(flat, r"活动前\s*[¥￥]\s*([\d.]+)"))

    tier_qty = _num(_grab(flat, r"≥\s*([\d]+)\s*件"))
    tier_price = _num(_grab(flat, r"≥\s*[\d]+\s*件\s*¥\s*([\d.]+)"))

    return {
        "price_max": price_max,
        "downstream_price_cny": _num(_grab(flat, r"下游售价\s*¥\s*([\d.]+)\s*起")),
        "downstream_margin_pct": _num(_grab(flat, r"利润率\s*([\d.]+)%\s*起")),
        "cheaper_than_platform_pct": _num(_grab(flat, r"比平台同款便宜\s*(?:近)?\s*([\d.]+)%")),
        "goods_repurchase_pct": _num(_grab(flat, r"商品复购率\s*([\d.]+)%")),
        "weight_g": weight_g,
        "weight_kg": weight_kg or (round(weight_g / 1000.0, 3) if weight_g else None),
        "weight_max_g": max(weights) if weights else None,
        "unit_weight_g": min(singles) if singles else None,
        "pack_weight_g": min(p["weight_g"] for p in packs) if packs else None,
        "pieces_per_pack": max((p.get("pieces_per_pack") or 0) for p in packs) if packs else None,
        "length_cm": lightest.get("length_cm"),
        "width_cm": lightest.get("width_cm"),
        "height_cm": lightest.get("height_cm"),
        "volume_cm3": lightest.get("volume_cm3"),
        "sku_table": skus,
        "has_pack_block": ("包装信息" in (text or "")) or ("商品件重尺" in (text or "")),
        "net_content": _grab(flat, r"净含量\s*([\d.]+\s*(?:ml/g|g|ml|ml/g))"),
        "price_min": price,
        "tier_qty": tier_qty,
        "tier_price": tier_price,
        "moq": _grab(flat, r"([\d]+)\s*[\u4e00-\u9fa5]{1,2}\s*起批"),
        "quality_rate": _num(_grab(flat, r"品质达标率\s*([\d.]+)%")),
        "fulfillment_rate": _num(_grab(flat, r"履约率\s*([\d.]+)%")),
        "pickup_48h_rate": _num(_grab(flat, r"48\s*h\s*揽收率\s*(?:高)?\s*([\d.]+)%")),
        "pickup_rate": _num(_grab(flat, r"揽收率\s*([\d.]+)%")) if "48h揽收率" not in flat else None,
        "repurchase_rate": _num(_grab(flat, r"店铺回头率\s*([\d.]+)%")),
        "shop_years": _num(_grab(flat, r"入驻\s*([\d]+)\s*年")),
        "stock_max": _num(_grab(flat, r"库存\s*([\d]+)")),
        "sku_count": len(skus) or len(re.findall(r"库存\s*[\d]+\s*(?:片|件|盒|支|个|套)", flat)) or None,
        "sales_text": _grab(flat, r"已售\s*([\d.]+\s*(?:万)?\s*\+?\s*(?:片|件|盒|支|个|套))"),
        "freight_cny": _num(_grab(flat, r"运费\s*¥\s*([\d.]+)\s*起")),
        "special_cosmetics_no": _grab(flat, r"特殊用途化妆品证号\s*(\w+)"),
        "cross_border_only": ("是否跨境出口专供货源 是" in flat)
        or bool(re.search(r"仅供外贸出口|跨境专供", flat)),
        "dropship": ("分销代发" in (text or "")) or ("代发下单" in (text or "")),
        "commit_48h": "承诺48小时发货" in flat,
        "free_return_shipping": "退货包运费" in flat,
        "brand": _grab(flat, r"品牌\s+(\S+)\s+是否进口"),
        "origin": _grab(flat, r"产地\s+(\S+)\s+货号"),
        "downstream_platforms": _grab(flat, r"主要下游平台\s+(\S+\s*(?:、|,)\s*\S+)"),
        "pack_sizes": _pack_sizes(flat),
        "pack_size_max": max(_pack_sizes(flat)) if _pack_sizes(flat) else None,
        "spec_text": _grab(flat, r"产品规格\s+([^，。]{4,200})"),
    }


def is_blocked(text: str) -> bool:
    head = (text or "")[:1200]
    return bool(re.search(r"访问异常|异常流量|安全验证|滑块|验证码|请拖动|robot", head))
