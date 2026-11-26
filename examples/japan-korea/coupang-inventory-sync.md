# 示例：Coupang 库存与价格同步（含认证前置校验）

技术栈：Python 3.11 + PostgreSQL + Coupang WING Open API

## 一、等级判定

| 环节 | 等级 | 说明 |
|---|---|---|
| 拉取订单与库存 | A | WING Open API 正式接口，需 vendorId + 服务审批 |
| 库存/价格回写 | A | 支持批量，需做节流（平台有 QPS 限制） |
| 商品创建 | A | 但认证字段缺失会被拒审，需前置校验 |
| KC 认证申请 | C | 需韩国境内责任人或授权代理，脚本只做资质台账 |

## 二、核心设计：认证台账先行

日韩上架失败的头号原因不是文案，是**必填认证号**。先建台账，再谈自动化。

```sql
CREATE TABLE cert_registry (
  id            BIGSERIAL PRIMARY KEY,
  category      TEXT NOT NULL,      -- 品类
  cert_type     TEXT NOT NULL,      -- KC / KC자율 / RRA / MFDS
  cert_no       TEXT NOT NULL,
  holder        TEXT,               -- 证书持有人（境内代理人）
  valid_from    DATE,
  valid_to      DATE,
  doc_url       TEXT,
  status        TEXT DEFAULT 'active'
);
```

规则：

- 上架前 `SELECT` 校验：品类命中强制清单且无有效证书 → **直接拦单**，返回缺失项而不是让平台报错。
- 每日扫描 `valid_to < now() + 60d`，生成续证待办。
- 证书持有人与店铺主体不一致时，标记"代理关系待补"，进人工队列。

## 三、库存同步流程

```
平台订单 ──▶ 扣减本地可用 ──▶ 计算回写值 ──▶ 批量回写 Coupang
                                      │
                          失败 ──▶ 重试(指数退避) ──▶ 死信
```

关键参数：

| 参数 | 建议值 | 说明 |
|---|---|---|
| 同步频率 | 15 分钟 | 低于平台 QPS 上限，留余量 |
| 批量大小 | 100 SKU/批 | 过大易超时，过小浪费配额 |
| 安全库存 | 按销量波动设 3–7 天 | 韩国消费者对缺货极敏感 |
| 重试 | 3 次，2s/8s/30s | 429 时读 `Retry-After` |

## 四、价格同步的"钱"规则

价格是涉钱动作，必须设计成提案制：

```
if abs(new_price - old_price) / old_price > 5%:
    → 生成提案，人工确认
else:
    → 自动执行
```

并且：单 SKU 每日最多自动调价 1 次；全店每日自动调价 SKU 不超过 10%。防止脚本失控把利润打穿。

## 五、代码骨架

```python
async def sync_stock(client, vendor_id, items):
    for batch in chunk(items, 100):
        payload = [{
            "sellerProductId": it.seller_product_id,
            "vendorId": vendor_id,
            "quantity": max(0, it.available - it.reserved - it.safety_stock),
        } for it in batch]
        r = await client.post("/v2/products/quantity/update", json=payload)
        if r.status == 429:
            await sleep(int(r.headers.get("Retry-After", 5)))
            continue
```

## 六、日韩区域注意点

- 韩国 VAT 10%，平台代扣与自行申报要分开记；`tax_withheld` 单列。
- KC 认证号是商品必填字段，`sellerProductId` 变更后需重新提交认证信息。
- 韩语敬语与尺码（KS 码）必须本地化，直译英文详情页转化会明显下滑。
- 韩国消费者对当日/次日达预期高，缺货惩罚重，安全库存要比欧美高。

## 七、分阶段上线

1. 只读：订单 + 库存拉取，跑 1 周核对差异
2. 库存回写（单店，5% SKU 灰度）
3. 扩到全店，价格同步先只做"降价"（不自动涨价）
4. 价格提案制全量上线
5. 上架自动化接入认证台账

## 八、待核实

- [ ] WING API 当前 QPS 与批量上限（以开发者后台为准）
- [ ] 本品类 KC 是"认证"还是"自律安全确认"
- [ ] 是否需韩国境内代理人，代理关系如何举证
- [ ] 平台对"缺货率"的考核阈值与处罚规则
