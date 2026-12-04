#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
中国个人所得税、五险一金与薪酬拆解核心计算引擎。

政策依据（2026 年现行口径）：
1. 综合所得 7 级超额累进税率与全年 60,000 元基本减除费用（《中华人民共和国个人所得税法》）。
2. 全年一次性奖金单独计税优惠延续至 2027 年 12 月 31 日（财政部 税务总局公告 2023 年第 30 号）。
3. 住房公积金税前扣除遵循《财税〔2006〕10 号》：个人与单位免税比例上限均为 12%，基数不超过封顶上限。
4. 社保与公积金缴费基数上下限、大病医疗附加费及专项附加扣除均支持按所在城市政策灵活配置。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


# 通用默认参考上下限（元/月，用户可在界面按所在城市政策自由修改）
DEFAULT_SOCIAL_MIN = 5025.0
DEFAULT_SOCIAL_MAX = 25127.0
DEFAULT_FUND_MIN = 2660.0
DEFAULT_FUND_MAX = 42400.0
TAX_BASIC_DEDUCTION_ANNUAL = 60000.0  # 法定年度基本减除费用


@dataclass
class SalaryInputs:
    """工资计算器完整参数模型（包含勾选状态与计算参数）。"""

    # 勾选开关（默认仅勾选基本工资、月度绩效、年终奖）
    chk_base: bool = True
    chk_perf: bool = True
    chk_bonus: bool = True
    chk_ot: bool = False
    chk_other: bool = False
    chk_fund: bool = False
    chk_social: bool = False
    chk_tax: bool = False
    chk_living: bool = False

    # 现金收入项参数
    base_monthly: float = 15000.0                # 月基本工资（元）
    base_months: float = 12.0                    # 计薪月数（完整年为 12，入职半年可填 6）
    perf_monthly: float = 3000.0                 # 月标准绩效（元）
    perf_ratio: float = 100.0                    # 绩效实发比例（%）
    bonus_base_mode: str = "base"                # 年终奖基数口径：base / base_perf / custom
    bonus_custom_base: float = 15000.0           # 年终奖自定义基数（元）
    bonus_months: float = 3.0                    # 年终奖月数
    bonus_prorate: float = 1.0                   # 在职折算系数（0~1）

    ot_base_mode: str = "base"                   # 加班费基数口径：base / base_perf
    ot_days: float = 8.0                         # 年度休息日加班天数
    ot_multiplier: float = 2.0                   # 休息日法定加班倍率
    ot_workdays: float = 21.75                   # 法定月计薪天数

    other_monthly: float = 0.0                   # 月度现金补贴（餐补/交通补等）
    other_annual: float = 0.0                    # 年度一次性现金激励

    # 住房公积金参数
    fund_base_mode: str = "base"                 # 公积金基数口径：base / base_perf / custom
    fund_custom_base: float = 15000.0            # 公积金自定义基数（元）
    fund_emp_rate: float = 8.0                   # 个人缴存比例（%）
    fund_comp_rate: float = 8.0                  # 公司缴存比例（%）
    fund_apply_cap: bool = True                  # 是否启用基数上下限封顶保底
    fund_min_base: float = DEFAULT_FUND_MIN      # 公积金缴费基数下限（元/月）
    fund_max_base: float = DEFAULT_FUND_MAX      # 公积金缴费基数上限（元/月）

    # 个人社保参数
    social_base_mode: str = "base_perf"          # 社保基数口径：base_perf / base / custom
    social_custom_base: float = 18000.0          # 社保自定义基数（元）
    social_rate: float = 10.5                    # 个人综合比例（养老8+医疗2+失业0.5=10.5%）
    social_major_illness: float = 0.0            # 大病医疗附加费（部分城市如 10 元/月）
    social_apply_cap: bool = True                # 是否启用基数上下限封顶保底
    social_min_base: float = DEFAULT_SOCIAL_MIN  # 社保缴费基数下限（元/月）
    social_max_base: float = DEFAULT_SOCIAL_MAX  # 社保缴费基数上限（元/月）

    # 个人所得税参数
    tax_special_monthly: float = 1500.0          # 月专项附加扣除（如一二线城市租房 1,500 元/月）
    tax_bonus_mode: str = "separate"             # 年终奖计税：separate（单独） / combined（合并）

    # 生活开支参数
    living_monthly: float = 5000.0               # 月均生活与租房开支（元）
    living_annual: float = 0.0                   # 年度额外大额开支（元）

    def to_dict(self) -> dict[str, Any]:
        """序列化为可持久化 JSON 字典。"""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SalaryInputs":
        """从字典反序列化，忽略未知字段并为新增字段自动补齐默认值。"""
        valid_fields = cls.__dataclass_fields__.keys()
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)


