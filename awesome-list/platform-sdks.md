# 平台 API / SDK 清单

> 检索时间 2026-11，★ 数与活跃度会变，引用前请现场复核。
> 协议标「待核实」= 本次未逐一打开 LICENSE 文件，商用前必须自查。

## 俄罗斯

| 平台 | 仓库 | 协议 | 说明 |
|---|---|---|---|
| Ozon / WB / YM / Avito | `ilyautov/marketplaces-mcp-ru` | MIT | MCP Server，千级方法，写操作带 safety gate；适合直接给 Agent 用 |
| Ozon | `a-ulianov/OzonAPI` | 待核实 | Python 异步，含限流与自动重试，文档与示例较全 |
| Ozon | `gam6itko/ozon-seller` | 待核实 | PHP 客户端，适合 PHP 栈 |
| Ozon | `diPhantxm/ozon-api-client` | 待核实 | Go 客户端 |
| Wildberries | `matacoder/wildberries-rest-api` | 待核实 | 公开 API 封装（订单/销售/缺货） |
| Wildberries | `glmn/wb-private-api` | 待核实 | ⚠️ 私有接口，绕过官方通道，ToS 风险高，不建议商用 |
| Yandex Market | `yandex-market/yandex-market-partner-api` | 官方 | 官方 API 仓库/规范 |
| 价格与搜索（RU） | `Vladimir-Human/ru-marketplace-mcp` | 待核实 | 12 个俄/中平台只读比价，无需 API Key，适合竞品监控 |

## 欧洲

| 平台 | 仓库 | 协议 | 说明 |
|---|---|---|---|
| Allegro | `allegro/allegro-api` | 官方 | 官方 REST 规范与 issue 区 |
| Allegro | `chawel/python-allegro` | 待核实 | Python 封装（较旧，需自行维护） |
| Bol.com | `picqer/bol-retailer-php-client` | 待核实 | Retailer API，PHP 生态成熟 |
| Bol.com | `pennersr/python-bol-api` | 待核实 | Python 轻量封装 |
| OTTO | `otto-de/marketplace-php-sdk` | 官方 | 官方 PHP SDK |
| OTTO | `kochfreiburg/otto-market-mcp-server` | 待核实 | MCP Server，订单/商品/退货/库存/价格 |
| Fnac Darty | `DBXLS/Fnac-darty-library-api` | 待核实 | ★ 极少，仅作参考，不建议直接依赖 |
| Bol/OTTO/Mirakl 系 | 搜索关键词 `mirakl api client` | — | Fnac Darty、ManoMano、Conforama 多基于 Mirakl，接 Mirakl 可一次覆盖多平台 |

## 日韩

| 平台 | 仓库 | 协议 | 说明 |
|---|---|---|---|
| Rakuten | `yheihei/rms-api-sample` | 待核实 | RMS API 示例（日文文档为主） |
| Rakuten | `JakeJP/Rakuten.RMS.Api` | 待核实 | .NET 客户端 |
| Coupang | `kyungdongseo/coupang` | 待核实 | Open API 封装 |
| Coupang | `JEJEMEME/PCoupangAPI` | 待核实 | Python 封装（Partners API） |
| Coupang（只读比价） | `uju777/coupang-mcp` | 待核实 | MCP，无需 API Key，仅搜索与比价 |

## 东南亚

| 平台 | 仓库 | 协议 | 说明 |
|---|---|---|---|
| Shopee | `EcomPHP/shopee-php` | 待核实 | Open Platform v2，PHP SDK，质量较好 |
| Shopee | `QuoVadis86/shopee-sdk` | 待核实 | Go，覆盖 380+ endpoint |
| Lazada | `EcomPHP/lazada-php` | 待核实 | Lazada Open Platform，PHP |
| 多平台统一 | `easycb/easycb-go` | 待核实 | Lazada/TikTok/Shopee/SHEIN/Ozon 一套接口，跨平台场景省事 |
| 多平台统一 | `codustry/marketeer` | 待核实 | 归一化 Shopee/Lazada/TikTok + LINE/Meta/WhatsApp，含客服渠道 |

## 通用建议

- **优先官方 SDK/规范**：官方仓库至少有版本可追溯，社区封装半年不更新就会踩坑。
- **跨平台项目先算清协议成本**：`easycb/easycb-go` 这类一站式项目要逐一确认其内部各 SDK 的协议，避免被 AGPL 拖累。
- **接 Mirakl 系平台**：Fnac Darty、ManoMano 等多基于 Mirakl，一套对接可覆盖多个欧洲本土平台，这是欧洲方案里性价比最高的一步。
- **私有 API 一律不用**：`wb-private-api` 这类绕过官方通道的项目，账号风险远高于收益。
