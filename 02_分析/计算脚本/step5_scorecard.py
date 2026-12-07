# -*- coding: utf-8 -*-
"""S3：由记分卡数据生成单文件 HTML 应用（查询、分数、等级、Top3 驱动、三年趋势）。

运行：python 02_分析/计算脚本/step5_scorecard.py
输出：03_应用/index.html、03_应用/启动说明.md
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, MID

APP = ROOT / "03_应用"
APP.mkdir(parents=True, exist_ok=True)
df = pd.read_csv(MID / "记分卡数据.csv", encoding="utf-8-sig")
k1 = json.loads((MID / "关键结果.json").read_text(encoding="utf-8"))
k2 = json.loads((MID / "关键结果_v2.json").read_text(encoding="utf-8"))
UNKNOWN = set(k2["new_industries"])
THR = float(k2["threshold_cover"])

records = []
for cid, g in df.groupby("company_id"):
    g = g.sort_values("year")
    rec = {"id": cid, "name": g.iloc[-1]["name"], "industry": g.iloc[-1]["industry"],
           "isNew": bool(g.iloc[-1]["is_new"]), "unknown": g.iloc[-1]["industry"] in UNKNOWN,
           "years": []}
    for _, r in g.iterrows():
        rec["years"].append({
            "year": int(r["year"]), "score": float(r["score"]), "p": float(r["p"]),
            "grade": r["grade"], "action": r["action"], "label": int(r["label"]),
            "d1": [r["d1"], float(r["d1c"])], "d2": [r["d2"], float(r["d2c"])],
            "d3": [r["d3"], float(r["d3c"])],
            "lev": None if pd.isna(r["lev"]) else float(r["lev"]),
            "cur": None if pd.isna(r["cur_ratio"]) else float(r["cur_ratio"]),
            "pledge": None if pd.isna(r["pledge_ratio"]) else float(r["pledge_ratio"]),
        })
    records.append(rec)
records.sort(key=lambda x: x["id"])

GRADE_COLOR = {"低风险": "#2f5fe0", "关注": "#3f8fb5", "预警": "#e0a32f",
               "高风险": "#e0702f", "严重风险": "#9b3fa0"}

HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>上市公司财务风险预警记分卡 | 202364066 王博闻</title>
<style>
:root{--blue:#1e3a8a;--blue2:#2f5fe0;--orange:#e08a2f;--line:#dbe3f0;--bg:#f5f7fc;--ink:#1f2937;--muted:#667085}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:"Microsoft YaHei","PingFang SC",sans-serif;font-size:14px}
header{background:linear-gradient(100deg,#1e3a8a,#2f5fe0);color:#fff;padding:22px 30px}
header h1{margin:0 0 6px;font-size:21px;font-weight:600}
header p{margin:0;opacity:.85;font-size:12.5px}
.wrap{max-width:1180px;margin:0 auto;padding:22px 24px 50px}
.notice{background:#fff8ec;border:1px solid #f0d3a0;color:#8a5a12;padding:10px 14px;border-radius:8px;font-size:12.5px;margin-bottom:18px}
.panel{background:#fff;border:1px solid var(--line);border-radius:10px;padding:18px 20px;margin-bottom:18px;box-shadow:0 1px 3px rgba(30,58,138,.05)}
.panel h2{margin:0 0 14px;font-size:15px;color:var(--blue);font-weight:600}
.toolbar{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
select,input,button{font-family:inherit;font-size:13.5px;padding:8px 10px;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--ink)}
select{min-width:330px}
button{cursor:pointer;background:var(--blue2);color:#fff;border-color:var(--blue2)}
button.ghost{background:#fff;color:var(--blue2)}
button:hover{opacity:.88}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:16px}
.card{background:#f8faff;border:1px solid var(--line);border-radius:8px;padding:13px 15px}
.card .k{font-size:11.5px;color:var(--muted);margin-bottom:6px}
.card .v{font-size:23px;font-weight:700;color:var(--blue)}
.card .s{font-size:11.5px;color:var(--muted);margin-top:4px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:18px}
.badge{display:inline-block;padding:4px 12px;border-radius:20px;color:#fff;font-size:13px;font-weight:600}
table{width:100%;border-collapse:collapse;font-size:12.8px}
th,td{padding:8px 9px;text-align:left;border-bottom:1px solid var(--line)}
th{background:#f1f5fd;color:var(--blue);font-weight:600;position:sticky;top:0}
tbody tr:hover{background:#f7faff}
.drivers li{margin:9px 0;list-style:none}
.bar{height:9px;border-radius:5px;background:#e8eefb;position:relative;margin-top:5px;overflow:hidden}
.bar i{display:block;height:100%;border-radius:5px}
.pill{font-size:11px;padding:2px 7px;border-radius:10px;background:#eef2fb;color:var(--blue)}
.warn{background:#fff1f0;border-color:#f0b5b0;color:#9b3030}
footer{font-size:11.8px;color:var(--muted);line-height:1.9;margin-top:8px}
code{background:#eef2fb;padding:1px 5px;border-radius:3px;font-size:11.5px}
.scroll{max-height:390px;overflow:auto;border:1px solid var(--line);border-radius:8px}
@media(max-width:820px){.grid{grid-template-columns:repeat(2,1fr)}.two{grid-template-columns:1fr}select{min-width:200px}}
</style>
</head>
<body>
<header>
  <h1>上市公司财务风险预警与可解释记分卡</h1>
  <p>《人工智能工具应用实践》期末大作业 · 题目E · 202364066 王博闻 · 指导教师 孙智广 · 随机种子 20261015</p>
</header>
<div class="wrap">
  <div class="notice">仅用于课程分析，不构成投资建议。数据为模拟/脱敏数据；分数是模型风险排序，不代表违约概率。未知行业样本不自动评级，须转人工复核。</div>

  <div class="panel">
    <h2>① 公司查询</h2>
    <div class="toolbar">
      <select id="company"></select>
      <button class="ghost" id="prevY">上一年</button>
      <button class="ghost" id="nextY">下一年</button>
      <span id="yearTag" class="pill"></span>
      <span id="rangeHint" style="color:var(--muted);font-size:12.5px"></span>
    </div>
    <div id="detail"></div>
  </div>

  <div class="panel">
    <h2>② 2025 年全量评分（100 家，可按等级/行业筛选）</h2>
    <div class="toolbar" style="margin-bottom:12px">
      <input id="kw" placeholder="输入公司编号或名称搜索" style="min-width:260px">
      <select id="gradeFilter" style="min-width:150px"><option value="">全部等级</option></select>
      <select id="industryFilter" style="min-width:150px"><option value="">全部行业</option></select>
      <span id="count" style="color:var(--muted);font-size:12.5px"></span>
    </div>
    <div class="scroll"><table>
      <thead><tr><th>公司</th><th>名称</th><th>行业</th><th>风险分</th><th>等级</th><th>判定</th><th>实际标签</th><th>Top1 驱动</th></tr></thead>
      <tbody id="tbody"></tbody>
    </table></div>
  </div>

  <div class="panel">
    <h2>③ 口径与证据</h2>
    <footer>
      · 分数 = 模型风险概率 × 100；5 级分界与复核动作见 <code>02_分析/中间结果/风险等级映射.csv</code>。<br>
      · 判定阈值：<b>__THR__</b>（v2 按训练期 90% 正类召回目标反推，仅用训练期分位数）；未知行业（<b>__UNKNOWN__</b>）不自动评级。<br>
      · 驱动因素为标准化特征 × 逻辑回归系数，来源 <code>Top5驱动因素.csv</code>；三年趋势为模型回测分数，训练期年份存在拟合乐观，仅用于趋势展示。<br>
      · 证据表：表A <code>特征说明表.csv</code>、表B <code>模型评估记录.csv</code>、表C <code>变更v1v2差异表.csv</code>、表D <code>个案解释.csv</code>；图1—图7 见 <code>02_分析/图表/</code>。<br>
      · 复现：<code>python 02_分析/计算脚本/step1_preprocess.py → step2_model.py → step3_change.py → step5_scorecard.py</code>。
    </footer>
  </div>
</div>

<script id="payload" type="application/json">__DATA__</script>
<script>
const DATA = JSON.parse(document.getElementById('payload').textContent);
const GC = __GC__;
const THR = __THRJS__;
const UNKNOWN = __UNKJS__;
let cur = DATA[0].id, year = 2025;
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const rec = id => DATA.find(d => d.id === id);
const yr = (d, y) => d.years.find(v => v.year === y) || d.years[d.years.length-1];

const sel = $('#company');
DATA.forEach(d => { const o=document.createElement('option'); o.value=d.id; o.textContent=d.id+' · '+d.name+' ('+d.industry+')'; sel.appendChild(o); });
sel.onchange = e => { cur = e.target.value; year = 2025; render(); };
$('#prevY').onclick = () => { if(year>2023){year--; render();} };
$('#nextY').onclick = () => { if(year<2025){year++; render();} };
$('#yearTag').textContent = '';

function gradeColor(g){ return GC[g] || '#667085'; }
function driverList(ds){
  return '<ul class="drivers">' + ds.map(([n,v],i)=>{
    const w = Math.min(100, Math.abs(v)*120+12);
    const col = v>0 ? '#e08a2f' : '#2f5fe0';
    return '<li><b>'+esc(n)+'</b> <span class="pill">'+(v>0?'推高风险':'降低风险')+' '+(v>0?'+':'')+v.toFixed(3)+'</span>'+
      '<div class="bar"><i style="width:'+w+'%;background:'+col+'"></i></div></li>';
  }).join('') + '</ul>';
}
function trendSVG(d){
  const W=430,H=150,L=34,R=12,T=14,B=28;
  const pts = d.years.map(v=>[v.year, v.score]);
  const X = y => L + (y-2023)*(W-L-R)/2;
  const Y = s => H-B - Math.max(0,Math.min(100,s))/100*(H-T-B);
  let g='';
  [0,25,50,75,100].forEach(s=>{ g+='<line x1="'+L+'" y1="'+Y(s)+'" x2="'+(W-R)+'" y2="'+Y(s)+'" stroke="#e6ecf7"/>'+
    '<text x="4" y="'+(Y(s)+4)+'" font-size="10" fill="#889">'+s+'</text>'; });
  const path = pts.map((p,i)=>(i?'L':'M')+X(p[0])+','+Y(p[1])).join(' ');
  g += '<path d="'+path+'" fill="none" stroke="#2f5fe0" stroke-width="2.5"/>';
  pts.forEach(p=>{ g += '<circle cx="'+X(p[0])+'" cy="'+Y(p[1])+'" r="4.5" fill="#2f5fe0"/>'+
    '<text x="'+X(p[0])+'" y="'+(Y(p[1])-9)+'" font-size="10.5" text-anchor="middle" fill="#1e3a8a">'+p[1].toFixed(1)+'</text>'+
    '<text x="'+X(p[0])+'" y="'+(H-8)+'" font-size="10.5" text-anchor="middle" fill="#667085">'+p[0]+'</text>'; });
  return '<svg width="100%" viewBox="0 0 '+W+' '+H+'">'+g+'</svg>';
}
function render(){
  const d = rec(cur), v = yr(d, year);
  $('#yearTag').textContent = '当前年度：'+year;
  const outside = d.unknown;
  const badge = outside ? '<span class="badge warn">超出适用范围 · 转人工复核</span>'
                        : '<span class="badge" style="background:'+gradeColor(v.grade)+'">'+esc(v.grade)+'</span>';
  $('#detail').innerHTML =
   '<div class="grid">'+
    '<div class="card"><div class="k">公司 / 行业</div><div class="v" style="font-size:17px">'+esc(d.id)+'</div><div class="s">'+esc(d.name)+' · '+esc(d.industry)+(d.isNew?' · 第三步增量':'')+'</div></div>'+
    '<div class="card"><div class="k">风险分（'+year+'）</div><div class="v">'+v.score.toFixed(2)+'</div><div class="s">模型风险概率 '+(v.p*100).toFixed(2)+'% · 阈值 '+(THR*100).toFixed(2)+'%</div></div>'+
    '<div class="card"><div class="k">预警等级</div><div style="margin-top:6px">'+badge+'</div><div class="s">'+esc(outside?'未知行业不自动评级':v.action)+'</div></div>'+
    '<div class="card"><div class="k">次年实际标签（回测用）</div><div class="v" style="font-size:19px">'+(v.label?'被风险警示':'未被警示')+'</div><div class="s">标签不参与打分，仅用于核验</div></div>'+
   '</div>'+
   '<div class="two">'+
    '<div><h2 style="font-size:13.5px;margin:18px 0 8px;color:#1e3a8a">Top3 驱动因素（'+year+'）</h2>'+driverList([v.d1,v.d2,v.d3])+
      '<div style="font-size:12px;color:#667085;line-height:1.9">关键原始指标：资产负债率 '+(v.lev==null?'—':v.lev.toFixed(3))+
      ' ｜ 流动比率 '+(v.cur==null?'—':v.cur.toFixed(3))+' ｜ 控股股东质押比例 '+(v.pledge==null?'—':v.pledge.toFixed(3))+'</div></div>'+
    '<div><h2 style="font-size:13.5px;margin:18px 0 8px;color:#1e3a8a">三年风险分趋势（模型回测）</h2>'+trendSVG(d)+
      '<div style="font-size:11.5px;color:#667085">注：2023—2024 为训练期回测分数，存在拟合乐观；2025 为测试期分数。趋势仅作展示，不作预测。</div></div>'+
   '</div>';
  $('#rangeHint').textContent = outside ? '行业 '+d.industry+' 未出现在训练期 8 类中，按变更响应 CR-E-01 转人工复核' : '自动评级覆盖：训练期见过的 8 个行业';
}

const gf = $('#gradeFilter'), inf = $('#industryFilter');
Object.keys(GC).forEach(g=>{const o=document.createElement('option');o.value=g;o.textContent=g;gf.appendChild(o);});
[...new Set(DATA.map(d=>d.industry))].sort().forEach(i=>{const o=document.createElement('option');o.value=i;o.textContent=i;inf.appendChild(o);});
function table(){
  const kw=$('#kw').value.trim().toLowerCase(), g=$('#gradeFilter').value, i=$('#industryFilter').value;
  const rows = DATA.map(d=>({d, v:yr(d,2025)}))
    .filter(({d})=> (!kw || d.id.toLowerCase().includes(kw) || d.name.toLowerCase().includes(kw)) && (!i||d.industry===i))
    .filter(({d,v})=> !g || (!d.unknown && v.grade===g))
    .sort((a,b)=>b.v.score-a.v.score);
  $('#tbody').innerHTML = rows.map(({d,v})=>{
    const outside=d.unknown;
    const grade = outside?'<span class="badge warn" style="font-size:11px">人工复核</span>':
      '<span class="pill" style="background:'+gradeColor(v.grade)+'22;color:'+gradeColor(v.grade)+'">'+esc(v.grade)+'</span>';
    return '<tr><td>'+d.id+'</td><td>'+esc(d.name)+'</td><td>'+esc(d.industry)+'</td><td>'+v.score.toFixed(2)+'</td><td>'+grade+'</td><td>'+
      (outside?'—':(v.p>=THR?'预警':'通过'))+'</td><td>'+(v.label?'1':'0')+'</td><td>'+esc(v.d1[0])+' ('+(v.d1[1]>0?'+':'')+v.d1[1].toFixed(3)+')</td></tr>';
  }).join('');
  $('#count').textContent='共 '+rows.length+' 家';
}
['#kw','#gradeFilter','#industryFilter'].forEach(s=>$(s).addEventListener('input',table));
sel.value=cur; render(); table();
</script>
</body></html>
"""

