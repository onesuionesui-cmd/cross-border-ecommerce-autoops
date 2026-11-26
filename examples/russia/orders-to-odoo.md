# 示例：Wildberries + Ozon 订单同步到本地 Odoo

技术栈：Python 3.11 + PostgreSQL + Odoo 17（XML-RPC / JSON-RPC）

## 一、等级判定

| 环节 | 等级 | 说明 |
|---|---|---|
| 订单拉取 | A | 两家都有正式 Seller API，注册即有 Key |
| 订单写入 Odoo | A | Odoo 内部接口，完全可控 |
| 库存回写平台 | A | 需做预留与防超卖 |
| 状态回传（发货标记） | A | 幂等键 = 平台订单号 + 状态 |
| 诚实标识赋码 | C | 需在官方系统操作，脚本只做"缺码拦截 + 待办生成" |

结论：**订单同步可全自动**；标识与清关材料只能自动准备、人工提交。

## 二、架构

```
┌────────────┐   ┌────────────┐
│ Ozon API   │   │ WB API     │
└─────┬──────┘   └─────┬──────┘
      │  poll/15min    │
      └───────┬────────┘
              ▼
      ┌───────────────┐
      │  adapter 层    │  统一订单模型 + 签名差异隔离
      └───────┬───────┘
              ▼
      ┌───────────────┐     ┌──────────────┐
      │  幂等键表      │────▶│ 差异队列(死信)│
      └───────┬───────┘     └──────┬───────┘
              ▼                    │
      ┌───────────────┐            │
      │ Odoo sale.order│◀──────────┘ 人工重放
      └───────┬───────┘
              ▼
      ┌───────────────┐
      │ stock.reserve │──▶ 回写平台库存（预留+释放）
      └───────────────┘
```

## 三、统一订单模型

```python
@dataclass
class UnifiedOrder:
    platform: str            # ozon | wb
    platform_order_id: str
    store_id: str
    created_at: datetime     # UTC
    currency: str            # RUB
    total_local: Decimal     # 原币
    items: list[OrderItem]   # sku, qty, unit_price, discount
    buyer_region: str
    clearance_mode: str      # online | offline   ← 俄罗斯必须存
    delivery_type: str       # fbo | fbs | dbw
    raw: dict                # 原始报文，留档用
```

幂等键：`f"{platform}:{platform_order_id}:{status}"`，写入 `ir_model_data` 或自建 `x_sync_journal` 表，重复即跳过。

## 四、适配层要点（三家鉴权完全不同）

| 平台 | 鉴权 | 拉单接口 | 备注 |
|---|---|---|---|
| Ozon | Header `Client-Id` + `Api-Key` | `/v3/posting/fbs/list`、`/v2/posting/fbo/list` | FBO 与 FBS 是两套，别漏 |
| Wildberries | `Authorization: <token>`，按域分接口 | `/api/v3/orders/new`、`/api/v3/orders` | token 按权限分多个，订单与库存可能是不同 token |
| Yandex Market | `Api-Key` + `campaignId` | `/campaigns/{id}/orders` | 若后期接入 |

代码骨架（Ozon 拉单）：

```python
async def fetch_ozon_new(session, client_id, api_key, since):
    payload = {"dir": "ASC", "filter": {"since": since.isoformat()}, "limit": 500, "offset": 0}
    async with session.post(
        "https://api-seller.ozon.ru/v3/posting/fbs/list",
        headers={"Client-Id": client_id, "Api-Key": api_key},
        json=payload, timeout=aiohttp.ClientTimeout(total=30),
    ) as r:
        r.raise_for_status()
        body = await r.json()
        return body["result"]["postings"]
```

必须加的三件事：**429/5xx 指数退避**、**单次拉取上限分页**、**失败落死信表**（不要静默丢单）。

## 五、Odoo 写入

- 用 JSON-RPC `sale.order.create`，`client_order_ref` 存平台单号（唯一索引）。
- 币种用 RUB，Odoo 里维护汇率表；同时写 `x_amount_base` 便于报表。
- 订单行按 `default_code` 匹配 SKU，匹配不到进"待建品"队列，不要自动建品（会造成脏数据）。
- 写入成功后才回写平台"已接收"，避免 Odoo 失败但平台侧已确认。

## 六、库存防超卖

```
可用 = 物理库存 − 平台预留 − 安全库存
回写值 = max(0, 可用)
```

并发写多平台时对 `stock.reserve` 加行级锁（`SELECT ... FOR UPDATE`），或用 Redis 分布式锁按 SKU 粒度串行。

## 七、部署与运维

- 调度：APScheduler / cron，每 15 分钟一轮；库存回写每 30 分钟，避开平台整点高峰。
- 监控：死信表条数、连续失败次数、单轮耗时；三条任一超阈值告警。
- 密钥：`.env` + 系统密钥库，不入库、不进日志。
- 灰度：先只读同步 2 周，比对 Odoo 与平台后台订单总数与金额。

## 八、分阶段上线

1. 只读同步 + 差异报表（2 周）
2. 双写（Odoo 写 + 人工抽查，2 周）
3. 切流，关闭人工录单
4. 加库存回写（先只回 WB 一个店，跑稳再扩）

## 九、合规提示

- EAC 与诚实标识不解决会产生"能卖但不能上架"的僵局，先做前置校验字段。
- 152-FZ 要求个人信息存境内，Odoo 若部署在境外需评估；建议俄境内 VPS。
- 线上/线下清关成本分流计算，`clearance_mode` 字段必须贯穿到财务。
