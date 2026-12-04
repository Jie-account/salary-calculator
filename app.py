#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
交互式工资计算器（Windows 原生暗色桌面客户端）
- 现代深色主题（含 Windows 深色标题栏、暗色下拉菜单与高对比排版）；
- 数据方案本地 JSON 持久化，支持加载、覆盖保存、另存为、删除与恢复示例；
- 左侧精巧定宽且全部勾选项默认折叠，仅在展开超出高度时自动启用滚动条并解锁滚轮；
- 右侧自适应列宽，清晰区分「现金工资（税前）」「实际工资（银行卡到手）」与「实际总薪酬（含双边公积金）」；
- 点击「方案对比」弹出独立横向对比窗口，支持自由勾选对比方案与统一口径校验。
"""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk
from typing import Any

# 确保同目录模块可直接导入（兼容从任意工作目录启动）
CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from storage import SchemeStore
from tax_engine import (
    DEFAULT_FUND_MAX,
    DEFAULT_FUND_MIN,
    DEFAULT_SOCIAL_MAX,
    DEFAULT_SOCIAL_MIN,
    SalaryInputs,
    calc_salary,
    fmt_rmb,
    fmt_wan,
)


# 统一暗色主题色板（Slate Dark）
THEME = {
    "bg": "#0F141B",             # 主画布底色
    "card": "#161D27",           # 卡片表面
    "sub_bg": "#1B2431",         # 折叠展开内部面板
    "input_bg": "#0D1219",       # 输入框底色
    "border": "#263244",         # 卡片与控件细边框
    "divider": "#222D3D",        # 内部弱分割线
    "fg": "#E6EDF3",             # 主文字
    "muted": "#8B98AB",          # 次级说明文字
    "dim": "#5A677A",            # 未勾选弱文字
    "btn_bg": "#212B3B",         # 普通按钮底色
    "btn_hover": "#2B384D",      # 普通按钮悬停
    "primary": "#3B82F6",        # 主强调蓝
    "primary_hover": "#2563EB",  # 主强调悬停
    "primary_soft": "#172554",   # 蓝色柔和高亮底
    "primary_fg": "#93C5FD",     # 蓝色高亮文字
    "success": "#34D399",        # 福利/正向差额绿
    "warning": "#FB923C",        # 扣缴/提示琥珀橙
    "warning_bg": "#2B1E14",     # 提示条暗橙底
    "danger_bg": "#341A1F",      # 删除按钮暗红底
    "danger_hover": "#4B222A",   # 删除按钮悬停
    "danger_fg": "#F87171",      # 删除按钮红字
    "tbl_head": "#1D2634",       # 表格表头底
    "tbl_sel": "#1E3A5F",        # 表格选中行
    "sum_bg": "#1D2736",         # 普通汇总行底
    "track_bg": "#222C3B",       # 进度条与柱图轨道底
    "charts": ["#3B82F6", "#14B8A6", "#8B5CF6", "#F59E0B", "#F43F5E", "#38BDF8"],
}

# 界面枚举映射（中文显示 <-> 内部口径值）
BONUS_MODE_TO_KEY = {"基本工资": "base", "基本+绩效": "base_perf", "自定义": "custom"}
BONUS_KEY_TO_MODE = {v: k for k, v in BONUS_MODE_TO_KEY.items()}

OT_MODE_TO_KEY = {"基本工资": "base", "基本+绩效": "base_perf"}
OT_KEY_TO_MODE = {v: k for k, v in OT_MODE_TO_KEY.items()}

FUND_MODE_TO_KEY = {"基本工资": "base", "基本+绩效": "base_perf", "自定义": "custom"}
FUND_KEY_TO_MODE = {v: k for k, v in FUND_MODE_TO_KEY.items()}

SOCIAL_MODE_TO_KEY = {"基本+绩效": "base_perf", "基本工资": "base", "自定义": "custom"}
SOCIAL_KEY_TO_MODE = {v: k for k, v in SOCIAL_MODE_TO_KEY.items()}

TAX_MODE_TO_KEY = {"单独计税": "separate", "合并计税": "combined"}
TAX_KEY_TO_MODE = {v: k for k, v in TAX_MODE_TO_KEY.items()}


def apply_windows_dark_titlebar(win: tk.Misc) -> None:
    """在 Windows 10/11 下启用深色原生标题栏。"""
    if sys.platform != "win32":
        return
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        if not hwnd:
            return
        value = ctypes.c_int(1)
        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)
            )
    except Exception:
        pass


class CollapsibleCheckItem(tk.Frame):
    """暗色精简可勾选折叠项（默认全部折叠收起）。"""

    def __init__(
        self,
        parent: tk.Widget,
        title: str,
        check_var: tk.BooleanVar,
        on_change,
        on_toggle=None,
    ) -> None:
        super().__init__(parent, bg=THEME["card"], highlightthickness=1, highlightbackground=THEME["border"])
        self.check_var = check_var
        self.on_change = on_change
        self.on_toggle = on_toggle
        self.expanded = False

        self.header = tk.Frame(self, bg=THEME["card"], padx=10, pady=7, cursor="hand2")
        self.header.pack(fill="x")

        self.chk = ttk.Checkbutton(
            self.header,
            text=title,
            variable=self.check_var,
            command=self.on_change,
            style="Item.TCheckbutton",
        )
        self.chk.pack(side="left")

        self.arrow_lbl = tk.Label(
            self.header,
            text="▸",
            font=("Microsoft YaHei UI", 9),
            fg=THEME["muted"],
            bg=THEME["btn_bg"],
            width=2,
            pady=1,
            cursor="hand2",
        )
        self.arrow_lbl.pack(side="right", padx=(6, 0))

        self.summary_lbl = tk.Label(
            self.header,
            text="",
            font=("Consolas", 9, "bold"),
            fg=THEME["fg"],
            bg=THEME["card"],
            cursor="hand2",
        )
        self.summary_lbl.pack(side="right")

        for widget in (self.header, self.summary_lbl, self.arrow_lbl):
            widget.bind("<Button-1>", lambda _e: self.toggle())

        self.divider = tk.Frame(self, bg=THEME["divider"], height=1)
        self.body = tk.Frame(self, bg=THEME["sub_bg"], padx=10, pady=8)

    def set_expanded(self, expand: bool) -> None:
        """显式设置折叠或展开状态。"""
        if self.expanded == expand:
            return
        self.expanded = expand
        if self.expanded:
            self.divider.pack(fill="x")
            self.body.pack(fill="x")
            self.arrow_lbl.configure(text="▾", bg=THEME["primary_soft"], fg=THEME["primary_fg"])
        else:
            self.divider.pack_forget()
            self.body.pack_forget()
            self.arrow_lbl.configure(text="▸", bg=THEME["btn_bg"], fg=THEME["muted"])
        if self.on_toggle:
            self.on_toggle()

    def toggle(self) -> None:
        """切换折叠状态。"""
        self.set_expanded(not self.expanded)

    def set_summary(self, text: str, active: bool) -> None:
        """刷新右侧实时小计与配色。"""
        self.summary_lbl.configure(
            text=text,
            fg=THEME["fg"] if active else THEME["dim"],
            font=("Consolas", 9, "bold" if active else "normal"),
        )


class SchemeCompareWindow(tk.Toplevel):
    """独立弹出的暗色多方案横向对比窗口。"""

    def __init__(
        self,
        parent: "SalaryCalculatorApp",
        store: SchemeStore,
        current_inputs: SalaryInputs,
        current_label: str,
    ) -> None:
        super().__init__(parent)
        self.title("方案横向对比")
        self.geometry("1040x620")
        self.minsize(840, 500)
        self.configure(bg=THEME["bg"])
        self.transient(parent)
        self.after(20, lambda: apply_windows_dark_titlebar(self))

        self.store = store
        self.current_inputs = current_inputs
        self.current_label = current_label

        self.scheme_map: dict[str, SalaryInputs] = {}
        for name in self.store.names():
            item = self.store.get(name)
            if item is not None:
                self.scheme_map[name] = item
        self.live_key = f"当前编辑中（{self.current_label}）"
        self.scheme_map[self.live_key] = SalaryInputs.from_dict(self.current_inputs.to_dict())

        self.check_vars: dict[str, tk.BooleanVar] = {}
        self.v_unify_mode = tk.StringVar(value="按各自已存勾选口径")
        self.v_base_scheme = tk.StringVar(value="")
        self.v_chart_metric = tk.StringVar(value="实际工资(到手)")
        self._last_rows: list[tuple[str, dict[str, Any]]] = []

        self._build_ui()
        self._refresh_comparison()

    def _build_ui(self) -> None:
        """构建独立对比窗口布局。"""
        top = tk.Frame(self, bg=THEME["card"], highlightthickness=1, highlightbackground=THEME["border"], padx=14, pady=10)
        top.pack(fill="x", padx=14, pady=(12, 8))

        tk.Label(top, text="对比口径", font=("Microsoft YaHei UI", 8, "bold"), fg=THEME["muted"], bg=THEME["card"]).pack(side="left")
        cb_mode = ttk.Combobox(
            top,
            textvariable=self.v_unify_mode,
            values=["按各自已存勾选口径", "统一完整税后口径（含加班+五险一金+个税）", "统一税前现金口径（底薪+绩效+年终+加班）"],
            state="readonly",
            width=36,
            style="Dark.TCombobox",
        )
        cb_mode.pack(side="left", padx=(6, 16))
        cb_mode.bind("<<ComboboxSelected>>", lambda _e: self._refresh_comparison())

        tk.Label(top, text="差额基准", font=("Microsoft YaHei UI", 8, "bold"), fg=THEME["muted"], bg=THEME["card"]).pack(side="left")
        self.cb_base = ttk.Combobox(top, textvariable=self.v_base_scheme, state="readonly", width=22, style="Dark.TCombobox")
        self.cb_base.pack(side="left", padx=(6, 16))
        self.cb_base.bind("<<ComboboxSelected>>", lambda _e: self._refresh_comparison())

        tk.Label(top, text="柱图指标", font=("Microsoft YaHei UI", 8, "bold"), fg=THEME["muted"], bg=THEME["card"]).pack(side="left")
        cb_metric = ttk.Combobox(
            top,
            textvariable=self.v_chart_metric,
            values=["实际工资(到手)", "现金工资(税前)", "实际总薪酬(含公积金)"],
            state="readonly",
            width=18,
            style="Dark.TCombobox",
        )
        cb_metric.pack(side="left", padx=(6, 0))
        cb_metric.bind("<<ComboboxSelected>>", lambda _e: self._refresh_comparison())

        sel_card = tk.Frame(self, bg=THEME["card"], highlightthickness=1, highlightbackground=THEME["border"], padx=14, pady=9)
        sel_card.pack(fill="x", padx=14, pady=(0, 8))

        tk.Label(sel_card, text="参与方案", font=("Microsoft YaHei UI", 8, "bold"), fg=THEME["muted"], bg=THEME["card"]).pack(side="left", padx=(0, 10))
        chk_wrap = tk.Frame(sel_card, bg=THEME["card"])
        chk_wrap.pack(side="left", fill="x", expand=True)

        for name in self.scheme_map:
            var = tk.BooleanVar(value=(name != self.live_key))
            self.check_vars[name] = var
            ttk.Checkbutton(
                chk_wrap,
                text=name,
                variable=var,
                command=self._refresh_comparison,
                style="Item.TCheckbutton",
            ).pack(side="left", padx=(0, 12))

        tbl_card = tk.Frame(self, bg=THEME["card"], highlightthickness=1, highlightbackground=THEME["border"])
        tbl_card.pack(fill="both", expand=True, padx=14, pady=(0, 8))
        tbl_card.rowconfigure(0, weight=1)
        tbl_card.columnconfigure(0, weight=1)

        cols = ("name", "scope", "cash", "actual", "reg_m", "fund", "total", "diff")
        self.tree = ttk.Treeview(tbl_card, columns=cols, show="headings", style="Dark.Treeview")
        for cid, text, anc in [
            ("name", "方案名称", "w"),
            ("scope", "计算口径", "w"),
            ("cash", "现金工资(税前)", "e"),
            ("actual", "实际工资(到手)", "e"),
            ("reg_m", "常规月到手", "e"),
            ("fund", "双边公积金", "e"),
            ("total", "实际总薪酬", "e"),
            ("diff", "较基准差额", "e"),
        ]:
            self.tree.heading(cid, text=text, anchor=anc)
            self.tree.column(cid, anchor=anc, stretch=False)

        self.tree.tag_configure("pos", foreground=THEME["success"])
        self.tree.tag_configure("neg", foreground=THEME["warning"])
        self.tree.bind("<Configure>", self._resize_compare_columns)

        yscroll = ttk.Scrollbar(tbl_card, orient="vertical", command=self.tree.yview, style="Dark.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=yscroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")

        chart_card = tk.Frame(self, bg=THEME["card"], highlightthickness=1, highlightbackground=THEME["border"], padx=14, pady=10)
        chart_card.pack(fill="x", padx=14, pady=(0, 12))
        self.lbl_chart_title = tk.Label(chart_card, text="可视化对比", font=("Microsoft YaHei UI", 9, "bold"), fg=THEME["fg"], bg=THEME["card"], anchor="w")
        self.lbl_chart_title.pack(fill="x", pady=(0, 6))

        self.chart_canvas = tk.Canvas(chart_card, height=150, bg=THEME["card"], highlightthickness=0)
        self.chart_canvas.pack(fill="x")
        self.chart_canvas.bind("<Configure>", lambda _e: self._draw_chart())

    def _resize_compare_columns(self, event: tk.Event) -> None:
        """按窗口宽度动态分配对比表各列宽度。"""
        tw = max(760, event.width - 4)
        ratios = {
            "name": (0.18, 130),
            "scope": (0.19, 130),
            "cash": (0.11, 95),
            "actual": (0.115, 100),
            "reg_m": (0.095, 85),
            "fund": (0.095, 85),
            "total": (0.11, 95),
            "diff": (0.105, 90),
        }
        used = 0
        cols = list(ratios.keys())
        for cid in cols[:-1]:
            r, mn = ratios[cid]
            w = max(mn, int(tw * r))
            self.tree.column(cid, width=w)
            used += w
        self.tree.column(cols[-1], width=max(90, tw - used))

    def _effective_inputs(self, raw_inp: SalaryInputs) -> SalaryInputs:
        """按顶部选择的口径构造实际测算输入。"""
        inp = SalaryInputs.from_dict(raw_inp.to_dict())
        mode = self.v_unify_mode.get()
        if mode.startswith("统一完整税后"):
            inp.chk_base = inp.chk_perf = inp.chk_bonus = inp.chk_ot = True
            inp.chk_fund = inp.chk_social = inp.chk_tax = True
            inp.chk_living = False
        elif mode.startswith("统一税前现金"):
            inp.chk_base = inp.chk_perf = inp.chk_bonus = inp.chk_ot = True
            inp.chk_fund = inp.chk_social = inp.chk_tax = inp.chk_living = False
        return inp

    def _refresh_comparison(self) -> None:
        """刷新对比表与柱图。"""
        selected = [name for name, var in self.check_vars.items() if var.get()]
        self.cb_base.configure(values=selected)
        if selected and self.v_base_scheme.get() not in selected:
            self.v_base_scheme.set(selected[0])
        elif not selected:
            self.v_base_scheme.set("")

        for iid in self.tree.get_children():
            self.tree.delete(iid)

        rows: list[tuple[str, dict[str, Any]]] = []
        for name in selected:
            rows.append((name, calc_salary(self._effective_inputs(self.scheme_map[name]))))
        self._last_rows = rows

        base_name = self.v_base_scheme.get()
        base_res = dict(rows).get(base_name) if base_name else None

        for name, res in rows:
            if base_res is None or name == base_name:
                diff_str, tag = "基准", ()
            else:
                diff_val = res["actual_total_comp"] - base_res["actual_total_comp"]
                diff_str = fmt_rmb(diff_val, show_sign=True)
                tag = ("pos",) if diff_val > 0 else (("neg",) if diff_val < 0 else ())

            self.tree.insert(
                "", "end",
                values=(
                    name, res["checked_summary"],
                    fmt_rmb(res["gross_cash"]), fmt_rmb(res["actual_net_cash"]),
                    fmt_rmb(res["regular_monthly_net"]), fmt_rmb(res["fund_dual"]),
                    fmt_rmb(res["actual_total_comp"]), diff_str,
                ),
                tags=tag,
            )
        self._draw_chart()

    def _draw_chart(self) -> None:
        """绘制暗色风格水平对比柱状图。"""
        self.chart_canvas.delete("all")
        metric_name = self.v_chart_metric.get()
        self.lbl_chart_title.configure(text=f"横向柱图对比 · {metric_name}（年度）")

        if not self._last_rows:
            self.chart_canvas.create_text(12, 24, text="请至少勾选一个方案进行对比", anchor="w", fill=THEME["muted"], font=("Microsoft YaHei UI", 9))
            return

        key_map = {
            "实际工资(到手)": "actual_net_cash",
            "现金工资(税前)": "gross_cash",
            "实际总薪酬(含公积金)": "actual_total_comp",
        }
        mkey = key_map.get(metric_name, "actual_net_cash")

        w = max(420, self.chart_canvas.winfo_width())
        max_val = max((r[mkey] for _, r in self._last_rows), default=1.0) or 1.0
        row_h = 30
        self.chart_canvas.configure(height=min(max(110, len(self._last_rows) * row_h + 14), 230))

        label_w, right_pad = 185, 145
        bar_max_w = max(80, w - label_w - right_pad)

        for idx, (name, res) in enumerate(self._last_rows):
            y = 10 + idx * row_h
            val = max(0.0, res[mkey])
            bw = bar_max_w * (val / max_val)
            color = THEME["charts"][idx % len(THEME["charts"])]

            short_name = name if len(name) <= 14 else name[:13] + "…"
            self.chart_canvas.create_text(4, y + 11, text=short_name, anchor="w", fill=THEME["fg"], font=("Microsoft YaHei UI", 8, "bold"))
            self.chart_canvas.create_rectangle(label_w, y + 4, label_w + bar_max_w, y + 19, fill=THEME["track_bg"], outline="")
            if bw > 0:
                self.chart_canvas.create_rectangle(label_w, y + 4, label_w + bw, y + 19, fill=color, outline="")
            self.chart_canvas.create_text(
                label_w + bar_max_w + 10, y + 11,
                text=f"{fmt_rmb(val)} ({fmt_wan(val)})",
                anchor="w", fill=THEME["fg"], font=("Consolas", 8, "bold"),
            )


class SalaryCalculatorApp(tk.Tk):
    """工资计算器主窗口（现代暗色主题 + 精巧左栏 + 宽敞自适应右栏）。"""

    LEFT_PANEL_WIDTH = 335  # 左侧定宽，避免挤压右侧展示空间

    def __init__(self, store: SchemeStore | None = None) -> None:
        super().__init__()
        self.title("工资计算器")
        self.geometry("1200x760")
        self.minsize(980, 620)
        self.configure(bg=THEME["bg"])
        self.after(20, lambda: apply_windows_dark_titlebar(self))

        self.store = store if store is not None else SchemeStore()
        self.sections: list[CollapsibleCheckItem] = []
        self.all_expanded = False
        self.latest_result: dict[str, Any] | None = None
        self.compare_win: SchemeCompareWindow | None = None
        self._updating = False
        self._dirty = False
        self._left_scrollable = False

        self._init_styles()
        self._init_variables()
        self._build_ui()
        self._bind_traces()

        names = self.store.names()
        if names:
            self.load_scheme(names[0])
        else:
            self.recalculate()
        self.after(50, self._update_left_scroll_state)

    def _init_styles(self) -> None:
        """配置全局暗色 ttk 与下拉弹出菜单样式。"""
        self.option_add("*TCombobox*Listbox.background", THEME["card"])
        self.option_add("*TCombobox*Listbox.foreground", THEME["fg"])
        self.option_add("*TCombobox*Listbox.selectBackground", THEME["tbl_sel"])
        self.option_add("*TCombobox*Listbox.selectForeground", THEME["fg"])
        self.option_add("*TCombobox*Listbox.font", ("Microsoft YaHei UI", 9))

        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure("Item.TCheckbutton", background=THEME["card"], foreground=THEME["fg"], font=("Microsoft YaHei UI", 9, "bold"), indicatorcolor=THEME["input_bg"], indicatorrelief="flat")
        style.map(
            "Item.TCheckbutton",
            background=[("active", THEME["card"])],
            indicatorcolor=[("selected", THEME["primary"]), ("active", THEME["btn_hover"])],
        )

        style.configure("Sub.TCheckbutton", background=THEME["sub_bg"], foreground=THEME["muted"], font=("Microsoft YaHei UI", 8), indicatorcolor=THEME["input_bg"])
        style.map(
            "Sub.TCheckbutton",
            background=[("active", THEME["sub_bg"])],
            indicatorcolor=[("selected", THEME["primary"])],
        )

        style.configure(
            "Dark.TCombobox",
            fieldbackground=THEME["input_bg"],
            background=THEME["btn_bg"],
            foreground=THEME["fg"],
            arrowcolor=THEME["muted"],
            bordercolor=THEME["border"],
            lightcolor=THEME["border"],
            darkcolor=THEME["border"],
            padding=3,
        )
        style.map(
            "Dark.TCombobox",
            fieldbackground=[("readonly", THEME["input_bg"])],
            foreground=[("readonly", THEME["fg"])],
            selectbackground=[("readonly", THEME["input_bg"])],
            selectforeground=[("readonly", THEME["fg"])],
        )

        style.configure(
            "Dark.Vertical.TScrollbar",
            background=THEME["btn_bg"],
            troughcolor=THEME["bg"],
            bordercolor=THEME["bg"],
            arrowcolor=THEME["muted"],
            relief="flat",
        )
        style.map("Dark.Vertical.TScrollbar", background=[("active", THEME["btn_hover"])])

        style.configure(
            "Dark.Treeview",
            background=THEME["card"],
            fieldbackground=THEME["card"],
            foreground=THEME["fg"],
            rowheight=30,
            font=("Microsoft YaHei UI", 9),
            borderwidth=0,
        )
        style.configure(
            "Dark.Treeview.Heading",
            background=THEME["tbl_head"],
            foreground=THEME["muted"],
            font=("Microsoft YaHei UI", 9, "bold"),
            relief="flat",
            bordercolor=THEME["border"],
        )
        style.map("Dark.Treeview.Heading", background=[("active", THEME["btn_bg"])])
        style.map("Dark.Treeview", background=[("selected", THEME["tbl_sel"])], foreground=[("selected", THEME["fg"])])

    def _init_variables(self) -> None:
        """初始化表单绑定变量（通用脱敏默认值）。"""
        self.v_scheme_name = tk.StringVar(value="")

        self.v_chk_base = tk.BooleanVar(value=True)
        self.v_chk_perf = tk.BooleanVar(value=True)
        self.v_chk_bonus = tk.BooleanVar(value=True)
        self.v_chk_ot = tk.BooleanVar(value=False)
        self.v_chk_other = tk.BooleanVar(value=False)
        self.v_chk_fund = tk.BooleanVar(value=False)
        self.v_chk_social = tk.BooleanVar(value=False)
        self.v_chk_tax = tk.BooleanVar(value=False)
        self.v_chk_living = tk.BooleanVar(value=False)

        self.v_base_monthly = tk.StringVar(value="15000")
        self.v_base_months = tk.StringVar(value="12")
        self.v_perf_monthly = tk.StringVar(value="3000")
        self.v_perf_ratio = tk.StringVar(value="100")

        self.v_bonus_base_mode = tk.StringVar(value="基本工资")
        self.v_bonus_custom_base = tk.StringVar(value="15000")
        self.v_bonus_months = tk.StringVar(value="3")
        self.v_bonus_prorate = tk.StringVar(value="1")

        self.v_ot_base_mode = tk.StringVar(value="基本工资")
        self.v_ot_days = tk.StringVar(value="8")
        self.v_ot_multiplier = tk.StringVar(value="2")
        self.v_ot_workdays = tk.StringVar(value="21.75")

        self.v_other_monthly = tk.StringVar(value="0")
        self.v_other_annual = tk.StringVar(value="0")

        self.v_fund_base_mode = tk.StringVar(value="基本工资")
        self.v_fund_custom_base = tk.StringVar(value="15000")
        self.v_fund_emp_rate = tk.StringVar(value="8")
        self.v_fund_comp_rate = tk.StringVar(value="8")
        self.v_fund_apply_cap = tk.BooleanVar(value=True)
        self.v_fund_min_base = tk.StringVar(value=f"{DEFAULT_FUND_MIN:g}")
        self.v_fund_max_base = tk.StringVar(value=f"{DEFAULT_FUND_MAX:g}")

        self.v_social_base_mode = tk.StringVar(value="基本+绩效")
        self.v_social_custom_base = tk.StringVar(value="18000")
        self.v_social_rate = tk.StringVar(value="10.5")
        self.v_social_major_illness = tk.StringVar(value="0")
        self.v_social_apply_cap = tk.BooleanVar(value=True)
        self.v_social_min_base = tk.StringVar(value=f"{DEFAULT_SOCIAL_MIN:g}")
        self.v_social_max_base = tk.StringVar(value=f"{DEFAULT_SOCIAL_MAX:g}")

        self.v_tax_special_monthly = tk.StringVar(value="1500")
        self.v_tax_bonus_mode = tk.StringVar(value="单独计税")

        self.v_living_monthly = tk.StringVar(value="5000")
        self.v_living_annual = tk.StringVar(value="0")

    def _build_ui(self) -> None:
        """构建主窗口布局：暗色顶栏 + 精巧定宽左栏 + 宽敞自适应右栏。"""
        top = tk.Frame(self, bg=THEME["card"], highlightthickness=1, highlightbackground=THEME["border"], padx=16, pady=10)
        top.pack(fill="x", padx=14, pady=(12, 10))

        left_brand = tk.Frame(top, bg=THEME["card"])
        left_brand.pack(side="left")
        tk.Label(left_brand, text="工资计算器", font=("Microsoft YaHei UI", 13, "bold"), fg=THEME["fg"], bg=THEME["card"]).pack(side="left")
        tk.Label(left_brand, text="2026 现行税制", font=("Microsoft YaHei UI", 8), fg=THEME["muted"], bg=THEME["btn_bg"], padx=6, pady=2).pack(side="left", padx=(8, 0))
        self.lbl_dirty = tk.Label(left_brand, text="", font=("Microsoft YaHei UI", 8), fg=THEME["warning"], bg=THEME["card"])
        self.lbl_dirty.pack(side="left", padx=(8, 0))

        bar = tk.Frame(top, bg=THEME["card"])
        bar.pack(side="right")

        tk.Label(bar, text="方案", font=("Microsoft YaHei UI", 8, "bold"), fg=THEME["muted"], bg=THEME["card"]).pack(side="left", padx=(0, 6))
        self.cb_schemes = ttk.Combobox(bar, textvariable=self.v_scheme_name, state="readonly", width=24, style="Dark.TCombobox")
        self.cb_schemes.pack(side="left", padx=(0, 8))
        self.cb_schemes.bind("<<ComboboxSelected>>", lambda _e: self._on_select_scheme())

        self._btn(bar, "覆盖保存", self.overwrite_current_scheme).pack(side="left", padx=2)
        self._btn(bar, "另存为", self.save_as_new_scheme).pack(side="left", padx=2)
        self._btn(bar, "删除", self.delete_current_scheme, danger=True).pack(side="left", padx=2)
        self._btn(bar, "恢复示例", self.reset_default_schemes).pack(side="left", padx=(2, 10))
        self._btn(bar, "方案对比", self.open_compare_window, primary=True).pack(side="left")

        self._refresh_scheme_combobox()

        body = tk.Frame(self, bg=THEME["bg"])
        body.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        body.columnconfigure(0, weight=0, minsize=self.LEFT_PANEL_WIDTH)
        body.columnconfigure(1, weight=1, minsize=560)
        body.rowconfigure(0, weight=1)

        self._build_left_panel(body)
        self._build_right_panel(body)

    def _btn(self, parent: tk.Widget, text: str, cmd, primary: bool = False, danger: bool = False) -> tk.Button:
        """创建暗色扁平按钮。"""
        if primary:
            bg, fg, abg, afg = THEME["primary"], "#FFFFFF", THEME["primary_hover"], "#FFFFFF"
        elif danger:
            bg, fg, abg, afg = THEME["danger_bg"], THEME["danger_fg"], THEME["danger_hover"], "#FCA5A5"
        else:
            bg, fg, abg, afg = THEME["btn_bg"], THEME["fg"], THEME["btn_hover"], "#FFFFFF"
        return tk.Button(
            parent,
            text=text,
            font=("Microsoft YaHei UI", 8, "bold" if primary else "normal"),
            bg=bg, fg=fg, activebackground=abg, activeforeground=afg,
            relief="flat", padx=9, pady=4, cursor="hand2", command=cmd,
        )

    def _build_left_panel(self, parent: tk.Frame) -> None:
        """构建左侧精巧定宽、按需滚动的默认折叠参数栏。"""
        left = tk.Frame(parent, bg=THEME["bg"], width=self.LEFT_PANEL_WIDTH)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left.grid_propagate(False)
        left.rowconfigure(1, weight=1)
        left.columnconfigure(0, weight=1)

        tbar = tk.Frame(left, bg=THEME["card"], highlightthickness=1, highlightbackground=THEME["border"], padx=8, pady=7)
        tbar.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        self._btn(tbar, "默认3项", self._check_default_3).pack(side="left", padx=(0, 4))
        self._btn(tbar, "全现金", self._check_all_cash).pack(side="left", padx=(0, 4))
        self._btn(tbar, "全税后", self._check_full_net).pack(side="left")

        self.btn_toggle_all = self._btn(tbar, "全部展开", self._toggle_all_sections)
        self.btn_toggle_all.pack(side="right")

        swrap = tk.Frame(left, bg=THEME["bg"])
        swrap.grid(row=1, column=0, sticky="nsew")
        swrap.rowconfigure(0, weight=1)
        swrap.columnconfigure(0, weight=1)

        self.left_canvas = tk.Canvas(swrap, bg=THEME["bg"], highlightthickness=0)
        self.left_sb = ttk.Scrollbar(swrap, orient="vertical", command=self.left_canvas.yview, style="Dark.Vertical.TScrollbar")
        self.left_inner = tk.Frame(self.left_canvas, bg=THEME["bg"])

        self.left_win = self.left_canvas.create_window((0, 0), window=self.left_inner, anchor="nw")
        self.left_inner.bind("<Configure>", lambda _e: self._update_left_scroll_state())
        self.left_canvas.bind("<Configure>", self._on_left_canvas_resize)
        self.left_canvas.configure(yscrollcommand=self.left_sb.set)

        self.left_canvas.grid(row=0, column=0, sticky="nsew")
        self.left_sb.grid(row=0, column=1, sticky="ns")
        self.left_sb.grid_remove()
        self.left_canvas.bind_all("<MouseWheel>", self._on_mousewheel)

        # 组一：现金收入
        self._group_label("现金收入")

        self.sec_base = self._make_section("基本工资", self.v_chk_base)
        self._row_fields(self.sec_base.body, [("月薪(元)", self.v_base_monthly), ("计薪月数", self.v_base_months)])

        self.sec_perf = self._make_section("月度绩效", self.v_chk_perf)
        self._row_fields(self.sec_perf.body, [("月绩效(元)", self.v_perf_monthly), ("实发比例(%)", self.v_perf_ratio)])

        self.sec_bonus = self._make_section("年终奖", self.v_chk_bonus)
        self._row_combo_field(self.sec_bonus.body, "计奖基数", self.v_bonus_base_mode, list(BONUS_MODE_TO_KEY.keys()), "月数", self.v_bonus_months)
        self._row_fields(self.sec_bonus.body, [("在职折算(0~1)", self.v_bonus_prorate)])
        self.bonus_custom_row = self._row_fields(self.sec_bonus.body, [("自定义基数(元)", self.v_bonus_custom_base)])

        self.sec_ot = self._make_section("休息日加班费", self.v_chk_ot)
        self._row_combo_field(self.sec_ot.body, "计算基数", self.v_ot_base_mode, list(OT_MODE_TO_KEY.keys()), "年天数", self.v_ot_days)
        self._row_fields(self.sec_ot.body, [("倍率", self.v_ot_multiplier), ("月计薪天数", self.v_ot_workdays)])

        self.sec_other = self._make_section("其他补贴 / 激励", self.v_chk_other)
        self._row_fields(self.sec_other.body, [("月补贴(元)", self.v_other_monthly), ("年一次性(元)", self.v_other_annual)])

        # 组二：扣缴、公积金与开支
        self._group_label("扣缴、公积金与开支")

        self.sec_fund = self._make_section("住房公积金", self.v_chk_fund)
        self._row_combo_field(self.sec_fund.body, "缴费基数", self.v_fund_base_mode, list(FUND_MODE_TO_KEY.keys()), "个人比例(%)", self.v_fund_emp_rate)
        self._row_fields(self.sec_fund.body, [("公司比例(%)", self.v_fund_comp_rate)])
        self.fund_custom_row = self._row_fields(self.sec_fund.body, [("自定义基数(元)", self.v_fund_custom_base)])
        ttk.Checkbutton(
            self.sec_fund.body,
            text="启用基数上下限封顶保底",
            variable=self.v_fund_apply_cap,
            command=self._on_input_changed,
            style="Sub.TCheckbutton",
        ).pack(anchor="w", pady=(2, 4))
        self.fund_cap_row = self._row_fields(self.sec_fund.body, [("基数下限(元)", self.v_fund_min_base), ("基数上限(元)", self.v_fund_max_base)])

        self.sec_social = self._make_section("个人社保", self.v_chk_social)
        self._row_combo_field(self.sec_social.body, "缴费基数", self.v_social_base_mode, list(SOCIAL_MODE_TO_KEY.keys()), "个人比例(%)", self.v_social_rate)
        self._row_fields(self.sec_social.body, [("大病医疗(元/月)", self.v_social_major_illness)])
        self.social_custom_row = self._row_fields(self.sec_social.body, [("自定义基数(元)", self.v_social_custom_base)])
        ttk.Checkbutton(
            self.sec_social.body,
            text="启用基数上下限封顶保底",
            variable=self.v_social_apply_cap,
            command=self._on_input_changed,
            style="Sub.TCheckbutton",
        ).pack(anchor="w", pady=(2, 4))
        self.social_cap_row = self._row_fields(self.sec_social.body, [("基数下限(元)", self.v_social_min_base), ("基数上限(元)", self.v_social_max_base)])

        self.sec_tax = self._make_section("个人所得税", self.v_chk_tax)
        self._row_combo_field(self.sec_tax.body, "年终奖计税", self.v_tax_bonus_mode, list(TAX_MODE_TO_KEY.keys()), "专项附加(元/月)", self.v_tax_special_monthly)
        self.lbl_tax_tip = tk.Label(
            self.sec_tax.body, text="", font=("Microsoft YaHei UI", 8),
            fg=THEME["primary_fg"], bg=THEME["primary_soft"],
            padx=8, pady=4, anchor="w", justify="left", wraplength=280,
        )
        self.lbl_tax_tip.pack(fill="x", pady=(4, 0))

        self.sec_living = self._make_section("生活与租房开支", self.v_chk_living)
        self._row_fields(self.sec_living.body, [("月开销(元)", self.v_living_monthly), ("年额外(元)", self.v_living_annual)])

    def _build_right_panel(self, parent: tk.Frame) -> None:
        """构建右侧宽敞自适应的暗色展示区。"""
        right = tk.Frame(parent, bg=THEME["bg"])
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(2, weight=1)

        krow = tk.Frame(right, bg=THEME["bg"])
        krow.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        for i in range(3):
            krow.columnconfigure(i, weight=1)

        self.k_cash_val, self.k_cash_sub, self.k_cash_tag = self._kpi_card(krow, 0, "现金工资（税前）", "名义现金", False)
        self.k_actual_val, self.k_actual_sub, self.k_actual_tag = self._kpi_card(krow, 1, "实际工资（银行卡到手）", "核心实得", True)
        self.k_total_val, self.k_total_sub, self.k_total_tag = self._kpi_card(krow, 2, "实际总薪酬（含公积金）", "全资产", False)

        vis = tk.Frame(right, bg=THEME["card"], highlightthickness=1, highlightbackground=THEME["border"], padx=14, pady=10)
        vis.grid(row=1, column=0, sticky="ew", pady=(0, 10))

        vhead = tk.Frame(vis, bg=THEME["card"])
        vhead.pack(fill="x", pady=(0, 6))
        tk.Label(vhead, text="薪酬去向分布", font=("Microsoft YaHei UI", 9, "bold"), fg=THEME["fg"], bg=THEME["card"]).pack(side="left")
        self.lbl_pool = tk.Label(vhead, text="", font=("Consolas", 9), fg=THEME["muted"], bg=THEME["card"])
        self.lbl_pool.pack(side="right")

        self.bar_canvas = tk.Canvas(vis, height=14, bg=THEME["track_bg"], highlightthickness=0)
        self.bar_canvas.pack(fill="x")
        self.bar_canvas.bind("<Configure>", lambda _e: self._draw_bar())

        self.legend_wrap = tk.Frame(vis, bg=THEME["card"])
        self.legend_wrap.pack(fill="x", pady=(6, 0))

        self.lbl_notice = tk.Label(
            vis, text="", font=("Microsoft YaHei UI", 8),
            fg=THEME["warning"], bg=THEME["warning_bg"],
            padx=8, pady=4, anchor="w", justify="left", wraplength=740,
        )

        dcard = tk.Frame(right, bg=THEME["card"], highlightthickness=1, highlightbackground=THEME["border"])
        dcard.grid(row=2, column=0, sticky="nsew")
        dcard.rowconfigure(1, weight=1)
        dcard.columnconfigure(0, weight=1)

        dhead = tk.Frame(dcard, bg=THEME["card"], padx=14, pady=9)
        dhead.grid(row=0, column=0, sticky="ew")
        tk.Label(dhead, text="逐项明细", font=("Microsoft YaHei UI", 9, "bold"), fg=THEME["fg"], bg=THEME["card"]).pack(side="left")
        self.lbl_reg_month = tk.Label(dhead, text="", font=("Microsoft YaHei UI", 8), fg=THEME["muted"], bg=THEME["card"])
        self.lbl_reg_month.pack(side="right")

        twrap = tk.Frame(dcard, bg=THEME["card"])
        twrap.grid(row=1, column=0, sticky="nsew")
        twrap.rowconfigure(0, weight=1)
        twrap.columnconfigure(0, weight=1)

        cols = ("name", "cat", "formula", "monthly", "annual")
        self.detail_tree = ttk.Treeview(twrap, columns=cols, show="headings", style="Dark.Treeview")
        for cid, txt, anc in [
            ("name", "项目", "w"),
            ("cat", "类别", "center"),
            ("formula", "计算公式", "w"),
            ("monthly", "月均(元)", "e"),
            ("annual", "年度(元)", "e"),
        ]:
            self.detail_tree.heading(cid, text=txt, anchor=anc)
            self.detail_tree.column(cid, anchor=anc, stretch=False)

        self.detail_tree.tag_configure("deduct", foreground=THEME["warning"])
        self.detail_tree.tag_configure("benefit", foreground=THEME["success"])
        self.detail_tree.tag_configure("sum", background=THEME["sum_bg"], foreground=THEME["fg"], font=("Microsoft YaHei UI", 9, "bold"))
        self.detail_tree.tag_configure("sum_hi", background=THEME["primary_soft"], foreground=THEME["primary_fg"], font=("Microsoft YaHei UI", 9, "bold"))

        self.detail_tree.bind("<Configure>", self._resize_detail_columns)

        dsb = ttk.Scrollbar(twrap, orient="vertical", command=self.detail_tree.yview, style="Dark.Vertical.TScrollbar")
        self.detail_tree.configure(yscrollcommand=dsb.set)
        self.detail_tree.grid(row=0, column=0, sticky="nsew")
        dsb.grid(row=0, column=1, sticky="ns")

    def _resize_detail_columns(self, event: tk.Event) -> None:
        """按右侧明细表实时宽度合理分配 5 列比例。"""
        tw = max(560, event.width - 4)
        w_name = max(165, int(tw * 0.22))
        w_cat = max(80, int(tw * 0.11))
        w_monthly = max(100, int(tw * 0.14))
        w_annual = max(112, int(tw * 0.15))
        w_formula = max(150, tw - w_name - w_cat - w_monthly - w_annual)

        self.detail_tree.column("name", width=w_name)
        self.detail_tree.column("cat", width=w_cat)
        self.detail_tree.column("formula", width=w_formula)
        self.detail_tree.column("monthly", width=w_monthly)
        self.detail_tree.column("annual", width=w_annual)

    def _on_left_canvas_resize(self, event: tk.Event) -> None:
        """同步左栏内部宽度并刷新滚动解锁状态。"""
        self.left_canvas.itemconfigure(self.left_win, width=event.width)
        self._update_left_scroll_state()

    def _update_left_scroll_state(self) -> None:
        """仅当左栏内容高度超出可视高度时才启用滚动并显示滚动条，否则锁定顶部。"""
        self.left_inner.update_idletasks()
        content_h = self.left_inner.winfo_reqheight()
        view_h = self.left_canvas.winfo_height()
        if view_h <= 1:
            return

        need_scroll = content_h > view_h + 2
        self._left_scrollable = need_scroll
        if need_scroll:
            self.left_canvas.configure(scrollregion=(0, 0, self.left_canvas.winfo_width(), content_h))
            self.left_sb.grid()
        else:
            self.left_canvas.configure(scrollregion=(0, 0, self.left_canvas.winfo_width(), view_h))
            self.left_canvas.yview_moveto(0.0)
            self.left_sb.grid_remove()

    def _kpi_card(self, parent: tk.Frame, col: int, title: str, tag_txt: str, highlight: bool):
        """构建顶部暗色 KPI 卡片。"""
        padx = (0, 6) if col == 0 else (6, 0) if col == 2 else (3, 3)
        card = tk.Frame(
            parent,
            bg=THEME["card"],
            highlightthickness=2 if highlight else 1,
            highlightbackground=THEME["primary"] if highlight else THEME["border"],
            padx=12, pady=10,
        )
        card.grid(row=0, column=col, sticky="nsew", padx=padx)

        h = tk.Frame(card, bg=THEME["card"])
        h.pack(fill="x")
        tk.Label(h, text=title, font=("Microsoft YaHei UI", 8, "bold"), fg=THEME["muted"], bg=THEME["card"]).pack(side="left")
        tag = tk.Label(
            h, text=tag_txt, font=("Microsoft YaHei UI", 7),
            bg=THEME["primary"] if highlight else THEME["btn_bg"],
            fg="#FFFFFF" if highlight else THEME["muted"],
            padx=5, pady=1,
        )
        tag.pack(side="right")

        val = tk.Label(card, text="¥0", font=("Consolas", 16, "bold"), fg=THEME["primary_fg"] if highlight else THEME["fg"], bg=THEME["card"], anchor="w")
        val.pack(fill="x", pady=(6, 2))
        sub = tk.Label(card, text="", font=("Microsoft YaHei UI", 8), fg=THEME["muted"], bg=THEME["card"], anchor="w", justify="left")
        sub.pack(fill="x")
        return val, sub, tag

    def _group_label(self, text: str) -> None:
        tk.Label(self.left_inner, text=text, font=("Microsoft YaHei UI", 8, "bold"), fg=THEME["muted"], bg=THEME["bg"], anchor="w").pack(fill="x", pady=(6, 4))

    def _make_section(self, title: str, var: tk.BooleanVar) -> CollapsibleCheckItem:
        sec = CollapsibleCheckItem(
            self.left_inner, title, var,
            on_change=self._on_input_changed,
            on_toggle=lambda: self.after(10, self._update_left_scroll_state),
        )
        sec.pack(fill="x", pady=(0, 5))
        self.sections.append(sec)
        return sec

    def _make_entry(self, parent: tk.Widget, var: tk.StringVar) -> tk.Entry:
        return tk.Entry(
            parent,
            textvariable=var,
            font=("Consolas", 9),
            bg=THEME["input_bg"],
            fg=THEME["fg"],
            insertbackground=THEME["fg"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=THEME["border"],
            highlightcolor=THEME["primary"],
        )

    def _row_fields(self, parent: tk.Frame, fields: list[tuple[str, tk.StringVar]]) -> tk.Frame:
        row = tk.Frame(parent, bg=THEME["sub_bg"])
        row.pack(fill="x", pady=(0, 6))
        for i, (label, var) in enumerate(fields):
            row.columnconfigure(i, weight=1)
            box = tk.Frame(row, bg=THEME["sub_bg"])
            box.grid(row=0, column=i, sticky="ew", padx=(0, 6) if i == 0 and len(fields) > 1 else (0, 0))
            tk.Label(box, text=label, font=("Microsoft YaHei UI", 8), fg=THEME["muted"], bg=THEME["sub_bg"], anchor="w").pack(fill="x")
            self._make_entry(box, var).pack(fill="x", pady=(2, 0), ipady=2)
        return row

    def _row_combo_field(
        self,
        parent: tk.Frame,
        combo_label: str,
        combo_var: tk.StringVar,
        values: list[str],
        input_label: str,
        input_var: tk.StringVar,
    ) -> tk.Frame:
        row = tk.Frame(parent, bg=THEME["sub_bg"])
        row.pack(fill="x", pady=(0, 6))
        row.columnconfigure(0, weight=1)
        row.columnconfigure(1, weight=1)

        lbox = tk.Frame(row, bg=THEME["sub_bg"])
        lbox.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        tk.Label(lbox, text=combo_label, font=("Microsoft YaHei UI", 8), fg=THEME["muted"], bg=THEME["sub_bg"], anchor="w").pack(fill="x")
        ttk.Combobox(lbox, textvariable=combo_var, values=values, state="readonly", style="Dark.TCombobox").pack(fill="x", pady=(2, 0))

        rbox = tk.Frame(row, bg=THEME["sub_bg"])
        rbox.grid(row=0, column=1, sticky="ew")
        tk.Label(rbox, text=input_label, font=("Microsoft YaHei UI", 8), fg=THEME["muted"], bg=THEME["sub_bg"], anchor="w").pack(fill="x")
        self._make_entry(rbox, input_var).pack(fill="x", pady=(2, 0), ipady=2)
        return row

    def _bind_traces(self) -> None:
        vars_to_trace = [
            self.v_base_monthly, self.v_base_months, self.v_perf_monthly, self.v_perf_ratio,
            self.v_bonus_base_mode, self.v_bonus_custom_base, self.v_bonus_months, self.v_bonus_prorate,
            self.v_ot_base_mode, self.v_ot_days, self.v_ot_multiplier, self.v_ot_workdays,
            self.v_other_monthly, self.v_other_annual,
            self.v_fund_base_mode, self.v_fund_custom_base, self.v_fund_emp_rate, self.v_fund_comp_rate,
            self.v_fund_min_base, self.v_fund_max_base,
            self.v_social_base_mode, self.v_social_custom_base, self.v_social_rate, self.v_social_major_illness,
            self.v_social_min_base, self.v_social_max_base,
            self.v_tax_special_monthly, self.v_tax_bonus_mode,
            self.v_living_monthly, self.v_living_annual,
        ]
        for v in vars_to_trace:
            v.trace_add("write", lambda *_a: self._on_input_changed())

    def _on_mousewheel(self, event: tk.Event) -> None:
        if not self._left_scrollable:
            return
        widget = self.winfo_containing(event.x_root, event.y_root)
        while widget is not None:
            if widget == self.left_canvas:
                self.left_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
                return
            widget = widget.master

    def _safe_float(self, var: tk.StringVar, default: float = 0.0) -> float:
        try:
            return float(var.get().strip())
        except ValueError:
            return default

    def _sync_dynamic_rows(self) -> None:
        """按需显隐自定义基数与上下限输入行。"""
        changed = False
        changed |= self._toggle_row(self.bonus_custom_row, self.v_bonus_base_mode.get() == "自定义")
        changed |= self._toggle_row(self.fund_custom_row, self.v_fund_base_mode.get() == "自定义")
        changed |= self._toggle_row(self.fund_cap_row, self.v_fund_apply_cap.get())
        changed |= self._toggle_row(self.social_custom_row, self.v_social_base_mode.get() == "自定义")
        changed |= self._toggle_row(self.social_cap_row, self.v_social_apply_cap.get())
        if changed:
            self.after(10, self._update_left_scroll_state)

    @staticmethod
    def _toggle_row(row: tk.Frame, visible: bool) -> bool:
        is_packed = bool(row.winfo_manager())
        if visible and not is_packed:
            row.pack(fill="x", pady=(0, 6))
            return True
        if not visible and is_packed:
            row.pack_forget()
            return True
        return False

    def _set_dirty(self, dirty: bool) -> None:
        self._dirty = dirty
        self.lbl_dirty.configure(text="· 未保存" if dirty else "")

    def _on_input_changed(self) -> None:
        if self._updating:
            return
        self._set_dirty(True)
        self.recalculate()

    def read_inputs(self) -> SalaryInputs:
        return SalaryInputs(
            chk_base=self.v_chk_base.get(),
            chk_perf=self.v_chk_perf.get(),
            chk_bonus=self.v_chk_bonus.get(),
            chk_ot=self.v_chk_ot.get(),
            chk_other=self.v_chk_other.get(),
            chk_fund=self.v_chk_fund.get(),
            chk_social=self.v_chk_social.get(),
            chk_tax=self.v_chk_tax.get(),
            chk_living=self.v_chk_living.get(),
            base_monthly=self._safe_float(self.v_base_monthly),
            base_months=self._safe_float(self.v_base_months, 12.0),
            perf_monthly=self._safe_float(self.v_perf_monthly),
            perf_ratio=self._safe_float(self.v_perf_ratio, 100.0),
            bonus_base_mode=BONUS_MODE_TO_KEY.get(self.v_bonus_base_mode.get(), "base"),
            bonus_custom_base=self._safe_float(self.v_bonus_custom_base),
            bonus_months=self._safe_float(self.v_bonus_months),
            bonus_prorate=self._safe_float(self.v_bonus_prorate, 1.0),
            ot_base_mode=OT_MODE_TO_KEY.get(self.v_ot_base_mode.get(), "base"),
            ot_days=self._safe_float(self.v_ot_days),
            ot_multiplier=self._safe_float(self.v_ot_multiplier, 2.0),
            ot_workdays=self._safe_float(self.v_ot_workdays, 21.75),
            other_monthly=self._safe_float(self.v_other_monthly),
            other_annual=self._safe_float(self.v_other_annual),
            fund_base_mode=FUND_MODE_TO_KEY.get(self.v_fund_base_mode.get(), "base"),
            fund_custom_base=self._safe_float(self.v_fund_custom_base),
            fund_emp_rate=self._safe_float(self.v_fund_emp_rate),
            fund_comp_rate=self._safe_float(self.v_fund_comp_rate),
            fund_apply_cap=self.v_fund_apply_cap.get(),
            fund_min_base=self._safe_float(self.v_fund_min_base, DEFAULT_FUND_MIN),
            fund_max_base=self._safe_float(self.v_fund_max_base, DEFAULT_FUND_MAX),
            social_base_mode=SOCIAL_MODE_TO_KEY.get(self.v_social_base_mode.get(), "base_perf"),
            social_custom_base=self._safe_float(self.v_social_custom_base),
            social_rate=self._safe_float(self.v_social_rate),
            social_major_illness=self._safe_float(self.v_social_major_illness),
            social_apply_cap=self.v_social_apply_cap.get(),
            social_min_base=self._safe_float(self.v_social_min_base, DEFAULT_SOCIAL_MIN),
            social_max_base=self._safe_float(self.v_social_max_base, DEFAULT_SOCIAL_MAX),
            tax_special_monthly=self._safe_float(self.v_tax_special_monthly),
            tax_bonus_mode=TAX_MODE_TO_KEY.get(self.v_tax_bonus_mode.get(), "separate"),
            living_monthly=self._safe_float(self.v_living_monthly),
            living_annual=self._safe_float(self.v_living_annual),
        )

    def apply_inputs(self, inp: SalaryInputs) -> None:
        self._updating = True
        try:
            self.v_chk_base.set(inp.chk_base)
            self.v_chk_perf.set(inp.chk_perf)
            self.v_chk_bonus.set(inp.chk_bonus)
            self.v_chk_ot.set(inp.chk_ot)
            self.v_chk_other.set(inp.chk_other)
            self.v_chk_fund.set(inp.chk_fund)
            self.v_chk_social.set(inp.chk_social)
            self.v_chk_tax.set(inp.chk_tax)
            self.v_chk_living.set(inp.chk_living)

            self.v_base_monthly.set(f"{inp.base_monthly:g}")
            self.v_base_months.set(f"{inp.base_months:g}")
            self.v_perf_monthly.set(f"{inp.perf_monthly:g}")
            self.v_perf_ratio.set(f"{inp.perf_ratio:g}")
            self.v_bonus_base_mode.set(BONUS_KEY_TO_MODE.get(inp.bonus_base_mode, "基本工资"))
            self.v_bonus_custom_base.set(f"{inp.bonus_custom_base:g}")
            self.v_bonus_months.set(f"{inp.bonus_months:g}")
            self.v_bonus_prorate.set(f"{inp.bonus_prorate:g}")
            self.v_ot_base_mode.set(OT_KEY_TO_MODE.get(inp.ot_base_mode, "基本工资"))
            self.v_ot_days.set(f"{inp.ot_days:g}")
            self.v_ot_multiplier.set(f"{inp.ot_multiplier:g}")
            self.v_ot_workdays.set(f"{inp.ot_workdays:g}")
            self.v_other_monthly.set(f"{inp.other_monthly:g}")
            self.v_other_annual.set(f"{inp.other_annual:g}")
            self.v_fund_base_mode.set(FUND_KEY_TO_MODE.get(inp.fund_base_mode, "基本工资"))
            self.v_fund_custom_base.set(f"{inp.fund_custom_base:g}")
            self.v_fund_emp_rate.set(f"{inp.fund_emp_rate:g}")
            self.v_fund_comp_rate.set(f"{inp.fund_comp_rate:g}")
            self.v_fund_apply_cap.set(inp.fund_apply_cap)
            self.v_fund_min_base.set(f"{inp.fund_min_base:g}")
            self.v_fund_max_base.set(f"{inp.fund_max_base:g}")
            self.v_social_base_mode.set(SOCIAL_KEY_TO_MODE.get(inp.social_base_mode, "基本+绩效"))
            self.v_social_custom_base.set(f"{inp.social_custom_base:g}")
            self.v_social_rate.set(f"{inp.social_rate:g}")
            self.v_social_major_illness.set(f"{inp.social_major_illness:g}")
            self.v_social_apply_cap.set(inp.social_apply_cap)
            self.v_social_min_base.set(f"{inp.social_min_base:g}")
            self.v_social_max_base.set(f"{inp.social_max_base:g}")
            self.v_tax_special_monthly.set(f"{inp.tax_special_monthly:g}")
            self.v_tax_bonus_mode.set(TAX_KEY_TO_MODE.get(inp.tax_bonus_mode, "单独计税"))
            self.v_living_monthly.set(f"{inp.living_monthly:g}")
            self.v_living_annual.set(f"{inp.living_annual:g}")
        finally:
            self._updating = False

        self._set_dirty(False)
        self.recalculate()

    # ---- 数据方案管理 ----

    def _refresh_scheme_combobox(self, select_name: str | None = None) -> None:
        names = self.store.names()
        self.cb_schemes.configure(values=names)
        if select_name and select_name in names:
            self.v_scheme_name.set(select_name)
        elif self.v_scheme_name.get() not in names:
            self.v_scheme_name.set(names[0] if names else "")

    def _on_select_scheme(self) -> None:
        name = self.v_scheme_name.get()
        if name:
            self.load_scheme(name)

    def load_scheme(self, name: str) -> None:
        item = self.store.get(name)
        if item is None:
            return
        self.v_scheme_name.set(name)
        self.apply_inputs(item)

    def overwrite_current_scheme(self) -> None:
        name = self.v_scheme_name.get().strip()
        if not name:
            self.save_as_new_scheme()
            return
        if not messagebox.askyesno("覆盖方案", f"确定用当前配置覆盖「{name}」吗？", parent=self):
            return
        self.store.save(name, self.read_inputs())
        self._refresh_scheme_combobox(select_name=name)
        self._set_dirty(False)

    def save_as_new_scheme(self) -> None:
        name = simpledialog.askstring("保存方案", "请输入方案名称：", initialvalue=self.v_scheme_name.get(), parent=self)
        if not name:
            return
        clean = name.strip()
        if not clean:
            return
        if clean in self.store.names():
            if not messagebox.askyesno("方案已存在", f"方案「{clean}」已存在，是否覆盖？", parent=self):
                return
        self.store.save(clean, self.read_inputs())
        self._refresh_scheme_combobox(select_name=clean)
        self._set_dirty(False)

    def delete_current_scheme(self) -> None:
        name = self.v_scheme_name.get().strip()
        if not name:
            return
        if not messagebox.askyesno("删除方案", f"确定删除方案「{name}」吗？", parent=self):
            return
        self.store.delete(name)
        names = self.store.names()
        self._refresh_scheme_combobox(select_name=names[0] if names else None)
        if names:
            self.load_scheme(names[0])
        else:
            self._set_dirty(True)

    def reset_default_schemes(self) -> None:
        if not messagebox.askyesno("恢复示例方案", "将补回 3 套通用示例方案（已自定义的其他方案会保留），是否继续？", parent=self):
            return
        self.store.reset_defaults()
        first = self.store.names()[0]
        self._refresh_scheme_combobox(select_name=first)
        self.load_scheme(first)

    def open_compare_window(self) -> None:
        if self.compare_win is not None and self.compare_win.winfo_exists():
            self.compare_win.destroy()
        label = self.v_scheme_name.get() or "未命名"
        self.compare_win = SchemeCompareWindow(self, self.store, self.read_inputs(), label)
        self.compare_win.focus_set()

    # ---- 实时计算与渲染 ----

    def recalculate(self) -> None:
        self._sync_dynamic_rows()
        inp = self.read_inputs()
        res = calc_salary(inp)
        self.latest_result = res

        raw, inc = res["raw"], res["inc"]
        cm = res["contrib_months"]

        self.sec_base.set_summary(fmt_rmb(inc["base"]) if inp.chk_base else f"未选 ({fmt_rmb(raw['base'])})", inp.chk_base)
        self.sec_perf.set_summary(fmt_rmb(inc["perf"]) if inp.chk_perf else f"未选 ({fmt_rmb(raw['perf'])})", inp.chk_perf)
        self.sec_bonus.set_summary(fmt_rmb(inc["bonus"]) if inp.chk_bonus else f"未选 ({fmt_rmb(raw['bonus'])})", inp.chk_bonus)
        self.sec_ot.set_summary(fmt_rmb(inc["ot"]) if inp.chk_ot else f"未选 ({fmt_rmb(raw['ot'])})", inp.chk_ot)
        self.sec_other.set_summary(fmt_rmb(inc["other"]) if inp.chk_other else "未选", inp.chk_other)
        self.sec_fund.set_summary(f"双边 {fmt_rmb(res['fund_dual'])}" if inp.chk_fund else f"未选 ({fmt_rmb(raw['fund_dual'])})", inp.chk_fund)
        self.sec_social.set_summary(f"-{fmt_rmb(res['social_emp'])}" if inp.chk_social else f"未选 (-{fmt_rmb(raw['social'])})", inp.chk_social)
        self.sec_tax.set_summary(f"-{fmt_rmb(res['actual_tax'])}" if inp.chk_tax else "未选", inp.chk_tax)
        self.sec_living.set_summary(f"-{fmt_rmb(res['living_cost'])}" if inp.chk_living else f"未选 (-{fmt_rmb(raw['living'])})", inp.chk_living)

        if inp.chk_tax and inc["bonus"] > 0:
            diff = res["tax_save_by_separate"]
            if diff > 1:
                self.lbl_tax_tip.configure(text=f"单独计税省 {fmt_rmb(diff)}（年终 {res['bonus_rate']}% 档 · 政策至2027年底）")
            elif diff < -1:
                self.lbl_tax_tip.configure(text=f"合并计税反省 {fmt_rmb(-diff)}，建议切换为合并")
            else:
                self.lbl_tax_tip.configure(text="单独与合并计税税额基本一致")
        elif inp.chk_tax:
            self.lbl_tax_tip.configure(text=f"综合所得边际税档 {res['marginal_rate']}%（起征 6 万/年）")
        else:
            self.lbl_tax_tip.configure(text="勾选后自动对比年终奖单独/合并计税")

        gross = res["gross_cash"]
        actual = res["actual_net_cash"]
        total = res["actual_total_comp"]

        self.k_cash_tag.configure(text=f"{res['income_count']} 项现金")
        self.k_cash_val.configure(text=fmt_rmb(gross))
        self.k_cash_sub.configure(text=f"{fmt_wan(gross)} · 月均 {fmt_rmb(gross / cm)}\n常规月发 {fmt_rmb(res['regular_monthly_gross'])}")

        self.k_actual_val.configure(text=fmt_rmb(actual))
        if res["cash_deductions"] == 0:
            self.k_actual_tag.configure(text="未扣税险金")
            self.k_actual_sub.configure(text=f"{fmt_wan(actual)} · 月均 {fmt_rmb(actual / cm)}\n等同税前现金")
        else:
            rate_str = f" · 税率{res['actual_tax'] / gross * 100:.1f}%" if (inp.chk_tax and gross > 0) else ""
            self.k_actual_tag.configure(text=f"扣 {fmt_wan(res['cash_deductions'])}")
            self.k_actual_sub.configure(text=f"{fmt_wan(actual)} · 月均 {fmt_rmb(actual / cm)}{rate_str}\n常规月到手约 {fmt_rmb(res['regular_monthly_net'])}")

        self.k_total_val.configure(text=fmt_rmb(total))
        if inp.chk_living:
            self.k_total_tag.configure(text=f"净存 {fmt_wan(res['net_savings'])}")
            fund_txt = f"含双边公积金 {fmt_rmb(res['fund_dual'])}" if inp.chk_fund else "未计公积金"
            self.k_total_sub.configure(text=f"{fund_txt}\n扣生活费年净存 {fmt_rmb(res['net_savings'])}")
        elif inp.chk_fund:
            self.k_total_tag.configure(text=f"含金 {fmt_wan(res['fund_dual'])}")
            self.k_total_sub.configure(text=f"{fmt_wan(total)}（公司新增 {fmt_rmb(res['fund_comp'])}）\n银行卡 + 公积金账户")
        else:
            self.k_total_tag.configure(text="未计公积金")
            self.k_total_sub.configure(text=f"{fmt_wan(total)}\n勾选公积金后计入双边余额")

        self.lbl_reg_month.configure(text=f"常规月税前 {fmt_rmb(res['regular_monthly_gross'])}  →  月实际到手约 {fmt_rmb(res['regular_monthly_net'])}")

        notes = []
        if inp.chk_tax and (not inp.chk_social or not inp.chk_fund):
            notes.append("未同时勾选社保或公积金，测算个税会略高于实际。")
        if res["social_capped"] and inp.chk_social:
            notes.append(f"社保基数已按上下限调整为 {res['social_base']:,.0f} 元/月。")
        if res["fund_capped"] and inp.chk_fund:
            notes.append(f"公积金基数已按上下限调整为 {res['fund_base']:,.0f} 元/月。")
        if notes:
            self.lbl_notice.configure(text="提示：" + " ".join(notes))
            self.lbl_notice.pack(fill="x", pady=(6, 0))
        else:
            self.lbl_notice.pack_forget()

        self._draw_bar()
        self._refresh_detail_table(inp, res)

    def _draw_bar(self) -> None:
        if not self.latest_result:
            return
        res = self.latest_result
        inp = self.read_inputs()
        pool = res["gross_cash"] + res["fund_comp"]
        self.lbl_pool.configure(text=f"总池 {fmt_rmb(pool)}")

        segs: list[tuple[str, float, str]] = []
        if res["cash_deductions"] == 0 and not inp.chk_fund:
            inc = res["inc"]
            for name, key, cidx in [
                ("基本工资", "base", 0), ("月度绩效", "perf", 1),
                ("年终奖", "bonus", 2), ("休息日加班", "ot", 3), ("其他补贴", "other", 4),
            ]:
                if inc[key] > 0:
                    segs.append((name, inc[key], THEME["charts"][cidx]))
        else:
            if res["actual_net_cash"] > 0:
                segs.append(("实际工资", res["actual_net_cash"], THEME["charts"][0]))
            if res["fund_dual"] > 0:
                segs.append(("双边公积金", res["fund_dual"], THEME["charts"][1]))
            if res["social_emp"] > 0:
                segs.append(("个人社保", res["social_emp"], THEME["charts"][3]))
            if res["actual_tax"] > 0:
                segs.append(("个税", res["actual_tax"], THEME["charts"][4]))

        self.bar_canvas.delete("all")
        w = max(1, self.bar_canvas.winfo_width())
        h = max(1, self.bar_canvas.winfo_height())
        for child in self.legend_wrap.winfo_children():
            child.destroy()

        if pool <= 0 or not segs:
            tk.Label(self.legend_wrap, text="请至少勾选一项现金收入", font=("Microsoft YaHei UI", 8), fg=THEME["muted"], bg=THEME["card"]).pack(side="left")
            return

        x = 0.0
        for name, val, color in segs:
            pct = val / pool
            sw = w * pct
            self.bar_canvas.create_rectangle(x, 0, x + sw, h, fill=color, outline="")
            x += sw

            cell = tk.Frame(self.legend_wrap, bg=THEME["card"])
            cell.pack(side="left", padx=(0, 12))
            tk.Frame(cell, bg=color, width=9, height=9).pack(side="left", padx=(0, 4))
            tk.Label(cell, text=f"{name} {fmt_rmb(val)} ({pct * 100:.1f}%)", font=("Microsoft YaHei UI", 8), fg=THEME["fg"], bg=THEME["card"]).pack(side="left")

    def _refresh_detail_table(self, inp: SalaryInputs, res: dict[str, Any]) -> None:
        for iid in self.detail_tree.get_children():
            self.detail_tree.delete(iid)

        for r in res["rows"]:
            tag = (r["kind"],) if r["kind"] in ("deduct", "benefit") else ()
            self.detail_tree.insert(
                "", "end",
                values=(r["name"], r["category"], r["formula"], fmt_rmb(r["monthly"], True), fmt_rmb(r["annual"], True)),
                tags=tag,
            )

        cm = res["contrib_months"]
        self.detail_tree.insert(
            "", "end",
            values=("现金工资（税前）", "现金口径", "已勾选现金收入总和", fmt_rmb(res["gross_cash"] / cm), fmt_rmb(res["gross_cash"])),
            tags=("sum",),
        )
        self.detail_tree.insert(
            "", "end",
            values=("实际工资（现金到手）", "实得口径", "现金工资 − 个税 − 个人社保 − 个人公积金", fmt_rmb(res["actual_net_cash"] / cm), fmt_rmb(res["actual_net_cash"])),
            tags=("sum_hi",),
        )
        if inp.chk_fund:
            self.detail_tree.insert(
                "", "end",
                values=("实际总薪酬（含公积金）", "全资产", "实际现金到手 + 双边公积金", fmt_rmb(res["actual_total_comp"] / cm), fmt_rmb(res["actual_total_comp"])),
                tags=("sum",),
            )
        if inp.chk_living:
            self.detail_tree.insert(
                "", "end",
                values=("年度净储蓄", "净结余", "实际现金到手 − 生活与租房开支", fmt_rmb(res["net_savings"] / cm), fmt_rmb(res["net_savings"])),
                tags=("sum",),
            )

    def _check_default_3(self) -> None:
        self.v_chk_base.set(True)
        self.v_chk_perf.set(True)
        self.v_chk_bonus.set(True)
        for v in (self.v_chk_ot, self.v_chk_other, self.v_chk_fund, self.v_chk_social, self.v_chk_tax, self.v_chk_living):
            v.set(False)
        self._on_input_changed()

    def _check_all_cash(self) -> None:
        for v in (self.v_chk_base, self.v_chk_perf, self.v_chk_bonus, self.v_chk_ot, self.v_chk_other):
            v.set(True)
        for v in (self.v_chk_fund, self.v_chk_social, self.v_chk_tax, self.v_chk_living):
            v.set(False)
        self._on_input_changed()

    def _check_full_net(self) -> None:
        for v in (self.v_chk_base, self.v_chk_perf, self.v_chk_bonus, self.v_chk_ot, self.v_chk_fund, self.v_chk_social, self.v_chk_tax):
            v.set(True)
        self.v_chk_other.set(False)
        self.v_chk_living.set(False)
        self._on_input_changed()

    def _toggle_all_sections(self) -> None:
        self.all_expanded = not self.all_expanded
        for sec in self.sections:
            sec.set_expanded(self.all_expanded)
        self.btn_toggle_all.configure(text="全部折叠" if self.all_expanded else "全部展开")
        self.after(20, self._update_left_scroll_state)


def enable_windows_hidpi() -> None:
    """在 Windows 下启用高分屏 DPI 感知。"""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main() -> None:
    """启动工资计算器桌面客户端。"""
    enable_windows_hidpi()
    app = SalaryCalculatorApp()
    app.mainloop()


if __name__ == "__main__":
    main()
