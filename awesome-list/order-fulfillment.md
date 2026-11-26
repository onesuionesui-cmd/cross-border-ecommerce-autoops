# 订单与履约开源清单

## 工作流编排

| 仓库 | 协议 | 适合 | 注意 |
|---|---|---|---|
| `n8n-io/n8n` | fair-code（Sustainable Use License） | 多平台订单同步、重试、告警、Webhook 分发 | 不是 OSI 开源；对外提供托管服务前需读商业条款 |
| `airbytehq/airbyte` | 待核实 | 大批量数据同步（订单/结算/广告）到数仓 | 重，适合日更大批量而非实时 |
| `apache/airflow` | Apache-2.0 | 复杂依赖调度、补数、回填 | 运维成本高，小团队别上 |

## 订单与 ERP 集成

| 仓库 | 协议 | 适合 | 注意 |
|---|---|---|---|
| `odoo/odoo` | LGPL-3.0 | 销售、库存、发票、多公司多币种 | 电商模块需二次开发；社区版无官方电商连接器 |
| `OCA/e-commerce` | 待核实（OCA 多为 AGPL-3） | Odoo 电商扩展模块集 | AGPL 传染，闭源分发需隔离 |
| `OCA/connector-*` | 待核实 | 与外部系统对接的连接器框架 | 版本与 Odoo 大版本强绑定 |
| `Dolibarr/dolibarr` | GPL-3.0 | 轻量 ERP，小团队低成本起步 | 电商与多仓能力弱于 Odoo |

## 物流追踪与面单

| 方案 | 类型 | 说明 |
|---|---|---|
| 17TRACK API | 商业 API（非开源） | 覆盖广，按单计费；适合跨境多承运商聚合 |
| 菜鸟开放平台 | 商业 API | 东南亚与中国出口链路覆盖好 |
| 各平台官方物流（SLS / LGS / FBA） | 平台内置 | 优先用，轨迹回传自动完成 |
| 自建聚合 | 代码 | 各承运商 Webhook 归一化成统一 `{tracking_no, status, event_time}` |

## 直接可用的端到端项目

| 仓库 | 协议 | 适合 | 注意 |
|---|---|---|---|
| `sonaecom/Automate-Ecom-Store` | MIT | Shopee / TikTok Shop / Lazada 卖家中心全流程（邀约、上架、库存、客服、日报） | 浏览器自动化；有配额与幂等日志；多数模块为 Beta，需监督运行 |
| `southernspark-nfxh/aliexpress-auto-listing-skill` | AGPL-3.0 | 1688 → 店小秘 → 速卖通上架流水线 | 发布环节需人工点一次；AGPL 商用注意 |
| `Tnkzr/autonomous-ecommerce-business-operator` | 待核实（无 LICENSE 文件） | eBay/Amazon/Shopify/TikTok 的选品→上架→调价闭环 | 无协议即默认保留版权，仅可参考思路 |

## 履约异常筛查的规则基线

异常判定建议先用规则，不要一上来上模型：

```
超期未发货：now - paid_at > platform_sla(handling_time)
地址异常：收货国 ≠ 站点国 且 邮编校验失败
欺诈嫌疑：首单 + 高客单 + 地址与账单国不一致 + 多账号同 IP
物流停滞：now - last_event_at > 48h 且 status ∈ {in_transit, at_hub}
扣关风险：申报价值/品名与 HS 不符，或属限制品类
```

规则命中后进人工队列，不自动退款、不自动取消——这两步代价太高。
