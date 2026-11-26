# Cross-Border E-Commerce AutoOps Skill · V1.0 欧亚区域版

> 面向 AI Agent 的跨境电商自动化方案设计 Skill。覆盖欧洲、俄罗斯、日韩、东南亚四大市场，输出「开源选型 → 二次开发 → 系统集成 → 区域合规」的可执行方案，并明确标注每个环节**能不能真的全自动**。

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-1.0.0-blue.svg)](CHANGELOG.md)
[![Skills](https://img.shields.io/badge/format-Agent%20Skills-orange.svg)](https://docs.claude.com/en/docs/claude-code/skills)

---

## 它解决什么问题

做跨境电商自动化，最常见的三个错：

1. **以为能全自动**——平台根本不给 API，只能靠后台点鼠标，方案写完就废。
2. **重复造轮子**——每个模块各买一套 SaaS，数据对不上，费用翻倍。
3. **合规踩坑**——CE / EAC / KC / PSE、IOSS、EPR、KC 标识，一条没做就下架。

这个 Skill 的答案是：**先判等级，再选开源，最后给改造点**。

- 判等级：把场景分成 A 可全自动 / B 半自动 / C 仅方案，绝不把 B 包装成 A。
- 选开源：五维打分（活跃度、区域适配、协议、技术栈、接入成本），一次给 2–3 个候选。
- 给改造点：模块级 diff 思路、集成架构、分阶段上线，而不是"你自己研究一下"。

---

## 快速开始

```bash
git clone <your-repo-url> cross-border-ecommerce-autoops
cp -r cross-border-ecommerce-autoops ~/.claude/skills/
```

然后直接用自然语言提问：

> 我在 Ozon 和 Wildberries 上卖家居，月订单 3000，想把订单自动同步到本地 Odoo，顺便做分仓库存同步。

Skill 会走：判定等级 → 检索候选 → 给集成架构 → 列改造点 → 标合规与待核实项。

技术栈不限定。方案默认兼容 Python / Node.js / PHP，部署兼容 Windows 与 Linux。

---

## 覆盖范围

| 区域 | 核心平台 | 说明 |
|---|---|---|
| 🇪🇺 欧洲 | Amazon 欧洲站、eBay、OTTO、About You、Allegro、Bol.com、Fnac Darty、ManoMano、Kaufland、Shopify/WooCommerce、TikTok Shop 英欧 | 合规最重：CE、WEEE、EPR、GPSR、IOSS |
| 🇷🇺 俄罗斯 | Wildberries、Ozon、Yandex Market、AliExpress 俄站 | API 最好用，认证是 EAC + 俄文标签 |
| 🇯🇵🇰🇷 日韩 | Amazon 日站、Rakuten、Yahoo! Shopping、Coupang、Gmarket & Auction、11st、Naver | 认证严：PSE、PSC、KC；标识义务细 |
| 🌏 东南亚 | Shopee、Lazada、TikTok Shop、Tokopedia、Shopline | COD 占比高，本地准入差异大 |

> V1.0 不含北美、中东、拉美、非洲。V2.0 规划见 [Roadmap](#roadmap)。

---

## 六大模块

| 模块 | 能全自动的部分 | 必须人工的部分 |
|---|---|---|
| 商品上架 | 文案生成、属性映射、CSV 生成、API 建品 | 认证材料、类目审核、平台申诉 |
| 订单履约 | 拉单、面单、状态回传、异常筛查 | 欺诈判定、扣关处置、部分退款决策 |
| 库存补货 | 多平台同步、安全库存测算、补货建议 | 采购下单、账期与供应商谈判 |
| 客服 | 模板回复、意图分类、差评预警 | 赔付承诺、法律表述、申诉提交 |
| 营销 | 素材生成、关键词结构、站外投放 | 报名与定价、预算放量 |
| 财务 | 对账、净利核算、多币种报表 | 税务申报、审计确认 |

每个模块的详细输出物、开源底座与常见坑，见 [SKILL.md](SKILL.md) 第 3 节。

---

## 仓库结构

```
├── SKILL.md                  # 主技能（V1.0 欧亚版）
├── README.md
├── LICENSE
├── CHANGELOG.md
├── docs/
│   ├── usage-guide.md        # 使用指南与示例对话
│   ├── open-source-compliance.md   # 开源协议商用指引
│   └── region-rules/         # 区域规则速查（平台能力/认证/税务/物流）
│       ├── europe.md
│       ├── russia.md
│       ├── japan-korea.md
│       └── southeast-asia.md
├── awesome-list/             # 已验证开源项目清单
│   ├── platform-sdks.md
│   ├── order-fulfillment.md
│   ├── inventory-erp.md
│   ├── customer-service.md
│   ├── marketing-social.md
│   └── finance-bi.md
├── examples/                 # 四个区域的完整落地示例
│   ├── europe/
│   ├── russia/
│   ├── japan-korea/
│   └── southeast-asia/
└── prompts/                  # 分子模块提示词，可单独取用
    ├── 商品上架子提示词.md
    ├── 订单履约子提示词.md
    ├── 库存补货子提示词.md
    ├── 客服运营子提示词.md
    ├── 营销大促子提示词.md
    ├── 财务对账子提示词.md
    └── 开源选型专项提示词.md
```

---

## 典型技术栈

| 层 | 默认选型 | 替代 |
|---|---|---|
| 工作流编排 | n8n | Apache Airflow（重调度场景） |
| ERP / 库存 | Odoo | Dolibarr（轻量） |
| 客服 | Chatwoot | uvdesk |
| EDM | Mautic / Listmonk | phpList |
| BI / 看板 | Metabase | Superset、Grafana |
| 预测 | Prophet / LightGBM | — |
| 路径优化 | OR-Tools（VRP） | 自研启发式 |
| 浏览器自动化（B 级场景） | Playwright + 反检测浏览器 | — |
| AI 客服 | LangChain + 向量库 | Dify |

原则：**同一层只选一个**。工作流不叠加 n8n + Zapier + Make，ERP 不叠加 Odoo + 自研中台。

---

## 使用须知

- 本 Skill 输出**方案与代码思路**，不代做真实业务操作、不代做税务申报、不碰账号注册与实名。
- 平台规则、税率、认证清单变化快，文档中的具体数值均标注「以官方最新规则为准」。
- 推荐的每个开源项目都标了协议；AGPL 与无 LICENSE 项目商用前务必自查。
- 涉及 VAT、清关、知识产权的内容仅为信息参考，最终以当地专业机构意见为准。

---

## Roadmap

| 版本 | 计划 |
|---|---|
| V1.1 | 补齐四个区域的官方文档链接与 API 权限申请路径；增加 Ozon/WB/Coupang/Shopee 的可运行示例脚本 |
| V1.2 | 增加 MCP Server 形态（订单查询、库存查询、利润核算三组只读工具） |
| V2.0 | 扩展北美（Amazon US/CA、Walmart、eBay US）、中东（Noon、Souq 系）、拉美（Mercado Libre） |

---

## Topics 建议

```
ecommerce-automation, cross-border-ecommerce, ai-agent-skills, claude-skills,
ozon, wildberries, yandex-market, allegro, bol-com, otto-market,
coupang, rakuten, shopee, lazada, tiktok-shop, tokopedia,
odoo, n8n, marketplace-api, region-compliance
```

---

## License

MIT，见 [LICENSE](LICENSE)。文档中引用的第三方项目各自遵循其原协议。
