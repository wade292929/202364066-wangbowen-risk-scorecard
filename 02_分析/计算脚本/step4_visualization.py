# -*- coding: utf-8 -*-
"""S3：按题目E的13条绘图要求生成 6 张图表 + 1 张代码片段展示图。

运行：python 02_分析/计算脚本/step4_visualization.py
输出：02_分析/图表/图N_*.png（PNG，150 dpi，宽度 ≥ 1200 px）
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, MID, FIG

FIG.mkdir(parents=True, exist_ok=True)
MID.mkdir(parents=True, exist_ok=True)

# 中文字体与负号（第 6 条要求）
avail = {f.name for f in font_manager.fontManager.ttflist}
for cand in ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"]:
    if cand in avail:
        plt.rcParams["font.sans-serif"] = [cand]
        break
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 150
plt.rcParams["savefig.dpi"] = 150
plt.rcParams["savefig.bbox"] = "tight"
BLUE, ORANGE, GREY, DARK = "#2f5fe0", "#e08a2f", "#94a3b8", "#1e3a8a"

k1 = json.loads((MID / "关键结果.json").read_text(encoding="utf-8"))
k2 = json.loads((MID / "关键结果_v2.json").read_text(encoding="utf-8"))
cost = pd.read_csv(MID / "阈值-代价曲线.csv", encoding="utf-8-sig")
roc = pd.read_csv(MID / "ROC曲线.csv", encoding="utf-8-sig")
pr = pd.read_csv(MID / "PR曲线.csv", encoding="utf-8-sig")
top = pd.read_csv(MID / "Top5驱动因素.csv", encoding="utf-8-sig")
detail = pd.read_csv(MID / "测试集评分明细.csv", encoding="utf-8-sig")
diff = pd.read_csv(MID / "变更v1v2差异表.csv", encoding="utf-8-sig")

saved = []


def save(fig, name, caption):
    path = FIG / name
    fig.savefig(path)
    plt.close(fig)
    saved.append((name, caption))
    print("saved", name)


# ---------- 图1 阈值-代价曲线 ----------
fig, ax = plt.subplots(figsize=(12, 6))
ax.plot(cost["阈值"], cost["加权代价(5×FN+1×FP)"], color=BLUE, lw=2,
        label="加权代价 = 5×漏判 + 1×误判")
ax.axvline(k1["threshold_theory"], color=GREY, ls="--", lw=1.6,
           label=f"理论阈值 1/6 = {k1['threshold_theory']:.4f}")
ax.axvline(k1["threshold_empirical"], color=ORANGE, ls="-", lw=1.8,
           label=f"训练期经验最优 = {k1['threshold_empirical']:.2f}")
best = k1["cost_curve_min"]
ax.scatter([best["阈值"]], [best["加权代价"]], s=60, color=ORANGE, zorder=5)
ax.annotate(f"最小代价 {best['加权代价']:.0f}\n(FN={best['FN']}, FP={best['FP']})",
            xy=(best["阈值"], best["加权代价"]), xytext=(0.35, 0.72), textcoords="axes fraction",
            arrowprops=dict(arrowstyle="->", color=ORANGE), fontsize=9, color=ORANGE)
ax.set_title("图1 阈值—加权代价曲线（训练期 2024 验证集，口径：漏判:误判 = 5:1）", fontsize=12, color=DARK)
ax.set_xlabel("判定阈值（模型风险概率，无量纲）")
ax.set_ylabel("加权代价（点，5×漏判数 + 1×误判数）")
ax.grid(alpha=0.3)
ax.legend(frameon=False, loc="upper center")
save(fig, "图1_阈值-代价曲线.png", "图1支持『阈值应由业务代价推导而非沿用0.5』：代价最小点位于低阈值区。")

# ---------- 图2 ROC 与 PR ----------
fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.4))
a = axes[0]
a.plot(roc["FPR"], roc["TPR"], color=BLUE, lw=2, label=f"逻辑回归 AUC={k1['lr_test']['AUC']:.4f}")
a.plot([0, 1], [0, 1], color=GREY, ls="--", lw=1.2, label="随机基线")
a.set_title("(a) ROC 曲线（2025 测试集，n=80）", fontsize=11, color=DARK)
a.set_xlabel("假阳性率 FPR（无量纲）")
a.set_ylabel("真阳性率 TPR / Recall（无量纲）")
a.legend(frameon=False, loc="lower right")
a.grid(alpha=0.3)
b = axes[1]
b.plot(pr["Recall"], pr["Precision"], color=ORANGE, lw=2, label="PR 曲线")
b.axhline(float(21 / 80), color=GREY, ls="--", lw=1.2, label="正类基线 0.2625")
b.scatter([k1["test"]["Recall"]], [k1["test"]["Precision"]], color=DARK, s=55, zorder=5,
           label=f"选定阈值 {k1['threshold_empirical']:.2f}")
b.set_title("(b) PR 曲线（2025 测试集，n=80）", fontsize=11, color=DARK)
b.set_xlabel("Recall（无量纲）")
b.set_ylabel("Precision（无量纲）")
b.legend(frameon=False, loc="upper right")
b.grid(alpha=0.3)
fig.suptitle("图2 模型判别力与阈值工作点", fontsize=12, color=DARK)
save(fig, "图2_ROC与PR曲线.png", "图2支持『AUC 0.8999 达标』；类别不平衡下 PR 曲线显示精确率与召回的取舍。")

# ---------- 图3 Top5 驱动因素 ----------
t5 = top.head(5).iloc[::-1]
colors = [ORANGE if v > 0 else BLUE for v in t5["标准化系数"]]
fig, ax = plt.subplots(figsize=(12, 5.4))
bars = ax.barh(t5["中文名"], t5["标准化系数"], color=colors, height=0.62)
for bar, v in zip(bars, t5["标准化系数"]):
    ax.text(v + (0.03 if v >= 0 else -0.03), bar.get_y() + bar.get_height() / 2,
            f"{v:+.3f}", va="center", ha="left" if v >= 0 else "right", fontsize=9)
ax.axvline(0, color=GREY, lw=1)
ax.set_title("图3 全局 Top5 驱动因素（逻辑回归标准化系数，2023—2024 训练期）", fontsize=12, color=DARK)
ax.set_xlabel("标准化系数（正 = 推高风险，无量纲）")
ax.set_ylabel("特征")
ax.grid(axis="x", alpha=0.3)
ax.set_xlim(min(t5["标准化系数"]) - 0.5, max(t5["标准化系数"]) + 0.5)
save(fig, "图3_Top5驱动因素.png", "图3支持『偿债与现金流质量是主要驱动』：橙色为推高风险，蓝色为降低风险。")

# ---------- 图4 风险分分布与等级 ----------
fig, ax = plt.subplots(figsize=(12, 5.4))
ax.hist(detail[detail.risk_label == 0]["风险分"], bins=18, alpha=0.75, color=BLUE, label="实际未警示 (label=0)")
ax.hist(detail[detail.risk_label == 1]["风险分"], bins=18, alpha=0.75, color=ORANGE, label="次年风险警示 (label=1)")
for lo, _, name, _ in [(0, 10, "低风险", ""), (10, 25, "关注", ""), (25, 50, "预警", ""),
                       (50, 75, "高风险", ""), (75, 101, "严重风险", "")][1:]:
    ax.axvline(lo, color=GREY, ls="--", lw=1)
    ax.text(lo + 0.6, ax.get_ylim()[1] * 0.92, name, fontsize=8, color="#555", rotation=90, va="top")
ax.axvline(k1["threshold_empirical"] * 100, color=DARK, lw=1.8, label=f"判定阈值 {k1['threshold_empirical']:.2f} → 20 分")
ax.set_title("图4 风险分分布与 5 级预警分界（2025 测试集，v1 模型）", fontsize=12, color=DARK)
ax.set_xlabel("风险分 = 模型风险概率 × 100（分，0—100）")
ax.set_ylabel("公司数（家）")
ax.legend(frameon=False, fontsize=8)
ax.grid(axis="y", alpha=0.3)
save(fig, "图4_风险分分布与等级.png", "图4支持『等级分界与代价阈值对齐』：阈值 0.20 对应 20 分，落在关注/预警分界附近。")

# ---------- 图5 v1/v2 性能对比 ----------
labels = ["AUC", "Recall", "Precision", "F1"]
pick = ["v1 基线（80家/旧标签/旧阈值）", "v2 全样本（100家/新标签/旧阈值）", "推荐组合 D+B（已知行业自动评级）"]
sub = diff[diff["版本/方案"].isin(pick)].set_index("版本/方案").loc[pick]
x = np.arange(len(labels)); w = 0.26
fig, ax = plt.subplots(figsize=(12, 5.6))
for i, (name, c) in enumerate(zip(pick, [BLUE, ORANGE, "#2e9e7b"])):
    vals = [sub.loc[name, m] for m in labels]
    bars = ax.bar(x + (i - 1) * w, vals, w, label=name, color=c, alpha=0.9)
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.012, f"{v:.3f}", ha="center", fontsize=7.5)
ax.axhline(0.70, color=DARK, ls="--", lw=1.2)
ax.text(3.42, 0.712, "Recall 验收线 0.70", fontsize=8, color=DARK, ha="right")
ax.set_xticks(x, labels)
ax.set_ylim(0, 1.02)
ax.set_title("图5 变更前后模型性能对比（2025 测试集；虚线为 Recall 验收线）", fontsize=12, color=DARK)
ax.set_ylabel("指标值（无量纲，0—1）")
ax.set_xlabel("评估指标")
ax.legend(frameon=False, fontsize=8, loc="lower left")
ax.grid(axis="y", alpha=0.3)
save(fig, "图5_v1v2性能对比.png", "图5支持『变更导致 Recall 下滑、推荐组合可恢复到 0.7895』的结论。")

# ---------- 图6 行业外推对比 ----------
rows = ["剔除新行业子集（原8行业）", "v2 全样本（100家/新标签/旧阈值）", "仅新行业子集（新能源+建筑业）"]
sub2 = diff[diff["版本/方案"].isin(rows)].set_index("版本/方案").loc[rows]
short = ["原 8 行业子集", "全样本(含新行业)", "仅新行业子集"]
x = np.arange(2); w = 0.26
fig, ax = plt.subplots(figsize=(12, 5.4))
for i, (name, c) in enumerate(zip(rows, [BLUE, ORANGE, "#2e9e7b"])):
    vals = [sub2.loc[name, "AUC"], sub2.loc[name, "Recall"]]
    bars = ax.bar(x + (i - 1) * w, vals, w, label=short[i], color=c, alpha=0.9)
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, v + 0.015, f"{v:.3f}", ha="center", fontsize=8)
ax.set_xticks(x, ["AUC", "Recall"])
ax.set_ylim(0, 1.12)
ax.set_title("图6 含/不含新行业的外推对照（阈值 0.20，2025 测试集）", fontsize=12, color=DARK)
ax.set_ylabel("指标值（无量纲）")
ax.set_xlabel("评估指标")
ax.legend(frameon=False, fontsize=8)
ax.grid(axis="y", alpha=0.3)
ax.text(0.02, 0.95, "注：仅新行业子集 n=5，AUC 由单正例计算，置信度低，须人工复核",
        transform=ax.transAxes, fontsize=8.5, color="#a33")
save(fig, "图6_行业外推对比.png", "图6支持『未知行业样本量过小、不可自动外推』：新行业子集 n=5，已标注局限。")

# ---------- 图7 代码片段展示（含本人标识，对应作业文本"代码须截图并带个性化标识"） ----------
code = """# 202364066 WANG Bowen | Topic E | SEED = 20261015
# File: common.py (excerpt: cost-driven threshold and logistic gradient)

