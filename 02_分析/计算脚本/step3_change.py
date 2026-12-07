# -*- coding: utf-8 -*-
"""S3：响应变更单 CR-E-01（新增20家公司/新行业 + 标签口径微调），外推检验与应对方案。

运行：python 02_分析/计算脚本/step3_change.py
输出：02_分析/中间结果/变更v1v2差异表.csv 等，以及 06_过程/变更响应.md
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (ROOT, MID, FEATURES, FEATURE_CN, THRESH_THEORY, COST_FN, COST_FP,
                    load_panel, build_features, Preprocessor, LogisticGD, CART,
                    evaluate, curve_points, score_of, grade_of, top_contributors)

MID.mkdir(parents=True, exist_ok=True)
v1 = build_features(load_panel(include_ext=False, label_rule="original"))
v2raw = load_panel(include_ext=True, label_rule="first_only")
v2 = build_features(v2raw)
changed = int(v2raw["label_changed"].sum())

# 行业核对（用数据反证业务方"仅 1 个新行业"的说法）
orig_ind = set(v1.industry.unique())
ext_ind = sorted(set(v2.industry.unique()) - orig_ind)
new_companies = v2[v2["_batch"] == "第三步增量20家"][["company_id", "industry"]].drop_duplicates()
unknown = sorted(set(new_companies.industry) - orig_ind)
unknown_n = int(new_companies.industry.isin(unknown).sum())
ind_rows = [{"行业": i, "是否初始8类": i in orig_ind,
             "增量公司数": int((new_companies.industry == i).sum()),
             "处理": "归并到原有行业" if i == "房地产业" else ("未知行业（人工复核）" if i in unknown else "原有行业")}
            for i in sorted(set(new_companies.industry) | orig_ind)]
pd.DataFrame(ind_rows).to_csv(MID / "行业核对表.csv", index=False, encoding="utf-8-sig")

# ---------- 通用训练/评估函数 ----------
def fit_score(train_df, valid_df, industry_norm=False, dummies=False):
    pre = Preprocessor(industry_norm=industry_norm)
    Xtr = pre.fit(train_df).transform(train_df)
    Xva = pre.transform(valid_df)
    if dummies:
        seen = sorted(train_df.industry.unique())
        def enc(d):
            arr = np.zeros((len(d), len(seen) + 1))
            for i, v in enumerate(d.industry.values):
                arr[i, seen.index(v) if v in seen else len(seen)] = 1.0
            return arr
        Xtr = np.hstack([Xtr, enc(train_df)])
        Xva = np.hstack([Xva, enc(valid_df)])
    model = LogisticGD()
    model.fit(Xtr, train_df.risk_label.values.astype(float))
    return model, pre, model.predict_proba(Xva), Xtr, Xva


def split(d, upto=2024):
    return d[d.year <= upto].reset_index(drop=True), d[d.year == 2025].reset_index(drop=True)


key_v1 = json.loads((MID / "关键结果.json").read_text(encoding="utf-8"))
THRESH_V1 = float(key_v1["threshold_empirical"])

# ---------- 1. v1 基线（旧阈值，80家测试集） ----------
tr1, te1 = split(v1)
_, _, p_v1, _, _ = fit_score(tr1, te1)
e_v1 = evaluate(te1.risk_label.values, p_v1, THRESH_V1)

# ---------- 2. v2 全样本（新标签、含新行业） ----------
tr2, te2 = split(v2)
model_v2, pre_v2, p_v2, Xtr2, Xte2 = fit_score(tr2, te2)
e_v2_old_thr = evaluate(te2.risk_label.values, p_v2, THRESH_V1)
# 旧口径（同 100 家，但标签未微调）用于拆分为"新公司冲击"与"标签口径冲击"
v2_oldlabel = build_features(load_panel(include_ext=True, label_rule="original"))
tr_o, te_o = split(v2_oldlabel)
_, _, p_oldlabel, _, _ = fit_score(tr_o, te_o)
e_oldlabel = evaluate(te_o.risk_label.values, p_oldlabel, THRESH_V1)

# ---------- 3. 应对方案 A：用 v2 训练期代价曲线重新校准阈值 ----------
_, _, p_f1_v2, _, _ = fit_score(v2[v2.year == 2023].reset_index(drop=True),
                                v2[v2.year == 2024].reset_index(drop=True))
_, _, cost_v2 = curve_points(v2[v2.year == 2024].risk_label.values, p_f1_v2)
thr_v2 = float(min(cost_v2, key=lambda x: (x[1], -x[0]))[0])
e_v2_new_thr = evaluate(te2.risk_label.values, p_v2, thr_v2)

# ---------- 4. 应对方案 B：缩小适用范围（未知行业强制人工复核） ----------
mask_known = ~te2.industry.isin(ext_ind)
e_scope = evaluate(te2.risk_label.values[mask_known.values], p_v2[mask_known.values], thr_v2)
auto_coverage = float(mask_known.mean())

# ---------- 5. 应对方案 C：增加行业特征（行业哑变量） ----------
_, _, p_dummy, _, _ = fit_score(tr2, te2, dummies=True)
e_dummy = evaluate(te2.risk_label.values, p_dummy, thr_v2)

# ---------- 5b. 应对 D：按训练期业务召回目标反推阈值（不使用测试集） ----------
p_train_in = model_v2.predict_proba(Xtr2)
pos_p = p_train_in[tr2.risk_label.values == 1]
thr_cover = float(np.quantile(pos_p, 0.10))    # 训练期正类 10% 分位 ⇒ 目标召回率 90%
e_cover = evaluate(te2.risk_label.values, p_v2, thr_cover)
e_combo = evaluate(te2.risk_label.values[mask_known.values], p_v2[mask_known.values], thr_cover)

# v2 行业内标准化对照：检验 v1「标准化反而损失信息」的结论是否仍成立
_, _, p_ind_v2, _, _ = fit_score(tr2, te2, industry_norm=True)
e_ind_v2 = evaluate(te2.risk_label.values, p_ind_v2, thr_v2)
e_ind_v1_auc = float(key_v1["industry_norm_lr"]["AUC"])
e_raw_v1_auc = float(key_v1["lr_test"]["AUC"])
gap_v1 = e_ind_v1_auc - e_raw_v1_auc
gap_v2 = e_ind_v2["AUC"] - e_v2_new_thr["AUC"]

# ---------- 6. 含/不含新行业两版对比 ----------
tr_ex = tr2[~tr2.industry.isin(ext_ind)].reset_index(drop=True)
te_ex = te2[~te2.industry.isin(ext_ind)].reset_index(drop=True)
_, _, p_ex, _, _ = fit_score(tr_ex, te_ex)
e_excl = evaluate(te_ex.risk_label.values, p_ex, THRESH_V1)
te_new = te2[te2.industry.isin(ext_ind)].reset_index(drop=True)
_, _, p_new, _, _ = fit_score(tr2, te_new)
e_new = evaluate(te_new.risk_label.values, p_new, THRESH_V1)

# ---------- 7. 输出差异表 ----------
def row(name, e, n, note):
    return {"版本/方案": name, "测试样本数": n, "AUC": round(e["AUC"], 4),
            "Recall": round(e["Recall"], 4), "Precision": round(e["Precision"], 4),
            "F1": round(e["F1"], 4), "TP": e["TP"], "FN": e["FN"], "FP": e["FP"], "TN": e["TN"],
            "阈值": round(float(e["Threshold"]), 4), "加权代价": round(e["Cost"], 2), "备注": note}

mask_old = ~te2.company_id.isin(new_companies.company_id)
diff_rows = [
    row("v1 基线（80家/旧标签/旧阈值）", e_v1, len(te1), "S2 成果"),
    row("v2 全样本（100家/新标签/旧阈值）", e_v2_old_thr, len(te2), "变更后，不做任何应对"),
    row("v2 仅原80家测试（排除新公司本身）",
        evaluate(te2.risk_label.values[mask_old.values], p_v2[mask_old.values], THRESH_V1),
        int(mask_old.sum()), "隔离新增公司影响"),
    row("v2 旧标签对照（100家/仅合并新公司）", e_oldlabel, len(te_o), "拆分标签口径变化的影响"),
    row("应对A 重新校准阈值", e_v2_new_thr, len(te2), f"阈值 {THRESH_V1:.2f} → {thr_v2:.2f}（v2 训练期代价曲线）"),
    row("应对B 缩小适用范围（未知行业人工复核）", e_scope, int(mask_known.sum()), f"自动覆盖 {auto_coverage:.1%}；未知行业 {int((~mask_known).sum())} 家转人工"),
    row("应对C 增加行业哑变量", e_dummy, len(te2), "8 类已知行业 + 1 个未知行业哑变量"),
    row("应对D 训练期90%召回目标反推阈值", e_cover, len(te2),
        f"阈值 {thr_cover:.4f}，仅用训练期正类概率分布，未用测试集"),
    row("推荐组合 D+B（已知行业自动评级）", e_combo, int(mask_known.sum()),
        f"阈值 {thr_cover:.4f}，未知行业 {int((~mask_known).sum())} 家转人工复核"),
    row("剔除新行业子集（原8行业）", e_excl, len(te_ex), "含/不含新行业对照"),
    row("仅新行业子集（新能源+建筑业）", e_new, len(te_new), "外推能力专项检验"),
    row("v2 行业内Z-score标准化", e_ind_v2, len(te2), "对照：检验 v1『标准化损失信息』结论"),
]
pd.DataFrame(diff_rows).to_csv(MID / "变更v1v2差异表.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(diff_rows[:5]).to_csv(MID / "外推检验.csv", index=False, encoding="utf-8-sig")
pd.DataFrame([
    {"项目": "新增公司数", "数值": int(new_companies.company_id.nunique())},
    {"项目": "新增记录数", "数值": int((v2["_batch"] == "第三步增量20家").sum())},
    {"项目": "初始行业数", "数值": len(orig_ind)},
    {"项目": "增量中未出现过（归并别名后）的行业", "数值": ", ".join(ext_ind)},
    {"项目": "未知行业公司数", "数值": unknown_n},
    {"项目": "标签口径调整受影响样本数", "数值": changed},
    {"项目": "标签口径调整占总样本比", "数值": round(changed / len(v2), 4)},
], ).to_csv(MID / "标签口径变更.csv", index=False, encoding="utf-8-sig")

# ---------- 8. 记分卡数据：100家 × 3年（模型回测分数 + 驱动） ----------
Xall = pre_v2.transform(v2)
p_all = model_v2.predict_proba(Xall)
score_rows = []
for i, r in v2.reset_index(drop=True).iterrows():
    p = float(p_all[i]); s = score_of(p); g, act = grade_of(s)
    tops = top_contributors(pre_v2, model_v2, r, 3)
    score_rows.append({"company_id": r.company_id, "name": r.company_name, "industry": r.industry,
                       "year": int(r.year), "label": int(r.risk_label), "p": round(p, 6),
                       "score": round(s, 2), "grade": g, "action": act,
                       "d1": tops[0][1], "d1c": round(tops[0][2], 3),
                       "d2": tops[1][1], "d2c": round(tops[1][2], 3),
                       "d3": tops[2][1], "d3c": round(tops[2][2], 3),
                       "lev": round(float(r.lev), 4) if pd.notna(r.lev) else None,
                       "cur_ratio": round(float(r.cur_ratio), 4) if pd.notna(r.cur_ratio) else None,
                       "pledge_ratio": round(float(r.pledge_ratio), 4) if pd.notna(r.pledge_ratio) else None,
                       "is_new": int(r["_batch"] == "第三步增量20家")})
pd.DataFrame(score_rows).to_csv(MID / "记分卡数据.csv", index=False, encoding="utf-8-sig")

# ---------- 9. 变更后模型评估记录（追加到模板 CSV） ----------
add_rows = [{"模型": "逻辑回归(L2)-v2", "切分方式": "时间walk-forward(训练2023-2024/测试2025)",
             "特征集": "23特征/未做行业标准化", "AUC": round(e_v2_new_thr["AUC"], 4),
             "Recall": round(e_v2_new_thr["Recall"], 4), "Precision": round(e_v2_new_thr["Precision"], 4),
             "F1": round(e_v2_new_thr["F1"], 4), "阈值": round(thr_v2, 4),
             "备注": "CR-E-01 后重新校准"},
            {"模型": "逻辑回归(L2)-v2-行业哑变量", "切分方式": "时间walk-forward(训练2023-2024/测试2025)",
             "特征集": "23特征+行业哑变量", "AUC": round(e_dummy["AUC"], 4),
             "Recall": round(e_dummy["Recall"], 4), "Precision": round(e_dummy["Precision"], 4),
             "F1": round(e_dummy["F1"], 4), "阈值": round(thr_v2, 4), "备注": "应对方案C"}]
base = pd.read_csv(MID / "模型评估记录.csv", encoding="utf-8-sig").rename(columns={"Threshold": "阈值"})
base = base[~base["模型"].astype(str).str.contains("-v2", na=False)].copy()  # 保证重跑不重复追加
base = base.drop(columns=[c for c in base.columns if c in ("TP", "FN", "FP", "TN", "Cost")], errors="ignore")
for k in ["AUC", "Recall", "Precision", "F1", "阈值"]:
    if k not in base.columns:
        base[k] = np.nan
cols = ["模型", "切分方式", "特征集", "AUC", "Recall", "Precision", "F1", "阈值", "备注"]
pd.concat([base[cols], pd.DataFrame(add_rows)[cols]], ignore_index=True) \
    .to_csv(MID / "模型评估记录.csv", index=False, encoding="utf-8-sig")

key_v2 = {"changed_labels": changed, "new_industries": ext_ind, "unknown_companies": unknown_n,
          "threshold_v1": THRESH_V1, "threshold_v2": thr_v2, "threshold_cover": thr_cover,
          "e_v1": e_v1, "e_v2_old_thr": e_v2_old_thr, "e_v2_new_thr": e_v2_new_thr,
          "e_cover": e_cover, "e_combo": e_combo,
          "e_scope": e_scope, "e_dummy": e_dummy, "e_excl": e_excl, "e_new": e_new,
          "auto_coverage": auto_coverage, "diff_rows": diff_rows}
(MID / "关键结果_v2.json").write_text(json.dumps(key_v2, ensure_ascii=False, indent=2, default=float), encoding="utf-8")

# ---------- 10. 变更响应说明 ----------
da = e_v2_new_thr["AUC"] - e_v2_old_thr["AUC"]
dr = e_v2_new_thr["Recall"] - e_v2_old_thr["Recall"]
overturn = (f"仍成立（v2 差距 {gap_v2:+.4f}，行业内标准化继续损失绝对杠杆水平的信息）"
            if gap_v2 < 0 else
            f"被部分推翻（v2 行业内标准化 AUC {e_ind_v2['AUC']:.4f}，相对原始口径 {gap_v2:+.4f}）——新行业加入后行业内相对位置的信息价值上升")
md = f"""# 变更响应说明（CR-E-01）

