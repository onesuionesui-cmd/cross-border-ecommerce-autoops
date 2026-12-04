# 1688 搜索/类目入口验证单

版本：1.0　日期：2026-12-04　对应版本：OpsBoard 0.6.0（见 `CHANGELOG.md`）

这份验证单回答一个具体问题：**1688 类目链接能不能在“不登录”的情况下拿到完整商品列表？**
结论先说：**不能**。匿名只拿得到搜索页外壳，商品列表由一个带签名的 mtop 接口返回，匿名请求被风控拦下；已登录会话下可以稳定拿到每页 58 条、翻页不重复。

---

## 1. 目标与范围

| 项 | 内容 |
| --- | --- |
| 平台 / 端 | 1688 中国站 / PC 网页（`s.1688.com/selloffer/offer_search.htm`） |
| 首个入口 | 化妆品类目，按销量降序，第 1 页起 |
| 入口 URL | `https://s.1688.com/selloffer/offer_search.htm?keywords=%BB%AF%D7%B1%C6%B7&spm=1688global.home%2F2026.searchbox.0&beginPage=1&sortType=va_sales360&descendOrder=true` |
| 子项目 | 列表页（商品卡）；详情页另做，不在本单验证 |
| 字段优先级 | 必需：商品 ID、标题、价格、起批、销量、供应商；扩展：运费、标签、回头率、类目属性 |
| 采集方法 | 浏览器 DOM 读取（Ego Lite，已登录会话）；HTTP 直连仅在验证阶段使用 |

## 2. 匿名 / 登录对照（2026-12-04 实测）

| 验证项 | 匿名（无 Cookie） | 已登录（Ego Lite 会话） |
| --- | --- | --- |
| 搜索页 HTML | 200，约 25.7 KB | 200，同结构 |
| `<title>` | `搜索 - 阿里巴巴1688`（通用壳） | `化妆品_化妆品批发_化妆品供应_阿里巴巴`（真实标题） |
| 内嵌 `window.data.abResultData` | 存在，但只有 1419 字符配置（keywords / ab_params / zeus_params） | 内含真实搜索上下文 |
| 商品卡数量 | **0** | **58 / 页** |
| 翻页 | 不适用 | `beginPage` 生效，2 页 116 条、无重复 |
| 风控信号 | 第二次请求起下发 `x5secdata`（滑块验证 Cookie） | 无 |
| 数据接口 | `mtop.relationrecommend.wirelessrecommend.recommend`（`getOfferList`） | 同接口，带 `_m_h5_tk` 令牌 + `sign` |

匿名请求里 `zeus_params.pc_search_no_login_intercept` 在不同请求间为 `"0"` / `"1"` 漂移，说明“匿名是否拦截”是灰度开关，**不能作为可长期匿名的依据**；实测的 `x5secdata` 与空列表才是硬信号。

## 3. 真实数据入口

- 路径：`https://h5api.m.1688.com/h5/mtop.relationrecommend.wirelessrecommend.recommend/2.0/`
- 关键参数：`appKey=12574478`、`api=mtop.relationrecommend.WirelessRecommend.recommend`、`v=2.0`、`type=originaljson`
- 业务参数（`data` 内层）：`appId=32517`、`method=getOfferList`、`beginPage`、`pageSize=60`、`sortType`、`descendOrder`、`keywords`（注意：内层关键词是 GBK percent-encoding）
- 鉴权：需要 `_m_h5_tk` 令牌，签名 `sign = md5(token & t & appKey & data)`
- 匿名复现结果：先取令牌再带签名请求，返回 `FAIL_SYS_ILLEGAL_ACCESS::非法请求`；页面侧同时被 `x5sec` 挑战

**结论**：这条链路依赖登录 Cookie。按指南 §5，“验证码 / 签名失败属于阻断，不做破解、账号轮换或 IP 轮换”。因此本项目走“已登录浏览器 DOM 读取”，不实现 mtop 签名直连，也不保存用户 Cookie。

## 4. 分页与完整性