def clamp_base(val: float, low: float, high: float, apply_cap: bool) -> tuple[float, bool]:
    """按上下限封顶保底，返回 (生效基数, 是否触发封顶或保底)。"""
    raw = max(0.0, val)
    if not apply_cap or raw == 0 or high < low:
        return raw, False
    clamped = min(max(raw, low), high)
    return clamped, abs(clamped - raw) > 1e-6


def calc_annual_progressive_tax(taxable_income: float) -> tuple[float, int]:
    """计算综合所得年度累进个税，返回 (年税额, 适用最高边际税率%)。"""
    x = max(0.0, taxable_income)
    if x <= 0:
        return 0.0, 0
    if x <= 36000:
        return x * 0.03, 3
    if x <= 144000:
        return x * 0.10 - 2520.0, 10
    if x <= 300000:
        return x * 0.20 - 16920.0, 20
    if x <= 420000:
        return x * 0.25 - 31920.0, 25
    if x <= 660000:
        return x * 0.30 - 52920.0, 30
    if x <= 960000:
        return x * 0.35 - 85920.0, 35
    return x * 0.45 - 181920.0, 45


def calc_bonus_separate_tax(bonus: float) -> tuple[float, int]:
    """计算全年一次性奖金单独计税税额，返回 (年终税额, 适用税率%)。"""
    b = max(0.0, bonus)
    if b <= 0:
        return 0.0, 0
    m = b / 12.0
    if m <= 3000:
        return b * 0.03, 3
    if m <= 12000:
        return b * 0.10 - 210.0, 10
    if m <= 25000:
        return b * 0.20 - 1410.0, 20
    if m <= 35000:
        return b * 0.25 - 2660.0, 25
    if m <= 55000:
        return b * 0.30 - 4410.0, 30
    if m <= 80000:
        return b * 0.35 - 7160.0, 35
    return b * 0.45 - 15160.0, 45