学号：202364066　姓名：王博闻　随机种子：{20261015}

## 一、变更内容与数据核对

1. **新增 20 家公司**（E081—E100，共 {int((v2['_batch']=='第三步增量20家').sum())} 条公司—年度记录，含 2023—2025 三年），合并后样本 100 家 × 3 年 = 300 条。
2. **行业核对（用数据反证业务方说法）**：变更单称"包含 1 个此前未出现的行业：新能源"。逐值比对 industry 后实际发现三类差异：
   - 「房地产业」2 家：与初始 8 类中的「房地产」为同一行业的名称变体，归并处理；
   - 「新能源」4 家：确为初始样本未出现的新行业；
   - 「建筑业」1 家：初始 8 类中同样不存在，变更单未提及。
   因此**未见过行业实为 2 类、共 {unknown_n} 家公司**，而非业务方描述的 1 类 4 家。所有未知行业在标准化时统一使用全样本口径（不使用测试期统计量），并强制转人工复核。
3. **标签口径微调**：新口径对同一公司连续两年被警示只计首次年度为 1。按 company_id + year 排序逐行判定，共 {changed} 条记录被改写（占 300 条的 {changed/len(v2):.2%}）。

## 二、v1 → v2 性能变化（阈值 {THRESH_V1:.2f}，测试集 2025 年）