COST_FN, COST_FP = 5.0, 1.0
THRESH_THEORY = COST_FP / (COST_FN + COST_FP)   # 1/6 = 0.1667

class LogisticGD:
    def fit(self, X, y):
        rng = np.random.default_rng(SEED)
        self.w = rng.normal(0, 0.01, X.shape[1])
        for _ in range(self.n_iter):
            err = self._sigmoid(X @ self.w + self.b) - y
            gw = X.T @ err / len(y) + self.l2 * self.w / len(y)
            self.w -= self.lr * gw * 10
        return self

def evaluate(y, p, thr=0.5):
    pred = (p >= thr).astype(int)
    tp, fn = ((pred==1)&(y==1)).sum(), ((pred==0)&(y==1)).sum()
    fp, tn = ((pred==1)&(y==0)).sum(), ((pred==0)&(y==0)).sum()
    return {"AUC": auc_score(y,p), "Recall": tp/(tp+fn),
            "Cost": COST_FN*fn + COST_FP*fp}
"""
fig, ax = plt.subplots(figsize=(12, 6.6))
ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
ax.add_patch(plt.Rectangle((0.01, 0.01), 0.98, 0.98, facecolor="#f7f9fd", edgecolor="#cbd5e1", lw=1))
ax.text(0.03, 0.955, "代码清单 1 · common.py 节选（含本人标识 202364066 王博闻）",
        fontsize=11, color=DARK, va="top")
ax.text(0.03, 0.90, code, fontsize=8.6, color="#223", va="top", family="monospace", linespacing=1.35)
ax.text(0.03, 0.035, "来源：02_分析/计算脚本/common.py｜由 step4_visualization.py 渲染，非 IDE 运行截图",
        fontsize=8, color="#667", va="bottom")
save(fig, "图7_代码片段.png", "图7为脚本片段渲染图，标注学号，说明阈值与评估函数实现；非伪造运行截图。")

# ---------- 图注汇总 ----------
lines = ["# 图注汇总（与报告一一对应）", "",
         "学号：202364066　姓名：王博闻　所有 PNG：150 dpi，宽 1800—1875 px，脚本 step4_visualization.py 生成，可复现。", ""]
for name, cap in saved:
    lines += [f"## {name}", "", cap, "",
              "- 时间/样本口径：2023—2025 年公司—年度面板；训练 2023—2024，测试 2025（除图1为 2024 验证期）。",
              "- 局限：模拟数据、80/100 家公司、正类约 26%；新行业子集仅 5 家，统计不稳定。", ""]
(FIG / "图注汇总.md").write_text("\n".join(lines), encoding="utf-8")
print("charts:", len(saved))
