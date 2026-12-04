# OpsBoard · 本地跨境电商运营面板

一个跑在本机的桌面面板，把 Ozon / Wildberries / Yandex Market / Trendyol / Kaspi / Uzum 店铺的日常经营收进一个窗口：看数据、按规则动手、每次动手留痕且可撤销。

原生 Tkinter，不是网页，不起本地服务，不需要浏览器。数据只写本机 SQLite。

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)](opsboard/main.py)
[![No Web](https://img.shields.io/badge/UI-desktop-orange.svg)](opsboard/)

---

## 一、这个项目解决什么问题

跨境店铺做久了，问题通常不是"没有数据"，而是数据和人手对不上：

1. **后台太散**：订单在平台后台，库存在表格里，广告花费在另一个页面，利润要手工拼。
2. **靠人盯**：断货、毛利跌破线、广告 ACOS 失控、订单卡着不发货、退款率异常——全靠每天翻一遍。
3. **不敢自动**：脚本能改价改库存，但改错了没人知道，也没法退回去。

OpsBoard 的回应是：**把"看"和"动手"放进同一个本地程序，并且给动手加上护栏、审计和回滚。**

它服务的范围很明确：**你自己店铺的经营**。平台 API 只开放卖家自己的订单、商品、库存、广告数据，拿不到全平台的类目销量——所以它不是全站选品工具；它能做的是用自有订单验证需求，再把平台搜索/类目信号集中到一个页面（见 `docs/platform-sales-data.md`）。新增的 1688 选品是“货源侧筛选”，不是平台销量数据库，第一轮只做两个类目、低频采样。

---

## 二、主要功能

| 模块 | 能做什么 |
|---|---|
| **总览** | 近 30 天 GMV、毛利额、客单价、广告 ACOS、平均可售天数、风险 SKU；14 天走势与销量 Top 8 |
| **品类** | 按类目看自己店铺的 GMV、占比、订单、件数、客单价、环比；点行下钻到 SKU、平台构成、14 天走势；导出 CSV |
| **商品** | 全部 SKU 的售价、成本、佣金、物流、毛利率、库存、可售天数、30 天销量，自动打「断货风险 / 低毛利 / 滞销」标记；支持搜索与排序 |
| **1688 选品（实验）** | 复用 Ego Lite 的 1688 登录态，低频采集搜索页和少量详情页；支持粘贴类目/搜索链接按原排序翻页采集；按评分卡输出 A/B/C、净利率、供应商代理指标和淘汰原因 |
| **订单** | 最近 500 条流水，按状态筛选；平台同步回来的订单标记为「平台同步」 |
| **自动化** | 六条规则开关（自动 / 手动 / 关闭）、待办列表、单条执行、批量执行、逐条撤销 |
| **审计日志** | 谁触发、改了什么、依据是什么，全部落库；选中可看明细 |
| **设置** | 平台凭证、成本默认值、护栏、自动刷新、告警、CSV 导入、重置演示数据 |
| **成本档案** | 按 SKU 填真实成本、佣金比例、单均物流；毛利、库存货值、提价目标价按档案重算 |
| **平台** | 登记 Ozon / WB / Yandex Market / Trendyol / Kaspi / Uzum / Hepsiburada 的官方接口、自有数据、选品数据与配置状态；选中可测试连接，直接跳设置 |
| **平台同步** | Ozon、WB、Yandex Market、Trendyol、Kaspi、Uzum 六家官方 Seller API 只读拉订单，按订单号去重；未配置的平台跳过，不拿演示数据顶替 |
| **告警** | 自动执行后推摘要到飞书群机器人或通用 webhook，带节流 |
| **凭证加密** | Api-Key / Token 用 Windows DPAPI 加密存储，绑定当前账户 |
| **打包** | `build_exe.bat` 产出单文件 `dist\OpsBoard.exe`，目标机器不用装 Python |

### 六条规则

| 编号 | 规则 | 触发条件 | 动作 | 默认 |
|---|---|---|---|---|
| R1 | 断货补货 | 可售天数 < 采购周期 + 5 天 | 按 21 天安全库存补货 | 自动 |
| R2 | 毛利保卫 | 毛利率 < 10% | 提价至 18% 目标毛利，单次涨幅受护栏限制 | 自动 |
| R3 | 广告止损 | 14 天 ACOS > 25% 且花费 > 3000₽ | 暂停该 SKU 广告 | 自动 |
| R4 | 滞销清仓 | 30 天零销量且库存 > 30 | 降价 10%，不低于成本 1.15 倍 | 自动 |
| R5 | 超时催发 | 付款超 24 小时未发货（近 7 天） | 生成催发任务 | 手动 |
| R6 | 退款异常 | 退款率 > 3%，且至少 10 单、2 单退款 | 标记待查 | 手动 |

### 护栏

- 单次调价 ≤ `auto.max_price_delta`（默认 15%）
- 单次扫描最多执行 20 条，每日上限 200 条
- 顶部「暂停自动执行」一键停调度，只扫描不执行
- 每条动作执行前写入反向操作，可逐条撤销
- 没有凭证时全部标「模拟执行」，不谎报成功

---

## 三、安装方法

### 直接用程序

需要 Python 3.9+（安装时勾选 tcl/tk），**不需要任何第三方包**。

```powershell
git clone https://github.com/<your-account>/cross-border-ecommerce-autoops.git
cd cross-border-ecommerce-autoops
py -3 opsboard\main.py
```

把 `<your-account>` 换成仓库页面上的账号。

Windows 也可以双击 `run_opsboard.bat`。

### 不装 Python 的机器

在有 Python 的机器上跑一次：

```powershell
build_exe.bat
```

把 `dist\OpsBoard.exe` 拷过去双击即可。首次启动会解压到临时目录，比源码启动慢 1–2 秒。

---

## 四、使用方法

### 1. 先看演示数据

首次启动会自动建库并灌入演示数据：48 个 SKU、90 天订单、30 天广告、14 个品类。**启动后会自动跑一轮规则**，所以演示库里的库存和价格会被「模拟执行」改动。

想回到初始状态：设置页「重置演示数据」，或 `py -3 opsboard\main.py --reset`。

### 2. 接自己的店铺

设置页把「数据模式」切到**真实接口**，再填：

- **Ozon**：Client-Id、Api-Key；要改库存还必须填仓库 ID（不填会在执行时报错，不会假装成功）
- **Wildberries**：Token，只读接口可用；写操作本版未接入
- **Yandex Market**：Api-Key、Campaign ID（卖家后台的活动 ID）
- **Trendyol**：Seller ID、API Key、API Secret
- **Kaspi.kz**：X-Auth-Token
- **Uzum Market**：API Key、Shop IDs（多个用逗号分隔，如 `12345,67890`）

填完点对应平台的「测试连接」验证。凭证会用 DPAPI 加密后落库。各平台能拿到什么、拿不到什么，见 `docs/platform-sales-data.md`。

### 3. 填成本档案

商品页右上角「成本档案」，按 SKU 填成本、佣金比例（填 15 表示 15%）、单均物流。

没填的 SKU 用设置页的「默认佣金 / 默认物流」。**先把档案填准再开自动执行**，否则规则会按错误的毛利去调价。

### 4. 1688 选品（实验）

这是分支功能，不要求启用；不装 Ego Lite 也能用 OpsBoard 的其他页。

前置：

1. 安装 Ego Lite（Windows），完成首次设置。
2. 在 Ego Lite 里手动登录 1688，确认首页显示“采购车 / 我的订单 / 消息”。
3. OpsBoard 会自动找 `%ProgramFiles%\Citro Labs\ego lite\Application\0.6.4.22\ego-browser.exe`；找不到时在设置表里配 `sourcing.ego_browser`。

使用：

1. 打开“选品”页，选实验类目（家居收纳 / 宠物清洁 / 化妆品），关键词可改。
2. 点“开始采集”。后端用同一个 1688 登录态打开一个独立 Space，先搜 1 页，再对少量候选看详情。
3. 结果按 A/B/C 排序：A 进试单，B 观察补数据，C 淘汰；选中行双击可打开 1688 商品页。
4. 遇到登录过期、验证码、403，程序会停并提示人工处理，不自动绕过。

按类目链接采集（2026-12-04 新增）：

1. 在“选品”页第二行粘贴 1688 搜索/类目链接（例如按销量排序的化妆品类目），填页数（1–20）。
2. 点“按链接采集”。程序解析 `keywords`（GBK 还原）、`sortType`、`descendOrder`、`beginPage`，按原排序逐页采集，保留翻页参数不丢排序。
3. 每页间隔 8 秒，按“页”计日限额（默认 12 页/天）；命中登录页或验证页立即停止，状态记 `blocked` / `partial`。
4. 结果带覆盖说明：采了几页、停止原因（`page_limit` / `empty_page` / `blocked` …），页限不当末页。

命令行等价入口：

```bat
py -3 opsboard/main.py --sourcing-url "https://s.1688.com/selloffer/offer_search.htm?keywords=...&beginPage=1&sortType=va_sales360&descendOrder=true" --pages 2 --details 0
```

匿名验证结论：1688 商品列表来自带签名的 mtop 接口，匿名请求被 `x5sec` 滑块拦截、直连接口返回 `FAIL_SYS_ILLEGAL_ACCESS`，**不登录拿不到列表**。因此只走已登录浏览器读取，不保存 Cookie、不做签名直连。证据见 `docs/1688-entry-verification.md`。

默认安全值：搜索页最少间隔 45 秒、每天最多 12 轮；按链接采集每页间隔 8 秒、每天最多 12 页；详情页每天最多 8 个；只跑一个 Space、一个页面，不并发。评分当前按汇率 12.35、家居 8 倍/宠物 5 倍到手价、国际物流 150₽ + 800₽/kg 估算；这些来自 2026-11-29 的平台样本，仍只用于排序，不是真实利润。

选品标准、硬性门槛和实测记录见 `docs/1688-sourcing-criteria.md`；入口验证与匿名结论见 `docs/1688-entry-verification.md`；Ego Lite 接入细节见 `docs/ego-lite-1688-feasibility.md`。

### 5. 同步订单

品类页「同步平台数据」按当前区间（7 / 30 / 90 天）拉订单。没有凭证的平台会被跳过；全部未配置时会明确提示，不会拿演示数据冒充。

新平台第一次接，建议先拉 7 天，核对条数再放大。Kaspi 的订单条目要逐单再查一次，订单多时会慢一些；Yandex 按 Campaign 授权；Uzum 的 `shopIds` 必填。

### 6. 调自动化

自动化页把规则设成「自动 / 手动 / 关闭」。自动 = 扫描到就执行；手动 = 进待办等你点；关闭 = 不检测。

护栏在设置页，急停在顶部。执行错了在待办列表里选中那条点「撤销选中」。

### 7. 看审计

所有执行、撤销、导入、设置变更、告警发送都进审计表。出了问题先翻这里，不用猜。

### 8. 开告警（可选）

设置页填飞书群机器人地址或任意 webhook，勾选启用。每次自动执行推一条摘要：执行几条、哪些规则、哪些 SKU、还剩多少待办。默认 900 秒节流。

### 命令行参数

```powershell
py -3 opsboard\main.py --tab automation   # 直接打开某个页签
py -3 opsboard\main.py --reset            # 清空并重建演示数据
py -3 opsboard\main.py --selftest         # 构建界面后自动关闭，自检
```

---

## 五、输入输出示例

### 品类页导出的 CSV

```
品类,GMV,占比,订单数,件数,客单价,环比,SKU数
家居,809035.00,13.52%,165,223,4903.24,+32.00%,6
汽车,687177.00,11.48%,90,118,7635.30,+47.10%,2
3C,676057.00,11.30%,162,214,4173.19,+15.30%,4
```

### 同步结果

```
Ozon：新增 128 条，跳过 4 条
Wildberries：新增 96 条，跳过 0 条
Yandex Market：新增 37 条，跳过 2 条
Trendyol：新增 54 条，跳过 0 条
Kaspi.kz：新增 41 条，跳过 1 条
Uzum Market：新增 18 条，跳过 0 条
```

没有凭证时（只列已配置平台，未配置直接跳过）：

```
未配置任何平台凭证，已跳过同步
```

### 自动执行后的审计

```
#42  R2 毛利保卫 / OZ-1007：模拟执行，提价 3216 → 3700₽（+15.0%）
#43  R1 断货补货 / OZ-1001：模拟执行，库存 +80（原 14）
```

### 告警消息

```
OpsBoard 自动执行 11 条 · 新增待办 6
· 断货预警与自动补货 / OZ-1001：模拟执行，库存 +80（原 14）
· 毛利保卫 / OZ-1007：模拟执行，提价 3216 → 3700₽
待处理 6 条 · 2026-11-26 21:40:12
```

---

## 六、数据与安全

```
%APPDATA%\EcomAutoOps\ops.db     数据库
%APPDATA%\EcomAutoOps\config.json  提示词工作台配置（可选）
%APPDATA%\EcomAutoOps\last_error.log  崩溃日志
```

- 数据只落本机，不上传；告警只发规则名、SKU、结果，不发凭证与订单明细。
- `ozon.api_key`、`wb.token`、`yandex.api_key`、`trendyol.api_key`、`trendyol.api_secret`、`kaspi.token`、`uzum.token` 用 Windows DPAPI 加密，绑定当前 Windows 账户。数据库被拷走也解不开；换机器或换账户要重新填一次。
- 想换数据库位置：设环境变量 `ECOM_OPS_DB` 指向别的文件。

---

## 七、已知边界

- **拿不到全平台数据**：卖家 API 只给自店的订单、商品、库存、广告。品类页的占比是"你自己店铺的品类结构"，不是平台市场份额。WB 的搜索词报告、Ozon 的搜索/加购指标能补一部分需求信号，但跨店销量仍要靠 MPStats / Moneyplace 这类外部数据源；本仓库不做前台页面抓取。
- **新平台连接器未用真实凭证联调**：Yandex / Trendyol / Kaspi / Uzum 的端点、认证和字段按官方文档实现，首次接入请先用 7 天窗口核对条数；Kaspi 条目接口和 Uzum 日期单位如有差异，会在同步结果里报错而不是静默吞掉。
- **Hepsiburada 暂未接连接器**：平台页只登记接口能力，避免未经验证的实现混进同步。
- **WB 写操作未接入**：改价、改库存会明确报错并留痕。
- **多店铺未支持**：商品与动作按单店铺建模，硬加会出现"动作打到错误店铺"的风险，需要先做 SKU 命名空间与动作路由。
- **毛利口径**：总览与品类按订单上记录的实际佣金 / 物流；商品页与 R2 按当前成本档案。改过佣金后两者会不一致，这是有意的。
- **1688 选品仍是实验**：低频、少量、人工接管；不绕过验证码/登录墙，不保证账号绝对不被限制。评分里的汇率、加价倍数、国际物流是临时假设，第一轮只用于排序；实测只覆盖三个类目，不代表全类目结论。**化妆品类目页只给单片/单件价**，未折算箱规前单位经济必然为负，评分只能当“是否值得继续看”的粗筛。
- **演示数据不是真账**：佣金 15%、物流 240₽ 是生成参数，只用于演示规则。

---

## 八、附带：提示词工作台（可选）

仓库里还有一份跨境电商自动化的方案设计资料，以及一个用来拼提示词的单文件小工具。它们是**辅助**，不是这个面板的主体：

- `SKILL.md`：自动化等级判定、六模块方案、开源选型方法
- `docs/region-rules/`：欧洲 / 俄罗斯 / 日韩 / 东南亚规则速查
- `awesome-list/`：已验证开源清单
- `examples/`：四份完整落地示例
- `app/ecom_console.py`：把上面的资料组织成可复制的提示词，可选调用模型

```powershell
py -3 app\ecom_console.py
```

或双击 `run_console.bat`。不装这个工具也不影响面板使用。

---

## 仓库结构

```
├── opsboard/                 # 主体：本地运营面板
│   ├── main.py               # 入口（--reset / --tab / --selftest）
│   ├── core/                 # db / secure / analytics / sync / alerts / automation
│   ├── connectors/           # ozon / wb / yandex / trendyol / kaspi / uzum / registry
│   ├── sourcing/             # 1688 采集、评分卡、SQLite 落库（Ego Lite 适配）
│   └── ui/                   # 主窗口、成本档案窗、图表与可排序表格
├── run_opsboard.bat          # 双击启动面板
├── build_exe.bat             # 打包 dist\OpsBoard.exe
├── app/
│   └── ecom_console.py       # 可选：提示词工作台
├── run_console.bat
├── SKILL.md                  # 可选：自动化方案设计资料
├── docs/
│   ├── region-rules/         # 四区域规则速查
│   ├── platform-sales-data.md # 各平台销售/选品数据能力
│   ├── 1688-sourcing-criteria.md # 1688 选品标准与实测记录
│   ├── 1688-entry-verification.md # 1688 入口验证单（匿名/登录对照、分页、字段）
│   ├── market-calibration.md  # 汇率、平台价格与物流校准
│   ├── ego-lite-1688-feasibility.md # Ego Lite + 1688 可行性
│   ├── usage-guide.md
│   ├── desktop-app.md
│   └── open-source-compliance.md
├── awesome-list/             # 已验证开源清单
├── examples/                 # 四区域落地示例
├── prompts/                  # 子提示词
├── CHANGELOG.md
├── CONTRIBUTING.md
└── LICENSE                   # MIT
```

---

## 版本与许可

- 版本与变更见 [CHANGELOG.md](CHANGELOG.md)
- 许可：MIT，见 [LICENSE](LICENSE)。文档中引用的第三方项目各自遵循其原协议
- 税率、认证清单、平台接口随政策变动，文档中的数值以官方最新规则为准