def calc_salary(inp: SalaryInputs) -> dict[str, Any]:
    """
    执行完整薪酬与税费计算，严格区分：
    - 现金工资（gross_cash）：税前现金收入总计
    - 实际工资（actual_net_cash）：扣除个税、个人社保、个人公积金后的银行卡净到手现金
    - 实际总薪酬（actual_total_comp）：实际工资 + 双边公积金账户总额
    """
    base_m = max(0.0, inp.base_monthly)
    months = max(1.0, inp.base_months)
    contrib_months = min(12.0, months)

    perf_m = max(0.0, inp.perf_monthly)
    perf_ratio = max(0.0, inp.perf_ratio) / 100.0
    perf_actual_m = perf_m * perf_ratio

    # 1. 现金收入项计算
    if inp.bonus_base_mode == "base":
        bonus_base, bonus_base_label = base_m, "基本工资"
    elif inp.bonus_base_mode == "base_perf":
        bonus_base, bonus_base_label = base_m + perf_actual_m, "基本+实发绩效"
    else:
        bonus_base, bonus_base_label = max(0.0, inp.bonus_custom_base), "自定义基数"

    ot_base = base_m if inp.ot_base_mode == "base" else (base_m + perf_actual_m)
    ot_base_label = "基本工资" if inp.ot_base_mode == "base" else "基本+绩效"
    ot_workdays = max(1.0, inp.ot_workdays)

    raw_base = base_m * months
    raw_perf = perf_actual_m * months
    raw_bonus = bonus_base * max(0.0, inp.bonus_months) * max(0.0, inp.bonus_prorate)
    raw_ot = (ot_base / ot_workdays) * max(0.0, inp.ot_multiplier) * max(0.0, inp.ot_days)
    raw_other = max(0.0, inp.other_monthly) * contrib_months + max(0.0, inp.other_annual)

    inc_base = raw_base if inp.chk_base else 0.0
    inc_perf = raw_perf if inp.chk_perf else 0.0
    inc_bonus = raw_bonus if inp.chk_bonus else 0.0
    inc_ot = raw_ot if inp.chk_ot else 0.0
    inc_other = raw_other if inp.chk_other else 0.0

    gross_cash = inc_base + inc_perf + inc_bonus + inc_ot + inc_other
    regular_monthly_gross = (
        (base_m if inp.chk_base else 0.0)
        + (perf_actual_m if inp.chk_perf else 0.0)
        + (max(0.0, inp.other_monthly) if inp.chk_other else 0.0)
    )

    # 2. 住房公积金（含上下限封顶与 12% 免税上限校验）
    if inp.fund_base_mode == "base":
        fund_raw_base = base_m
    elif inp.fund_base_mode == "base_perf":
        fund_raw_base = base_m + perf_actual_m
    else:
        fund_raw_base = max(0.0, inp.fund_custom_base)

    fund_low = max(0.0, inp.fund_min_base)
    fund_high = max(fund_low, inp.fund_max_base)
    fund_base, fund_capped = clamp_base(fund_raw_base, fund_low, fund_high, inp.fund_apply_cap)
    fund_emp_rate = max(0.0, inp.fund_emp_rate) / 100.0
    fund_comp_rate = max(0.0, inp.fund_comp_rate) / 100.0
    raw_fund_emp = fund_base * fund_emp_rate * contrib_months
    raw_fund_comp = fund_base * fund_comp_rate * contrib_months
    fund_emp = raw_fund_emp if inp.chk_fund else 0.0
    fund_comp = raw_fund_comp if inp.chk_fund else 0.0
    fund_dual = fund_emp + fund_comp

    # 财税〔2006〕10 号：免税比例上限 12%，免税基数不超过当地封顶上限
    tax_free_fund_base = min(fund_base, fund_high)
    fund_emp_tax_deduct = (tax_free_fund_base * min(fund_emp_rate, 0.12) * contrib_months) if inp.chk_fund else 0.0
    fund_comp_excess = max(0.0, fund_comp - (tax_free_fund_base * min(fund_comp_rate, 0.12) * contrib_months)) if inp.chk_fund else 0.0

    # 3. 个人社保（含上下限封顶与可选大病医疗附加费）
    if inp.social_base_mode == "base_perf":
        social_raw_base = base_m + perf_actual_m
    elif inp.social_base_mode == "base":
        social_raw_base = base_m
    else:
        social_raw_base = max(0.0, inp.social_custom_base)

    social_low = max(0.0, inp.social_min_base)
    social_high = max(social_low, inp.social_max_base)
    social_base, social_capped = clamp_base(social_raw_base, social_low, social_high, inp.social_apply_cap)
    social_rate = max(0.0, inp.social_rate) / 100.0
    major_illness_m = max(0.0, inp.social_major_illness)
    raw_social_base_fee = social_base * social_rate * contrib_months
    raw_major_illness_fee = major_illness_m * contrib_months
    raw_social_emp = raw_social_base_fee + raw_major_illness_fee

    social_emp = raw_social_emp if inp.chk_social else 0.0
    social_tax_deduct = raw_social_base_fee if inp.chk_social else 0.0

    # 4. 个人所得税（全年固定 60,000 基本减除 + 三险一金税前扣除 + 专项附加扣除）
    tax_special_total = max(0.0, inp.tax_special_monthly) * contrib_months
    pre_tax_deduct = TAX_BASIC_DEDUCTION_ANNUAL + social_tax_deduct + fund_emp_tax_deduct + tax_special_total
    taxable_gross = gross_cash + fund_comp_excess

    combined_taxable = max(0.0, taxable_gross - pre_tax_deduct)
    combined_tax, combined_rate = calc_annual_progressive_tax(combined_taxable)

    regular_taxable = max(0.0, (taxable_gross - inc_bonus) - pre_tax_deduct)
    reg_tax, reg_rate = calc_annual_progressive_tax(regular_taxable)
    bonus_tax, bonus_rate = calc_bonus_separate_tax(inc_bonus)
    separate_tax = reg_tax + bonus_tax

    use_separate = (inp.tax_bonus_mode == "separate") and (inc_bonus > 0)
    actual_tax = (separate_tax if use_separate else combined_tax) if inp.chk_tax else 0.0
    marginal_rate = reg_rate if use_separate else combined_rate
    tax_save_by_separate = combined_tax - separate_tax

    # 5. 生活开支
    raw_living = max(0.0, inp.living_monthly) * contrib_months + max(0.0, inp.living_annual)
    living_cost = raw_living if inp.chk_living else 0.0

    # 6. 汇总核心指标：严格区分现金工资与实际工资
    cash_deductions = fund_emp + social_emp + actual_tax
    actual_net_cash = gross_cash - cash_deductions
    actual_total_comp = actual_net_cash + fund_dual
    net_savings = actual_net_cash - living_cost

    regular_monthly_tax = (reg_tax / contrib_months) if (inp.chk_tax and use_separate) else (actual_tax / contrib_months)
    regular_monthly_net = (
        regular_monthly_gross
        - (fund_emp / contrib_months)
        - (social_emp / contrib_months)
        - regular_monthly_tax
    )

    # 7. 逐项公式明细
    rows: list[dict[str, Any]] = []
    if inp.chk_base:
        rows.append({
            "name": "基本工资",
            "category": "现金收入",
            "formula": f"{base_m:,.0f} × {months:g} 月",
            "monthly": inc_base / contrib_months,
            "annual": inc_base,
            "kind": "income",
        })
    if inp.chk_perf:
        rows.append({
            "name": "月度绩效",
            "category": "现金收入",
            "formula": f"{perf_m:,.0f} × {inp.perf_ratio:g}% × {months:g} 月",
            "monthly": inc_perf / contrib_months,
            "annual": inc_perf,
            "kind": "income",
        })
    if inp.chk_bonus:
        rows.append({
            "name": "年终奖",
            "category": "现金收入",
            "formula": f"{bonus_base:,.0f}({bonus_base_label}) × {inp.bonus_months:g} 月 × {inp.bonus_prorate:g}",
            "monthly": inc_bonus / contrib_months,
            "annual": inc_bonus,
            "kind": "income",
        })
    if inp.chk_ot:
        rows.append({
            "name": "休息日加班费",
            "category": "现金收入",
            "formula": f"{ot_base:,.0f}({ot_base_label}) ÷ {ot_workdays:g} × {inp.ot_multiplier:g} × {inp.ot_days:g} 天",
            "monthly": inc_ot / contrib_months,
            "annual": inc_ot,
            "kind": "income",
        })
    if inp.chk_other:
        rows.append({
            "name": "其他补贴/激励",
            "category": "现金收入",
            "formula": f"月补 {inp.other_monthly:,.0f} × {contrib_months:g} + 年激励 {inp.other_annual:,.0f}",
            "monthly": inc_other / contrib_months,
            "annual": inc_other,
            "kind": "income",
        })
    if inp.chk_fund:
        cap_tag = " [封顶]" if fund_capped else ""
        rows.append({
            "name": "个人公积金",
            "category": "实发扣缴",
            "formula": f"基数 {fund_base:,.0f}{cap_tag} × {inp.fund_emp_rate:g}% × {contrib_months:g} 月",
            "monthly": -fund_emp / contrib_months,
            "annual": -fund_emp,
            "kind": "deduct",
        })
        rows.append({
            "name": "公司公积金",
            "category": "账户福利",
            "formula": f"基数 {fund_base:,.0f}{cap_tag} × {inp.fund_comp_rate:g}% × {contrib_months:g} 月",
            "monthly": fund_comp / contrib_months,
            "annual": fund_comp,
            "kind": "benefit",
        })
    if inp.chk_social:
        cap_tag = " [封顶]" if social_capped else ""
        ill_tag = f" + 大病 {major_illness_m:g}/月" if major_illness_m > 0 else ""
        rows.append({
            "name": "个人社保",
            "category": "实发扣缴",
            "formula": f"基数 {social_base:,.0f}{cap_tag} × {inp.social_rate:g}%{ill_tag} × {contrib_months:g} 月",
            "monthly": -social_emp / contrib_months,
            "annual": -social_emp,
            "kind": "deduct",
        })
    if inp.chk_tax:
        if use_separate:
            tax_formula = f"综合税 ¥{reg_tax:,.0f} + 年终单独税 ¥{bonus_tax:,.0f}（专项 {tax_special_total:,.0f}）"
        else:
            tax_formula = f"合并应税额 ¥{combined_taxable:,.0f}（税档 {combined_rate}%，专项 {tax_special_total:,.0f}）"
        rows.append({
            "name": "个人所得税",
            "category": "实发扣缴",
            "formula": tax_formula,
            "monthly": -actual_tax / contrib_months,
            "annual": -actual_tax,
            "kind": "deduct",
        })
    if inp.chk_living:
        rows.append({
            "name": "生活租房开支",
            "category": "开支测算",
            "formula": f"月均 {inp.living_monthly:,.0f} × {contrib_months:g} + 额外 {inp.living_annual:,.0f}",
            "monthly": -living_cost / contrib_months,
            "annual": -living_cost,
            "kind": "deduct",
        })

    checked_tags = []
    for flag, label in [
        (inp.chk_base, "底薪"), (inp.chk_perf, "绩效"), (inp.chk_bonus, "年终"),
        (inp.chk_ot, "加班"), (inp.chk_other, "补贴"), (inp.chk_fund, "公积金"),
        (inp.chk_social, "社保"), (inp.chk_tax, "个税"), (inp.chk_living, "生活费"),
    ]:
        if flag:
            checked_tags.append(label)

    return {
        "raw": {
            "base": raw_base,
            "perf": raw_perf,
            "bonus": raw_bonus,
            "ot": raw_ot,
            "other": raw_other,
            "fund_dual": raw_fund_emp + raw_fund_comp,
            "social": raw_social_emp,
            "living": raw_living,
        },
        "inc": {
            "base": inc_base,
            "perf": inc_perf,
            "bonus": inc_bonus,
            "ot": inc_ot,
            "other": inc_other,
        },
        "contrib_months": contrib_months,
        "gross_cash": gross_cash,
        "regular_monthly_gross": regular_monthly_gross,
        "regular_monthly_net": regular_monthly_net,
        "fund_base": fund_base,
        "fund_capped": fund_capped,
        "fund_emp": fund_emp,
        "fund_comp": fund_comp,
        "fund_dual": fund_dual,
        "social_base": social_base,
        "social_capped": social_capped,
        "social_emp": social_emp,
        "actual_tax": actual_tax,
        "marginal_rate": marginal_rate,
        "bonus_rate": bonus_rate,
        "tax_save_by_separate": tax_save_by_separate,
        "cash_deductions": cash_deductions,
        "actual_net_cash": actual_net_cash,
        "actual_total_comp": actual_total_comp,
        "living_cost": living_cost,
        "net_savings": net_savings,
        "rows": rows,
        "checked_summary": "+".join(checked_tags) if checked_tags else "无",
        "income_count": sum([inp.chk_base, inp.chk_perf, inp.chk_bonus, inp.chk_ot, inp.chk_other]),
    }


def fmt_rmb(value: float, show_sign: bool = False) -> str:
    """格式化人民币金额（整数千分位）。"""
    n = round(value)
    abs_str = f"{abs(n):,}"
    if n < 0:
        return f"-¥{abs_str}"
    if show_sign and n > 0:
        return f"+¥{abs_str}"
    return f"¥{abs_str}"


def fmt_wan(value: float) -> str:
    """格式化为万元（保留两位小数）。"""
    return f"{value / 10000.0:.2f} 万"