| 检查 | 结果 |
| --- | --- |
| 首 / 次页 | 58 条 / 58 条，ID 无重叠 |
| 排序保持 | 翻页后仍是销量降序，未跳到推荐位 |
| 每页条数 | 固定 58（服务端渲染，非无限滚动） |
| 去重 | 按 `item_id` 去重，2 页合计 116 条唯一 |
| 停止原因 | 本次为 `page_limit`（只采 2 页），**不代表末页** |
| 末页 | 未验证（页限内不追到底） |

覆盖口径：只声明“该链接 + 该排序 + 该时间点 + 已采页数内可见的结果”。`sourcing_runs.stop_reason` 会记录 `page_limit / empty_page / blocked / login_required / navigation_failed`，不把页限伪装成末页。

## 5. 字段字典（列表页）

| 字段 | 原始位置 | 类型 | 说明 / 缺失原因 |
| --- | --- | --- | --- |
| `item_id` | 卡片 `a[href*="/offer/"]` | 字符串 | 原生 ID，去重键 |
| `title` | `[class*=titleText]` | 文本 | — |
| `purchase_price` | `[class*=colDesc]` 内 `¥x.y` | 数值（元） | **单件/单片价**，不是整箱价 |
| `freight` | `colDesc` 内“运费 x 元” | 数值（元） | 无运费文案时记 0，代表“未标注”而非包邮 |
| `sales_text` | `colDescAfter`，缺失时回退卡片全文 | 文本 | 保留原文（如“已售10万+件”） |
| `sales_count` | 由 `sales_text` 换算 | 整数 | “万”级为**近似值**，不等同精确销量 |
| `tags` | `[class*=tagRow]` | 文本 | 如“退货包运费 / 7天无理由 / 先采后付” |
| `supplier` | `[class*=shopRow]` | 文本 | 公司名，非店铺 ID |
| `moq` | 卡片全文“N件起批” | 文本 | 缺失时为空 |
| `repurchase_rate` | `tagRow` 或卡片全文“回头率 x%” | 0-1 | **化妆品类目页不展示，实测 113/113 缺失** |
| `image` | 卡片 `img[src]` | URL | — |

详情页字段（品质达标率、履约率、48h 揽收、毛重、店铺年限）只在详情采集时补齐，属于扩展字段。

## 6. 实测记录（化妆品，2 页）

- 运行时间：2026-12-04 18:55（UTC-8）
- 链接：见 §1，排序 = 销量降序
- 结果：请求 2 页 → 页面返回 116 条 → 去重后 116 条 → 价格无效剔除 3 条 → 入库 113 条
- 停止原因：`page_limit`
- 任务状态：`completed`
- 明细：`sourcing_runs` + `sourcing_candidates`（本地库），样本 ID `997430245625`、`677740660058`、`597023183036`
- 证据留存（仓库外）：`%TEMP%\1688_mtop_anon.json`（匿名 mtop 响应）、`%TEMP%\1688_anon_ab.json`（匿名页 `abResultData`）、`%TEMP%\1688_mtop_api.json`（登录态接口响应）

## 7. 已知缺口

1. **计价单位**：化妆品列表页给的是单片/单件价（0.2–3 元），而国际物流按 150₽ + 800₽/kg 计，单件必然亏。要选出可做的货，必须补“箱规 / 每件数量”，再按整盒重算单位经济；目前只把低价标为风险项，不做臆测换算。
2. **回头率缺失**：化妆品类目页不展示“回头率”，评分卡相应维度只能留空（记录在 `missing`），不影响其他维度。
3. **销量近似**：“10万+”只能记近似值，销量排序在头部会大量并列，不宜据此做细排。
4. **末页未验证**：本次只采 2 页，未追到末页或时间边界；历史下界未知。
5. **详情页未纳入本单**：品质/履约/48h/重量需另测，且限频更严（≥60 秒/个）。

## 8. 复核计划

- 每次改选择器或换类目：先跑 1 页、对 3 条卡片人工比对页面数值。
- 每周固定 2 轮、每轮 ≤2 页、详情 ≤3 个；命中 `blocked` / `login_required` 立即停 24 小时并人工检查。
- 结构变化（标题或价格取不到、条数突然为 0）时，先按本单 §5 逐字段对齐，再决定是否改解析。
