# -*- coding: utf-8 -*-
"""链接解析与类目归类的离线单测（不联网）。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from opsboard.sourcing.service import category_for_keywords, category_config
from opsboard.sourcing.url_source import decode_keywords, page_url, parse_search_url

COSMETIC_URL = (
    "https://s.1688.com/selloffer/offer_search.htm"
    "?keywords=%BB%AF%D7%B1%C6%B7&spm=1688global.home%2F2026.searchbox.0"
    "&beginPage=1&sortType=va_sales360&descendOrder=true"
)


class DecodeTest(unittest.TestCase):
    def test_gbk_keywords(self):
        self.assertEqual(decode_keywords("%BB%AF%D7%B1%C6%B7"), "化妆品")

    def test_plain_keywords(self):
        self.assertEqual(decode_keywords("面膜"), "面膜")

    def test_utf8_percent_keywords(self):
        self.assertEqual(decode_keywords("%E9%9D%A2%E8%86%9C"), "面膜")


class ParseTest(unittest.TestCase):
    def test_parse_cosmetic_link(self):
        entry = parse_search_url(COSMETIC_URL)
        self.assertTrue(entry.ok, entry.problems)
        self.assertEqual(entry.keywords, "化妆品")
        self.assertEqual(entry.sort_type, "va_sales360")
        self.assertTrue(entry.descend)
        self.assertEqual(entry.begin_page, 1)
        self.assertEqual(entry.sort_label, "销量降序")

    def test_reject_other_host(self):
        entry = parse_search_url("https://detail.1688.com/offer/123.html")
        self.assertFalse(entry.ok)

    def test_reject_missing_keywords(self):
        entry = parse_search_url("https://s.1688.com/selloffer/offer_search.htm?beginPage=1")
        self.assertFalse(entry.ok)

    def test_page_url_keeps_other_params(self):
        url = page_url(COSMETIC_URL, 3)
        self.assertIn("beginPage=3", url)
        self.assertIn("sortType=va_sales360", url)
        self.assertIn("%BB%AF%D7%B1%C6%B7", url)
        self.assertEqual(parse_search_url(url).begin_page, 3)

    def test_page_url_appends_when_absent(self):
        url = page_url("https://s.1688.com/selloffer/offer_search.htm?keywords=x", 2)
        self.assertIn("beginPage=2", url)


class CategoryTest(unittest.TestCase):
    def test_cosmetic_to_beauty(self):
        self.assertEqual(category_for_keywords("化妆品"), "化妆品")
        self.assertEqual(category_for_keywords("面膜"), "化妆品")

    def test_known_category(self):
        self.assertEqual(category_for_keywords("折叠收纳盒"), "家居收纳")
        self.assertEqual(category_for_keywords("宠物梳毛刷"), "宠物清洁")

    def test_unknown_falls_back_to_custom(self):
        self.assertEqual(category_for_keywords("汽车脚垫"), "自定义类目")
        self.assertEqual(category_config("自定义类目")["slug"], "custom")

    def test_beauty_allows_restricted(self):
        self.assertTrue(category_config("化妆品").get("allow_restricted"))


if __name__ == "__main__":
    unittest.main()