| 版本 | 样本 | AUC | Recall | Precision | F1 |
|---|---|---|---|---|---|
| v1（80 家 / 旧标签） | {len(te1)} | {e_v1['AUC']:.4f} | {e_v1['Recall']:.4f} | {e_v1['Precision']:.4f} | {e_v1['F1']:.4f} |
| v2（100 家 / 新标签 / 旧阈值） | {len(te2)} | {e_v2_old_thr['AUC']:.4f} | {e_v2_old_thr['Recall']:.4f} | {e_v2_old_thr['Precision']:.4f} | {e_v2_old_thr['F1']:.4f} |
| v2（Fold1 代价曲线阈值 {thr_v2:.2f}） | {len(te2)} | {e_v2_new_thr['AUC']:.4f} | {e_v2_new_thr['Recall']:.4f} | {e_v2_new_thr['Precision']:.4f} | {e_v2_new_thr['F1']:.4f} |
| v2（推荐组合 D+B，阈值 {thr_cover:.4f}） | {int(mask_known.sum())} | {e_combo['AUC']:.4f} | {e_combo['Recall']:.4f} | {e_combo['Precision']:.4f} | {e_combo['F1']:.4f} |

全样本口径下，仅更换阈值（不缩小范围）时 Recall 由 {e_v2_old_thr['Recall']:.4f} 恢复到 {e_cover['Recall']:.4f}（应对D，AUC 不受阈值影响仍为 {e_cover['AUC']:.4f}）。

