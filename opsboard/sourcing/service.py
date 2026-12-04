# -*- coding: utf-8 -*-
"""1688 选品任务编排：搜索/类目链接 -> 候选 -> 详情 -> 评分 -> 落库。"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from opsboard.core import db
from opsboard.sourcing import store
from opsboard.sourcing.decision import CostModel, decide
from opsboard.sourcing.detail_parser import parse_detail
from opsboard.sourcing.ego_client import EgoClient, EgoError
from opsboard.sourcing.url_source import describe, parse_search_url


CATEGORIES: dict[str, dict[str, Any]] = {
    "家居收纳": {
        "slug": "home",
        "keywords": ["折叠收纳盒", "悬挂收纳袋", "抽屉分隔盒"],
        "match": ("收纳", "折叠", "整理", "储物"),
        "target_markup": 8.0,
        "default_weight_kg": 0.3,
        "retail_unit_cny": 20.0,
    },
    "宠物清洁": {
        "slug": "pet",
        "keywords": ["宠物梳毛刷", "宠物指甲剪", "宠物去毛刷"],
        "match": ("宠物", "猫", "狗", "梳", "指甲", "去毛"),
        "target_markup": 4.0,
        "default_weight_kg": 0.1,
        "retail_unit_cny": 12.0,
    },
    "化妆品": {
        "slug": "beauty",
        "keywords": ["化妆品", "面膜", "护肤", "彩妆"],
        "match": ("化妆品", "面膜", "护肤", "彩妆", "口红", "唇釉", "眼影", "精华",
                  "乳液", "水乳", "卸妆", "防晒", "粉底", "睫毛", "美甲"),
        "target_markup": 4.0,
        "default_weight_kg": 0.1,
        "retail_unit_cny": 8.0,
        # 化妆品属于受限/认证敏感类：不直接判死，改为风险项 + 合规提示，
        # 具体是否可上架由人工核对成分、备案与 EAC 认证后决定。
        "allow_restricted": True,
        "compliance": "化妆品：出口需 EAC/成分与标签合规核验，评分只用于筛选",
    },
}

# 链接里的关键词不在已知类目时，用这套兜底参数
CUSTOM_CATEGORY: dict[str, Any] = {
    "slug": "custom",
    "keywords": [],
    "match": (),
    "target_markup": 4.0,
    "default_weight_kg": 0.2,
}

RESTRICTED_WORDS = (
    "电池", "充电", "液体", "喷雾", "食品", "零食", "化妆品", "护肤",
    "医疗器械", "药品", "刀具", "激光", "打火机", "磁铁",
)


def _f(con: sqlite3.Connection, key: str, default: float) -> float:
    try:
        return float(db.get_setting(con, key, str(default)))
    except (TypeError, ValueError):
        return default


def _i(con: sqlite3.Connection, key: str, default: int) -> int:
    try:
        return int(float(db.get_setting(con, key, str(default))))
    except (TypeError, ValueError):
        return default


def _pct(value: Any) -> float | None:
    """详情页返回 99.9 这种百分数，评分卡用 0.999。"""
    if value is None:
        return None
    try:
        return round(float(value) / 100.0, 4)
    except (TypeError, ValueError):
        return None


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def category_for_keywords(keywords: str) -> str:
    """按链接关键词猜类目；猜不到就归到“自定义类目”，参数走 CUSTOM_CATEGORY。"""
    text = keywords or ""
    best, best_hits = "", 0
    for name, cfg in CATEGORIES.items():
        hits = sum(1 for token in cfg.get("match", ()) if token in text)
        if hits > best_hits:
            best, best_hits = name, hits
    return best or "自定义类目"


def category_config(category: str) -> dict[str, Any]:
    return CATEGORIES.get(category, CUSTOM_CATEGORY)


class SourcingService:
    def __init__(self, db_path: str, ego: EgoClient | None = None):
        self.db_path = db_path
        self._ego = ego

    def _client(self, con: sqlite3.Connection) -> EgoClient:
        if self._ego is not None:
            return self._ego
        exe = db.get_setting(con, "sourcing.ego_browser", "")
        interval = _i(con, "sourcing.min_interval", 45)
        gap = _i(con, "sourcing.page_gap", 8)
        return EgoClient(exe_path=exe, min_interval=interval, page_gap=gap)

    def _filter_cards(self, category: str, cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
        tokens = category_config(category).get("match", ())
        if not tokens:
            return cards
        kept = []
        for card in cards:
            title = str(card.get("title", ""))
            if any(token in title for token in tokens):
                kept.append(card)
        return kept

    def _drop_invalid_price(self, con: sqlite3.Connection,
                            cards: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
        floor = _f(con, "sourcing.min_price_cny", 0.1)
        kept = [c for c in cards if _num(c.get("purchase_price"), 0.0) >= floor]
        return kept, len(cards) - len(kept)

    def _score(self, con: sqlite3.Connection, category: str, keyword: str,
               card: dict[str, Any], detail: dict[str, Any], run_id: int) -> dict[str, Any]:
        fx = _f(con, "sourcing.fx_cny_rub", 12.35)
        cat_cfg = category_config(category)
        slug = str(cat_cfg.get("slug", "custom"))

        parsed = parse_detail(str(detail.get("body") or ""))

        price_cny = parsed["price_min"] or _num(detail.get("price_min"), 0.0)
        if price_cny <= 0:
            price_cny = _num(card.get("purchase_price"), 0.0)
        if price_cny <= 0:
            raise ValueError("采购价无效")
        freight_cny = parsed["freight_cny"] or _num(card.get("freight"), 0.0)
        weight_kg = parsed["weight_kg"] or _num(detail.get("weight_kg"), 0.0) or None

        moq = str(parsed["moq"] or card.get("moq") or "")
        title = str(card.get("title") or detail.get("title") or "")
        tags = str(card.get("tags") or "")

        risk_flags: list[str] = []
        hit_restricted = any(word in title for word in RESTRICTED_WORDS)
        restricted = bool(hit_restricted and not cat_cfg.get("allow_restricted"))
        if hit_restricted:
            risk_flags.append(str(cat_cfg.get("compliance", "受限品：需人工核对资质")))

        repurchase = parsed["repurchase_rate"]
        if repurchase is None:
            repurchase = detail.get("repurchase_rate") or card.get("repurchase_rate")
        pickup = parsed["pickup_48h_rate"]
        if pickup is None:
            pickup = detail.get("ship_48h_rate")
        quality = parsed["quality_rate"]
        if quality is None:
            quality = detail.get("quality_rate")

        fields: dict[str, Any] = {
            "item_id": str(card.get("item_id") or detail.get("item_id") or ""),
            "title": title,
            "price_min": price_cny,
            "price_max": parsed["price_max"],
            "weight_kg": weight_kg,
            "moq": moq,
            "freight_cny": freight_cny,
            "quality_rate": quality,
            "pickup_48h_rate": pickup,
            "repurchase_rate": repurchase,
            "shop_years": parsed["shop_years"] or detail.get("shop_years"),
            "sku_count": parsed["sku_count"] or detail.get("sku_count"),
            "stock_max": parsed["stock_max"],
            "sales_count": card.get("sales_count"),
            "pack_weight_g": parsed["pack_weight_g"],
            "downstream_price_cny": parsed["downstream_price_cny"],
            "goods_repurchase_pct": parsed["goods_repurchase_pct"],
            "special_cosmetics_no": parsed["special_cosmetics_no"],
            "brand_or_ip": False,
            "restricted": restricted,
        }

        cost = CostModel(
            fx_cny_rub=fx,
            intl_fixed_rub=_f(con, "sourcing.intl_fixed_rub", 150),
            intl_per_kg_rub=_f(con, "sourcing.intl_rub_per_kg", 800),
            domestic_freight_cny=_f(con, "sourcing.domestic_freight_cny", 2.5),
            commission_rate=_f(con, "finance.commission", 0.15),
            ad_rate=_f(con, "sourcing.ad_rate", 0.05),
            return_rate=_f(con, "sourcing.return_rate", 0.02),
            target_margin=_f(con, "sourcing.target_margin", 0.18),
            max_parcel_kg=_f(con, "sourcing.max_parcel_kg", 2.0),
            default_retail_unit_cny=_f(
                con, f"sourcing.retail_unit_{slug}",
                float(cat_cfg.get("retail_unit_cny", 10.0)),
            ),
        )
        verdict = decide(fields, cost)
        plan = verdict.plan

        return {
            "item_id": fields["item_id"],
            "run_id": run_id,
            "category": category,
            "keyword": keyword,
            "title": title,
            "url": card.get("url") or f"https://detail.1688.com/offer/{fields['item_id']}.html",
            "image": card.get("image"),
            "purchase_price": round((price_cny + freight_cny) * fx, 2),
            "freight": round(freight_cny * fx, 2),
            "sales_count": card.get("sales_count"),
            "sales_text": card.get("sales_text"),
            "repurchase_rate": repurchase,
            "supplier": card.get("supplier") or detail.get("shop_name"),
            "shop_years": fields["shop_years"],
            "supplier_rating": None,
            "quality_rate": quality,
            "fulfillment_rate": parsed["fulfillment_rate"],
            "ship_48h_rate": pickup,
            "weight_kg": weight_kg,
            "moq": moq,
            "sku_count": fields["sku_count"],
            "score": verdict.score,
            "grade": verdict.grade,
            "net_margin": round(plan.net_rate * 100, 2) if plan else None,
            "reasons": json.dumps(verdict.reasons, ensure_ascii=False),
            "missing": json.dumps(verdict.evidence_missing, ensure_ascii=False),
            "collected_at": store.now_iso(),
            "pack_qty": plan.pack_qty if plan else None,
            "landed_unit": plan.landed_unit_cny if plan else None,
            "retail_unit": plan.retail_unit_cny if plan else cost.default_retail_unit_cny,
            "break_even_unit": plan.break_even_unit_cny if plan else None,
            "net_rate": plan.net_rate if plan else None,
            "evidence": verdict.evidence,
            "action": verdict.action,
            "pack_weight_g": fields["pack_weight_g"],
            "price_max": parsed["price_max"],
            "downstream_cny": parsed["downstream_price_cny"],
        }

    def _run_cards(self, con: sqlite3.Connection, client: EgoClient, category: str, keyword: str,
                   cards: list[dict[str, Any]], detail_limit: int, run_id: int,
                   search_limit: int, apply_match: bool) -> tuple[list[dict[str, Any]], int]:
        if apply_match:
            cards = self._filter_cards(category, cards)
        cards, _dropped = self._drop_invalid_price(con, cards)
        cards.sort(key=lambda c: (-_num(c.get("sales_count"), 0),
                                  -_num(c.get("repurchase_rate"), 0)))
        cards = cards[:max(1, search_limit)]

        detailed = 0
        rows: list[dict[str, Any]] = []
        for idx, card in enumerate(cards):
            detail: dict[str, Any] = {}
            if idx < max(0, detail_limit) and card.get("item_id"):
                try:
                    detail = client.detail(str(card["item_id"]))
                    detailed += 1
                except EgoError as exc:
                    detail = {"_detail_error": str(exc)}
            try:
                rows.append(self._score(con, category, keyword, card, detail, run_id))
            except ValueError:
                continue
        for row in rows:
            store.upsert_candidate(con, row)
        return rows, detailed

    # ---------------------------------------------------------------- 单次搜索

    def collect(self, category: str, keyword: str = "", search_limit: int = 50,
                detail_limit: int = 5) -> dict[str, Any]:
        if category not in CATEGORIES:
            raise ValueError(f"未知类目：{category}")
        keyword = (keyword or CATEGORIES[category]["keywords"][0]).strip()
        db.init_db()
        con = db.connect()
        try:
            daily_limit = _i(con, "sourcing.daily_search_limit", 12)
            if store.count_today(con) >= daily_limit:
                raise RuntimeError(f"今天已跑 {daily_limit} 轮，达到上限；明天再跑")
            detail_cap = _i(con, "sourcing.daily_detail_limit", 8)
            detail_limit = max(0, min(detail_limit, detail_cap - store.count_details_today(con)))

            client = self._client(con)
            searched = client.search(keyword, limit=search_limit)
            cards = searched.get("cards", [])
            run_id = store.save_run(con, category, keyword, "running", len(cards), 0)
            rows, detailed = self._run_cards(con, client, category, keyword, cards,
                                             detail_limit, run_id, search_limit, apply_match=True)
            con.execute(
                "UPDATE sourcing_runs SET status=?, items=?, detail_items=? WHERE id=?",
                ("completed", len(rows), detailed, run_id),
            )
            con.commit()
            return {
                "run_id": run_id,
                "mode": "keyword",
                "category": category,
                "keyword": keyword,
                "searched": len(cards),
                "kept": len(rows),
                "detailed": detailed,
                "candidates": rows,
            }
        except Exception as exc:
            try:
                store.save_run(con, category, keyword, "failed", 0, 0, str(exc))
            except Exception:
                pass
            raise
        finally:
            con.close()

    # ------------------------------------------------------------ 按链接采集

    def collect_url(self, url: str, pages: int = 1, detail_limit: int | None = None,
                    page_gap: int | None = None, search_limit: int = 200) -> dict[str, Any]:
        """粘贴 1688 类目/搜索链接，按原排序翻页采集。

        覆盖口径：只声明“该链接、该排序、该时间点下、已采页数内可见的结果”；
        stop_reason 记录是页限还是空页/验证阻断，不把页限当末页。
        """
        entry = parse_search_url(url)
        if not entry.ok:
            raise ValueError(describe(entry))
        category = category_for_keywords(entry.keywords)

        db.init_db()
        con = db.connect()
        try:
            page_cap = _i(con, "sourcing.daily_page_limit", 12)
            used = store.count_pages_today(con)
            if used >= page_cap:
                raise RuntimeError(f"今天已采 {used}/{page_cap} 页，达到页限额；明天再跑")
            pages = max(1, min(int(pages), page_cap - used))

            detail_cap = _i(con, "sourcing.daily_detail_limit", 8)
            if detail_limit is None:
                detail_limit = _i(con, "sourcing.detail_limit", 5)
            detail_limit = max(0, min(int(detail_limit), detail_cap - store.count_details_today(con)))

            client = self._client(con)
            fetched = client.search_url(url, pages=pages,
                                        gap=page_gap if page_gap is not None else None)
            pages_done = len(fetched.get("pages", []))
            cards = fetched.get("cards", [])
            stop_reason = str(fetched.get("stop_reason") or "")

            run_id = store.save_run(con, category, entry.keywords, "running", len(cards), 0,
                                    source_url=url, pages=pages_done, stop_reason=stop_reason)
            rows, detailed = self._run_cards(con, client, category, entry.keywords, cards,
                                             detail_limit, run_id, search_limit, apply_match=False)

            status = "completed"
            if stop_reason in ("blocked", "login_required"):
                status = "partial" if rows else "blocked"
            elif stop_reason == "empty_page" and not rows:
                status = "empty"
            elif stop_reason == "navigation_failed":
                status = "partial" if rows else "failed"
            con.execute(
                "UPDATE sourcing_runs SET status=?, items=?, detail_items=? WHERE id=?",
                (status, len(rows), detailed, run_id),
            )
            con.commit()
            return {
                "run_id": run_id,
                "mode": "url",
                "status": status,
                "category": category,
                "keyword": entry.keywords,
                "source_url": url,
                "sort": entry.sort_label,
                "begin_page": entry.begin_page,
                "pages_requested": pages,
                "pages_done": pages_done,
                "page_stats": fetched.get("pages", []),
                "stop_reason": stop_reason,
                "searched": len(cards),
                "kept": len(rows),
                "detailed": detailed,
                "candidates": rows,
            }
        except Exception as exc:
            try:
                store.save_run(con, category, entry.keywords, "failed", 0, 0, str(exc),
                               source_url=url)
            except Exception:
                pass
            raise
        finally:
            con.close()
