# -*- coding: utf-8 -*-
"""1688 选品评分与单位经济计算。

这一层只做确定性判断，不访问浏览器、不访问数据库。
输入是已经采集到的候选品字段，输出是评分、评级、淘汰原因和净利指标。
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass(frozen=True)
class Candidate:
    """一个 1688 候选品的可评分字段。缺失值用 None，不要用 0 冒充。"""

    item_id: str
    title: str
    category: str
    purchase_price: float
    target_price: float
    one_piece_dropship: bool | None = None
    free_shipping: bool | None = None
    monthly_sales: float | None = None
    supplier_rating: float | None = None
    response_rate: float | None = None       # 0-1，例如 0.92
    repurchase_rate: float | None = None     # 0-1，例如 0.28
    ship_48h: bool | None = None
    stock: int | None = None
    weight_kg: float | None = None
    longest_side_cm: float | None = None
    sku_count: int | None = None
    brand_or_ip: bool = False
    restricted: bool = False
    risk_flags: tuple[str, ...] = ()
    # 详情页可得的代理指标；费率统一用 0-1
    quality_rate: float | None = None
    fulfillment_rate: float | None = None
    ship_48h_rate: float | None = None
    shop_years: int | None = None
    review_score: float | None = None
    review_count: int | None = None


@dataclass(frozen=True)
class UnitEconomics:
    """把采购到售价之间的费用全部显式列出来。费率均为 0-1。"""

    domestic_shipping: float = 0.0
    international_shipping: float = 0.0
    commission_rate: float = 0.15
    tax_rate: float = 0.0
    return_rate: float = 0.02
    extra_rate: float = 0.0
    ad_rate: float = 0.05
    fixed_fee: float = 0.0
    target_margin: float = 0.18


@dataclass
class Evaluation:
    total: float
    grade: str
    passed_gates: bool
    net_margin: float
    pre_ad_margin: float
    reasons: list[str] = field(default_factory=list)
    gates: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    dimensions: dict[str, float] = field(default_factory=dict)
    break_even_price: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _round_money(value: float) -> float:
    return round(float(value), 2)


def estimate_margin(c: Candidate, e: UnitEconomics) -> dict[str, float]:
    """按“广告前贡献 -> 广告后净利”的顺序算，不做任何估算替代。"""
    if c.target_price <= 0:
        raise ValueError("target_price 必须大于 0")
    pct = e.commission_rate + e.tax_rate + e.return_rate + e.extra_rate
    pre_ad = (
        c.target_price
        - c.purchase_price
        - e.domestic_shipping
        - e.international_shipping
        - c.target_price * pct
        - e.fixed_fee
    )
    net = pre_ad - c.target_price * e.ad_rate
    return {
        "pre_ad_margin": _round_money(pre_ad),
        "pre_ad_rate": round(pre_ad / c.target_price, 4),
        "net_margin": _round_money(net),
        "net_rate": round(net / c.target_price, 4),
    }


def break_even_price(c: Candidate, e: UnitEconomics) -> float | None:
    """固定费不随售价分档时的盈亏平衡价；分档费率由上层另算。"""
    pct = e.commission_rate + e.tax_rate + e.return_rate + e.extra_rate
    denom = 1 - pct
    if denom <= 0:
        return None
    fixed = c.purchase_price + e.domestic_shipping + e.international_shipping + e.fixed_fee
    return round(fixed / denom, 2)


def _hard_gates(c: Candidate, e: UnitEconomics, net_rate: float) -> list[str]:
    gates: list[str] = []
    if c.purchase_price <= 0:
        gates.append("采购价无效")
    if c.target_price <= 0:
        gates.append("目标售价无效")
    if c.one_piece_dropship is False:
        gates.append("不支持一件代发")
    if c.ship_48h is False:
        gates.append("不承诺 48 小时发货")
    if c.supplier_rating is not None and c.supplier_rating < 4.6:
        gates.append("供应商评分低于 4.6")
    if c.weight_kg is not None and c.weight_kg > 2.0:
        gates.append("重量超过 2kg")
    if c.longest_side_cm is not None and c.longest_side_cm > 40:
        gates.append("最长边超过 40cm")
    if c.brand_or_ip:
        gates.append("存在品牌/IP 风险")
    if c.restricted:
        gates.append("属于带电/液体/食品/化妆品等受限品")
    if net_rate < 0:
        gates.append("单位经济为负")
    elif net_rate < 0.10:
        gates.append("净利率低于 10%")
    if e.target_margin >= 1:
        gates.append("目标净利率配置无效")
    return gates


def _demand_score(c: Candidate) -> tuple[float, list[str]]:
    if c.monthly_sales is None:
        return 0.0, ["缺少月销量"]
    sales = c.monthly_sales
    if sales >= 5000:
        return 20.0, []
    if sales >= 1000:
        return 16.0, []
    if sales >= 300:
        return 12.0, []
    if sales >= 100:
        return 8.0, []
    if sales > 0:
        return 4.0, []
    return 0.0, ["月销量为 0"]


def _margin_score(net_rate: float) -> float:
    if net_rate >= 0.30:
        return 25.0
    if net_rate >= 0.25:
        return 22.0
    if net_rate >= 0.20:
        return 18.0
    if net_rate >= 0.15:
        return 12.0
    if net_rate >= 0.10:
        return 6.0
    return 0.0


def _supplier_score(c: Candidate) -> tuple[float, list[str]]:
    score = 0.0
    missing: list[str] = []
    if c.supplier_rating is None:
        missing.append("缺少供应商评分")
    elif c.supplier_rating >= 4.8:
        score += 8
    elif c.supplier_rating >= 4.6:
        score += 5
    else:
        missing.append("供应商评分偏低")

    if c.response_rate is None:
        missing.append("缺少响应率")
    elif c.response_rate >= 0.90:
        score += 5
    elif c.response_rate >= 0.80:
        score += 3
    else:
        missing.append("响应率低于 80%")

    if c.ship_48h is True:
        score += 4
    elif c.ship_48h is None:
        missing.append("缺少发货时效")

    if c.repurchase_rate is None:
        missing.append("缺少复购率")
    elif c.repurchase_rate >= 0.25:
        score += 3
    elif c.repurchase_rate >= 0.15:
        score += 2
    else:
        missing.append("复购率低于 15%")

    if c.quality_rate is not None:
        score += 4 if c.quality_rate >= 0.99 else (2 if c.quality_rate >= 0.95 else 0)
    if c.fulfillment_rate is not None:
        score += 4 if c.fulfillment_rate >= 0.98 else (2 if c.fulfillment_rate >= 0.95 else 0)
    if c.shop_years is not None:
        score += 4 if c.shop_years >= 5 else (2 if c.shop_years >= 3 else 0)
    return min(20.0, score), missing


def _logistics_score(c: Candidate) -> tuple[float, list[str]]:
    score = 0.0
    missing: list[str] = []
    if c.weight_kg is None:
        missing.append("缺少重量")
    elif c.weight_kg <= 0.5:
        score += 8
    elif c.weight_kg <= 1.0:
        score += 6
    elif c.weight_kg <= 2.0:
        score += 4

    if c.longest_side_cm is None:
        missing.append("缺少最长边")
    elif c.longest_side_cm <= 20:
        score += 4
    elif c.longest_side_cm <= 40:
        score += 2

    if c.one_piece_dropship is True:
        score += 3
    elif c.one_piece_dropship is None:
        missing.append("缺少一件代发状态")
    return score, missing


def _risk_score(c: Candidate) -> tuple[float, list[str]]:
    score = 20.0
    reasons: list[str] = []
    for flag in c.risk_flags:
        score -= 5
        reasons.append(f"风险项：{flag}")
    if c.sku_count is not None and c.sku_count > 10:
        score -= 3
        reasons.append("SKU 组合超过 10 个，售后复杂度偏高")
    if c.brand_or_ip or c.restricted:
        score = 0.0
    return max(0.0, score), reasons


def evaluate(c: Candidate, e: UnitEconomics) -> Evaluation:
    """按 100 分评分卡评级；硬性门槛不通过时直接 C。"""
    margin = estimate_margin(c, e)
    net_rate = margin["net_rate"]
    gates = _hard_gates(c, e, net_rate)

    missing: list[str] = []
    reasons: list[str] = []
    demand, demand_missing = _demand_score(c)
    supplier, supplier_missing = _supplier_score(c)
    logistics, logistics_missing = _logistics_score(c)
    risk, risk_reasons = _risk_score(c)
    missing.extend(demand_missing + supplier_missing + logistics_missing)
    reasons.extend(risk_reasons)

    dimensions = {
        "demand": demand,
        "margin": _margin_score(net_rate),
        "supplier": supplier,
        "logistics": logistics,
        "risk": risk,
    }
    total = round(sum(dimensions.values()), 1)

    if gates:
        grade = "C"
        reasons = gates + reasons
        total = 0.0
    elif total >= 80:
        grade = "A"
    elif total >= 65:
        grade = "B"
    else:
        grade = "C"

    return Evaluation(
        total=total,
        grade=grade,
        passed_gates=not gates,
        net_margin=margin["net_margin"],
        pre_ad_margin=margin["pre_ad_margin"],
        reasons=reasons,
        gates=gates,
        missing=missing,
        dimensions=dimensions,
        break_even_price=break_even_price(c, e),
    )
