# -*- coding: utf-8 -*-
"""1688 选品任务编排：搜索 -> 候选 -> 详情 -> 评分 -> 落库。"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from opsboard.core import db
from opsboard.sourcing import store
from opsboard.sourcing.criteria import Candidate, UnitEconomics, evaluate
from opsboard.sourcing.ego_client import EgoClient, EgoError


CATEGORIES: dict[str, dict[str, Any]] = {
    "家居收纳": {
        "slug": "home",
        "keywords": ["折叠收纳盒", "悬挂收纳袋", "抽屉分隔盒"],
        "match": ("收纳", "折叠", "整理", "储物"),
        "target_markup": 8.0,
        "default_weight_kg": 0.3,
    },
    "宠物清洁": {
        "slug": "pet",
        "keywords": ["宠物梳毛刷", "宠物指甲剪", "宠物去毛刷"],
        "match": ("宠物", "猫", "狗", "梳", "指甲", "去毛"),
        "target_markup": 4.0,
        "default_weight_kg": 0.1,
    },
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


class SourcingService:
    def __init__(self, db_path: str, ego: EgoClient | None = None):
        self.db_path = db_path
        self._ego = ego

    def _client(self, con: sqlite3.Connection) -> EgoClient:
        if self._ego is not None:
            return self._ego
        exe = db.get_setting(con, "sourcing.ego_browser", "")
        interval = _i(con, "sourcing.min_interval", 45)
        return EgoClient(exe_path=exe, min_interval=interval)

    def _filter_cards(self, category: str, cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
        tokens = CATEGORIES.get(category, {}).get("match", ())
        if not tokens:
            return cards
        kept = []
        for card in cards:
            title = str(card.get("title", ""))
            if any(token in title for token in tokens):
                kept.append(card)
        return kept

    def _score(self, con: sqlite3.Connection, category: str, keyword: str,
               card: dict[str, Any], detail: dict[str, Any], run_id: int) -> dict[str, Any]:
        fx = _f(con, "sourcing.fx_cny_rub", 12.35)
        cat_cfg = CATEGORIES.get(category, {})
        slug = str(cat_cfg.get("slug", "home"))
        markup = _f(con, f"sourcing.target_markup_{slug}", float(cat_cfg.get("target_markup", 4.0)))
        intl_per_kg = _f(con, "sourcing.intl_rub_per_kg", 800)
        intl_fixed = _f(con, "sourcing.intl_fixed_rub", 150)
        default_weight = _f(con, f"sourcing.default_weight_{slug}", float(cat_cfg.get("default_weight_kg", 0.2)))
        commission = _f(con, "finance.commission", 0.15)
        return_rate = _f(con, "sourcing.return_rate", 0.02)
        ad_rate = _f(con, "sourcing.ad_rate", 0.05)
        tax_rate = _f(con, "sourcing.tax_rate", 0.0)
        fixed_fee = _f(con, "sourcing.fixed_fee", 0.0)
        target_margin = _f(con, "sourcing.target_margin", 0.18)

        price_cny = _num(detail.get("price_min"), 0.0)
        if price_cny <= 0:
            price_cny = _num(card.get("purchase_price"), 0.0)
        if price_cny < 0.5:
            price_cny = 0.0
        freight_cny = _num(card.get("freight"), 0.0)
        purchase_rub = round((price_cny + freight_cny) * fx, 2) if price_cny > 0 else 0.0
        target_price = round(max(purchase_rub * markup, purchase_rub + 1), 2)

        actual_weight = _num(detail.get("weight_kg"), 0.0) or _num(card.get("weight_kg"), 0.0)
        weight = actual_weight or default_weight
        intl = round(intl_fixed + weight * intl_per_kg, 2)

        moq = str(detail.get("moq") or "")
        tags = str(card.get("tags") or "")
        if "不支持一件代发" in str(detail.get("body_excerpt") or ""):
            one_piece: bool | None = False
        elif ("1" in moq and "起批" in moq) or ("一件代发" in tags) or ("代发" in tags):
            one_piece = True
        else:
            one_piece = None
        free_shipping = "包邮" in tags
        ship48_rate = _pct(detail.get("ship_48h_rate"))
        if ship48_rate is None and "48小时" in tags:
            ship48_rate = 0.95
        ship_48h = None if ship48_rate is None else ship48_rate >= 0.95
        title = str(card.get("title") or detail.get("title") or "")
        restricted = any(word in title for word in RESTRICTED_WORDS)
        repurchase = detail.get("repurchase_rate") or card.get("repurchase_rate")
        if repurchase is not None and float(repurchase) > 1:
            repurchase = round(float(repurchase) / 100.0, 4)

        candidate = Candidate(
            item_id=str(card.get("item_id") or detail.get("item_id") or ""),
            title=title,
            category=category,
            purchase_price=purchase_rub,
            target_price=target_price,
            one_piece_dropship=one_piece,
            free_shipping=free_shipping,
            monthly_sales=card.get("sales_count"),
            supplier_rating=None,
            response_rate=None,
            repurchase_rate=repurchase,
            ship_48h=ship_48h,
            stock=None,
            weight_kg=actual_weight or None,
            longest_side_cm=None,
            sku_count=detail.get("sku_count"),
            brand_or_ip=False,
            restricted=restricted,
            risk_flags=(),
            quality_rate=_pct(detail.get("quality_rate")),
            fulfillment_rate=_pct(detail.get("fulfillment_rate")),
            ship_48h_rate=ship48_rate,
            shop_years=detail.get("shop_years"),
            review_score=detail.get("review_score"),
            review_count=None,
        )
        economics = UnitEconomics(
            domestic_shipping=0.0,
            international_shipping=intl,
            commission_rate=commission,
            tax_rate=tax_rate,
            return_rate=return_rate,
            ad_rate=ad_rate,
            fixed_fee=fixed_fee,
            target_margin=target_margin,
        )
        result = evaluate(candidate, economics)
        return {
            "item_id": candidate.item_id,
            "run_id": run_id,
            "category": category,
            "keyword": keyword,
            "title": candidate.title,
            "url": card.get("url") or f"https://detail.1688.com/offer/{candidate.item_id}.html",
            "image": card.get("image"),
            "purchase_price": candidate.purchase_price,
            "freight": round(freight_cny * fx, 2),
            "sales_count": candidate.monthly_sales,
            "sales_text": card.get("sales_text"),
            "repurchase_rate": candidate.repurchase_rate,
            "supplier": card.get("supplier") or detail.get("shop_name"),
            "shop_years": candidate.shop_years,
            "supplier_rating": candidate.supplier_rating,
            "quality_rate": candidate.quality_rate,
            "fulfillment_rate": candidate.fulfillment_rate,
            "ship_48h_rate": candidate.ship_48h_rate,
            "weight_kg": candidate.weight_kg,
            "moq": moq,
            "sku_count": candidate.sku_count,
            "score": result.total,
            "grade": result.grade,
            "net_margin": round(result.net_margin / candidate.target_price * 100, 2),
            "reasons": json.dumps(result.reasons, ensure_ascii=False),
            "missing": json.dumps(result.missing, ensure_ascii=False),
            "collected_at": store.now_iso(),
        }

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
            cards = self._filter_cards(category, searched.get("cards", []))
            cards = [c for c in cards
                     if not c.get("purchase_price") or _num(c.get("purchase_price"), 0.0) >= 0.5]
            cards.sort(key=lambda c: (-_num(c.get("sales_count"), 0),
                                      -_num(c.get("repurchase_rate"), 0)))
            cards = cards[:max(1, search_limit)]
            run_id = store.save_run(con, category, keyword, "running", len(cards), 0)

            detailed = 0
            rows = []
            for idx, card in enumerate(cards):
                detail: dict[str, Any] = {}
                if idx < max(0, detail_limit) and card.get("item_id"):
                    try:
                        detail = client.detail(str(card["item_id"]))
                        detailed += 1
                    except EgoError as exc:
                        detail = {"_detail_error": str(exc)}
                rows.append(self._score(con, category, keyword, card, detail, run_id))
            rows = [r for r in rows if "采购价无效" not in str(r.get("reasons", ""))]

            for row in rows:
                store.upsert_candidate(con, row)
            con.execute(
                "UPDATE sourcing_runs SET status=?, items=?, detail_items=? WHERE id=?",
                ("completed", len(rows), detailed, run_id),
            )
            con.commit()
            return {
                "run_id": run_id,
                "category": category,
                "keyword": keyword,
                "searched": len(searched.get("cards", [])),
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
