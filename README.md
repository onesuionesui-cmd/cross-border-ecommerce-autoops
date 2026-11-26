# Cross-Border E-Commerce AutoOps Skill · V1.0 欧亚区域版

> 一个给 AI Agent 用的**跨境电商自动化方案设计技能包**。覆盖欧洲、俄罗斯、日韩、东南亚四大市场，把"这个环节能不能全自动"先说清楚，再给开源选型、二次开发改造点、系统集成路径和区域合规提示。

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-1.0.0-blue.svg)](CHANGELOG.md)
[![Format](https://img.shields.io/badge/format-Agent%20Skills-orange.svg)](SKILL.md)

**先说清楚它是什么**：仓库主体是 Markdown 提示词、规则库和示例，没有服务端、没有必须安装的依赖。核心用法是把 `SKILL.md` 交给支持 Agent Skills 的客户端（Claude Code、Codex、Cursor 等），让它在跨境电商问题上按一套固定的、可核验的方法论作答。

另附一个**可选的本地桌面控制面板**（`app/`，Python + Tkinter，零第三方包，非网页），用来拼装标准输入、翻阅规则库、可选地直接调用模型出方案。不装它也能完整使用本 Skill。

---

## 一、项目解决什么问题

做跨境电商自动化，翻车最多的不是"写不出代码"，而是方向就错了。三个典型：

1. **以为能全自动**。平台根本不给 API，只能登录后台点鼠标，方案写完就废——或者更糟，拿浏览器硬刷，把店铺刷进风控名单。
2. **重复造轮子**。商品、订单、库存、客服、财务各买一套 SaaS，数据对不上，月费翻倍，最后还是要人工对数。
3. **合规踩坑**。CE、EAC、KC、PSE、IOSS、EPR、GPSR，任何一条没做，上架即下架，严重的直接封店。

这个 Skill 用三步回应：

- **先判等级**：把每个环节判成 A 可全自动 / B 半自动 / C 仅方案。平台只有 B 能力时，第一句就告诉你"做不到全自动"，并给带人工闸门的替代方案。
- **再选开源**：按五维打分（维护活跃度 30%、区域适配 25%、协议风险 20%、技术栈 15%、接入成本 10%），一次给 2–3 个候选，附"什么情况下不该选它"。
- **最后给改造点**：模块级改动清单、数据模型、幂等键、集成架构、分阶段上线，而不是一句"你自己研究一下"。

**它不做什么**：不执行真实业务写操作，不代做 VAT/JCT 申报与认证申请，不碰账号注册与实名，不给刷单、刷评、跟卖、绕风控、灰色清关的思路。

---

## 二、主要功能

| 能力 | 具体内容 | 对应文件 |
|---|---|---|
| **A/B/C 自动化等级判定** | 按平台开放能力判定；明确哪些步骤必须人工点，杜绝把半自动包装成全自动 | `SKILL.md` §1 |
| **六大模块方案** | 商品上架、订单履约、库存补货、客服运营、营销大促、财务对账，每模块固定输出「判定 → 输入 → 输出物 → 开源底座 → 常见坑」 | `SKILL.md` §3 |
| **五维开源选型** | 统一打分表 + 2–3 个候选对比 + 改造点 + 不适用场景 | `SKILL.md` §4、`prompts/开源选型专项提示词.md` |
| **四区域规则库** | 每个区域的平台开放能力、认证清单、税务清关、物流节点、语言本地化、运营禁忌、官方入口、待核实清单 | `docs/region-rules/`（4 份） |
| **已验证开源清单** | 平台 SDK、履约、库存 ERP、客服、营销、财务 BI 六类，逐条标协议与风险；未核实的写"待核实"，不编造 ★ 数 | `awesome-list/`（6 份） |
| **四套完整落地示例** | 欧洲利润核算、俄罗斯订单入 Odoo、日韩 Coupang 库存同步、东南亚 Shopee COD 筛查 | `examples/`（4 份） |
| **七个子提示词** | 按模块单独取用，不必加载整份 SKILL.md | `prompts/`（7 份） |
| **三套交付模板** | 运营方案（模板 A）、技术落地方案（模板 B）、选型对比（模板 C） | `SKILL.md` §5 |

覆盖范围：欧洲（Amazon 欧站、eBay、OTTO、About You、Allegro、Bol.com、Fnac Darty、ManoMano、Kaufland、Shopify/WooCommerce/BigCommerce、TikTok Shop 英欧）、俄罗斯（Wildberries、Ozon、Yandex Market、AliExpress 俄站）、日韩（Amazon 日站、Rakuten、Yahoo! Shopping、Coupang、Gmarket & Auction、11st、Naver、TikTok Shop 日韩）、东南亚（Shopee、Lazada、TikTok Shop、Tokopedia、Shopline）。近 30 个平台，不含北美、中东、拉美、非洲。

---

## 三、安装方法

### 前置条件

- 一个支持 Agent Skills 的客户端：Claude Code、Codex、Cursor、Windsurf 或同类
- **只用 Skill**：不需要任何运行时，不需要装依赖，不需要填 Key
- **要用桌面面板**：需要 Python 3.9+（安装时勾选 tcl/tk），仍然不需要第三方包
- 只用纯文本模型也可以：把 `SKILL.md` 内容作为系统提示或对话前情粘贴进去即可

### 方式一：装进客户端的 skills 目录（推荐）

```bash
git clone https://github.com/onesuionesui-cmd/cross-border-ecommerce-autoops.git \
  ~/.claude/skills/cross-border-ecommerce-autoops
```

Windows（PowerShell）：

```powershell
git clone https://github.com/onesuionesui-cmd/cross-border-ecommerce-autoops.git `
  "$env:USERPROFILE\.claude\skills\cross-border-ecommerce-autoops"
```

目录名要和 `SKILL.md` 里 `name: cross-border-ecommerce-autoops` 保持一致，否则部分客户端扫不到。

### 方式二：只取子提示词

不装整个技能，直接把 `prompts/` 里需要的单个文件内容贴进对话，效果等价，适合只解决一个模块的场景。

### 方式三：放进项目里当参考资料

把仓库丢到项目的 `docs/vendor/` 下，让 Agent 在处理需求时读取对应文件（区域规则 + 开源清单 + 一个示例）。适合团队内部统一口径。

### 验证是否装好了

装完问一句：**"俄罗斯 Wildberries 的订单怎么同步到 Odoo？"**

正常的响应应该先给等级判定（订单拉取 A / 写入 A / 诚实标识 C），再给候选与改造点。如果它直接开始写代码、没有等级判定，说明没加载到 `SKILL.md`。

---

## 四、使用方法

### 4.1 标准输入：把五要素说全

Skill 开工前会确认四件事，缺了会追问。想一次问清，就按这个格式写：

```
【区域】欧洲 / 俄罗斯 / 日韩 / 东南亚
【平台】具体平台 + 站点
【模块】商品上架 / 订单履约 / 库存补货 / 客服 / 营销 / 财务 / 开源选型
【现有系统】ERP、店铺数、技术栈
【数据】订单表、SKU 成本表、广告报表等
【目标】可量化目标
【约束】预算、周期、合规限制
```

### 4.2 三种常用提问方式

**最简（它会追问）**

> 俄罗斯 Ozon 的库存同步怎么做？

**标准（推荐，一次到位）**

> 【区域】俄罗斯｜【平台】Wildberries + Ozon｜【模块】订单履约｜【现有系统】Odoo 17 + PostgreSQL，2 个店铺｜【目标】订单 15 分钟内进 ERP，库存双向同步

**开发向（要技术方案）**

> 帮我把 Allegro 波兰站和 Bol.com 的商品上架做成一套脚本，Python 栈，既要能出 CSV 也要能直接调 API，先告诉我哪些步骤做不到全自动。

### 4.3 怎么读它的输出

| 段落 | 你要看什么 |
|---|---|
| 等级判定 | 这个环节到底能不能无人值守。出现 B 就不要按 A 的预期验收 |
| 选型与改造 | 候选为什么是这几个、改造点落在哪一层、工作量大概多少 |
| 合规与待核实 | 所有 `⚠️ 待核实` 都必须自己去官方渠道复核，不能直接上线 |

### 4.4 四种常见追问

- **"先告诉我哪里做不到全自动"**：先拿到阻断点清单，再决定投不投入。
- **"只给 3 个候选，按五维打分"**：避免被塞一堆项目名。
- **"我已有 Odoo + n8n，别建议我新建系统"**：方案会收敛到集成，而不是另起炉灶。
- **"公式写出来，假设也写出来"**：财务类问题必用，否则数字无法复核。

### 4.5 不适用场景

- 要**完整可运行系统**：这里只给设计与改造点，代码要按你自己栈落地。
- 要**代替你操作店铺后台**：不做真实写操作，只给脚本设计与确认闸门。
- 要**税务申报结论**：只给申报底稿与校验规则，结论找当地税务师。
- 要**刷单刷评、绕风控、灰色清关**：直接拒绝。

---

## 五、输入输出示例

### 示例 1 · 技术落地方案（模板 B）

**输入**

```
【区域】俄罗斯
【平台】Wildberries + Ozon
【模块】订单履约
【现有系统】Odoo 17 + PostgreSQL，2 个店铺
【数据】日均 120 单
【目标】订单 15 分钟内进 ERP，库存双向同步
```

**输出（节选，结构与真实响应一致）**

```
## 一、等级判定
| 环节 | 等级 | 依据 |
| 订单拉取 | A | 两家都有正式 Seller API，注册即有 Key |
| 写入 Odoo | A | 内部接口可控，幂等键可设计 |
| 库存回写 | A | 需预留 + 防超卖 |
| 诚实标识赋码 | C | 官方系统操作，脚本只做缺码拦截 |

结论：订单同步可无人值守；标识与清关材料只能自动准备、人工提交。

## 二、架构
WB API / Ozon API → 适配层（统一订单模型）→ 幂等键表 → Odoo sale.order
→ stock.reserve → 回写平台库存

## 三、选型对比
| 候选 | 协议 | 适用 | 结论 |
| ilyautov/marketplaces-mcp-ru | MIT | WB/Ozon/YM/Avito 一站式，带写操作 safety gate | 推荐 |
| a-ulianov/OzonAPI + matacoder/wildberries-rest-api | 待核实 | 只要订单与库存，轻量 | 备选（自建适配层） |

## 四、改造点
1. 适配层：Ozon 用 Header 双 Key，WB 用分域 token，不要一套签名走天下
2. 幂等键：`{platform}:{order_id}:{status}`，写 x_sync_journal，重复即跳过
3. 币种：RUB 原币 + 汇率 + 本位币三列，汇率带日期
4. 清关模式：`clearance_mode` 字段贯穿到财务，线上/线下成本分流

## 五、分阶段上线
只读同步 2 周 → 双写对账 2 周 → 切流 → 库存回写单店灰度
```

完整版（含统一订单模型代码、Odoo 写入细节、防超卖锁、部署与监控）见 [`examples/russia/orders-to-odoo.md`](examples/russia/orders-to-odoo.md)。

### 示例 2 · 运营方案（模板 A）

**输入**

```
【区域】欧洲
【平台】Amazon 德国站 + Allegro 波兰站
【模块】财务
【数据】近 90 天订单表、SKU 成本表、广告报表
【目标】按 SKU 算上月真实净利，找出亏损产品
```

**输出（节选）**

```
## 一、结论
净利核算可全自动（A 级），VAT 申报只做底稿（C 级）。
第一步不是算净利，是把两平台结算科目映射成一张表——跳过这步，后面全不可信。

## 二、口径声明（必须先确认）
采购成本是否含国内运费与损耗 / 头程按重量还是体积重 / 广告按点击日还是结算日
/ VAT 是否计入成本 / 汇率用交易日还是月末

## 三、公式
净利 = 售价 − 采购成本 − 头程分摊 − 关税 − 平台佣金 − 履约费 − 仓储费
     − 广告费 − 退款与退货损耗 − 支付与汇损
（进口 VAT 单列，可抵扣部分不计入成本）

## 四、结果（示例口径）
| SKU | 站点 | 售价 | 净利 | 净利率 | 主因 |
| DE-B200 | Amazon DE | €39.00 | −€0.80 | −2.1% | 广告超支 + 退货率 9% |
| PL-D400 | Allegro | 89 PLN | −6 PLN | −6.7% | 履约费高于预期（体积重） |
```

完整版（含科目映射表、结算差异定位、税务底稿字段）见 [`examples/europe/profit-audit.md`](examples/europe/profit-audit.md)。

### 示例 3 · 开源选型（模板 C）

**输入**

```
【区域】日韩
【平台】Coupang
【需求】订单拉取 + 库存回写
【技术栈】Python
```

**输出（节选）**

```
## 候选
A（推荐）ilyautov/marketplaces-mcp-ru｜MIT｜支持 Coupang 之外四平台，若只做 Coupang 偏重
B kyungdongseo/coupang｜待核实｜直接对接 WING Open API，最轻
C JEJEMEME/PCoupangAPI｜待核实｜Partners API 为主，不适合卖家后台场景

## 什么情况下不该选 A
只做 Coupang 单平台、且不想引入 MCP 运行时——这时 B 更省事。

## 最小验证（1 天）
用 B 拉 20 条订单 → 转统一模型 → 写本地表；同时对一笔订单核对后台金额。
```

---

## 六、本地控制面板（可选，桌面版）

想少打字、少翻文件，可以用仓库自带的桌面面板：`app/ecom_console.py`。原生 Tkinter 窗口，单文件，不起网页服务，不装第三方包，断网也能用。

在仓库根目录启动：

```powershell
py -3 app\ecom_console.py
```

Windows 下也可以直接双击 `run_console.bat`（会自动依次尝试 `pyw` / `pythonw` / `python`）。想确认环境是否正常，跑一次 `py -3 app\ecom_console.py --selftest`，输出 `SELFTEST OK` 即界面可正常构建。

| 页签 | 用途 |
|---|---|
| 方案生成器 | 填区域/平台/模块/现状/数据/目标/约束 → 「生成输入块」可直接贴给 Agent；「生成完整指令」会连同 `SKILL.md` 与模块子提示词一起打包 |
| 规则库 · 区域 | 预览 `docs/region-rules/` 四篇 |
| 开源清单 | 预览 `awesome-list/` 六类 |
| 落地示例 | 预览 `examples/` 四份 |
| 子提示词 | 预览 `prompts/` 七个，可单独复制 |
| 历史 | 每次调模型的输入输出留档 |
| 设置 | 填 OpenAI 兼容接口的 base_url / 模型 / Key；不填也能用复制功能 |
| 自检 | 检查主技能、四区域规则、六份清单、四份示例、七个子提示词是否齐全 |

两点边界：配置与历史只写在本机 `%APPDATA%\EcomAutoOps\`，不入库不上传；面板只负责拼输入、查文档、调模型，不会碰任何店铺后台。调云端模型时 `SKILL.md` 会作为 system 内容发出，所以**别把订单数据、客户信息、自己的 Key 填进「数据」框**。

完整说明见 `docs/desktop-app.md`。

---

## 仓库结构

```
├── SKILL.md                  # 主技能：等级判定、六模块、五维选型、三套模板
├── README.md
├── LICENSE                   # MIT
├── CHANGELOG.md
├── CONTRIBUTING.md           # 提交规范：事实要能追溯、数字带口径
├── run_console.bat           # 双击启动桌面面板
├── app/
│   └── ecom_console.py       # 本地控制面板：拼输入、翻规则、可选调模型
├── docs/
│   ├── desktop-app.md        # 面板的启动、页签、模型接入与边界
│   ├── usage-guide.md        # 使用指南与提问模板
│   ├── open-source-compliance.md   # 协议商用指引（AGPL / fair-code / 无 LICENSE）
│   ├── region-rules/         # 四区域规则速查
│   │   ├── europe.md
│   │   ├── russia.md
│   │   ├── japan-korea.md
│   │   └── southeast-asia.md
│   └── release-notes/v1.0.0.md
├── awesome-list/             # 已验证开源清单（6 类）
│   ├── platform-sdks.md
│   ├── order-fulfillment.md
│   ├── inventory-erp.md
│   ├── customer-service.md
│   ├── marketing-social.md
│   └── finance-bi.md
├── examples/                 # 四区域完整落地示例
│   ├── europe/profit-audit.md
│   ├── russia/orders-to-odoo.md
│   ├── japan-korea/coupang-inventory-sync.md
│   └── southeast-asia/shopee-cod-anomaly.md
└── prompts/                  # 七个子提示词，可单独取用
```

**默认技术栈**（同一层只选一个，避免重复建设）：工作流 n8n → ERP/库存 Odoo → 客服 Chatwoot → EDM Mautic/Listmonk → BI Metabase（实时告警用 Grafana）→ 预测 Prophet/LightGBM → 路径 OR-Tools → B 级场景 Playwright。

---

## 版本与许可

- 版本：V1.0.0（欧亚区域版），变更见 [CHANGELOG.md](CHANGELOG.md)，发布说明见 [docs/release-notes/v1.0.0.md](docs/release-notes/v1.0.0.md)
- 许可：MIT，见 [LICENSE](LICENSE)。文档中引用的第三方项目各自遵循其原协议
- 贡献：见 [CONTRIBUTING.md](CONTRIBUTING.md)。涉及税率与合规的改动，需附官方链接作为依据

> 税率、免税额度、认证清单随政策变动，文档中的数值均标注「以官方最新规则为准」，对外引用前请复核。
