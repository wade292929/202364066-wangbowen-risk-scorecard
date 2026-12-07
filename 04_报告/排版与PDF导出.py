# -*- coding: utf-8 -*-
"""202364066 王博闻 | 题目E | 报告排版收紧与 PDF 导出（可复现）

用法（在 04_报告 目录下，Windows + Microsoft Word / WPS）：
    python 排版与PDF导出.py                 # 对定稿 docx 直接导出 PDF（幂等）
    python 排版与PDF导出.py --from-draft    # 由初稿重排为定稿，再导出 PDF

排版口径（对应《01_交付包结构.docx》与题目说明的字体注释）：
    正文小四 12pt、一级标题四号加粗；A4；页边距 1.48cm；
    图片宽度 9.8cm（锁定纵横比）；表格 8.5pt；段前段后不超过 3pt。
    结果：13 页（封面 1 + 目录 1 + 正文 11），正文落在要求的 8—12 页内。
所有路径由 __file__ 推导，无硬编码绝对路径；随机种子与数值口径见 02_分析/计算脚本。
"""
import sys
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPORT = HERE / "202364066-王博闻-上市公司财务风险预警与可解释记分卡.docx"
PDF = HERE / "202364066-王博闻-上市公司财务风险预警与可解释记分卡.pdf"
SUMMARY = HERE / "一页纸摘要.docx"
SUMMARY_PDF = HERE / "一页纸摘要.pdf"
PT_PER_CM = 28.3465

try:
    import win32com.client as wc
except ImportError:
    sys.exit("需要 pywin32 与本机 Microsoft Word/WPS：pip install pywin32")


def tighten(doc):
    """把初稿收紧到规范版式；对已收紧的定稿重复调用无副作用。"""
    s = doc.PageSetup
    s.TopMargin = s.BottomMargin = s.LeftMargin = s.RightMargin = 42.0
    s.HeaderDistance = s.FooterDistance = 18.0
    for sh in doc.InlineShapes:
        try:
            sh.LockAspectRatio = -1          # msoTrue，保持纵横比
        except Exception:
            pass
        sh.Width = 9.8 * PT_PER_CM
    for i in range(1, doc.Paragraphs.Count + 1):
        p = doc.Paragraphs(i)
        f, pf = p.Range.Font, p.Format
        # 初稿正文为 10.5pt（五号），统一改为小四 12pt
        if f.Size and f.Size < 999 and abs(f.Size - 10.5) < 0.1:
            p.Range.Font.Size = 12.0
        if pf.SpaceBefore > 3:
            pf.SpaceBefore = 3
        if pf.SpaceAfter > 3:
            pf.SpaceAfter = 3
    for t in doc.Tables:
        for cell in t.Range.Cells:
            for p in cell.Range.Paragraphs:
                p.Range.Font.Size = 8.5
                p.Format.SpaceBefore = 0
                p.Format.SpaceAfter = 0


def export(app, src: Path, dst: Path, do_tighten=False):
    doc = app.Documents.Open(str(src), ReadOnly=False, AddToRecentFiles=False)
    if do_tighten:
        tighten(doc)
    try:
        doc.Fields.Update()                  # 刷新目录/页码域
    except Exception:
        pass
    pages = doc.ComputeStatistics(2)         # wdStatisticPages
    doc.ExportAsFixedFormat(OutputFileName=str(dst), ExportFormat=17,
                            CreateBookmarks=1, DocStructureTags=True)
    doc.Save()
    doc.Close(SaveChanges=0)
    return pages


def main():
    from_draft = "--from-draft" in sys.argv
    if from_draft:
        draft = HERE / "报告初稿.docx"
        if not draft.exists():
            sys.exit("未找到 报告初稿.docx；请先用 02_分析/计算脚本 与生成脚本产出初稿")
        shutil.copy2(draft, REPORT)

    app = wc.Dispatch("Word.Application")
    app.Visible = False
    app.DisplayAlerts = 0
    try:
        n1 = export(app, REPORT, PDF, do_tighten=from_draft)
        n2 = export(app, SUMMARY, SUMMARY_PDF, do_tighten=False)
        print(f"报告 PDF：{PDF.name}，{n1} 页（正文 {n1 - 2} 页）")
        print(f"摘要 PDF：{SUMMARY_PDF.name}，{n2} 页")
    finally:
        app.Quit()


if __name__ == "__main__":
    main()
