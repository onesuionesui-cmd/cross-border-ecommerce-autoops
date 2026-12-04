# -*- coding: utf-8 -*-
"""SQLite 存储层：建表、种子数据、查询辅助。

数据只落在本机 %APPDATA%\\EcomAutoOps\\ops.db。
"""

from __future__ import annotations

import datetime as dt
import os
import random
import sqlite3
from pathlib import Path

APP_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "EcomAutoOps"
DB_PATH = Path(os.environ.get("ECOM_OPS_DB") or (APP_DIR / "ops.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    sku          TEXT PRIMARY KEY,
    title        TEXT NOT NULL,
    platform     TEXT NOT NULL,
    category     TEXT,
    cost         REAL NOT NULL,
    price        REAL NOT NULL,
    stock        INTEGER NOT NULL,
    safety_stock INTEGER NOT NULL,
    lead_time    INTEGER NOT NULL,
    status       TEXT DEFAULT 'active',
    updated_at   TEXT
);

CREATE TABLE IF NOT EXISTS orders (
    order_id   TEXT PRIMARY KEY,
    platform   TEXT NOT NULL,
    sku        TEXT NOT NULL,
    qty        INTEGER NOT NULL,
    price      REAL NOT NULL,
    commission REAL NOT NULL,
    logistics  REAL NOT NULL,
    status     TEXT NOT NULL,
    region     TEXT,
    category   TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ads (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    sku         TEXT NOT NULL,
    platform    TEXT NOT NULL,
    date        TEXT NOT NULL,
    impressions INTEGER NOT NULL,
    clicks      INTEGER NOT NULL,
    spend       REAL NOT NULL,
    ad_sales    REAL NOT NULL,
    paused      INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS inventory_moves (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         TEXT NOT NULL,
    sku        TEXT NOT NULL,
    delta      INTEGER NOT NULL,
    reason     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS actions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         TEXT NOT NULL,
    rule_id    TEXT NOT NULL,
    rule_name  TEXT NOT NULL,
    sku        TEXT,
    kind       TEXT NOT NULL,
    payload    TEXT NOT NULL,
    status     TEXT NOT NULL,
    mode       TEXT NOT NULL,
    result     TEXT,
    inverse    TEXT,
    executed_at TEXT
);

CREATE TABLE IF NOT EXISTS audit (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    ts     TEXT NOT NULL,
    actor  TEXT NOT NULL,
    event  TEXT NOT NULL,
    ref    TEXT,
    detail TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS costs (
    sku          TEXT PRIMARY KEY,
    unit_cost    REAL,
    commission   REAL,
    logistics    REAL,
    note         TEXT,
    updated_at   TEXT
);

CREATE TABLE IF NOT EXISTS sourcing_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT NOT NULL,
    category    TEXT NOT NULL,
    keyword     TEXT NOT NULL,
    status      TEXT NOT NULL,
    items       INTEGER DEFAULT 0,
    detail_items INTEGER DEFAULT 0,
    error       TEXT,
    source_url  TEXT,
    pages       INTEGER DEFAULT 0,
    stop_reason TEXT
);

CREATE TABLE IF NOT EXISTS sourcing_candidates (
    item_id       TEXT PRIMARY KEY,
    run_id        INTEGER,
    category      TEXT NOT NULL,
    keyword       TEXT NOT NULL,
    title         TEXT NOT NULL,
    url           TEXT NOT NULL,
    image         TEXT,
    purchase_price REAL,
    freight       REAL,
    sales_count   INTEGER,
    sales_text    TEXT,
    repurchase_rate REAL,
    supplier      TEXT,
    shop_years    INTEGER,
    supplier_rating REAL,
    quality_rate  REAL,
    fulfillment_rate REAL,
    ship_48h_rate REAL,
    weight_kg     REAL,
    moq           TEXT,
    sku_count     INTEGER,
    score         REAL,
    grade         TEXT,
    net_margin    REAL,
    reasons       TEXT,
    missing       TEXT,
    collected_at  TEXT NOT NULL,
    pack_qty        INTEGER,
    landed_unit     REAL,
    retail_unit     REAL,
    break_even_unit REAL,
    net_rate        REAL,
    evidence        TEXT,
    action          TEXT,
    pack_weight_g   REAL,
    price_max       REAL,
    downstream_cny  REAL
);

CREATE INDEX IF NOT EXISTS idx_orders_sku ON orders(sku);
CREATE INDEX IF NOT EXISTS idx_orders_time ON orders(created_at);
CREATE INDEX IF NOT EXISTS idx_actions_status ON actions(status);
CREATE INDEX IF NOT EXISTS idx_sourcing_grade ON sourcing_candidates(grade);
CREATE INDEX IF NOT EXISTS idx_sourcing_category ON sourcing_candidates(category);
"""

DEFAULT_SETTINGS = {
    "data.mode": "demo",
    "auto.enabled": "1",
    "auto.interval": "180",
    "auto.max_per_scan": "20",
    "auto.max_price_delta": "0.15",
    "rule.R1.mode": "auto",
    "rule.R2.mode": "auto",
    "rule.R3.mode": "auto",
    "rule.R4.mode": "auto",
    "rule.R5.mode": "manual",
    "rule.R6.mode": "manual",
    "ozon.client_id": "",
    "ozon.api_key": "",
    "ozon.warehouse_id": "",
    "wb.token": "",
    "last.scan": "",
    "last.sync": "",
    "ui.geometry": "",
    "ui.refresh": "0",
    "finance.commission": "0.15",
    "finance.logistics": "0",
    "sourcing.ego_browser": "",
    "sourcing.min_interval": "45",
    "sourcing.search_limit": "50",
    "sourcing.detail_limit": "5",
    "sourcing.daily_search_limit": "12",
    "sourcing.daily_detail_limit": "8",
    "sourcing.daily_page_limit": "12",
    "sourcing.page_gap": "8",
    "sourcing.min_price_cny": "0.1",
    "sourcing.low_price_warn_cny": "0.5",
    "sourcing.fx_cny_rub": "12.35",
    "sourcing.target_markup": "4.0",
    "sourcing.target_markup_home": "8.0",
    "sourcing.target_markup_pet": "4.0",
    "sourcing.target_markup_beauty": "4.0",
    "sourcing.default_weight_home": "0.3",
    "sourcing.default_weight_pet": "0.1",
    "sourcing.default_weight_beauty": "0.1",
    "sourcing.intl_fixed_rub": "150",
    "sourcing.intl_rub_per_kg": "800",
    "sourcing.return_rate": "0.02",
    "sourcing.ad_rate": "0.05",
    "sourcing.tax_rate": "0.0",
    "sourcing.fixed_fee": "0.0",
    "sourcing.target_margin": "0.18",
    "sourcing.max_parcel_kg": "2.0",
    "sourcing.retail_unit_beauty": "8.0",
    "sourcing.retail_unit_home": "20.0",
    "sourcing.retail_unit_pet": "12.0",
    "sourcing.retail_unit_custom": "10.0",
    "sourcing.domestic_freight_cny": "2.5",
    "alert.enabled": "0",
    "alert.webhook": "",
    "alert.min_interval": "900",
    "last.alert": "",
}

TITLES = [
    ("无线蓝牙耳机 TWS Pro 降噪", "3C"),
    ("便携榨汁杯 350ml USB 充电", "小家电"),
    ("磁吸手机支架 车载", "3C配件"),
    ("加厚珊瑚绒睡衣 女", "服饰"),
    ("儿童保温杯 316 不锈钢", "母婴"),
    ("折叠收纳箱 大号", "家居"),
    ("宠物自动喂食器 4L", "宠物"),
    ("瑜伽垫 TPE 加厚", "运动"),
    ("LED 化妆镜 触控调光", "美妆"),
    ("车载吸尘器 无线", "汽车"),
    ("厨房电子秤 0.1g", "厨房"),
    ("户外露营灯 充电", "户外"),
    ("加绒保暖手套 触屏", "服饰"),
    ("桌面收纳架 木质", "家居"),
    ("电动牙刷 声波", "个护"),
    ("蓝牙音箱 防水", "3C"),
    ("猫咪逗猫棒套装", "宠物"),
    ("旅行收纳袋 6 件套", "旅行"),
    ("硅胶烘焙模具", "厨房"),
    ("可折叠电脑支架", "3C配件"),
    ("运动水壶 大容量", "运动"),
    ("婴儿爬行垫 加厚", "母婴"),
    ("男士电动剃须刀", "个护"),
    ("香薰蜡烛礼盒", "家居"),
]

REGIONS = ["莫斯科", "圣彼得堡", "新西伯利亚", "叶卡捷琳堡", "喀山", "下诺夫哥罗德", "明斯克"]


# ------------------------------------------------------------------ 连接

def connect() -> sqlite3.Connection:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(DB_PATH), timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def now() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def init_db(seed: bool = True, reset: bool = False) -> None:
    con = connect()
    con.executescript(SCHEMA)
    # 轻量迁移：老库补 category 列
    cols = [row[1] for row in con.execute("PRAGMA table_info(orders)")]
    if "category" not in cols:
        con.execute("ALTER TABLE orders ADD COLUMN category TEXT")
    # 采集运行表补“链接来源 / 页数 / 停止原因”（覆盖说明用）
    run_cols = [row[1] for row in con.execute("PRAGMA table_info(sourcing_runs)")]
    for name, ddl in (("source_url", "TEXT"), ("pages", "INTEGER DEFAULT 0"),
                      ("stop_reason", "TEXT")):
        if name not in run_cols:
            con.execute(f"ALTER TABLE sourcing_runs ADD COLUMN {name} {ddl}")
    # 候选表补“销售单元 / 到手成本 / 保本价 / 证据等级”（决策流水线）
    cand_cols = [row[1] for row in con.execute("PRAGMA table_info(sourcing_candidates)")]
    for name, ddl in (("pack_qty", "INTEGER"), ("landed_unit", "REAL"),
                      ("retail_unit", "REAL"), ("break_even_unit", "REAL"),
                      ("net_rate", "REAL"), ("evidence", "TEXT"), ("action", "TEXT"),
                      ("pack_weight_g", "REAL"), ("price_max", "REAL"),
                      ("downstream_cny", "REAL")):
        if name not in cand_cols:
            con.execute(f"ALTER TABLE sourcing_candidates ADD COLUMN {name} {ddl}")
    for key, value in DEFAULT_SETTINGS.items():
        con.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (key, value))
    if reset:
        for table in ("orders", "ads", "actions", "audit", "inventory_moves", "products", "costs"):
            con.execute(f"DELETE FROM {table}")
        con.execute("DELETE FROM settings")
        for key, value in DEFAULT_SETTINGS.items():
            con.execute("INSERT INTO settings(key, value) VALUES(?, ?)", (key, value))
    if seed and con.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
        _seed(con)
        con.execute(
            "INSERT INTO audit(ts, actor, event, ref, detail) VALUES(?,?,?,?,?)",
            (now(), "system", "init", "demo", "已载入演示数据：48 个 SKU，90 天订单"),
        )
    con.commit()
    con.close()


# ------------------------------------------------------------------ 设置

def get_setting(con: sqlite3.Connection, key: str, default: str = "") -> str:
    row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row and row["value"] is not None else default


def set_setting(con: sqlite3.Connection, key: str, value: str) -> None:
    con.execute("INSERT INTO settings(key, value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))


def get_settings(con: sqlite3.Connection) -> dict:
    return {r["key"]: r["value"] for r in con.execute("SELECT key, value FROM settings")}


def get_secret(con: sqlite3.Connection, key: str) -> str:
    """读凭证：兼容老的明文值，DPAPI 密文解不开时返回空。"""
    from opsboard.core import secure
    return secure.unprotect(get_setting(con, key, ""))


def set_secret(con: sqlite3.Connection, key: str, value: str) -> None:
    from opsboard.core import secure
    set_setting(con, key, secure.protect(value.strip()) if value.strip() else "")


# ------------------------------------------------------------------ 成本档案

def costs_map(con: sqlite3.Connection) -> dict:
    return {r["sku"]: dict(r) for r in con.execute("SELECT * FROM costs")}


def save_cost(con: sqlite3.Connection, sku: str, unit_cost: float | None,
              commission: float | None, logistics: float | None, note: str = "") -> None:
    con.execute(
        "INSERT INTO costs(sku, unit_cost, commission, logistics, note, updated_at) "
        "VALUES(?,?,?,?,?,?) ON CONFLICT(sku) DO UPDATE SET "
        "unit_cost=excluded.unit_cost, commission=excluded.commission, "
        "logistics=excluded.logistics, note=excluded.note, updated_at=excluded.updated_at",
        (sku, unit_cost, commission, logistics, note, now()))


def clear_cost(con: sqlite3.Connection, sku: str) -> None:
    con.execute("DELETE FROM costs WHERE sku=?", (sku,))


# ------------------------------------------------------------------ 种子数据

def _seed(con: sqlite3.Connection) -> None:
    rng = random.Random(20261126)
    today = dt.date.today()
    products = []
    platforms = [("OZ", "Ozon"), ("WB", "Wildberries")]

    for code, pname in platforms:
        for idx, (title, cat) in enumerate(TITLES, start=1):
            sku = f"{code}-{1000 + idx}"
            price = float(round(rng.uniform(890, 6900) / 10) * 10)
            cost = float(round(price * rng.uniform(0.26, 0.44) / 10) * 10)
            stock = rng.randint(10, 130)
            lead = rng.choice([12, 15, 18, 21, 25])
            safety = rng.choice([20, 30, 40])
            products.append([sku, title, pname, cat, cost, price, stock, safety, lead])

    by_sku = {p[0]: p for p in products}

    # 人为埋点，让规则引擎有东西可抓
    p = by_sku["OZ-1001"]                      # 高销量 + 低库存 → 断货
    p[5], p[4], p[6], p[8] = 3590.0, 1150.0, 14, 18
    p = by_sku["WB-1001"]
    p[5], p[4], p[6], p[8] = 3390.0, 1080.0, 9, 18
    p = by_sku["OZ-1007"]                      # 贴着成本卖 → 低毛利
    p[5] = float(round(p[4] * 1.09))
    p = by_sku["WB-1012"]                      # 广告烧钱
    p[5], p[4] = 2680.0, 980.0
    p = by_sku["WB-1020"]                      # 30 天零销量 + 高库存 → 滞销
    p[6] = 148
    p = by_sku["OZ-1015"]                      # 退款偏高

    con.executemany(
        "INSERT INTO products(sku,title,platform,category,cost,price,stock,"
        "safety_stock,lead_time,status,updated_at) VALUES(?,?,?,?,?,?,?,?,?,'active',?)",
        [tuple(row) + (now(),) for row in products])

    weights = {}
    for row in products:
        sku = row[0]
        base = rng.uniform(0.4, 1.6)
        if sku in ("OZ-1001", "WB-1001", "OZ-1002", "WB-1002", "OZ-1010", "WB-1010"):
            base *= 2.2
        if sku == "WB-1020":
            base = 0.0
        weights[sku] = base

    order_rows = []
    seq = 0
    for back in range(89, -1, -1):
        day = today - dt.timedelta(days=back)
        weekday = day.weekday()
        count = rng.randint(28, 42) + (5 if weekday >= 4 else 0)
        count = int(count * (1.0 + (89 - back) / 260))      # 轻微增长
        picks = rng.choices(list(weights.keys()), weights=[weights[k] for k in weights], k=count)
        for sku in picks:
            if sku == "WB-1020" and back <= 30:
                continue
            prod = by_sku[sku]
            qty = rng.choices([1, 2, 3], weights=[0.72, 0.22, 0.06])[0]
            discount = rng.choice([0.0, 0.0, 0.0, 0.05, 0.10])
            price = round(prod[5] * (1 - discount))
            commission = round(price * qty * 0.15, 2)
            logistics = float(rng.randint(180, 340))
            status = rng.choices(
                ["delivered", "shipped", "paid", "refunded", "cancelled"],
                weights=[0.915, 0.050, 0.030, 0.012, 0.003])[0]
            if sku == "OZ-1015" and rng.random() < 0.25:
                status = "refunded"
            seq += 1
            order_rows.append((
                f"{sku[:2]}-{day.strftime('%y%m%d')}-{seq:04d}", prod[2], sku, qty, price,
                commission, logistics, status, rng.choice(REGIONS), prod[3],
                f"{day.isoformat()} {rng.randint(8, 23):02d}:{rng.randint(0, 59):02d}:00",
            ))

    con.executemany(
        "INSERT INTO orders(order_id,platform,sku,qty,price,commission,logistics,"
        "status,region,category,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)", order_rows)

    # 卡单：30 小时前付款未发货
    stuck_sku = "OZ-1010"
    ts = (dt.datetime.now() - dt.timedelta(hours=30)).strftime("%Y-%m-%d %H:%M:%S")
    con.execute(
        "INSERT INTO orders(order_id,platform,sku,qty,price,commission,logistics,"
        "status,region,category,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (f"OZ-STUCK-{today.strftime('%y%m%d')}", "Ozon", stuck_sku, 2, by_sku[stuck_sku][5],
         round(by_sku[stuck_sku][5] * 2 * 0.15, 2), 260.0, "paid", "莫斯科",
         by_sku[stuck_sku][3], ts))

    # 广告：近 30 天
    ads_rows = []
    for row in products:
        sku, price = row[0], row[5]
        if sku in ("WB-1020", "WB-1012"):
            continue
        sold = sum(1 for o in order_rows if o[2] == sku and o[9][:10] >= (today - dt.timedelta(days=30)).isoformat())
        if sold < 1:
            continue
        daily_sold = sold / 30.0
        for back in range(29, -1, -1):
            day = today - dt.timedelta(days=back)
            ad_sales = round(daily_sold * price * rng.uniform(0.70, 1.20), 2)
            if ad_sales < 1:
                continue
            spend = round(ad_sales * rng.uniform(0.07, 0.20), 2)
            clicks = max(1, int(spend / rng.uniform(30, 48)))
            impressions = clicks * rng.randint(40, 80)
            ads_rows.append((sku, row[2], day.isoformat(), impressions, clicks, spend, ad_sales, 0))

    # 广告埋点：WB-1012 ACOS 明显超标
    for back in range(13, -1, -1):
        day = (today - dt.timedelta(days=back)).isoformat()
        ads_rows.append(("WB-1012", "Wildberries", day, 18000, 610, 3900.0, 5200.0, 0))

    con.executemany(
        "INSERT INTO ads(sku,platform,date,impressions,clicks,spend,ad_sales,paused) "
        "VALUES(?,?,?,?,?,?,?,?)", ads_rows)


# ------------------------------------------------------------------ 查询

def products(con: sqlite3.Connection) -> list:
    return [dict(r) for r in con.execute("SELECT * FROM products ORDER BY platform, sku")]


def product(con: sqlite3.Connection, sku: str) -> dict | None:
    row = con.execute("SELECT * FROM products WHERE sku=?", (sku,)).fetchone()
    return dict(row) if row else None


def orders(con: sqlite3.Connection, status: str = "", limit: int = 500) -> list:
    sql = "SELECT * FROM orders"
    args: list = []
    if status:
        sql += " WHERE status=?"
        args.append(status)
    sql += " ORDER BY created_at DESC LIMIT ?"
    args.append(limit)
    return [dict(r) for r in con.execute(sql, args)]


def actions(con: sqlite3.Connection, status: str = "", limit: int = 200) -> list:
    sql = "SELECT * FROM actions"
    args: list = []
    if status:
        sql += " WHERE status=?"
        args.append(status)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    return [dict(r) for r in con.execute(sql, args)]


def recent_audit(con: sqlite3.Connection, limit: int = 300) -> list:
    return [dict(r) for r in con.execute(
        "SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,))]


def add_audit(con: sqlite3.Connection, actor: str, event: str, ref: str, detail: str) -> None:
    con.execute("INSERT INTO audit(ts, actor, event, ref, detail) VALUES(?,?,?,?,?)",
                (now(), actor, event, ref, detail))
    con.commit()