html = (HTML.replace("__DATA__", json.dumps(records, ensure_ascii=False, separators=(",", ":")))
            .replace("__GC__", json.dumps(GRADE_COLOR, ensure_ascii=False))
            .replace("__THR__", f"{THR:.4f}")
            .replace("__THRJS__", f"{THR:.6f}")
            .replace("__UNKJS__", json.dumps(sorted(UNKNOWN), ensure_ascii=False))
            .replace("__UNKNOWN__", "、".join(sorted(UNKNOWN))))
(APP / "index.html").write_text(html, encoding="utf-8")

start = f"""# 记分卡应用启动说明

- **入口**：双击打开 `03_应用/index.html`（单文件，数据已内嵌，无需服务器、无需联网、无需安装依赖）。
- **运行环境**：任意现代浏览器（Chrome / Edge / Firefox），Windows 11 + Python 3.13 生成。
- **数据来源**：`02_分析/中间结果/记分卡数据.csv`（100 家公司 × 3 年 = 300 条评分，由 `step3_change.py` 输出）。
- **功能**：公司查询、2023—2025 年份切换、风险分与 5 级预警、Top3 驱动因素、三年趋势、全量评分表筛选。
- **合规护栏**：未知行业（{'、'.join(sorted(UNKNOWN))}，共 {k2['unknown_companies']} 家）不自动评级，显示"超出适用范围 · 转人工复核"；判定阈值 {THR:.4f} 由训练期 90% 正类召回目标反推，不使用测试集调参。
- **声明**：仅用于课程分析，不构成投资建议；分数为风险排序，不代表违约概率；2023—2024 为训练期回测分数。
- **一键复现**：在根目录依次运行 `python 02_分析/计算脚本/step1_preprocess.py`、`step2_model.py`、`step3_change.py`、`step4_visualization.py`、`step5_scorecard.py`（固定种子 20261015）。
"""
(APP / "启动说明.md").write_text(start, encoding="utf-8")
print("scorecard generated:", APP / "index.html", "bytes =", (APP / "index.html").stat().st_size,
      "| companies =", len(records))
