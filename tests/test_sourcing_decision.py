"""选品决策流水线单测。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from opsboard.sourcing.decision import CostModel, best_pack, check_evidence, decide


def base(**kw):
    f = {
        "item_id": "1", "title": "测试面膜", "price_min": 0.2, "weight_kg": 0.03,
        "moq": "1", "quality_rate": 99.9, "pickup_48h_rate": 95.0,
        "repurchase_rate": 55.0, "shop_years": 8, "sku_count": 5,
        "sales_count": 10000, "pack_weight_g": None, "restricted": False,
    }
    f.update(kw)
    return f


class EvidenceTest(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(check_evidence(base())[0], "complete")

    def test_missing_weight_is_insufficient(self):
        level, missing = check_evidence(base(weight_kg=None))
        self.assertEqual(level, "insufficient")
        self.assertIn("单件重量", missing)

    def test_missing_supplier_is_partial(self):
        level, _ = check_evidence(base(quality_rate=None))
        self.assertEqual(level, "partial")


class PackTest(unittest.TestCase):
    def test_single_unit_never_works(self):
        # 单片 0.2 元、30g，国际运费约 14 元；只允许 1 件/包时必然算不过来
        plan, reasons = best_pack({"price_min": 0.2, "weight_kg": 0.03},
                                  CostModel(pack_options=(1,)))
        self.assertIsNone(plan)
        self.assertTrue(reasons)

    def test_bulk_makes_it_work(self):
        c = CostModel(default_retail_unit_cny=8.0)
        plan, _ = best_pack({"price_min": 0.2, "weight_kg": 0.03}, c)
        self.assertIsNotNone(plan)
        self.assertGreater(plan.pack_qty, 1)
        self.assertGreater(plan.net_rate, 0.3)

    def test_pack_respects_parcel_limit(self):
        c = CostModel(max_parcel_kg=0.5)
        plan, _ = best_pack({"price_min": 0.2, "weight_kg": 0.03}, c)
        if plan:
            self.assertLessEqual(plan.weight_kg, 0.5)

    def test_overweight_single_item_rejected(self):
        plan, reasons = best_pack({"price_min": 5, "weight_kg": 3.0}, CostModel())
        self.assertIsNone(plan)
        self.assertIn("超过单包上限", reasons[0])

    def test_landed_unit_below_retail(self):
        plan, _ = best_pack({"price_min": 0.2, "weight_kg": 0.03},
                            CostModel(default_retail_unit_cny=8.0))
        self.assertLess(plan.landed_unit_cny, plan.retail_unit_cny)
        self.assertLess(plan.break_even_unit_cny, plan.target_unit_cny)


class DecideTest(unittest.TestCase):
    def test_strong_item_grades_a(self):
        v = decide(base(sales_count=80000, pack_weight_g=200))
        self.assertEqual(v.grade, "A")
        self.assertTrue(v.passed)
        self.assertIsNotNone(v.plan)

    def test_thin_margin_is_gated(self):
        # 零售价压到 2 元，到手成本已接近或超过它
        v = decide(base(), CostModel(default_retail_unit_cny=1.5))
        self.assertFalse(v.passed)
        self.assertEqual(v.grade, "C")

    def test_partial_evidence_capped_at_b(self):
        v = decide(base(quality_rate=None, pickup_48h_rate=None, sales_count=80000,
                        pack_weight_g=200))
        self.assertEqual(v.evidence, "partial")
        self.assertNotEqual(v.grade, "A")

    def test_brand_risk_blocks(self):
        v = decide(base(brand_or_ip=True))
        self.assertFalse(v.passed)
        self.assertIn("品牌/IP 风险", v.gates)

    def test_action_is_always_present(self):
        for f in (base(), base(weight_kg=None), base(brand_or_ip=True)):
            self.assertTrue(decide(f).action)


if __name__ == "__main__":
    unittest.main()
