# -*- coding: utf-8 -*-
"""1688 选品决策流水线。

和 criteria.py 的分工：criteria 是 100 分评分卡（单件口径），这里是
面向跨境小包的**选品决策流程**，核心区别是把计价单位从“件”换成
“销售单元（一包几件）”：

    单片 0.2 元、30g 的面膜，单件发国际小包运费约 14 元，
    按件算永远亏；50 片一包后运费摊到 2.2 元/片，才可能成立。

流水线六步，每步都留痕，缺数据不猜，只降级：

    1 证据完备性  价格/重量/起批/供应商指标齐不齐
    2 硬门槛      价格无效、超重、违规、单价离谱
    3 单位经济    扫描标准打包数，求净利率最高的销售单元
    4 供应稳定性  品质达标率、48h 揽收率、店龄、回头率
    5 需求信号    销量、复购率、页面自带下游售价
    6 评级与动作  A/B/C + 下一步该干什么（可评估/补数据/放弃）

纯函数，不联网、不读写库。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

# 平台常见销售单元规格；1 件是兜底，其余对应 5/10/20 片等盒型
DEFAULT_PACK_OPTIONS = (1, 5, 10, 20, 30, 50, 100, 200)


@dataclass(frozen=True)
class CostModel:
    """跨境成本参数。汇率方向：人民币 -> 目标市场货币。"""

    fx_cny_rub: float = 12.35
    intl_fixed_rub: float = 150.0
    intl_per_kg_rub: float = 800.0
    domestic_freight_cny: float = 2.5
    commission_rate: float = 0.15
    ad_rate: float = 0.05
    return_rate: float = 0.02
    target_margin: float = 0.18
    max_parcel_kg: float = 2.0          # 单个国际小包重量上限
    unit_price_ceiling_cny: float = 15.0  # 单个零售单元的售价上限，超了没人买
    default_retail_unit_cny: float = 8.0  # 类目基准零售单价（元/件），运营可改
    pack_options: tuple[int, ...] = DEFAULT_PACK_OPTIONS

    @property
    def fee_rate(self) -> float:
        return self.commission_rate + self.ad_rate + self.return_rate

    def intl_cny(self, weight_kg: float) -> float:
        return (self.intl_fixed_rub + self.intl_per_kg_rub * weight_kg) / self.fx_cny_rub

    def to_local(self, cny: float) -> float:
        return round(cny * self.fx_cny_rub, 2)


@dataclass
class PackPlan:
    """一个候选的销售单元方案。"""

    pack_qty: int
    weight_kg: float
    landed_cny: float
    landed_unit_cny: float      # 到手成本摊到单件
    retail_unit_cny: float      # 采用的市场零售单价
    break_even_unit_cny: float  # 单件保本价（净利 0）
    target_unit_cny: float      # 达到目标净利率所需单件价
    unit_sell_rub: float
    net_unit_cny: float
    net_rate: float
    freight_share: float        # 运费占到手成本比例，越高越脆弱


@dataclass
class Verdict:
    item_id: str
    title: str
    evidence: str = ""            # complete / partial / insufficient
    evidence_missing: list[str] = field(default_factory=list)
    gates: list[str] = field(default_factory=list)
    passed: bool = True
    plan: PackPlan | None = None
    dimensions: dict[str, float] = field(default_factory=dict)
    score: float = 0.0
    grade: str = "C"
    action: str = ""
    reasons: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["plan"] = asdict(self.plan) if self.plan else None
        return d


# ------------------------------------------------------------------ 1 证据


def check_evidence(f: dict[str, Any]) -> tuple[str, list[str]]:
    """价格和重量缺一不可；缺了就降级，不用默认值冒充真实数据。"""
    missing: list[str] = []
    if not f.get("price_min"):
        missing.append("拿货价")
    if not f.get("weight_kg"):
        missing.append("单件重量")
    if not f.get("moq"):
        missing.append("起批量")
    if f.get("quality_rate") is None:
        missing.append("品质达标率")
    if f.get("pickup_48h_rate") is None:
        missing.append("48h揽收率")

    hard_missing = {"拿货价", "单件重量"} & set(missing)
    if hard_missing:
        return "insufficient", missing
    if missing:
        return "partial", missing
    return "complete", missing


# ------------------------------------------------------------------ 3 单位经济


def best_pack(f: dict[str, Any], c: CostModel,
              retail_unit_cny: float | None = None) -> tuple[PackPlan | None, list[str]]:
    """扫描标准打包数，返回净利率最高的销售单元方案。

    售价不反推：零售单价是市场事实，先用「页面下游售价 → 类目基准」估一个，
    再算净利率和保本价。反推售价只会把每个品都压到刚好达标，失去区分度。
    """
    price = float(f["price_min"])
    unit_w = float(f["weight_kg"])
    freight = float(f.get("freight_cny") or 0.0) or c.domestic_freight_cny
    retail = float(retail_unit_cny or c.default_retail_unit_cny)

    best: PackPlan | None = None
    over_weight = True
    notes: list[str] = []

    for pack in c.pack_options:
        weight = unit_w * pack
        if weight > c.max_parcel_kg:
            continue
        over_weight = False

        landed = price * pack + freight + c.intl_cny(weight)
        landed_unit = landed / pack
        if landed_unit >= retail:
            notes.append(f"{pack}件/包到手 ¥{landed_unit:.2f}/件，已高于零售价 ¥{retail:.2f}")
            continue
        if landed_unit > c.unit_price_ceiling_cny:
            continue

        net_unit = retail - landed_unit - retail * c.fee_rate
        plan = PackPlan(
            pack_qty=pack,
            weight_kg=round(weight, 3),
            landed_cny=round(landed, 2),
            landed_unit_cny=round(landed_unit, 2),
            retail_unit_cny=round(retail, 2),
            break_even_unit_cny=round(landed_unit / (1 - c.fee_rate), 2),
            target_unit_cny=round(landed_unit / (1 - c.fee_rate - c.target_margin), 2),
            unit_sell_rub=round(retail * c.fx_cny_rub, 2),
            net_unit_cny=round(net_unit, 2),
            net_rate=round(net_unit / retail, 4),
            freight_share=round(c.intl_cny(weight) / (retail * pack), 3),
        )
        if best is None or plan.net_rate > best.net_rate:
            best = plan

    if best:
        return best, []
    if over_weight:
        return None, [f"单件 {unit_w * 1000:.0f}g 已超过单包上限 {c.max_parcel_kg:.1f}kg，不适合小包"]
    hint = notes[0] if notes else f"任何打包规格下到手成本都高于零售价 ¥{retail:.2f}"
    return None, [f"按零售 ¥{retail:.2f}/件 算不过来：{hint}"]


# ------------------------------------------------------------------ 4/5 维度


def _ratio(value: Any) -> float | None:
    if value is None:
        return None
    v = float(value)
    return v / 100.0 if v > 1 else v


def score_supplier(f: dict[str, Any]) -> tuple[float, list[str]]:
    """供应稳定性 25 分：能不能持续稳定供货。"""
    score = 0.0
    missing: list[str] = []

    quality = _ratio(f.get("quality_rate"))
    if quality is None:
        missing.append("品质达标率")
    elif quality >= 0.99:
        score += 9
    elif quality >= 0.97:
        score += 6
    elif quality >= 0.95:
        score += 3

    pickup = _ratio(f.get("pickup_48h_rate"))
    if pickup is None:
        missing.append("48h揽收率")
    elif pickup >= 0.95:
        score += 7
    elif pickup >= 0.90:
        score += 5
    elif pickup >= 0.80:
        score += 3

    years = f.get("shop_years")
    if years is None:
        missing.append("店龄")
    elif years >= 8:
        score += 5
    elif years >= 4:
        score += 3
    elif years >= 2:
        score += 1

    repurchase = _ratio(f.get("repurchase_rate"))
    if repurchase is None:
        missing.append("店铺回头率")
    elif repurchase >= 0.5:
        score += 4
    elif repurchase >= 0.3:
        score += 2

    return min(25.0, score), missing


def score_demand(f: dict[str, Any]) -> tuple[float, list[str]]:
    """需求信号 20 分：卖得动吗。页面只有累计展示，不能当真实月销。"""
    score = 0.0
    missing: list[str] = []

    sales = f.get("sales_count")
    if not sales:
        missing.append("销量")
    elif sales >= 50000:
        score += 8
    elif sales >= 10000:
        score += 6
    elif sales >= 1000:
        score += 4
    elif sales > 0:
        score += 2

    down = f.get("downstream_price_cny")
    if down is None:
        missing.append("页面下游售价")
    elif down >= 8:
        score += 6
    elif down >= 5:
        score += 4
    elif down >= 3:
        score += 2

    goods_rep = _ratio(f.get("goods_repurchase_pct"))
    if goods_rep is not None:
        score += 4 if goods_rep >= 0.25 else (2 if goods_rep >= 0.15 else 0)

    sku = f.get("sku_count")
    if sku is not None and sku >= 3:
        score += 2

    return min(20.0, score), missing


def score_logistics(plan: PackPlan | None) -> tuple[float, list[str]]:
    """物流适配 15 分：国际运费占销售额越低，越抗运费波动。"""
    if plan is None:
        return 0.0, ["无可行打包方案"]
    share = plan.freight_share
    if share <= 0.25:
        return 15.0, []
    if share <= 0.35:
        return 12.0, []
    if share <= 0.45:
        return 8.0, []
    if share <= 0.55:
        return 4.0, []
    return 0.0, ["国际运费占销售额超过 55%，运费一涨就亏"]


def score_risk(f: dict[str, Any]) -> tuple[float, list[str]]:
    """风险 15 分。缺箱规不是错，但会降低可执行度。"""
    score = 15.0
    reasons: list[str] = []
    if f.get("restricted"):
        score -= 3
        reasons.append("受限品类，需人工核资质")
    if not f.get("pack_weight_g"):
        score -= 2
        reasons.append("无盒装规格，打包数需人工确认")
    if f.get("price_min") and float(f["price_min"]) < 0.5:
        score -= 2
        reasons.append("拿货价低于 0.5 元，需核对计价单位")
    if f.get("brand_or_ip"):
        score = 0.0
        reasons.append("品牌/IP 风险")
    return max(0.0, score), reasons


# ------------------------------------------------------------------ 6 评级


def decide(f: dict[str, Any], c: CostModel | None = None,
           retail_unit_cny: float | None = None) -> Verdict:
    """跑完整流水线，输入是合并后的候选字段字典。"""
    c = c or CostModel()
    v = Verdict(item_id=str(f.get("item_id") or ""), title=str(f.get("title") or ""))

    v.evidence, v.evidence_missing = check_evidence(f)

    plan, pack_reasons = (
        best_pack(f, c, retail_unit_cny)
        if v.evidence != "insufficient"
        else (None, ["缺价格或重量，无法算账"])
    )
    v.plan = plan

    if v.evidence == "insufficient":
        v.gates = list(pack_reasons)
    elif plan is None:
        v.gates = list(pack_reasons)
    elif plan.net_rate < 0.10:
        v.gates = [f"净利率 {plan.net_rate * 100:.0f}%，低于 10% 门槛"]
    elif f.get("brand_or_ip"):
        v.gates = ["品牌/IP 风险"]

    v.passed = not v.gates

    # 单位经济 25 分：净利率越高越好，同时惩罚“运费吃掉大半”的结构
    if plan:
        rate = plan.net_rate
        margin_score = (
            25.0 if rate >= 0.30 else
            20.0 if rate >= 0.25 else
            15.0 if rate >= 0.20 else
            10.0 if rate >= 0.15 else 5.0
        )
    else:
        margin_score = 0.0

    supplier, sup_missing = score_supplier(f)
    demand, dem_missing = score_demand(f)
    logistics, log_missing = score_logistics(plan)
    risk, risk_reasons = score_risk(f)

    v.dimensions = {
        "margin": margin_score,
        "supplier": supplier,
        "demand": demand,
        "logistics": logistics,
        "risk": risk,
    }
    v.score = round(sum(v.dimensions.values()), 1)
    v.reasons.extend(risk_reasons)
    v.evidence_missing = sorted(set(v.evidence_missing + sup_missing + dem_missing + log_missing))

    if v.gates:
        v.grade = "C"
        v.score = 0.0
        v.reasons = list(v.gates) + v.reasons
        v.action = "放弃" if v.evidence != "insufficient" else "补数据后再评"
    elif v.score >= 85:
        v.grade = "A"
        v.action = "安排样品与资质核实"
    elif v.score >= 68:
        v.grade = "B"
        v.action = "补关键字段后再比价"
    else:
        v.grade = "C"
        v.action = "暂缓"

    # 证据不全时不允许给 A：算得出来不等于算得准
    if v.evidence != "complete" and v.grade == "A":
        v.grade = "B"
        v.action = "补关键字段后再定档"

    return v
