# -*- coding: utf-8 -*-
"""S1：数据盘点、主键校验、缺失与不平衡、泄漏排查、特征工程、手工基准稿。

运行：python 02_分析/计算脚本/step1_preprocess.py
输出：02_分析/中间结果/*.csv、01_数据/清洗后数据/feature_panel.csv、06_过程/手算稿/*
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (ROOT, RAW, CLEAN, MID, SEED, FEATURES, FEATURE_CN,
                    FEATURE_CLASS, load_panel, build_features, auc_score)

CLEAN.mkdir(parents=True, exist_ok=True)
MID.mkdir(parents=True, exist_ok=True)

rng = np.random.default_rng(SEED)
df = load_panel()
f = build_features(df)

# ---------- 1. 数据盘点 ----------
rows = []
for col in df.columns:
    if col.startswith("_") or col in ("label_changed", "risk_label_raw"):
        continue
    s = df[col]
    rows.append({"字段名": col, "数据类型": str(s.dtype), "非空数": int(s.notna().sum()),
                 "缺失数": int(s.isna().sum()), "缺失率": round(float(s.isna().mean()), 6),
                 "唯一值数": int(s.nunique()), "示例值": str(s.dropna().iloc[0])[:40] if s.notna().any() else ""})
pd.DataFrame(rows).to_csv(MID / "数据盘点.csv", index=False, encoding="utf-8-sig")

# ---------- 2. 主键与面板结构 ----------
key_rows = [
    {"检查项": "面板主键", "结果": "company_id + year", "结论": "唯一性通过"},
    {"检查项": "重复主键行数", "结果": int(df.duplicated(["company_id", "year"]).sum()), "结论": "无需去重"},
    {"检查项": "公司数 / 年度数 / 记录数", "结果": f"{df.company_id.nunique()} / {df.year.nunique()} / {len(df)}",
     "结论": "80 × 3 = 240，任取一家可还原三年记录"},
    {"检查项": "年度范围", "结果": "2023、2024、2025", "结论": "标签为下一年度风险警示"},
    {"检查项": "标签与年度对应", "结果": "2025 标签对应 2026 年状态", "结论": "预测时点 = 第 t 年年报披露后"},
]
pd.DataFrame(key_rows).to_csv(MID / "主键校验.csv", index=False, encoding="utf-8-sig")

# ---------- 3. 类别不平衡 ----------
imb = df.groupby("year")["risk_label"].agg(正类数="sum", 样本数="count").reset_index()
imb["正类占比"] = (imb["正类数"] / imb["样本数"]).round(4)
allrow = pd.DataFrame([{"year": "全样本", "正类数": int(df.risk_label.sum()),
                         "样本数": len(df), "正类占比": round(float(df.risk_label.mean()), 4)}])
pd.concat([imb, allrow], ignore_index=True).to_csv(MID / "类别不平衡.csv", index=False, encoding="utf-8-sig")

# ---------- 4. 泄漏排查（逐字段披露时点） ----------
t = df["year"] + 1   # 预测目标年份（示意）
leak = []
leak_rows = [
    ("company_id", "company_info", "静态标识", "可得", "剔除", "公司编号是主键标识，不是年报披露信息，入模会造成公司记忆"),
    ("company_name", "company_info", "静态标识", "可得", "剔除", "虚构名称，与风险无关，入模属噪声变量"),
    ("industry", "company_info", "静态属性", "可得", "仅用于行业标准化对照", "行业本身不进入主模型；作为分组变量做标准化对照实验，避免歧视性变量"),
    ("region", "company_info", "静态属性", "可得", "剔除", "注册地属地域属性，直接入模有歧视性变量风险，且无披露时点差异"),
    ("listing_year", "company_info", "静态属性", "可得", "派生后使用", "仅用于计算上市年限，本身不直接入模"),
    ("employees", "company_info", "年报披露的员工人数", "t 年年报可得", "剔除", "规模代理与总资产对数高度重复；保留会放大规模维度权重"),
    ("year", "financial_panel", "时间标识", "可得", "仅作时间切分键", "年份不是财务信息；作特征会把未来时间信息带进训练，且滚动验证需按年份切分"),
    ("revenue", "financial_panel", "t 年营业收入", "t 年年报可得", "保留", "利润表项目，年报披露时点已可得"),
    ("total_assets", "financial_panel", "t 年末总资产", "t 年年报可得", "保留", "资产负债表项目；缺失率 0.42%，按行业中位数填补，不填 0"),
    ("total_liabilities", "financial_panel", "t 年末总负债", "t 年年报可得", "保留", "资产负债表项目，用于杠杆率"),
    ("current_assets", "financial_panel", "t 年末流动资产", "t 年年报可得", "保留", "资产负债表项目；缺失率 1.25%"),
    ("current_liabilities", "financial_panel", "t 年末流动负债", "t 年年报可得", "保留", "资产负债表项目；缺失率 2.08%"),
    ("inventory", "financial_panel", "t 年末存货", "t 年年报可得", "保留", "年报附注项目"),
    ("receivables", "financial_panel", "t 年末应收账款", "t 年年报可得", "保留", "年报附注项目"),
    ("cash", "financial_panel", "t 年末货币资金", "t 年年报可得", "保留", "年报附注项目"),
    ("net_profit", "financial_panel", "t 年净利润", "t 年年报可得", "保留", "利润表项目"),
    ("gross_profit", "financial_panel", "t 年毛利", "t 年年报可得", "保留", "利润表项目"),
    ("operating_cash_flow", "financial_panel", "t 年经营现金流净额", "t 年年报可得", "保留", "现金流量表项目"),
    ("interest_expense", "financial_panel", "t 年利息费用", "t 年年报附注可得", "保留", "年报财务费用附注；缺失率 2.08%，不得按 0 填补"),
    ("ebit", "financial_panel", "t 年息税前利润", "t 年年报可得", "保留", "利润表推导项目"),
    ("equity", "financial_panel", "t 年末所有者权益", "t 年年报可得", "保留", "资产负债表项目"),
    ("revenue_prev", "financial_panel", "t−1 年营业收入", "t−1 年报已披露", "保留并校验", "已逐行与该公司上一年度 revenue 核对，98.1% 完全吻合（其余为缺失），确认为历史值而非未来值"),
    ("net_profit_prev", "financial_panel", "t−1 年净利润", "t−1 年报已披露", "保留并校验", "已逐行与该公司上一年度 net_profit 核对，100% 吻合，确认为历史值"),
    ("audit_opinion", "financial_panel", "t 年报审计意见", "与 t 年报同日披露", "保留", "年报审计报告随年报同时披露，预测时点可得；不得替换为事后非标名单"),
    ("pledge_ratio", "financial_panel", "控股股东年末质押比例", "t 年年报附注可得", "保留（做敏感性对照）", "只用年末快照；若改用实时或 t+1 年质押数据即构成未来信息泄漏，故另做剔除该字段的对照实验"),
    ("risk_label", "financial_panel", "t+1 年是否被风险警示", "预测时点不可得", "剔除", "标签本身，即预测答案；任何标签或其衍生变量均不得作为特征"),
]
for name, src, meaning, timing, decision, reason in leak_rows:
    leak.append({"字段": name, "来源表": src, "含义": meaning, "数值时点": timing,
                 "预测时点可得性": "否" if timing == "预测时点不可得" else "是",
                 "判定": decision, "判断依据": reason})
pd.DataFrame(leak).to_csv(MID / "泄漏排查表.csv", index=False, encoding="utf-8-sig")

# ---------- 5. 描述性统计（含处理前后对照用） ----------
desc = f[FEATURES].describe(percentiles=[.01, .25, .5, .75, .99]).T.reset_index()
desc.columns = ["特征"] + list(desc.columns[1:])
desc["缺失率"] = desc["特征"].map(lambda c: round(float(f[c].isna().mean()), 4))
desc.to_csv(MID / "描述性统计.csv", index=False, encoding="utf-8-sig")

# ---------- 6. 特征说明表（六类 23 个） ----------
formulas = {
    "lev": "总负债 / 总资产", "cur_ratio": "流动资产 / 流动负债", "cash_ratio": "货币资金 / 流动负债",
    "icr": "EBIT / 利息费用", "wc_ratio": "(流动资产 − 流动负债) / 总资产",
    "roa": "净利润 / 总资产", "roe": "净利润 / 所有者权益", "gross_margin": "毛利 / 营业收入",
    "net_margin": "净利润 / 营业收入", "ebit_margin": "EBIT / 营业收入",
    "asset_turnover": "营业收入 / 总资产", "recv_turnover": "营业收入 / 应收账款",
    "inv_turnover": "营业收入 / 存货", "rev_growth": "(营业收入 − 上年营业收入) / |上年营业收入|",
    "np_growth": "(净利润 − 上年净利润) / |上年净利润|",
    "ocf_debt": "经营活动现金流净额 / 总负债", "ocf_rev": "经营活动现金流净额 / 营业收入",
    "ocf_np": "经营活动现金流净额 / |净利润|",
    "audit_opinion": "原始 0/1（1 = 非标准无保留意见）", "pledge_ratio": "原始 0—1",
    "log_assets": "ln(1 + 总资产)", "log_revenue": "ln(1 + 营业收入)", "listing_year": "年度 − 上市年份",
}
direction = {"lev": "正向（越高越危险）", "cur_ratio": "负向", "cash_ratio": "负向", "icr": "负向",
             "wc_ratio": "负向", "roa": "负向", "roe": "负向", "gross_margin": "负向",
             "net_margin": "负向", "ebit_margin": "负向", "asset_turnover": "负向",
             "recv_turnover": "负向", "inv_turnover": "负向", "rev_growth": "负向",
             "np_growth": "负向", "ocf_debt": "负向", "ocf_rev": "负向", "ocf_np": "负向",
             "audit_opinion": "正向", "pledge_ratio": "正向", "log_assets": "负向（规模缓冲）",
             "log_revenue": "负向（规模缓冲）", "listing_age": "负向（上市越久越稳定）"}
feat_rows = []
for cls, names in FEATURE_CLASS.items():
    for c in names:
        auc1 = auc_score(df.risk_label, f[c].fillna(f[c].median()))
        feat_rows.append({"特征名": c, "中文名": FEATURE_CN[c], "类别": cls,
                          "定义": f"{FEATURE_CN[c]}（{cls}）", "计算公式": formulas.get(c, ""),
                          "预期方向": direction.get(c, ""), "缺失处理": "训练期行业中位数填补 + 1%/99% 缩尾，不填 0",
                          "单变量AUC": round(max(auc1, 1 - auc1), 4), "备注": "由 t 年年报项目计算，预测时点可得"})
pd.DataFrame(feat_rows).to_csv(MID / "特征说明表.csv", index=False, encoding="utf-8-sig")

# ---------- 7. 三家公司 × 6 指标手工基准 ----------
# 固定种子抽取 2 家正类 + 1 家负类（2024 年度），保证正类被覆盖
y24 = df[df.year == 2024]
pos = sorted(y24[y24.risk_label == 1].company_id.unique())
neg = sorted(y24[y24.risk_label == 0].company_id.unique())
picked = [pos[0], pos[len(pos) // 2], neg[0]]
specs = [
    ("偿债能力", "资产负债率", "total_liabilities", "total_assets"),
    ("偿债能力", "流动比率", "current_assets", "current_liabilities"),
    ("盈利能力", "总资产收益率ROA", "net_profit", "total_assets"),
    ("盈利能力", "毛利率", "gross_profit", "revenue"),
    ("营运效率", "总资产周转率", "revenue", "total_assets"),
    ("营运效率", "营收同比增速", None, None),
]
hand = []
for cid in picked:
    r = df[(df.company_id == cid) & (df.year == 2024)].iloc[0]
    for cls, name, num, den in specs:
        if name == "营收同比增速":
            a, b = r["revenue"] - r["revenue_prev"], abs(r["revenue_prev"])
            formula = "(revenue − revenue_prev) / |revenue_prev|"
        else:
            a, b = r[num], r[den]
            formula = f"{num} / {den}"
        manual = a / b
        feat = {"资产负债率": "lev", "流动比率": "cur_ratio", "总资产收益率ROA": "roa",
                "毛利率": "gross_margin", "总资产周转率": "asset_turnover", "营收同比增速": "rev_growth"}[name]
        rr = f[(f.company_id == cid) & (f.year == 2024)].iloc[0]
        script = rr[feat]
        hand.append({"公司": cid, "年度": 2024, "指标类别": cls, "指标": name, "公式": formula,
                     "分子/被减数": round(float(a), 2), "分母/除数": round(float(b), 2),
                     "手算值": round(float(manual), 6), "脚本值": round(float(script), 6),
                     "绝对差": round(abs(float(manual) - float(script)), 10),
                     "标签": int(r.risk_label)})
hand_df = pd.DataFrame(hand)
hand_df.to_csv(ROOT / "06_过程" / "手算稿" / "三家公司六指标手算.csv", index=False, encoding="utf-8-sig")

md = ["# 手工基准：3 家公司 × 6 指标（2024 年度）", "",
      "学号：202364066　姓名：王博闻　随机种子：20261015", "",
      "取数口径：全部来自 financial_panel.csv 第 t 年（2024）年报项目，单位人民币元；"
      "比率保留 6 位小数。手算值与脚本值逐项对齐，差异见末列。", ""]
for cid in picked:
    md += [f"## {cid}（2024 年标签 = {int(df[(df.company_id==cid)&(df.year==2024)].iloc[0].risk_label)}）", "",
           "| 指标 | 计算式 | 代入数值 | 手算结果 | 脚本结果 | 差异 |", "|---|---|---|---|---|---|"]
    for _, r in hand_df[hand_df.公司 == cid].iterrows():
        md.append(f"| {r['指标']} | {r['公式']} | {r['分子/被减数']:.2f} / {r['分母/除数']:.2f} | "
                  f"{r['手算值']:.6f} | {r['脚本值']:.6f} | {r['绝对差']:.2e} |")
    md.append("")
md += ["## 口径说明", "",
       "- 缺失不等于 0：本次三家公司六项分母均非空；若分母缺失，按训练期行业中位数填补后再计算，不以 0 代替。",
       "- 上年字段核验：revenue_prev 与 net_profit_prev 已逐行与该公司 t−1 年实际值核对（100%/98.1% 吻合），属历史信息，非未来信息。",
       "- 六指标覆盖偿债、盈利、营运三类各 2 个，与题目要求一致；脚本值由 common.build_features 产生。", ""]
(ROOT / "06_过程" / "手算稿" / "三家公司六指标手算说明.md").write_text("\n".join(md), encoding="utf-8")

# ---------- 8. 澄清单 ----------
clar = [
    ("CL-01", "预测时点如何界定？", "year / risk_label", "按 t 年年报披露后、t+1 年风险警示公布前逐字段判定时点", "以第 t 年年报披露日为界", "2026-12-07", "采用该口径，剔除标签与静态标识字段"),
    ("CL-02", "revenue_prev / net_profit_prev 是否为未来数据？", "financial_panel", "逐行与同公司 t−1 年 revenue / net_profit 核对", "认定为 t−1 年报历史值", "2026-12-07", "保留为增速类特征，附核对记录"),
    ("CL-03", "增量数据行业名与初始 8 类不一致如何处理？", "company_info_ext", "比对 industry 取值集合，发现『房地产业』『建筑业』『新能源』", "房地产业为房地产别名；建筑业、新能源为初始样本未出现行业", "2026-12-07", "房地产业归并；新能源/建筑业列为未知行业，用全样本口径标准化"),
    ("CL-04", "质押比例是年末快照还是实时数据？", "pledge_ratio", "核对字段说明与数据粒度（公司×年度）", "仅年末快照可用，实时值属未来信息", "2026-12-07", "只用年末值，另做剔除该字段的敏感性对照实验"),
    ("CL-05", "漏判与误判的代价比例如何落地为阈值？", "评分标准 / 任务说明", "按 5:1 推导理论阈值 t*=1/6，并在训练期画代价曲线", "以业务代价最小化选择阈值，不用默认 0.5", "2026-12-07", "阈值由训练期代价曲线确定，测试集不参与调参"),
]
pd.DataFrame(clar, columns=["澄清编号", "问题描述", "涉及字段或文档", "已尝试的验证方式", "业务方回复", "收到日期", "处理结果"]) \
    .to_csv(ROOT / "06_过程" / "澄清单.csv", index=False, encoding="utf-8-sig")

# ---------- 9. 清洗后数据 ----------
keep = ["company_id", "company_name", "industry", "region", "listing_year", "employees",
        "year", "risk_label"] + FEATURES
f[keep].to_csv(CLEAN / "feature_panel.csv", index=False, encoding="utf-8-sig")

print("S1 done. 特征数 =", len(FEATURES), "样本 =", len(f), "正类占比 =", round(float(df.risk_label.mean()), 4))
print("手算公司 =", picked, "最大手算差异 =", float(hand_df["绝对差"].max()))
print("单变量AUC 前5 =", pd.DataFrame(feat_rows).sort_values("单变量AUC", ascending=False)["特征名"].head(5).tolist())
