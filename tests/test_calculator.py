#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工资计算器核心引擎、中文路径持久化与界面自动化测试套件。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import tax_engine as te
from storage import SchemeStore


class TestTaxEngine(unittest.TestCase):
    """核验中国个税累进税率、年终奖单独计税及五险一金封顶规则。"""

    def test_progressive_tax_brackets(self) -> None:
        self.assertEqual(te.calc_annual_progressive_tax(0), (0.0, 0))
        self.assertEqual(te.calc_annual_progressive_tax(36000), (1080.0, 3))
        self.assertEqual(te.calc_annual_progressive_tax(144000), (11880.0, 10))
        self.assertEqual(te.calc_annual_progressive_tax(300000), (43080.0, 20))
        self.assertEqual(te.calc_annual_progressive_tax(420000), (73080.0, 25))

    def test_bonus_separate_tax(self) -> None:
        # 36,000 -> 月均 3,000 -> 3% = 1,080
        self.assertEqual(te.calc_bonus_separate_tax(36000), (1080.0, 3))
        # 48,000 -> 月均 4,000 -> 10% - 210 = 4,590
        self.assertEqual(te.calc_bonus_separate_tax(48000), (4590.0, 10))

    def test_default_three_items(self) -> None:
        inp = te.SalaryInputs(base_monthly=15000, perf_monthly=3000, bonus_months=3.0)
        res = te.calc_salary(inp)
        # 15000*12 + 3000*12 + 15000*3 = 261000
        self.assertAlmostEqual(res["gross_cash"], 261000.0, places=2)
        self.assertAlmostEqual(res["actual_net_cash"], 261000.0, places=2)

    def test_overtime_formula_and_base_switch(self) -> None:
        r_base = te.calc_salary(te.SalaryInputs(base_monthly=15000, perf_monthly=3000, chk_ot=True, ot_base_mode="base", ot_days=8))
        r_both = te.calc_salary(te.SalaryInputs(base_monthly=15000, perf_monthly=3000, chk_ot=True, ot_base_mode="base_perf", ot_days=8))
        self.assertAlmostEqual(r_base["inc"]["ot"], 15000 / 21.75 * 2 * 8, places=2)
        self.assertAlmostEqual(r_both["inc"]["ot"], 18000 / 21.75 * 2 * 8, places=2)

    def test_social_and_fund_caps_and_major_illness(self) -> None:
        inp = te.SalaryInputs(
            base_monthly=35000,
            perf_monthly=0,
            chk_social=True,
            chk_fund=True,
            chk_tax=True,
            social_min_base=5025,
            social_max_base=25127,
            social_major_illness=10,
            fund_min_base=2660,
            fund_max_base=42400,
            fund_emp_rate=12,
            fund_comp_rate=12,
        )
        res = te.calc_salary(inp)
        self.assertEqual(res["social_base"], 25127.0)
        self.assertTrue(res["social_capped"])
        self.assertAlmostEqual(res["social_emp"], (25127.0 * 0.105 + 10.0) * 12, places=2)
        self.assertEqual(res["fund_base"], 35000.0)
        self.assertFalse(res["fund_capped"])
        self.assertAlmostEqual(res["actual_total_comp"] - res["actual_net_cash"], res["fund_dual"], places=2)

    def test_half_year_employment_annual_basic_deduction(self) -> None:
        # 入职半年（6 个月）：年度基本减除依法仍为 60,000，社保/公积金/租房按 6 个月扣
        inp = te.SalaryInputs(
            base_monthly=15000,
            base_months=6,
            perf_monthly=0,
            chk_bonus=False,
            chk_fund=True,
            fund_emp_rate=5,
            fund_comp_rate=5,
            chk_social=True,
            social_rate=10.5,
            social_major_illness=0,
            chk_tax=True,
            tax_special_monthly=1500,
        )
        res = te.calc_salary(inp)
        # 收入 90,000 - 基本减除 60,000 - 社保(9,450) - 公积金(4,500) - 专项(9,000) = 7,050 -> 3% = 211.5
        self.assertAlmostEqual(res["actual_tax"], 211.5, places=2)


class TestSchemeStoreChinesePath(unittest.TestCase):
    """核验含中文目录与中文方案名的保存、覆盖、删除与重载一致性。"""

    def test_crud_with_chinese_path(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            json_path = Path(td) / "中文配置目录" / "薪资方案.json"
            store = SchemeStore(json_path)
            self.assertEqual(len(store.names()), 3)

            # 新增方案
            s1 = te.SalaryInputs(base_monthly=16000, chk_fund=True, chk_tax=True)
            store.save("测试方案 · 一线标准", s1)
            self.assertIn("测试方案 · 一线标准", store.names())

            # 覆盖已有方案
            s2 = te.SalaryInputs(base_monthly=22000, chk_fund=True, chk_social=True, chk_tax=True)
            store.save("测试方案 · 一线标准", s2)
            reloaded = SchemeStore(json_path)
            loaded_item = reloaded.get("测试方案 · 一线标准")
            self.assertIsNotNone(loaded_item)
            assert loaded_item is not None
            self.assertEqual(loaded_item.base_monthly, 22000.0)
            self.assertTrue(loaded_item.chk_social)

            # 删除方案
            self.assertTrue(reloaded.delete("测试方案 · 一线标准"))
            self.assertNotIn("测试方案 · 一线标准", SchemeStore(json_path).names())


if __name__ == "__main__":
    unittest.main()
