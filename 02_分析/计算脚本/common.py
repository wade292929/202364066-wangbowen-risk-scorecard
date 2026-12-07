# -*- coding: utf-8 -*-
"""题目E 公共模块：数据装载、特征工程、模型与评估。

学号 202364066 王博闻 | 《人工智能工具应用实践》期末大作业
所有路径均由本文件位置推导，不含硬编码绝对路径；随机种子固定为 20261015。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "01_数据" / "原始数据"
CLEAN = ROOT / "01_数据" / "清洗后数据"
MID = ROOT / "02_分析" / "中间结果"
FIG = ROOT / "02_分析" / "图表"
SEED = 20261015
COST_FN, COST_FP = 5.0, 1.0          # 漏判 : 误判 = 5 : 1
THRESH_THEORY = COST_FP / (COST_FN + COST_FP)   # 1/6 ≈ 0.1667

# 六类共 23 个候选特征（业务含义见 02_分析/指标口径卡.csv）
FEATURES = [
    "lev", "cur_ratio", "cash_ratio", "icr", "wc_ratio",                 # 偿债
    "roa", "roe", "gross_margin", "net_margin", "ebit_margin",             # 盈利
    "asset_turnover", "recv_turnover", "inv_turnover", "rev_growth", "np_growth",  # 营运
    "ocf_debt", "ocf_rev", "ocf_np",                                     # 现金流
    "audit_opinion", "pledge_ratio",                                      # 治理/外部信号
    "log_assets", "log_revenue", "listing_age",                          # 规模与结构
]
FEATURE_CN = {
    "lev": "资产负债率", "cur_ratio": "流动比率", "cash_ratio": "现金比率",
    "icr": "利息保障倍数", "wc_ratio": "营运资金比率",
    "roa": "总资产收益率", "roe": "净资产收益率", "gross_margin": "毛利率",
    "net_margin": "净利率", "ebit_margin": "EBIT利润率",
    "asset_turnover": "总资产周转率", "recv_turnover": "应收账款周转率",
    "inv_turnover": "存货周转率", "rev_growth": "营收同比增速", "np_growth": "净利润同比增速",
    "ocf_debt": "经营现金流/总负债", "ocf_rev": "经营现金流/营收", "ocf_np": "盈利现金含量",
    "audit_opinion": "非标审计意见", "pledge_ratio": "控股股东质押比例",
    "log_assets": "总资产对数", "log_revenue": "营收对数", "listing_age": "上市年限",
}
FEATURE_CLASS = {
    "偿债能力": ["lev", "cur_ratio", "cash_ratio", "icr", "wc_ratio"],
    "盈利能力": ["roa", "roe", "gross_margin", "net_margin", "ebit_margin"],
    "营运效率": ["asset_turnover", "recv_turnover", "inv_turnover", "rev_growth", "np_growth"],
    "现金流质量": ["ocf_debt", "ocf_rev", "ocf_np"],
    "治理与外部信号": ["audit_opinion", "pledge_ratio"],
    "规模与结构": ["log_assets", "log_revenue", "listing_age"],
}

INDUSTRY_ALIAS = {"房地产业": "房地产"}   # 增量数据中出现的同义行业名，统一到原 8 类


def load_panel(include_ext: bool = False, label_rule: str = "original") -> pd.DataFrame:
    """装载公司信息 + 财务面板；label_rule='original'|'first_only'（变更单新口径）。"""
    ci = pd.read_csv(RAW / "company_info.csv", encoding="utf-8-sig")
    fp = pd.read_csv(RAW / "financial_panel.csv", encoding="utf-8-sig")
    ci["_batch"] = "初始80家"
    if include_ext:
        ci2 = pd.read_csv(RAW / "company_info_ext.csv", encoding="utf-8-sig")
        fp2 = pd.read_csv(RAW / "financial_panel_ext.csv", encoding="utf-8-sig")
        ci2["_batch"] = "第三步增量20家"
        ci = pd.concat([ci, ci2], ignore_index=True)
        fp = pd.concat([fp, fp2], ignore_index=True)
    ci["industry"] = ci["industry"].replace(INDUSTRY_ALIAS)
    df = fp.merge(ci[["company_id", "company_name", "industry", "region",
                      "listing_year", "employees", "_batch"]], on="company_id", how="left")
    df = df.sort_values(["company_id", "year"]).reset_index(drop=True)
    if label_rule == "first_only":
        # 新口径：同一公司连续两年被警示，只保留首次年度为 1
        prev = df.groupby("company_id")["risk_label"].shift(1).fillna(0)
        consecutive = (df["risk_label"] == 1) & (prev == 1)
        df["risk_label_raw"] = df["risk_label"].copy()
        df.loc[consecutive, "risk_label"] = 0
        df["label_changed"] = consecutive.astype(int)
    else:
        df["label_changed"] = 0
    return df


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """由原始报表项目构造 23 个比率/规模特征。缺失保持 NaN，绝不填 0。"""
    d = df.copy()
    g = lambda a, b: d[a] / d[b].replace(0, np.nan)
    d["lev"] = g("total_liabilities", "total_assets")
    d["cur_ratio"] = g("current_assets", "current_liabilities")
    d["cash_ratio"] = g("cash", "current_liabilities")
    d["icr"] = (d["ebit"] / d["interest_expense"].replace(0, np.nan)).clip(-50, 50)
    d["wc_ratio"] = (d["current_assets"] - d["current_liabilities"]) / d["total_assets"].replace(0, np.nan)
    d["roa"] = g("net_profit", "total_assets")
    d["roe"] = g("net_profit", "equity")
    d["gross_margin"] = g("gross_profit", "revenue")
    d["net_margin"] = g("net_profit", "revenue")
    d["ebit_margin"] = g("ebit", "revenue")
    d["asset_turnover"] = g("revenue", "total_assets")
    d["recv_turnover"] = g("revenue", "receivables")
    d["inv_turnover"] = g("revenue", "inventory")
    d["rev_growth"] = (d["revenue"] - d["revenue_prev"]) / d["revenue_prev"].abs().replace(0, np.nan)
    d["np_growth"] = (d["net_profit"] - d["net_profit_prev"]) / d["net_profit_prev"].abs().replace(0, np.nan)
    d["ocf_debt"] = g("operating_cash_flow", "total_liabilities")
    d["ocf_rev"] = g("operating_cash_flow", "revenue")
    d["ocf_np"] = d["operating_cash_flow"] / d["net_profit"].abs().replace(0, np.nan)
    d["log_assets"] = np.log1p(d["total_assets"].clip(lower=0))
    d["log_revenue"] = np.log1p(d["revenue"].clip(lower=0))
    d["listing_age"] = (d["year"] - d["listing_year"]).clip(lower=0)
    for c in FEATURES:
        d[c] = d[c].replace([np.inf, -np.inf], np.nan)
    return d


class Preprocessor:
    """只拟合训练期：中位数填补 -> 1%/99% 缩尾 -> 标准化（可选行业标准化）。"""

    def __init__(self, industry_norm: bool = False):
        self.industry_norm = industry_norm
        self.median = None
        self.lo = None
        self.hi = None
        self.mu = None
        self.sd = None
        self.ind_stats = None

    def fit(self, d: pd.DataFrame):
        self.median = d[FEATURES].median(numeric_only=True)
        f = d[FEATURES].fillna(self.median)
        self.lo, self.hi = f.quantile(0.01), f.quantile(0.99)
        f = f.clip(self.lo, self.hi, axis=1)
        if self.industry_norm:
            tmp = f.copy()
            tmp["industry"] = d["industry"].values
            self.ind_stats = tmp.groupby("industry")[FEATURES].agg(["mean", "std"]).replace(0, np.nan)
            f = self._industry_z(tmp)
        self.mu, self.sd = f.mean(), f.std(ddof=0).replace(0, 1.0)
        return self

    def _industry_z(self, tmp: pd.DataFrame) -> pd.DataFrame:
        out = tmp[FEATURES].astype(float).copy()
        overall = out.median(numeric_only=True)
        for ind, grp in tmp.groupby("industry"):
            idx = grp.index
            if ind in self.ind_stats.index:
                block = self.ind_stats.loc[ind]
                mu = block.xs("mean", level=1).reindex(FEATURES).astype(float).fillna(overall)
                sd = block.xs("std", level=1).reindex(FEATURES).astype(float).fillna(1.0).replace(0, 1.0)
            else:  # 训练期未出现的行业（如新能源）：用全样本口径，避免用测试期统计量
                mu, sd = overall, pd.Series(1.0, index=FEATURES)
            out.loc[idx] = (out.loc[idx] - mu) / sd
        return out

    def transform(self, d: pd.DataFrame) -> np.ndarray:
        f = d[FEATURES].fillna(self.median).clip(self.lo, self.hi, axis=1)
        if self.industry_norm:
            tmp = f.copy()
            tmp["industry"] = d["industry"].values
            f = self._industry_z(tmp)
        return ((f - self.mu) / self.sd).values.astype(float)


class LogisticGD:
    """L2 逻辑回归（梯度下降），输入为已标准化特征。系数用于全局/个案解释。"""

    def __init__(self, l2: float = 0.05, lr: float = 0.15, n_iter: int = 4000):
        self.l2, self.lr, self.n_iter = l2, lr, n_iter
        self.w = None
        self.b = 0.0

    @staticmethod
    def _sigmoid(z):
        return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))

    def fit(self, X, y):
        rng = np.random.default_rng(SEED)
        n, p = X.shape
        self.w = rng.normal(0, 0.01, p)
        for _ in range(self.n_iter):
            z = X @ self.w + self.b
            err = self._sigmoid(z) - y
            gw = X.T @ err / n + self.l2 * self.w / n
            gb = err.mean()
            self.w -= self.lr * gw * 10
            self.b -= self.lr * gb * 10
        return self

    def predict_proba(self, X):
        return self._sigmoid(X @ self.w + self.b)


class CART:
    """CART 决策树（Gini），固定深度与叶节点最小样本数，输出叶节点概率。"""

    def __init__(self, max_depth: int = 4, min_leaf: int = 8):
        self.max_depth, self.min_leaf = max_depth, min_leaf
        self.tree = None

    def fit(self, X, y):
        self.tree = self._grow(X, y, 0)
        return self

    def _grow(self, X, y, depth):
        p = (y.sum() + 1.0) / (len(y) + 2.0)   # Laplace 平滑
        if depth >= self.max_depth or len(y) < 2 * self.min_leaf or len(np.unique(y)) == 1:
            return {"leaf": True, "p": p, "n": len(y)}
        best = None
        for j in range(X.shape[1]):
            col = X[:, j]
            cand = np.unique(np.quantile(col, np.linspace(0.1, 0.9, 9))) if len(col) > 10 else np.unique(col)
            for t in cand:
                mask = col <= t
                if mask.sum() < self.min_leaf or (~mask).sum() < self.min_leaf:
                    continue
                g = (mask.sum() * self._gini(y[mask]) + (~mask).sum() * self._gini(y[~mask])) / len(y)
                if best is None or g < best[0] - 1e-12:
                    best = (g, j, float(t))
        if best is None:
            return {"leaf": True, "p": p, "n": len(y)}
        _, j, t = best
        mask = X[:, j] <= t
        return {"leaf": False, "j": j, "t": t,
                "left": self._grow(X[mask], y[mask], depth + 1),
                "right": self._grow(X[~mask], y[~mask], depth + 1)}

    @staticmethod
    def _gini(y):
        if len(y) == 0:
            return 0.0
        q = y.mean()
        return 2 * q * (1 - q)

    def predict_proba(self, X):
        out = np.zeros(len(X))
        for i, row in enumerate(X):
            node = self.tree
            while not node["leaf"]:
                node = node["left"] if row[node["j"]] <= node["t"] else node["right"]
            out[i] = node["p"]
        return out

    def describe(self):
        lines = []
        def walk(n, depth=0, prefix="ROOT"):
            if n["leaf"]:
                lines.append(f"{'  '*depth}{prefix}: 叶节点 n={n['n']} p={n['p']:.3f}")
                return
            lines.append(f"{'  '*depth}{prefix}: {FEATURE_CN[FEATURES[n['j']]]} <= {n['t']:.3f}")
            walk(n["left"], depth+1, "L")
            walk(n["right"], depth+1, "R")
        walk(self.tree)
        return "\n".join(lines)


def auc_score(y, p):
    y = np.asarray(y); p = np.asarray(p)
    n1, n0 = (y == 1).sum(), (y == 0).sum()
    if n1 == 0 or n0 == 0:
        return float("nan")
    r = pd.Series(p).rank(method="average").values
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def evaluate(y, p, thr=0.5):
    y = np.asarray(y); p = np.asarray(p)
    pred = (p >= thr).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum()); fn = int(((pred == 0) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    rec = tp / (tp + fn) if tp + fn else 0.0
    prec = tp / (tp + fp) if tp + fp else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {"AUC": auc_score(y, p), "Recall": rec, "Precision": prec, "F1": f1,
            "TP": tp, "FN": fn, "FP": fp, "TN": tn, "Threshold": thr,
            "Cost": COST_FN * fn + COST_FP * fp}


def curve_points(y, p):
    """返回 ROC、PR、阈值-代价曲线的点（阈值 0.02~0.98）。"""
    thrs = np.round(np.arange(0.02, 0.991, 0.01), 4)
    roc, pr, cost = [], [], []
    y = np.asarray(y)
    for t in thrs:
        e = evaluate(y, p, t)
        roc.append((1 - e["TN"] / max(e["TN"] + e["FP"], 1), e["Recall"], t))
        pr.append((e["Recall"], e["Precision"], t))
        cost.append((t, e["Cost"], e["FN"], e["FP"]))
    return roc, pr, cost


def score_of(p):
    return float(np.clip(p * 100, 0, 100))


GRADE_BANDS = [(0, 10, "低风险", "常规季度复核"),
               (10, 25, "关注", "抽样核查"),
               (25, 50, "预警", "人工复核财务明细"),
               (50, 75, "高风险", "专项评审、暂缓新增授信"),
               (75, 101, "严重风险", "立即复核并暂停新增授信")]


def grade_of(score):
    for lo, hi, name, action in GRADE_BANDS:
        if lo <= score < hi:
            return name, action
    return GRADE_BANDS[-1][2], GRADE_BANDS[-1][3]


def top_contributors(pre: Preprocessor, model: LogisticGD, row: pd.Series, k=3):
    """个案解释：标准化特征 × 系数 = 对该样本风险分的线性贡献。"""
    X = pre.transform(pd.DataFrame([row]))[0]
    contrib = X * model.w
    order = np.argsort(-np.abs(contrib))[:k]
    return [(FEATURES[i], FEATURE_CN[FEATURES[i]], float(contrib[i]),
             float(row[FEATURES[i]]) if pd.notna(row[FEATURES[i]]) else None) for i in order]
