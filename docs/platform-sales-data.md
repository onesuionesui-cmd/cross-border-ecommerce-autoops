# 境外平台销售数据与选品能力

> 结论先写：**官方 Seller API 基本只给你自己店铺的订单、商品、流量；拿不到全平台竞品销量。**
> 想做选品，能用的是“自有销售验证 + 平台搜索/类目信号 + 付费第三方数据”，
> 不是把后台页面爬下来。本文只依据各平台公开文档，接口和配额以官方最新说明为准。

## 一、能力矩阵

| 平台 | 区域 | 官方接口 | 自有订单 | 自有流量/转化 | 平台级搜索/竞品数据 | 对选品的直接帮助 |
|---|---|---|---|---|---|---|
| Ozon | 俄罗斯 / 独联体 | Seller API | 有 | 有（`/v1/analytics/data`，部分需 Premium） | 无全站竞品销量 | 验证自家 SKU 的需求与转化；不能判断整个类目大盘 |
| Wildberries | 俄罗斯 / 独联体 | Seller API | 有 | 有（销售漏斗） | **有平台级搜索词报告**（扩展指标需 Jam 订阅） | 看“买家在搜什么、搜了之后有没有下单”，最接近选品 |
| Yandex Market | 俄罗斯 / 白俄 / 哈萨克 | Partner API | 有 | 有经营报表（销售地理、关键指标等） | 无全站竞品销量 | 验证自家商品；竞品需 MPSTATS / Moneyplace |
| Trendyol | 土耳其 / 海湾 / 欧洲 | Seller API | 有 | 有限（订单/商品，无搜索词报告） | 无公开全站销量/搜索热度 | 只做自有店铺经营，不支撑跨店选品 |
| Kaspi.kz | 哈萨克斯坦 | Shop API v2 | 有 | 后台“分析”有本店份额/点击（非 API） | 无全站数据 | 看自家在单个商品/类目中的份额；全站靠人工导出或第三方 |
| Uzum Market | 乌兹别克斯坦 | Seller OpenAPI | 有 | 财务订单/商品，无流量报告 | 无全站数据 | 只做自有店铺经营 |
| Hepsiburada | 土耳其 | Marketplace API | 有 | 有限 | 无公开全站销量/搜索热度 | 自有店铺经营；本分支暂未接连接器 |

## 二、逐平台说明

### Ozon

- 订单：`/v3/posting/fbs/list` 等 Seller API，能拿到自家订单、商品、价格、库存。
- 分析：`/v1/analytics/data` 支持按 `sku`、`day`、`category` 等维度取 `revenue`、`ordered_units`、`hits_view_search`、`conv_tocart_search` 等指标；没有 Premium 的卖家在时间范围、维度和指标上有限制。
- 边界：这些指标是**你自己店铺/商品**的表现，不是平台全站类目销量。竞品销量要靠 MPSTATS、Moneyplace 等付费服务，或平台后台的类目报告。

### Wildberries

- 订单：`/api/v1/supplier/orders` 等，按 `dateFrom` 拉自家订单。
- 分析：`/api/v2/nm-report/detail` 返回商品卡销售漏斗；搜索查询报告能看到**整个 Wildberries 平台的搜索词**，扩展版还能看到点击、加购、下单转化和“需求大于供给”的提示。
- 边界：搜索词报告的基础版只给搜索量/趋势/对应类目；转化和竞品供给信号要 Jam 订阅。它不是“任意竞品的销量”，但比只看自家订单更接近选品。

### Yandex Market

- 订单：`GET /v2/campaigns/{campaignId}/orders`，按活动授权，返回订单与订单行（`offerId`、`count`、`price`、`buyerPrice`）。
- 报表：`v2/reports/*/generate` 可生成订单、销售地理、关键指标、竞争位置等报告；竞争位置是你在搜索/类目里的位置，不是竞品销量明细。
- 边界：全站竞品销量没有官方接口；第三方（MPSTATS、Moneyplace、EGGHEADS）补这块。

### Trendyol

- 订单：`GET /integration/order/sellers/{sellerId}/v2/orders`，Basic Auth（API Key + API Secret），`User-Agent` 必须带 sellerId。
- 商品：Seller API 有商品、价格、库存；公开文档没有平台级搜索热度或竞品销量接口。
- 边界：跨境店和本地店共用 Seller API；只能做自有店铺经营分析。

### Kaspi.kz

