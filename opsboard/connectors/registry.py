# -*- coding: utf-8 -*-
"""平台注册表：一份描述，供同步、设置页和“平台接入”页共用。

只收录有公开 Seller API 的欧亚平台。没有官方接口的平台不硬接，
避免把后台抓取包装成“同步”，那既不稳定也有封号风险。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CredentialField:
    key: str
    label: str
    secret: bool = False
    required: bool = True
    hint: str = ""


@dataclass(frozen=True)
class PlatformSpec:
    key: str
    name: str
    region: str
    api: str
    own_data: str
    selection_data: str
    docs: str
    note: str
    implemented: bool
    fields: tuple[CredentialField, ...]


PLATFORMS: tuple[PlatformSpec, ...] = (
    PlatformSpec(
        "ozon", "Ozon", "俄罗斯 / 独联体", "Seller API",
        "订单、商品、价格、库存",
        "自有店铺流量与销售分析（/v1/analytics/data，部分指标需 Premium）；无全站竞品销量",
        "https://docs.ozon.ru/api/seller/",
        "已有连接器；分析接口能看自家转化与搜索表现，不等于平台大盘。",
        True,
        (
            CredentialField("ozon.client_id", "Client-Id"),
            CredentialField("ozon.api_key", "Api-Key", secret=True),
            CredentialField("ozon.warehouse_id", "仓库 ID", required=False,
                            hint="改库存用，可留空"),
        ),
    ),
    PlatformSpec(
        "wb", "Wildberries", "俄罗斯 / 独联体", "Seller API",
        "订单、销售漏斗、库存",
        "销售漏斗 +“搜索查询”报告；搜索词覆盖全平台，扩展指标需 Jam 订阅",
        "https://dev.wildberries.ru/openapi/analytics",
        "搜索词报告是几个平台里最接近“选品”的官方数据，但高级版要订阅。",
        True,
        (CredentialField("wb.token", "Token", secret=True),),
    ),
    PlatformSpec(
        "yandex", "Yandex Market", "俄罗斯 / 白俄罗斯 / 哈萨克斯坦", "Partner API",
        "订单、订单条目、商品、价格、库存",
        "自有订单与经营报表；全站竞品销量需 MPSTATS / Moneyplace 等第三方",
        "https://yandex.ru/dev/market/partner-api/doc/ru/",
        "订单接口按活动（campaign）授权；报告接口可补销售地理与商品流转。",
        True,
        (
            CredentialField("yandex.api_key", "Api-Key", secret=True),
            CredentialField("yandex.campaign_id", "Campaign ID",
                            hint="卖家后台“活动 ID”，纯数字"),
        ),
    ),
    PlatformSpec(
        "trendyol", "Trendyol", "土耳其 / 海湾 / 欧洲", "Seller API",
        "订单、订单行、商品、价格、库存",
        "自有订单与商品数据；公开文档没有全站销量或搜索热度接口",
        "https://developers.trendyol.com/",
        "订单最多按两周窗口拉取；跨境店与本地店共用 Seller API。",
        True,
        (
            CredentialField("trendyol.seller_id", "Seller ID"),
            CredentialField("trendyol.api_key", "API Key", secret=True),
            CredentialField("trendyol.api_secret", "API Secret", secret=True),
        ),
    ),
    PlatformSpec(
        "kaspi", "Kaspi.kz", "哈萨克斯坦", "Shop API v2",
        "订单、订单条目、商品",
        "后台“分析”可看本店在单个商品/类目中的份额与点击；API 未暴露全站数据",
        "https://kaspi.kz/merchantcabinet/support/pages/viewpage.action?pageId=917615",
        "订单条目要逐单再查一次；同步条数多时注意限流。",
        True,
        (CredentialField("kaspi.token", "X-Auth-Token", secret=True),),
    ),
    PlatformSpec(
        "uzum", "Uzum Market", "乌兹别克斯坦", "Seller OpenAPI",
        "财务订单、订单条目、商品",
        "自有销售与商品数据；无公开全站销量/搜索热度接口",
        "https://api-seller.uzum.uz/api/seller-openapi/swagger/api-docs",
        "Authorization 直接放 API Key，不加 Bearer；shopIds 必填；金额按接口原值（UZS）。",
        True,
        (
            CredentialField("uzum.token", "API Key", secret=True),
            CredentialField("uzum.shop_ids", "Shop IDs",
                            hint="多个用逗号分隔，如 12345,67890"),
        ),
    ),
    PlatformSpec(
        "hepsiburada", "Hepsiburada", "土耳其", "Marketplace API",
        "订单、商品、价格、库存（官方接口）",
        "自有订单；无公开全站销量/搜索热度接口",
        "https://developers.hepsiburada.com/",
        "本分支先做能力登记，连接器留到下一版；避免未验证的接口混进同步。",
        False,
        (),
    ),
)


def specs() -> tuple[PlatformSpec, ...]:
    return PLATFORMS


def get(key: str) -> PlatformSpec:
    for spec in PLATFORMS:
        if spec.key == key:
            return spec
    raise KeyError(key)


def secret_keys() -> set[str]:
    return {f.key for p in PLATFORMS for f in p.fields if f.secret}


def credential_values(con, key: str) -> dict:
    """按注册表读取凭证；secret 走 DPAPI，普通项走 settings。"""
    from opsboard.core import db

    spec = get(key)
    values = {}
    for field in spec.fields:
        values[field.key] = (db.get_secret(con, field.key) if field.secret
                             else db.get_setting(con, field.key, ""))
    return values


def missing(con, key: str) -> list[str]:
    values = credential_values(con, key)
    return [f.label for f in get(key).fields
            if f.required and not str(values.get(f.key) or "").strip()]


def configured(con, key: str) -> bool:
    return not missing(con, key)


def make_client(con, key: str):
    """返回已初始化的客户端；缺凭证时抛 ValueError。"""
    if not get(key).implemented:
        raise ValueError(f"{get(key).name} 暂未接入")

    miss = missing(con, key)
    if miss:
        raise ValueError("缺少凭证：" + "、".join(miss))
    v = credential_values(con, key)

    if key == "ozon":
        from opsboard.connectors.ozon import OzonClient
        return OzonClient(v["ozon.client_id"], v["ozon.api_key"],
                          v["ozon.warehouse_id"])
    if key == "wb":
        from opsboard.connectors.wb import WBClient
        return WBClient(v["wb.token"])
    if key == "yandex":
        from opsboard.connectors.yandex import YandexClient
        return YandexClient(v["yandex.api_key"], v["yandex.campaign_id"])
    if key == "trendyol":
        from opsboard.connectors.trendyol import TrendyolClient
        return TrendyolClient(v["trendyol.seller_id"], v["trendyol.api_key"],
                              v["trendyol.api_secret"])
    if key == "kaspi":
        from opsboard.connectors.kaspi import KaspiClient
        return KaspiClient(v["kaspi.token"])
    if key == "uzum":
        from opsboard.connectors.uzum import UzumClient
        return UzumClient(v["uzum.token"], v["uzum.shop_ids"])
    raise ValueError(f"未知平台：{key}")


def ping(key: str, con) -> str:
    client = make_client(con, key)
    return client.ping()
