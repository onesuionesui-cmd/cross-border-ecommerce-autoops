"""详情页解析规则单测。

样本取自 2026-12-04 化妆品类目前两页的真实详情页文本
（只保留与解析相关的片段，避免把整页正文塞进仓库）。
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from opsboard.sourcing.detail_parser import _parse_sku_table, is_blocked, parse_detail

# 「包装信息」里只有重量一列
WEIGHT_ONLY = """包装信息
商品件重尺通过AI数据校验准确
产品规格\t重量(g)
某面膜-盒装25ml*5片\t190
某面膜-片装25ml\t30
商品详情
【平台活动下价格】
"""

# 五列：长 宽 高 体积 重量，缺失值用全角横线
FIVE_COLS = """包装信息
商品件重尺
产品规格\t长(cm)\t宽(cm)\t高(cm)\t体积(cm³)\t重量(g)
黄瓜面膜 30g\t15\t1\t15\t225\t40
蓝莓面膜 30g\t－\t－\t－\t－\t33
商品详情
"""

PRICE_RANGE = """下游售价¥9起， 利润率47%起 ¥ 0 . 20 ~ ¥ 1 . 59 1套起批
"""

PRICE_POT = """¥ 3 . 30 4罐起批 60天老客价 ¥ 3 . 00 75-1049罐
"""


class SkuTableTest(unittest.TestCase):
    def test_weight_only_table(self):
        skus = _parse_sku_table(WEIGHT_ONLY)
        self.assertEqual(len(skus), 2)
        self.assertEqual(skus[0]["weight_g"], 190)
        self.assertTrue(skus[0]["is_pack"])
        self.assertEqual(skus[0]["pieces_per_pack"], 5)
        self.assertEqual(skus[1]["weight_g"], 30)
        self.assertEqual(skus[1]["pieces_per_pack"], 1)

    def test_five_column_table_keeps_dimensions(self):
        skus = _parse_sku_table(FIVE_COLS)
        self.assertEqual(len(skus), 2)
        self.assertEqual(skus[0]["length_cm"], 15)
        self.assertEqual(skus[0]["volume_cm3"], 225)
        self.assertEqual(skus[0]["weight_g"], 40)
        # 全角横线是缺失，不是 0
        self.assertIsNone(skus[1]["length_cm"])
        self.assertEqual(skus[1]["weight_g"], 33)

    def test_table_stops_at_detail_block(self):
        text = WEIGHT_ONLY + "重量(g)\t999\n"
        skus = _parse_sku_table(text)
        self.assertEqual(len(skus), 2)

    def test_no_table_returns_empty(self):
        self.assertEqual(_parse_sku_table("包装信息\n商品详情\n"), [])


class PriceTest(unittest.TestCase):
    def test_range_price(self):
        row = parse_detail(PRICE_RANGE)
        self.assertEqual(row["price_min"], 0.20)
        self.assertEqual(row["price_max"], 1.59)
        self.assertEqual(row["downstream_price_cny"], 9.0)
        self.assertEqual(row["downstream_margin_pct"], 47.0)

    def test_price_with_uncommon_unit(self):
        row = parse_detail(PRICE_POT)
        self.assertEqual(row["price_min"], 3.30)
        self.assertEqual(row["moq"], "4")

    def test_downstream_price_not_taken_as_cost(self):
        # “下游售价¥9起”是建议零售价，不能当成拿货价
        row = parse_detail("下游售价¥9起 ¥ 0.20 ~ ¥ 1.59")
        self.assertEqual(row["price_min"], 0.20)


class WeightFallbackTest(unittest.TestCase):
    def test_weight_from_table_is_min_not_sum(self):
        row = parse_detail(WEIGHT_ONLY)
        self.assertEqual(row["weight_g"], 30)
        self.assertEqual(row["weight_max_g"], 190)
        self.assertEqual(row["weight_kg"], 0.03)

    def test_missing_weight_is_none(self):
        row = parse_detail("包装信息\n商品详情\n")
        self.assertIsNone(row["weight_g"])


class BlockedTest(unittest.TestCase):
    def test_detects_captcha(self):
        self.assertTrue(is_blocked("请拖动滑块完成验证"))

    def test_normal_page_is_not_blocked(self):
        self.assertFalse(is_blocked("商品详情 面膜 30g"))


if __name__ == "__main__":
    unittest.main()