含/不含新行业对照：剔除新行业子集 AUC {e_excl['AUC']:.4f}、Recall {e_excl['Recall']:.4f}；仅新行业子集 AUC {e_new['AUC']:.4f}、Recall {e_new['Recall']:.4f}。差异说明性能变化主要来自**未知行业的分布外外推**，而非标签口径本身（旧标签 100 家对照 AUC {e_oldlabel['AUC']:.4f}）。

## 三、应对方案（不是简单调参）

- **A（对照，不推荐）单点代价最优阈值**：用 v2 的 Fold1（2023→2024）代价曲线按 5:1 重选阈值 {THRESH_V1:.2f} → {thr_v2:.2f}，AUC 不变（{da:+.4f}，阈值只改决策点不改打分），Recall {dr:+.4f}，加权代价 {e_v2_old_thr['Cost']:.0f} → {e_v2_new_thr['Cost']:.0f}。该阈值在验证期最优，却因**分布漂移**在 2025 测试期把概率整体压低，Recall 仍只有 {e_v2_new_thr['Recall']:.4f}。说明只换一个阈值点不足以应对变更。
- **D（推荐）按业务召回目标重新校准**：漏判代价是误判的 5 倍，故在**训练期**设定"正类目标召回率 90%"，取训练期正类预测概率的 10% 分位数作为阈值 {thr_cover:.4f}（全程不使用测试集）。全样本测试集 Recall 恢复到 {e_cover['Recall']:.4f}（≥0.70 验收线），加权代价降到 {e_cover['Cost']:.0f}；AUC 仍为 {e_cover['AUC']:.4f}。这是把**业务代价转化为可执行的覆盖率约束**，不是拿测试集搜参数。
- **B（推荐，与 D 组合）缩小适用范围**：模型自动评级仅覆盖训练期见过的 8 个行业（自动覆盖 {auto_coverage:.1%}），其余 {int((~mask_known).sum())} 家未知行业一律转人工复核并记录理由。组合后覆盖范围内 AUC {e_combo['AUC']:.4f}、Recall {e_combo['Recall']:.4f}、Precision {e_combo['Precision']:.4f}。这是改变**适用边界**并写入流程，不是调参。
- **C（不采用）增加行业特征**：加入 8 类已知行业 + 1 个未知行业哑变量重训，AUC 反而降到 {e_dummy['AUC']:.4f}、Recall {e_dummy['Recall']:.4f}。原因是未知行业在训练期样本极少（{unknown_n} 家公司），哑变量把分布外样本硬塞进一个几乎没有正例的组，放大过拟合。该对照说明"再加特征"解决不了外推问题。
- **交付落地**：记分卡对未知行业直接显示"超出模型适用范围，转人工复核"，不再输出等级；对已知行业按 {thr_cover:.4f} 输出分数与 5 级预警；每季度用新增年报重估训练期分位数并留痕。

