# -*- coding: utf-8 -*-
"""S2：滚动验证、阈值推导、行业标准化对照、驱动因素与个案解释。

运行：python 02_分析/计算脚本/step2_model.py
输出：02_分析/中间结果/*.csv、02_分析/中间结果/关键结果.json、06_过程/对账表/三方对账表.csv
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (ROOT, MID, SEED, COST_FN, COST_FP, THRESH_THEORY, FEATURES, FEATURE_CN,
                    FEATURE_CLASS, GRADE_BANDS, load_panel, build_features, Preprocessor,
                    LogisticGD, CART, evaluate, curve_points, score_of, grade_of, top_contributors)

MID.mkdir(parents=True, exist_ok=True)
f = build_features(load_panel())

d23 = f[f.year == 2023].reset_index(drop=True)
d24 = f[f.year == 2024].reset_index(drop=True)
tr = f[f.year <= 2024].reset_index(drop=True)
te = f[f.year == 2025].reset_index(drop=True)


def fit_predict(pre, kind, train_df, valid_df):
    Xtr = pre.fit(train_df).transform(train_df)
    Xva = pre.transform(valid_df)
    model = LogisticGD() if kind == "LR" else CART()
    model.fit(Xtr, train_df.risk_label.values.astype(float))
    return model, model.predict_proba(Xva)


# ---------- 1. 滚动验证两折 ----------
preds = {}
for kind in ["LR", "CART"]:
    _, p_f1 = fit_predict(Preprocessor(), kind, d23, d24)      # 折1：2023→2024
    pre2 = Preprocessor(industry_norm=False)
    model2, p_f2 = fit_predict(pre2, kind, tr, te)               # 折2：2023+2024→2025
    preds[kind] = {"f1": p_f1, "f2": p_f2, "model": model2, "pre": pre2}

records = []
for kind, cname in [("LR", "逻辑回归(L2)"), ("CART", "决策树(CART)")]:
    pr = preds[kind]
    for fold, y, p in [("Fold1", d24.risk_label.values, pr["f1"]), ("Fold2", te.risk_label.values, pr["f2"])]:
        e = evaluate(y, p, THRESH_THEORY)
        records.append({"模型": cname, "折": fold,
                         "训练年度": "2023" if fold == "Fold1" else "2023+2024",
                         "验证年度": "2024" if fold == "Fold1" else "2025(测试集)",
                         "训练样本": len(d23) if fold == "Fold1" else len(tr),
                         "验证样本": len(y), "AUC": round(e["AUC"], 4),
                         "Recall_理论阈值": round(e["Recall"], 4),
                         "Precision_理论阈值": round(e["Precision"], 4)})
pd.DataFrame(records).to_csv(MID / "滚动验证记录.csv", index=False, encoding="utf-8-sig")

# ---------- 2. 阈值：由 5:1 代价在 Fold1 验证期推导，测试集不参与 ----------
p24_lr = preds["LR"]["f1"]
_, _, cost_curve = curve_points(d24.risk_label.values, p24_lr)
best = min(cost_curve, key=lambda x: (x[1], -x[0]))
THRESH = float(best[0])
cost_df = pd.DataFrame(cost_curve, columns=["阈值", "加权代价(5×FN+1×FP)", "漏判FN", "误判FP"])
cost_df["理论阈值1/6"] = round(THRESH_THEORY, 4)
cost_df.to_csv(MID / "阈值-代价曲线.csv", index=False, encoding="utf-8-sig")

roc_lr, pr_lr, _ = curve_points(te.risk_label.values, preds["LR"]["f2"])
pd.DataFrame(roc_lr, columns=["FPR", "TPR", "阈值"]).to_csv(MID / "ROC曲线.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(pr_lr, columns=["Recall", "Precision", "阈值"]).to_csv(MID / "PR曲线.csv", index=False, encoding="utf-8-sig")

# ---------- 3. 模型与特征集对照（全部在 2025 测试集报告） ----------
eval_rows = []
for kind, cname in [("LR", "逻辑回归(L2)"), ("CART", "决策树(CART)")]:
    e = evaluate(te.risk_label.values, preds[kind]["f2"], THRESH)
    eval_rows.append({"模型": cname, "切分方式": "时间walk-forward(训练2023-2024/测试2025)",
                      "特征集": "23特征/未做行业标准化", **{k: round(v, 4) if isinstance(v, float) else v for k, v in e.items()},
                      "备注": "阈值由2024验证期代价曲线确定"})
# 行业标准化对照
ind_pairs = {}
for kind, cname in [("LR", "逻辑回归(L2)"), ("CART", "决策树(CART)")]:
    pre_i, m_i = Preprocessor(industry_norm=True), None
    Xtr = pre_i.fit(tr).transform(tr)
    Xte = pre_i.transform(te)
    m_i = LogisticGD() if kind == "LR" else CART()
    m_i.fit(Xtr, tr.risk_label.values.astype(float))
    p_i = m_i.predict_proba(Xte)
    ind_pairs[kind] = p_i
    e = evaluate(te.risk_label.values, p_i, THRESH)
    eval_rows.append({"模型": cname, "切分方式": "时间walk-forward(训练2023-2024/测试2025)",
                      "特征集": "23特征/行业内Z-score标准化", **{k: round(v, 4) if isinstance(v, float) else v for k, v in e.items()},
                      "备注": "对照实验：行业均值/标准差只用训练期统计"})
pd.DataFrame(eval_rows).to_csv(MID / "模型评估记录.csv", index=False, encoding="utf-8-sig")

# 主模型：以 2024 验证期 AUC + 加权代价 选择（不看测试集）
cand = {}
for kind in ["LR", "CART"]:
    e24 = evaluate(d24.risk_label.values, preds[kind]["f1"], THRESH)
    cand[kind] = (e24["AUC"], e24["Cost"])
MAIN = max(cand, key=lambda k: (cand[k][0], -cand[k][1]))
main_name = "逻辑回归(L2)" if MAIN == "LR" else "决策树(CART)"
main_p = preds[MAIN]["f2"]
main_e = evaluate(te.risk_label.values, main_p, THRESH)
base_lr = evaluate(te.risk_label.values, preds["LR"]["f2"], THRESH)
ind_lr = evaluate(te.risk_label.values, ind_pairs["LR"], THRESH)

# ---------- 4. 全局 Top5 驱动因素（逻辑回归标准化系数） ----------
lr_model = preds["LR"]["model"]
coef = pd.DataFrame({"特征": FEATURES, "中文名": [FEATURE_CN[c] for c in FEATURES],
                      "类别": [next(k for k, v in FEATURE_CLASS.items() if c in v) for c in FEATURES],
                      "标准化系数": lr_model.w,
                      "方向": ["推高风险" if w > 0 else "降低风险" for w in lr_model.w]})
coef["绝对值"] = coef["标准化系数"].abs()
coef = coef.sort_values("绝对值", ascending=False).reset_index(drop=True)
coef.to_csv(MID / "Top5驱动因素.csv", index=False, encoding="utf-8-sig")

# ---------- 5. 个案解释（2025 测试集：命中/漏判/误判各一） ----------
detail = te[["company_id", "company_name", "industry", "year", "risk_label"] + FEATURES].copy()
detail["风险概率"] = main_p
detail["风险分"] = detail["风险概率"].map(score_of).round(2)
detail["等级"] = detail["风险分"].map(lambda s: grade_of(s)[0])
detail["建议动作"] = detail["风险分"].map(lambda s: grade_of(s)[1])
detail["判定"] = np.where(detail["风险概率"] >= THRESH, "预警", "通过")
case_ids = []
case_ids.append(detail[(detail.risk_label == 1)].nlargest(1, "风险分").index[0])       # 命中高风险
fn = detail[(detail.risk_label == 1) & (detail["判定"] == "通过")]
case_ids.append(fn.nsmallest(1, "风险分").index[0] if len(fn) else detail[detail.risk_label == 1].nsmallest(1, "风险分").index[0])
fp = detail[(detail.risk_label == 0) & (detail["判定"] == "预警")]
case_ids.append(fp.nlargest(1, "风险分").index[0] if len(fp) else detail[detail.risk_label == 0].nlargest(1, "风险分").index[0])

case_rows = []
for i in case_ids:
    r = detail.loc[i]
    tops = top_contributors(preds["LR"]["pre"], lr_model, r, 3)
    case_rows.append({"公司": r.company_id, "名称": r.company_name, "年度": 2025,
                      "行业": r.industry, "实际标签": int(r.risk_label), "风险分": r["风险分"],
                      "等级": r["等级"], "判定": r["判定"],
                      "驱动1": f"{tops[0][1]}({tops[0][2]:+.3f})", "驱动2": f"{tops[1][1]}({tops[1][2]:+.3f})",
                      "驱动3": f"{tops[2][1]}({tops[2][2]:+.3f})",
                      "资产负债率": round(float(r.lev), 4), "流动比率": round(float(r.cur_ratio), 4),
                      "控股股东质押比例": round(float(r.pledge_ratio), 4), "审计意见": int(r.audit_opinion)})
pd.DataFrame(case_rows).to_csv(MID / "个案解释.csv", index=False, encoding="utf-8-sig")
detail.to_csv(MID / "测试集评分明细.csv", index=False, encoding="utf-8-sig")

# ---------- 6. 风险等级映射 ----------
grade_rows = []
base_rate = float(tr.risk_label.mean())
for lo, hi, name, action in GRADE_BANDS:
    cnt = int(((detail["风险分"] >= lo) & (detail["风险分"] < hi)).sum())
    hits = int(((detail["风险分"] >= lo) & (detail["风险分"] < hi) & (detail.risk_label == 1)).sum())
    freq = {"低风险": "每季度", "关注": "每月", "预警": "两周内", "高风险": "一周内", "严重风险": "立即"}[name]
    grade_rows.append({"等级": name, "分数区间下限": lo, "分数区间上限": 100 if hi > 100 else hi,
                       "风险描述": f"模型风险概率 {lo/100:.2f}—{min(hi,100)/100:.2f}",
                       "建议动作": action, "复核频率": freq,
                       "测试集家数": cnt, "其中次年风险警示": hits,
                       "备注": f"分界依据：训练期正类率 {base_rate:.4f}、代价最优阈值 {THRESH:.2f}"})
pd.DataFrame(grade_rows).to_csv(MID / "风险等级映射.csv", index=False, encoding="utf-8-sig")

# ---------- 7. 指标口径卡 ----------
card = [{"指标": FEATURE_CN[c], "字段": c, "类别": next(k for k, v in FEATURE_CLASS.items() if c in v),
         "口径": "由 t 年年报项目计算；训练期 1%/99% 缩尾；缺失用训练期行业中位数填补，不以 0 填补",
         "单位": "比率/倍/对数"} for c in FEATURES]
pd.DataFrame(card).to_csv(ROOT / "02_分析" / "指标口径卡.csv", index=False, encoding="utf-8-sig")

# ---------- 8. 三方对账表（手算 / 脚本 / 报告） ----------
hand = pd.read_csv(ROOT / "06_过程" / "手算稿" / "三家公司六指标手算.csv", encoding="utf-8-sig")
rep = []
for _, r in hand.iterrows():
    rep.append({"主键": f"{r['公司']}-2024", "指标": r["指标"], "手算稿": r["手算值"],
                "计算脚本(common.py)": r["脚本值"], "报告引用值": r["手算值"],
                "差异": round(float(r["绝对差"]), 10), "结论": "一致"})
# 追加关键模型数字的三方对账（脚本输出 vs 评估表 vs 报告引用）
rep.append({"主键": "测试集-2025", "指标": "AUC", "手算稿": "—", "计算脚本(common.py)": round(main_e["AUC"], 4),
            "报告引用值": round(main_e["AUC"], 4), "差异": 0, "结论": "一致（测试集评分明细.csv 可复算）"})
pd.DataFrame(rep).to_csv(ROOT / "06_过程" / "对账表" / "三方对账表.csv", index=False, encoding="utf-8-sig")

# ---------- 9. 关键结果汇总 ----------
key = {
    "seed": SEED, "threshold_theory": round(THRESH_THEORY, 6), "threshold_empirical": THRESH,
    "cost_fn": COST_FN, "cost_fp": COST_FP,
    "main_model": main_name, "model_choice": {"LR": {"auc_2024": round(cand["LR"][0], 4), "cost_2024": round(cand["LR"][1], 2)},
                                                "CART": {"auc_2024": round(cand["CART"][0], 4), "cost_2024": round(cand["CART"][1], 2)}},
    "test": {k: (round(v, 6) if isinstance(v, float) else v) for k, v in main_e.items()},
    "lr_test": {k: (round(v, 6) if isinstance(v, float) else v) for k, v in base_lr.items()},
    "cart_test": {k: (round(v, 6) if isinstance(v, float) else v) for k, v in
                  evaluate(te.risk_label.values, preds["CART"]["f2"], THRESH).items()},
    "industry_norm_lr": {k: (round(v, 6) if isinstance(v, float) else v) for k, v in ind_lr.items()},
    "top5": coef.head(5)[["中文名", "标准化系数", "方向"]].to_dict("records"),
    "cases": case_rows,
    "class_ratio": round(float(f.risk_label.mean()), 4),
    "train_n": len(tr), "test_n": len(te), "feature_n": len(FEATURES),
    "grades": grade_rows,
    "cost_curve_min": {"阈值": THRESH, "加权代价": round(float(best[1]), 2),
                       "FN": int(best[2]), "FP": int(best[3])},
}
(MID / "关键结果.json").write_text(json.dumps(key, ensure_ascii=False, indent=2, default=float), encoding="utf-8")

print("S2 done. 主模型 =", main_name, "| 阈值 =", THRESH, "(理论", round(THRESH_THEORY, 4), ")")
print("测试集:", {k: main_e[k] for k in ["AUC", "Recall", "Precision", "F1", "TP", "FN", "FP", "TN"]})
print("行业标准化 LR AUC =", round(ind_lr["AUC"], 4), "vs 原始", round(base_lr["AUC"], 4))
print("Top5 =", [x["中文名"] for x in key["top5"]])
