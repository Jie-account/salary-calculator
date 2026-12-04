#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
工资计算器数据方案持久化模块。

设计说明：
- 本地用户方案默认保存在同目录 `data/schemes.json`（已被 .gitignore 忽略，不随仓库上传）；
- 首次启动或尚无本地方案文件时，自动写入 3 套通用脱敏示例方案；
- 所有文本读写均显式指定 UTF-8 编码，兼容 Windows 中文路径与中文方案名称。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tax_engine import SalaryInputs


def build_default_schemes() -> dict[str, SalaryInputs]:
    """构造通用脱敏示例方案集（均默认仅勾选基本工资、月度绩效与年终奖）。"""
    return {
        "示例 · 基础月薪（12k×14薪）": SalaryInputs(
            base_monthly=12000.0,
            base_months=12.0,
            perf_monthly=0.0,
            perf_ratio=100.0,
            bonus_base_mode="base",
            bonus_months=2.0,
            bonus_prorate=1.0,
            ot_days=0.0,
            fund_base_mode="base",
            fund_emp_rate=8.0,
            fund_comp_rate=8.0,
            social_base_mode="base",
            social_rate=10.5,
            tax_special_monthly=1500.0,
            tax_bonus_mode="separate",
            living_monthly=4500.0,
        ),
        "示例 · 含绩效年终（15k+3k）": SalaryInputs(
            base_monthly=15000.0,
            base_months=12.0,
            perf_monthly=3000.0,
            perf_ratio=100.0,
            bonus_base_mode="base",
            bonus_months=3.0,
            bonus_prorate=1.0,
            ot_days=8.0,
            fund_base_mode="base",
            fund_emp_rate=8.0,
            fund_comp_rate=8.0,
            social_base_mode="base_perf",
            social_rate=10.5,
            tax_special_monthly=1500.0,
            tax_bonus_mode="separate",
            living_monthly=5000.0,
        ),
        "示例 · 高薪封顶参考（30k）": SalaryInputs(
            base_monthly=30000.0,
            base_months=12.0,
            perf_monthly=0.0,
            perf_ratio=100.0,
            bonus_base_mode="base",
            bonus_months=3.0,
            bonus_prorate=1.0,
            ot_days=0.0,
            fund_base_mode="base",
            fund_emp_rate=12.0,
            fund_comp_rate=12.0,
            social_base_mode="base",
            social_rate=10.5,
            tax_special_monthly=1500.0,
            tax_bonus_mode="separate",
            living_monthly=7000.0,
        ),
    }


class SchemeStore:
    """基于 UTF-8 JSON 文件的数据方案持久化管理器。"""

    def __init__(self, file_path: Path | None = None) -> None:
        if file_path is None:
            file_path = Path(__file__).resolve().parent / "data" / "schemes.json"
        self.file_path = file_path
        self.schemes: dict[str, SalaryInputs] = {}
        self.load()

    def load(self) -> dict[str, SalaryInputs]:
        """读取本地方案；若文件不存在或内容为空，自动写入通用示例方案。"""
        if not self.file_path.exists():
            self.schemes = build_default_schemes()
            self.persist()
            return self.schemes

        try:
            raw = json.loads(self.file_path.read_text(encoding="utf-8"))
            items = raw.get("schemes", {}) if isinstance(raw, dict) else {}
            loaded: dict[str, SalaryInputs] = {}
            for name, payload in items.items():
                if isinstance(name, str) and isinstance(payload, dict):
                    loaded[name] = SalaryInputs.from_dict(payload)
            if not loaded:
                loaded = build_default_schemes()
                self.schemes = loaded
                self.persist()
            else:
                self.schemes = loaded
        except (OSError, json.JSONDecodeError):
            self.schemes = build_default_schemes()
            self.persist()
        return self.schemes

    def persist(self) -> None:
        """将当前所有方案原子写入 UTF-8 JSON 文件。"""
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        payload: dict[str, Any] = {
            "version": 1,
            "schemes": {name: inp.to_dict() for name, inp in self.schemes.items()},
        }
        tmp_path = self.file_path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_path.replace(self.file_path)

    def names(self) -> list[str]:
        """返回按保存顺序排列的方案名称列表。"""
        return list(self.schemes.keys())

    def get(self, name: str) -> SalaryInputs | None:
        """按名称获取方案深拷贝。"""
        item = self.schemes.get(name)
        return SalaryInputs.from_dict(item.to_dict()) if item is not None else None

    def save(self, name: str, inputs: SalaryInputs) -> None:
        """保存或覆盖指定名称的数据方案并落盘。"""
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("方案名称不能为空")
        self.schemes[clean_name] = SalaryInputs.from_dict(inputs.to_dict())
        self.persist()

    def delete(self, name: str) -> bool:
        """删除指定方案并落盘，返回是否删除成功。"""
        if name not in self.schemes:
            return False
        del self.schemes[name]
        self.persist()
        return True

    def reset_defaults(self) -> dict[str, SalaryInputs]:
        """补回通用示例方案（保留用户自定义的其余方案）。"""
        defaults = build_default_schemes()
        merged: dict[str, SalaryInputs] = {}
        merged.update(defaults)
        for name, inp in self.schemes.items():
            if name not in merged:
                merged[name] = inp
        self.schemes = merged
        self.persist()
        return self.schemes
