# -*- coding: utf-8 -*-
"""1688 选品评分卡的最小回归测试。"""

import unittest

from opsboard.sourcing.criteria import Candidate, UnitEconomics, estimate_margin, evaluate


def strong_econ():
    return UnitEconomics(domestic_shipping=2.0, international_shipping=8.0)


def strong_candidate(**overrides):
    data = dict(
        item_id="A1",
        title="折叠收纳盒",
        category="家居日用/收纳整理",
        purchase_price=20.0,
        target_price=100.0,
        one_piece_dropship=True,
        free_shipping=True,
        monthly_sales=3000,
        supplier_rating=4.9,
        response_rate=0.95,
        repurchase_rate=0.30,
        ship_48h=True,
        stock=500,
        weight_kg=0.4,
        longest_side_cm=25,
        sku_count=3,
    )
    data.update(overrides)
    return Candidate(**data)


class SourcingCriteriaTest(unittest.TestCase):
    def test_strong_candidate_is_a(self):
        result = evaluate(strong_candidate(), strong_econ())
        self.assertTrue(result.passed_gates)
        self.assertEqual(result.grade, "A")
        self.assertGreaterEqual(result.total, 80)
        self.assertAlmostEqual(result.net_margin, 48.0, places=2)

    def test_negative_margin_is_rejected(self):
        result = evaluate(
            strong_candidate(target_price=30.0, purchase_price=20.0),
            UnitEconomics(domestic_shipping=2, international_shipping=5),
        )
        self.assertFalse(result.passed_gates)
        self.assertEqual(result.grade, "C")
        self.assertIn("单位经济为负", result.gates)

    def test_restricted_product_is_rejected(self):
        result = evaluate(strong_candidate(restricted=True), UnitEconomics())
        self.assertEqual(result.grade, "C")
        self.assertIn("属于带电/液体/食品/化妆品等受限品", result.gates)

    def test_overweight_is_rejected(self):
        result = evaluate(strong_candidate(weight_kg=2.5), UnitEconomics())
        self.assertEqual(result.grade, "C")
        self.assertIn("重量超过 2kg", result.gates)

    def test_overlong_side_is_rejected(self):
        result = evaluate(strong_candidate(longest_side_cm=45), UnitEconomics())
        self.assertEqual(result.grade, "C")
        self.assertIn("最长边超过 40cm", result.gates)

    def test_missing_supplier_data_downgrades(self):
        result = evaluate(
            strong_candidate(
                supplier_rating=None,
                response_rate=None,
                repurchase_rate=None,
                ship_48h=None,
            ),
            UnitEconomics(),
        )
        self.assertTrue(result.passed_gates)
        self.assertEqual(result.grade, "B")
        self.assertIn("缺少供应商评分", result.missing)

    def test_margin_formula(self):
        margin = estimate_margin(strong_candidate(), strong_econ())
        self.assertAlmostEqual(margin["pre_ad_margin"], 53.0, places=2)
        self.assertAlmostEqual(margin["net_margin"], 48.0, places=2)
        self.assertAlmostEqual(margin["net_rate"], 0.48, places=4)


if __name__ == "__main__":
    unittest.main()