- 订单：`GET /shop/api/v2/orders`，`X-Auth-Token`，JSON:API 格式；订单条目在 `/orders/{id}/entries`。
- 分析：Kaspi Pay 后台的“分析”能看到本店在单个商品/类目中的销售份额、点击、转化，支持导出 Excel；这是**后台功能，不是公开 API**。
- 边界：API 只到订单/条目/商品；全站竞品数据要人工看后台或第三方工具。

### Uzum Market

- 订单：`GET /v1/finance/orders`，`Authorization: <API Key>`（不加 Bearer），`shopIds` 必填；返回 `orderItems`（`sellerSkuCode`、`amount`、`sellerPrice`、`status`、`date`）。
- 商品：Seller OpenAPI 有商品、价格、库存；没有公开的平台级搜索/竞品接口。
- 边界：金额字段按接口原值（UZS），币种换算与手续费口径以官方账单为准。

### Hepsiburada

- 订单/商品：Marketplace API 有官方订单、商品、价格、库存接口；需要商户账号申请。
- 边界：公开文档没有全站销量/搜索热度。本分支只登记能力，连接器留到下一版。

## 三、其他境外平台

| 平台 | 官方接口 | 能拿到什么 | 选品限制 |
|---|---|---|---|
| Amazon | SP-API | 自家订单、库存、广告、报表 | 无全站竞品销量；Keepa 等第三方补历史价格/排名 |
| eBay | Sell APIs / Browse API | 自家订单；公开在售列表 | 无成交价全量；Terapeak 等付费 |
| Shopee | Open Platform | 自家订单、商品、物流 | 无全站类目销量 |
| Lazada | Open Platform | 自家订单、商品、物流 | 无全站类目销量 |
| TikTok Shop | Partner Center API | 自家订单、商品、达人/联盟数据 | 无全站竞品销量 |

共同点：**官方开放平台是“卖家经营接口”，不是“市场情报接口”。**

## 四、拿这些数据怎么帮选品

1. **先用自有订单验证**：把各平台订单同步进面板，看 SKU 的 30 天销量、退货、毛利、库存周转。卖得动但毛利低的，先调价/换供应链；卖不动且库存高的，清仓。
2. **再用平台需求信号**：WB 的搜索词报告、Ozon 的 `hits_view_search` / `conv_tocart_search`，能看出“有人在搜、搜了有没有加购”。这比拍脑袋选类目可靠。
3. **最后用外部市场数据**：需要跨店销量、类目集中度、竞品定价时，接 MPSTATS / Moneyplace / SellerFox 等付费源；不要用前台爬虫，违反平台条款且容易封号。
4. **别把“自家占比”当“市场份额”**：品类页的占比是自家店铺结构，Kaspi 后台的“份额”是单个商品内的卖家份额，都不是平台大盘。

## 五、面板里的接入方式

- 设置页“欧亚平台凭证”填：Yandex（Api-Key + Campaign ID）、Trendyol（Seller ID + API Key + API Secret）、Kaspi（X-Auth-Token）、Uzum（API Key + Shop IDs）。
- “平台”页看每个平台的接入状态、官方接口、自有数据、选品数据与文档链接；选中可测试连接。
- 订单同步只拉**已配置**的平台；未配置直接跳过，不用演示数据顶替。
- 所有请求都是只读，不改价、不改库存、不改订单状态。

## 六、官方文档

- Ozon Seller API：https://docs.ozon.ru/api/seller/
- Wildberries Analytics：https://dev.wildberries.ru/openapi/analytics
- Yandex Market Partner API：https://yandex.ru/dev/market/partner-api/doc/ru/
- Trendyol Seller API：https://developers.trendyol.com/
- Kaspi Shop API：https://kaspi.kz/merchantcabinet/support/pages/viewpage.action?pageId=917615
- Uzum Seller OpenAPI：https://api-seller.uzum.uz/api/seller-openapi/swagger/api-docs
- Hepsiburada Developer：https://developers.hepsiburada.com/
- Amazon SP-API：https://developer-docs.amazon.com/sp-api/
- eBay APIs：https://developer.ebay.com/
- Shopee Open Platform：https://open.shopee.com/
- Lazada Open Platform：https://open.lazada.com/
- TikTok Shop Partner Center：https://partner.tiktokshop.com/

---

*最后更新：2026-11-26。平台接口、配额和订阅规则会变，接入前以官方文档为准。*
