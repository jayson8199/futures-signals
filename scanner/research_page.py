#!/usr/bin/env python3
"""「研报记账」页面（research_ledger.html + research_ledger.json），供 build_site.py 调用：body = research_page.build(out_dir)
数据由 research_ledger.compute() 现算。版式沿用 ledger_page.py（排名表 + 切换 + 明细）。"""
import json
from html import escape

import research_ledger as RL


def _names(tb, h, verdict):
    return [g for g, th in tb.items() if th.get(h, {}).get("v") == verdict]


def build(out):
    L = RL.compute()
    (out / "research_ledger.json").write_text(json.dumps(L, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    f = L["funnel"]
    allb = L["brokers"].get("全部", {})
    a5 = L["all"].get("全部机构", {}).get(5) or {}
    good, bad = _names(allb, 5, "说得准"), _names(allb, 5, "常说反")
    n_rank = sum(1 for th in allb.values() if th.get(5, {}).get("n", 0) >= RL.MIN_N)
    kp = [(f"{L['n_reports']:,}", f"采到的研报（{L['n_brokers']} 家机构）", ""), (f"{L['n_views']:,}", "标题里写了单品种明确方向", ""),
          (f"{a5.get('hit', 0)}%", f"全部观点 5 日胜率（随便做 {a5.get('base_hit', 0)}%）", ""),
          (str(len(good)), "5 日显著说得准的机构", "up"), (str(len(bad)), "5 日显著常说反的机构", "down")]
    kpis = "<div class='kpis'>" + "".join(f"<div class='kpi'><div class='v {c}'>{v}</div><div class='k'>{k}</div></div>" for v, k, c in kp) + "</div>"
    head = (f"<div class='hd'><div><h1>研报记账 · 哪家期货公司说得准</h1><div class='sub'>期货公司公开研报标题里的多空观点，发布后 1 / 5 / 20 个交易日对不对 ｜ "
            f"观点区间 {L['span'][0]} ~ {L['span'][1]} ｜ 价格截至 {L['asof']} ｜ 次日开盘入场、扣往返成本 {L['cost']}%、加权指数 ｜ 每天自动采集</div></div></div>")
    s = f"<b>整体</b>：{L['n_views']} 条观点合在一起，5 日胜率 {a5.get('hit')}%，和随便做（{a5.get('base_hit')}%）没有显著差别——研报标题的方向，平均来说不能直接当信号用。<br>"
    s += "<b>分机构</b>：" + (("5 日显著说得准的是 " + "、".join(good) + "；") if good else "5 日没有显著说得准的机构；")
    s += ("显著常说反的是 " + "、".join(bad) + "。") if bad else "没有显著常说反的机构。"
    s += f"够 {RL.MIN_N} 条样本、能下结论的只有 {n_rank} 家，其余只记账。<br>"
    s += (f"<b>怎么用</b>：写方向清单时，说得准的机构的观点可以多看一眼，但它只是加分项；同时检验十几家机构，碰巧显著一两家并不稀奇，要等后面几个月新样本继续站得住才算数。")
    view = f"<div class='view' style='font-family:var(--sans)'>{s}</div>"
    css = """<style>
.lg-bar{display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;margin-bottom:12px;padding:10px 12px;background:var(--panel);border:1px solid var(--line);border-radius:6px;font-size:13px}
.lg-bar .grp{display:flex;gap:4px;align-items:center;flex-wrap:wrap}.lg-bar .lab{color:var(--muted);font-size:12px;margin-right:4px}
.lg-bar button{font:inherit;font-size:12.5px;padding:3px 10px;border:1px solid var(--line2);background:var(--panel2);color:var(--ink);border-radius:4px;cursor:pointer}
.lg-bar button.on{background:var(--cyan);border-color:var(--cyan);color:#fff}.lg-bar select{font:inherit;font-size:12.5px;padding:3px 6px;border:1px solid var(--line2);border-radius:4px;background:var(--panel2);color:var(--ink)}
.vb{display:inline-block;font-size:11.5px;padding:1px 8px;border-radius:3px;border:1px solid var(--line2);color:var(--muted);background:var(--panel2);font-family:var(--sans)}
.vb.ok{color:var(--up);background:var(--up-dim);border-color:rgba(255,90,95,.4)}.vb.rev{color:var(--down);background:var(--down-dim);border-color:rgba(47,210,122,.4)}
.hitc{display:inline-flex;align-items:center;gap:6px}.hitc i{display:inline-block;width:60px;height:8px;background:var(--panel2);border:1px solid var(--line);position:relative}
.hitc i b{position:absolute;top:-1px;bottom:-1px;left:0;background:var(--cyan);opacity:.75}.hitc i s{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--ink)}
td.l,th.l{text-align:left}.sm{font-size:11px;color:var(--muted)}td.wrap{white-space:normal;min-width:260px;text-align:left;font-family:var(--sans)}
.lg-note{font-size:12px;color:var(--muted);margin:6px 2px 0}
.lg-more{margin:8px 0 0;font:inherit;font-size:12.5px;padding:4px 14px;border:1px solid var(--line2);background:var(--panel2);border-radius:4px;cursor:pointer;color:var(--ink)}
.fn{display:flex;flex-wrap:wrap;gap:6px 0;align-items:stretch;font-size:12.5px}.fn div{background:var(--panel2);border:1px solid var(--line);padding:8px 14px;border-radius:4px;margin-right:22px;position:relative}
.fn div b{display:block;font-size:18px;font-family:var(--mono)}.fn div:not(:last-child)::after{content:"→";position:absolute;right:-18px;top:50%;transform:translateY(-50%);color:var(--muted)}
@media(max-width:720px){.kpis{grid-template-columns:repeat(2,1fr)}}
</style>"""
    single = f.get("单品种但没写方向", 0) + f.get("有明确方向", 0)
    funnel = f"""<div class='card'><h3>这些观点是怎么筛出来的</h3><div class='fn'>
<div><b>{f.get('全部研报', 0):,}</b>采到的研报</div><div><b>{single:,}</b>一份只讲一个品种</div><div><b>{f.get('有明确方向', 0):,}</b>标题写了明确方向</div><div><b>{f.get('入账观点', 0):,}</b>入账（同机构同日同品种记一次）</div></div>
<div class='lg-note'>大多数研报标题只是「XX日报 20261211」，没有观点，所以入账比例很低。公开渠道只有标题，正文要逐份开 PDF，目前没有读；宁可少记，不靠猜。</div></div>"""
    controls = """<div class='lg-bar'>
<div class='grp'><span class='lab'>板块</span><span id='rSec'></span></div>
<div class='grp'><span class='lab'>看几天后的结果</span><button data-h='1'>1日</button><button data-h='5' class='on'>5日</button><button data-h='20'>20日</button></div>
</div>"""
    th = "<th>样本</th><th>看多占比</th><th>胜率 <span class='sm'>│竖线=随便做</span></th><th>平均每笔</th><th>超额</th><th>可信度 t</th><th>结论</th>"
    board = f"""<div class='card'><h3>机构排名 <span class='sm' id='rSub'></span></h3>
<div class='tbl' style='border-radius:6px'><table id='rBoard'><thead><tr><th class='l'>期货公司</th>{th}</tr></thead><tbody><tr><td colspan='8' class='muted'>加载中…</td></tr></tbody></table></div>
<div class='lg-note'>超额 = 按这家机构的观点做的平均结果 − 同品种「随便哪天同方向做」的平均结果，单位 %。|t|≥2 才算显著（已按日期聚合并修正窗口重叠）。
<span class='vb ok'>说得准</span> 显著跑赢；<span class='vb rev'>常说反</span> 显著跑输；<span class='vb'>看不出</span> 和随便做没差别；样本 &lt;{RL.MIN_N} 只记账不下结论。</div></div>"""
    bysym = f"""<details><summary>按品种看（所有机构合计）</summary><div class='tbl'><table id='rSym'><thead><tr><th class='l'>品种</th>{th}</tr></thead><tbody></tbody></table></div></details>"""
    detail = """<div class='card'><h3>观点明细（最近 1500 条）</h3>
<div class='lg-bar' style='margin-bottom:8px'><div class='grp'><span class='lab'>机构</span><select id='rBroker'><option value=''>全部机构</option></select></div>
<div class='grp'><span class='lab'>品种</span><select id='rSymSel'><option value=''>全部品种</option></select></div><span class='sm' id='rDetSub'></span></div>
<div class='tbl' style='border-radius:6px'><table id='rDet'><thead><tr><th>发布日</th><th class='l'>机构</th><th class='l'>品种</th><th>方向</th><th class='l'>研报标题 <span class='sm'>（方括号=判方向的词）</span></th><th>入场价</th><th>1日</th><th>5日</th><th>20日</th></tr></thead><tbody></tbody></table></div>
<button class='lg-more' id='rMore' hidden>再显示 100 条</button>
<div class='lg-note'>结果已按方向调整并扣成本：正数=方向说对。每条都列出原标题和判方向的词，觉得判错了可以直接指出来，我改规则。</div></div>"""
    method = f"""<details><summary>口径说明 · 和 aa-futures-research-ranking 的区别</summary><div class='card' style='border-radius:0 0 6px 6px;font-size:13px'><ul>
<li><b>数据</b>：交易可查的研报汇总，加中信、国泰君安、华泰、南华期货官网的公开研报列表；GitHub Actions 每天采一次，存在 <code>data/research/reports.csv</code>，只增不删。</li>
<li><b>只记什么</b>：标题只讲一个品种、并且对价格写了方向的。讲几个品种的合订本（早报、油脂油料、双焦等）不拆不猜；「震荡」「观望」不记；「运费上涨」「基差走强」「库存回落」这类说的不是价格，不记；带问号的不记；同一机构同一天对同一品种多空都说的丢弃。</li>
<li><b>要知道的局限</b>：很多标题是在描述已经发生的行情（「铜价回调整理」），不一定是预测，所以这张表更准确的名字是「研报标题口吻之后的走势」。规则抽查 40 条约 35 条判对，仍有误判。</li>
<li><b>算账</b>：和「信号记账」同一套：发布日之后第一个交易日开盘入场，1/5/20 日后收盘出场，用加权指数，扣往返成本 {L['cost']}%，对比同品种近三年「随便同方向做」的基准。</li>
<li><b>和那个仓库比</b>：它把一份研报标题里第一个品种直接入账、关键词命中就算方向（「压制」「回落」不管说的是什么），用主力连续、无成本、无基准，综合分是自定的加权。这里收紧了入账规则、换了加权指数、加了基准和显著性，并且每条都能点开看原标题核对。那个仓库没有许可证，只借思路，代码重写。</li>
</ul></div></details>"""
    js = """<script>(function(){
var D=null,H='5',SEC='全部',SHOW=30,VC={'说得准':'ok','常说反':'rev'};
function $(id){return document.getElementById(id)}
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function sg(v){if(v==null)return '<span class="vb">待定</span>';var c=v>0?'up':v<0?'down':'';return '<span class="'+c+'">'+(v>0?'+':'')+v.toFixed(2)+'%</span>'}
function rows(tb,label){var ord={'说得准':0,'看不出':1,'常说反':2,'样本不足':3},rs=[];
  Object.keys(tb||{}).forEach(function(g){var x=tb[g][H];if(x)rs.push([g,x])});
  rs.sort(function(a,b){return (ord[a[1].v]-ord[b[1].v])||(b[1].n>=30&&a[1].n>=30?b[1].ex-a[1].ex:b[1].n-a[1].n)});
  return rs.length?rs.map(function(r){var x=r[1];
    return '<tr><td class="l"><b>'+esc(label?label(r[0]):r[0])+'</b></td><td>'+x.n+'</td><td>'+x.long_pct+'%</td>'+
    '<td><span class="hitc">'+x.hit.toFixed(1)+'%<i title="随便做的胜率 '+x.base_hit+'%"><b style="width:'+Math.min(100,x.hit)+'%"></b><s style="left:'+Math.min(100,x.base_hit)+'%"></s></i></span></td>'+
    '<td>'+sg(x.avg)+'</td><td><b>'+sg(x.ex)+'</b></td><td>'+(x.t==null?'<span class="muted">—</span>':x.t.toFixed(1))+'</td><td><span class="vb '+(VC[x.v]||'')+'">'+x.v+'</span></td></tr>'}).join(''):'<tr><td colspan="8" class="muted">暂无数据</td></tr>'}
function board(){$('rSub').textContent='｜'+SEC+' · '+H+' 日后';$('rBoard').tBodies[0].innerHTML=rows(D.brokers[SEC]);
  $('rSym').tBodies[0].innerHTML=rows(D.by_sym,function(s){return (D.names[s]||s)+' '+s.replace(/0$/,'')})}
function detail(){var b=$('rBroker').value,s=$('rSymSel').value;
  var rs=D.detail.filter(function(r){return (!b||r[1]===b)&&(!s||r[2]===s)});$('rDetSub').textContent='共 '+rs.length+' 条';
  $('rDet').tBodies[0].innerHTML=rs.slice(0,SHOW).map(function(r){
    return '<tr><td>'+r[0]+'</td><td class="l">'+esc(r[1])+'</td><td class="l">'+esc(D.names[r[2]]||r[2])+'</td><td>'+(r[3]>0?'<span class="up">多</span>':'<span class="down">空</span>')+'</td>'+
    '<td class="wrap">'+esc(r[6])+' <span class="sm">['+esc(r[5])+']</span></td><td>'+(r[7]==null?'<span class="vb">待开盘</span>':r[7])+'</td><td>'+sg(r[8])+'</td><td>'+sg(r[9])+'</td><td>'+sg(r[10])+'</td></tr>'}).join('')||'<tr><td colspan="9" class="muted">没有符合条件的观点</td></tr>';
  $('rMore').hidden=rs.length<=SHOW}
function bind(){
  var secs=['全部'].concat(D.sectors).concat(['明确表态']);
  $('rSec').innerHTML=secs.map(function(s){return '<button data-s="'+s+'" class="'+(s===SEC?'on':'')+'">'+(s==='全部'?'全部板块':s==='明确表态'?'只看明确表态':s)+'</button>'}).join(' ');
  $('rSec').querySelectorAll('button').forEach(function(b){b.onclick=function(){SEC=b.dataset.s;$('rSec').querySelectorAll('button').forEach(function(x){x.classList.toggle('on',x===b)});board()}});
  document.querySelectorAll('.lg-bar button[data-h]').forEach(function(b){b.onclick=function(){H=b.dataset.h;document.querySelectorAll('.lg-bar button[data-h]').forEach(function(x){x.classList.toggle('on',x===b)});board()}});
  var bs={},ss={};D.detail.forEach(function(r){bs[r[1]]=1;ss[r[2]]=1});
  $('rBroker').innerHTML='<option value="">全部机构</option>'+Object.keys(bs).sort(function(a,b){return a.localeCompare(b,'zh-CN')}).map(function(b){return '<option>'+esc(b)+'</option>'}).join('');
  $('rSymSel').innerHTML='<option value="">全部品种</option>'+Object.keys(ss).sort(function(a,b){return (D.names[a]||a).localeCompare(D.names[b]||b,'zh-CN')}).map(function(s){return '<option value="'+s+'">'+esc(D.names[s]||s)+'</option>'}).join('');
  $('rBroker').onchange=$('rSymSel').onchange=function(){SHOW=30;detail()};$('rMore').onclick=function(){SHOW+=100;detail()}}
fetch('research_ledger.json',{cache:'no-cache'}).then(function(r){return r.json()}).then(function(d){D=d;bind();board();detail()}).catch(function(){
  $('rBoard').tBodies[0].innerHTML='<tr><td colspan="8" class="muted">数据加载失败，请刷新重试</td></tr>'});
})();</script>"""
    return css + head + kpis + view + funnel + controls + board + bysym + detail + method + js
