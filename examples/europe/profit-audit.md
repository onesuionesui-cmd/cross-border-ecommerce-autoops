# 示例：Amazon 德国站 + Allegro 波兰站 · SKU 级真实净利核算

> 示例数据仅用于演示口径，不可作为真实经营结论。

## 一、结论先行

- **能做全自动**：订单/结算/广告三类数据拉取、SKU 级净利计算、亏损清单生成，**A 级**，可无人值守日更。
- **做不到全自动**：VAT 申报与关税归类。归类和申报是 **C 级**，只能产出"申报底稿 + 校验规则"，由税务师确认。
- **第一步做什么**：先把两平台的结算文件字段对齐成一张表，再算净利。跳过这一步，后面所有分析都不可信。

## 二、现状诊断

| 项 | 现状 | 风险 |
|---|---|---|
| 数据来源 | 德国站用 SP-API 结算报告，波兰站用 Allegro Billing 接口 | 两者费用科目命名不同，需映射 |
| 币种 | EUR / PLN | 缺汇率日期字段会失真 |
| 成本 | 采购人民币、头程美元、售价欧/兹罗提 | 三币种必须统一到本位币（建议 EUR） |
| 税 | 德国 19%，波兰 23% | 平台代扣与自行申报要分开 |

## 三、统一结算表（关键动作）

对齐后的字段（缺一项净利必错）：

```
platform, store_id, settlement_id, period_start, period_end,
order_id, sku, qty, currency,
gross_sales, commission, fulfillment_fee, storage_fee,
ad_spend, refund_amount, return_cost,
tax_withheld, tax_payable,
fx_rate, fx_rate_date, amount_local, amount_base
```

平台科目映射（示例，实施时按各自后台科目表逐条核对）：

| 统一字段 | Amazon DE | Allegro PL |
|---|---|---|
| commission | Referral Fee | Prowizja |
| fulfillment_fee | FBA Fulfillment Fee | Opłata za dostawę |
| storage_fee | Monthly Storage Fee | Opłata magazynowa |
| ad_spend | Advertising Cost | Opłaty reklamowe |
| tax_withheld | Marketplace Withheld Tax | VAT (rozliczany przez Allegro) |

## 四、净利计算

```
净利 = gross_sales
     − 采购成本(CNY→EUR，按批次加权)
     − 头程分摊(USD→EUR，按体积重)
     − 关税(按 HS，德国/波兰分别)
     − 平台佣金 + 履约费 + 仓储费
     − 广告费(按点击日归集)
     − 退款与退货损耗
     − 支付与汇损
```

进口 VAT 单列（可抵扣），不计入成本；平台已代扣税也单列。

保本售价：

```
保本售价 = 总变动成本 / (1 − 目标净利率 − 平台佣金率)
```

## 五、输出示例（Demo 数据）

| SKU | 站点 | 售价 | 净利 | 净利率 | 主因 |
|---|---|---|---|---|---|
| DE-A100 | Amazon DE | €24.90 | €2.10 | 8.4% | 头程占比高 |
| DE-B200 | Amazon DE | €39.00 | −€0.80 | −2.1% | 广告超支 + 退货率 9% |
| PL-C300 | Allegro | 129 PLN | 18 PLN | 14.0% | 正常 |
| PL-D400 | Allegro | 89 PLN | −6 PLN | −6.7% | 履约费高于预期（体积重） |

结论：DE-B200 提价至 €42 或降广告占比至 12% 以下；PL-D400 换包装降体积重，否则下架。

## 六、实施步骤

1. **只读打通**（1 天）：拉近 90 天结算与订单，存原始 JSON + 归一化表，双份留存便于复核。
2. **口径校验**（2 天）：用平台后台自带的"结算汇总"核对总额，差异 >1% 先查科目映射。
3. **净利上表**（1 天）：跑通公式，输出 SKU 级净利，人工抽查 10 个 SKU 的采购与头程成本。
4. **自动化**（1 天）：n8n 每日 06:00 拉数 → 计算 → 写 Metabase；异常（差异 >1%）发告警。
5. **税务底稿**（不自动申报）：按站点、税率、期间输出申报底稿 CSV，交税务师。

## 七、风险与合规

- 德国 19%、波兰 23%，税率以税局最新口径为准；OSS 与 IOSS 适用性需按发货方式判断。
- Omnibus 指令要求展示 30 天内最低价，提价策略不能"先涨后降"。
- 若涉及反倾销品类（陶瓷、自行车等），关税成本可能颠覆结论，先查 HS。

## 八、待确认事项

- [ ] 采购成本是否含国内运费与损耗？
- [ ] 头程按重量还是按体积重分摊？
- [ ] 广告费按点击日还是结算日归集（决定月度对比是否可比）？
- [ ] 本位币选 EUR 还是 CNY？