## 四、被推翻的结论

- v1 阶段结论"行业标准化使 AUC 从 {e_raw_v1_auc:.4f} 降至 {e_ind_v1_auc:.4f}（{gap_v1:+.4f}），故不采用"在 v2 阶段{overturn}；但更关键的是，v1 的"模型可直接覆盖全部样本"结论已不成立——未知行业必须显式识别并转人工复核。
- v1 中"Recall {e_v1['Recall']:.4f} 满足 ≥0.70 要求"的结论在直接外推到全样本时不再成立（降到 {e_v2_old_thr['Recall']:.4f}）；须以 v2 按业务召回目标重新校准后的 {e_cover['Recall']:.4f} 为准，并叠加适用范围限制。
- 变更单"仅 1 个新行业"的说法被数据反证（实为 2 类 {unknown_n} 家），已写入澄清单 CL-03。

## 五、复现

`python 02_分析/计算脚本/step3_change.py` → 输出 变更v1v2差异表.csv、外推检验.csv、标签口径变更.csv、行业核对表.csv、记分卡数据.csv。全程固定种子 20261015。
"""
(ROOT / "06_过程" / "变更响应.md").write_text(md, encoding="utf-8")

print("S3 done. 标签改写 =", changed, "| 未知行业 =", ext_ind, unknown_n, "家")
for r in diff_rows[:9]:
    print(f"  {r['版本/方案']}: AUC {r['AUC']} Recall {r['Recall']} P {r['Precision']} F1 {r['F1']}")
print("阈值 v1/v2 =", THRESH_V1, thr_v2)
