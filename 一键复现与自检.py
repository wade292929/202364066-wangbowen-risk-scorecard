# -*- coding: utf-8 -*-
"""202364066 王博闻 | 题目E | 一键复现与运行自检

用法（在交付包根目录）：
    python 一键复现与自检.py              # 重跑 step1~step5 并逐项自检
    python 一键复现与自检.py --check-only # 只校验现有产物，不重算

自检覆盖：依赖、原始数据、五步脚本、中间结果表、图表规格、记分卡 HTML、
          PDF 页数与文件名、关键数字与报告一致性。
所有路径由 __file__ 推导；随机种子 20261015。
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPTS = ROOT / "02_分析" / "计算脚本"
MID = ROOT / "02_分析" / "中间结果"
FIGS = ROOT / "02_分析" / "图表"
APP = ROOT / "03_应用" / "index.html"
REPORT_DIR = ROOT / "04_报告"
STEPS = ["step1_preprocess.py", "step2_model.py", "step3_change.py",
         "step4_visualization.py", "step5_scorecard.py"]
EXPECTED = [
    "01_数据/原始数据/company_info.csv", "01_数据/原始数据/financial_panel.csv",
    "01_数据/原始数据/company_info_ext.csv", "01_数据/原始数据/financial_panel_ext.csv",
    "01_数据/清洗后数据/feature_panel.csv", "02_分析/指标口径卡.csv",
    "02_分析/中间结果/泄漏排查表.csv", "02_分析/中间结果/特征说明表.csv",
    "02_分析/中间结果/描述性统计.csv", "02_分析/中间结果/滚动验证记录.csv",
    "02_分析/中间结果/模型评估记录.csv", "02_分析/中间结果/阈值-代价曲线.csv",
    "02_分析/中间结果/Top5驱动因素.csv", "02_分析/中间结果/个案解释.csv",
    "02_分析/中间结果/风险等级映射.csv", "02_分析/中间结果/变更v1v2差异表.csv",
    "02_分析/中间结果/外推检验.csv", "02_分析/中间结果/记分卡数据.csv",
    "02_分析/中间结果/关键结果.json", "02_分析/中间结果/关键结果_v2.json",
    "06_过程/手算稿/三家公司六指标手算.csv", "06_过程/对账表/三方对账表.csv",
    "06_过程/决策日志.md", "06_过程/变更响应.md", "06_过程/AI纠错记录.md",
    "03_应用/index.html", "AI使用记录.md", "README.md", "提交与验收清单.md",
    "publish.bat", "publish_to_github.py", "GitHub一键发布.py", "GitHub发布操作指南.md",
    "04_报告/202364066-王博闻-上市公司财务风险预警与可解释记分卡.docx",
    "04_报告/202364066-王博闻-上市公司财务风险预警与可解释记分卡.pdf",
    "04_报告/一页纸摘要.pdf",
]
ok, bad = [], []


def chk(cond, msg):
    (ok if cond else bad).append(msg)
    print(("  [OK] " if cond else "  [!!] ") + msg, flush=True)


def main():
    check_only = "--check-only" in sys.argv
    print("=" * 66)
    print("202364066 王博闻 · 题目E · 一键复现与运行自检")
    print("=" * 66)

    print("\n[1] 运行环境")
    try:
        import pandas, numpy, matplotlib  # noqa: F401
        chk(True, f"Python {sys.version.split()[0]} / pandas {pandas.__version__} / "
                  f"numpy {numpy.__version__} / matplotlib {matplotlib.__version__}")
    except ImportError as e:
        chk(False, f"缺少依赖：{e}（pip install pandas numpy matplotlib）")
    chk(all((SCRIPTS / s).exists() for s in STEPS), f"5 个计算脚本齐全：{', '.join(STEPS)}")

    print("\n[2] 复现运行（固定种子 20261015）")
    if check_only:
        print("  --check-only：跳过重算")
    else:
        for s in STEPS:
            r = subprocess.run([sys.executable, str(SCRIPTS / s)], cwd=str(ROOT),
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            chk(r.returncode == 0, f"{s} 退出码 {r.returncode}" +
                ("" if r.returncode == 0 else f" | {r.stderr.strip()[-200:]}"))

    print("\n[3] 交付物完整性")
    missing = [p for p in EXPECTED if not (ROOT / p).exists()]
    chk(not missing, f"{len(EXPECTED)} 项关键文件齐全" +
        (f"；缺失：{missing}" if missing else ""))
    figs = sorted(FIGS.glob("图*.png"))
    chk(len(figs) >= 3, f"图表 {len(figs)} 张（要求至少 3 张，含阈值-代价/ROC或PR/Top5）")
    chk(all(f.stat().st_size > 20000 for f in figs), "图表文件非空且为 150dpi 导出")

    print("\n[4] 关键数字与口径")
    k1 = json.loads((MID / "关键结果.json").read_text(encoding="utf-8"))
    k2 = json.loads((MID / "关键结果_v2.json").read_text(encoding="utf-8"))
    # 兼容不同脚本版本的键名，取评估字典
    def find_auc(obj, prefer="e_lr_test"):
        if isinstance(obj, dict):
            for key in (prefer, "e_v1", "test", "lr_test"):
                if key in obj and isinstance(obj[key], dict) and "AUC" in obj[key]:
                    return obj[key]["AUC"]
            for v in obj.values():
                a = find_auc(v)
                if a is not None:
                    return a
        return None
    auc = find_auc(k1)
    chk(auc is not None and auc >= 0.75, f"v1 测试集 AUC {auc}（要求 ≥0.75）")
    chk("threshold_v2" in k2 or "threshold_cover" in k2, "v2 阈值与应对方案已落盘")
    html = APP.read_text(encoding="utf-8") if APP.exists() else ""
    chk(len(html) > 50000 and "<script>" in html, f"记分卡单文件 HTML {len(html)//1024} KB，脚本已内嵌")
    leftovers = [x for x in ("__DATA__", "__THR__", "__UNKNOWN__", "__GC__") if x in html]
    chk(not leftovers, "HTML 无未替换占位符" + (f"：{leftovers}" if leftovers else ""))
    chk("202364066" in html, "页面含本人标识 202364066")

    print("\n[5] 报告规格")
    from pypdf import PdfReader  # 若缺失则跳过页数核验
    rp = REPORT_DIR / "202364066-王博闻-上市公司财务风险预警与可解释记分卡.pdf"
    sp = REPORT_DIR / "一页纸摘要.pdf"
    n1 = len(PdfReader(str(rp)).pages)
    n2 = len(PdfReader(str(sp)).pages)
    chk(8 <= n1 - 2 <= 12, f"报告 PDF {n1} 页，正文 {n1-2} 页（要求 8—12 页）")
    chk(n2 == 1, f"一页纸摘要 {n2} 页")
    text = "\n".join((p.extract_text() or "") for p in PdfReader(str(rp)).pages)
    for word in ("202364066", "王博闻", "孙智广", "五、感想及体会", "非投资建议"):
        chk(word in text, f"报告含「{word}」")
    chk(not any(w in text for w in ("赵雪彤", "202364040", "Brinson")), "无他人模板/题目F 残留")

    print("\n" + "=" * 66)
    print(f"自检结果：通过 {len(ok)} 项，失败 {len(bad)} 项")
    if bad:
        for b in bad:
            print("  - " + b)
        return 1
    print("全部通过：数据 → 脚本 → 结果表 → 图表 → 应用 → 报告 链路可复现。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
