#!/usr/bin/env python3
"""「信号记账」页面（ledger.html + ledger.json），供 build_site.py 调用：body = ledger_page.build(out_dir)
数据由 signal_ledger.compute() 现算（约 10 秒），不落 data/。
版式参考 fuge0xsol/aa-futures-research-ranking 的「排名表 + 品种切换 + 明细表」，只借思路，沿用本站样式。
"""
import json
from html import escape

import signal_ledger as SL

POOL_LABEL = "我的6个品种"


def _verdict_counts(agg, h=5):
    c = {}
    for k, th in agg.items():
        if k.startswith("W_"):
            continue
        v = th.get(h, th.get(str(h), {})).get("v")
        if v:
            c[v] = c.get(v, 0) + 1
    return c


def _summary(L):
    """页首结论：程序按 5 日结果自动写，不加主观判断"""
    names = {t["key"]: t["name"] for t in L["types"]}
    out = []
    for g, label in (("全部", "54 个品种"), ("池", f"{POOL_LABEL}（rb SA MA TA m v）")):
        agg = L["agg"].get(g, {})
        good = [names[k] for k, th in agg.items() if not k.startswith("W_") and th.get(5, {}).get("v") == "有效"]
        rev = [names[k] for k, th in agg.items() if not k.startswith("W_") and th.get(5, {}).get("v") == "反着用"]
        fail = [names[k] for k, th in agg.items() if not k.startswith("W_") and th.get(5, {}).get("v") == "近一年失灵"]
        s = f"<b>{label}</b>：按 5 日结果，"
        s += ("显著跑赢基准的有 " + "、".join(good) + "；") if good else "没有一类信号显著跑赢「随便哪天同方向做」；"
        if rev:
            s += "显著跑输、结果和信号方向相反的有 " + "、".join(rev) + "；"
        if fail:
            s += "过去有效但近一年失灵的有 " + "、".join(fail) + "；"
        out.append(s.rstrip("；") + "。")
    man = [t for t in L["types"] if t["key"].startswith("W_")]
    mn = sum(L["agg"].get("全部", {}).get(t["key"], {}).get(1, {}).get("n", 0) for t in man)
    out.append(f"<b>人工方向</b>（每周方向清单、库存同比板块）目前只有 {mn} 条出了 1 日结果，样本太少，先记账、不下结论；攒到每类 30 条以上才看得出。")
    return "<br>".join(out)


def build(out):
    L = SL.compute()
    (out / "ledger.json").write_text(json.dumps(L, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    vc = _verdict_counts(L["agg"].get("全部", {}))
    pend = sum(1 for r in L["recent"] if r[7] is None)
    roll_n = sum(v[0] for v in L["roll_days"].values())
    roll_max_sym = max(L["roll_days"].items(), key=lambda kv: kv[1][1]) if L["roll_days"] else ("", [0, 0])
    kp = [(f"{L['n_signals']:,}", "已记账信号（2018 年起）", ""), (str(vc.get("有效", 0)), "5 日显著跑赢基准的信号类", "up"),
          (str(vc.get("反着用", 0)), "5 日显著反向的信号类", "down"), (str(vc.get("看不出", 0) + vc.get("近一年失灵", 0)), "和随便做没差别", ""),
          (str(pend), "最近信号 20 日结果待出", "")]
    kpis = "<div class='kpis'>" + "".join(f"<div class='kpi'><div class='v {c}'>{v}</div><div class='k'>{k}</div></div>" for v, k, c in kp) + "</div>"
    head = (f"<div class='hd'><div><h1>信号记账 · 事后算账</h1><div class='sub'>每条信号记下日期和方向，自动算发布后 1 / 5 / 20 个交易日的结果 ｜ "
            f"信号区间 {L['span'][0]} ~ {L['span'][1]} ｜ 价格截至 {L['asof']} ｜ 次日开盘入场、扣往返成本 {L['cost']}% ｜ 结果用加权指数，主力连续只做核对</div></div></div>")
    css = """<style>
.lg-bar{display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;margin-bottom:12px;padding:10px 12px;background:var(--panel);border:1px solid var(--line);border-radius:6px;font-size:13px}
.lg-bar .grp{display:flex;gap:4px;align-items:center;flex-wrap:wrap}.lg-bar .lab{color:var(--muted);font-size:12px;margin-right:4px}
.lg-bar button{font:inherit;font-size:12.5px;padding:3px 10px;border:1px solid var(--line2);background:var(--panel2);color:var(--ink);border-radius:4px;cursor:pointer}
.lg-bar button.on{background:var(--cyan);border-color:var(--cyan);color:#fff}.lg-bar select{font:inherit;font-size:12.5px;padding:3px 6px;border:1px solid var(--line2);border-radius:4px;background:var(--panel2);color:var(--ink)}
.vb{display:inline-block;font-size:11.5px;padding:1px 8px;border-radius:3px;border:1px solid var(--line2);color:var(--muted);background:var(--panel2);font-family:var(--sans)}
.vb.ok{color:var(--up);background:var(--up-dim);border-color:rgba(255,90,95,.4)}.vb.rev{color:var(--down);background:var(--down-dim);border-color:rgba(47,210,122,.4)}
.vb.warn{color:var(--amber);background:var(--amber-dim);border-color:rgba(242,181,68,.4)}
.hitc{display:inline-flex;align-items:center;gap:6px}.hitc i{display:inline-block;width:60px;height:8px;background:var(--panel2);border:1px solid var(--line);position:relative}
.hitc i b{position:absolute;top:-1px;bottom:-1px;left:0;background:var(--cyan);opacity:.75}.hitc i s{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--ink)}
td.l,th.l{text-align:left}.sm{font-size:11px;color:var(--muted)}
.hm td{min-width:52px;font-size:11.5px}.hm td.c{color:var(--ink)}
.lg-note{font-size:12px;color:var(--muted);margin:6px 2px 0}
.lg-more{margin:8px 0 0;font:inherit;font-size:12.5px;padding:4px 14px;border:1px solid var(--line2);background:var(--panel2);border-radius:4px;cursor:pointer;color:var(--ink)}
@media(max-width:720px){.kpis{grid-template-columns:repeat(2,1fr)}}
</style>"""
    controls = """<div class='lg-bar'>
<div class='grp'><span class='lab'>品种</span><button data-g='全部' class='on'>全部54个</button><button data-g='池'>我的6个品种</button><select id='lgSym'><option value=''>单个品种…</option></select></div>
<div class='grp'><span class='lab'>看几天后的结果</span><button data-h='1'>1日</button><button data-h='5' class='on'>5日</button><button data-h='20'>20日</button></div>
</div>"""
    board = """<div class='card'><h3>哪类信号真的有效 <span class='sm' id='lgBoardSub'></span></h3>
<div class='tbl' style='border-radius:6px'><table id='lgBoard'><thead><tr><th class='l'>信号</th><th>方向</th><th>样本</th><th>胜率 <span class='sm'>│竖线=随便做</span></th><th>平均每笔</th><th>超额</th><th>近12个月超额</th><th>可信度 t</th><th>结论</th></tr></thead><tbody><tr><td colspan='9' class='muted'>加载中…</td></tr></tbody></table></div>
<div class='lg-note'>超额 = 这类信号的平均结果 − 同品种同周期「随便哪天同方向做」的平均结果，单位 %。t 值按日期聚合并修正窗口重叠（Newey-West），|t|≥2 才算显著。
结论：<span class='vb ok'>有效</span> 显著跑赢且近一年仍为正；<span class='vb rev'>反着用</span> 显著跑输，结果和信号方向相反；<span class='vb warn'>近一年失灵</span> 全期显著但近 12 个月超额为负；<span class='vb'>看不出</span> 和随便做没差别；样本 &lt;30 只记账不下结论。</div></div>"""
    month = """<div class='card'><h3>按月看（5 日超额，%）<span class='sm' id='lgMonthSub'></span></h3>
<div class='tbl hm' style='border-radius:6px'><table id='lgMonth'><thead></thead><tbody></tbody></table></div>
<div class='lg-note'>每格是当月发出的信号 5 日后的平均超额，悬停看样本数和胜率。月底看这一张：连续几个月同色才有意义，单月一格红绿多半是噪音。</div></div>"""
    detail = """<div class='card'><h3>记账明细（最近 40 个交易日 + 全部人工方向）</h3>
<div class='lg-bar' style='margin-bottom:8px'><div class='grp'><span class='lab'>信号</span><select id='lgType'><option value=''>全部信号</option></select></div><span class='sm' id='lgDetSub'></span></div>
<div class='tbl' style='border-radius:6px'><table id='lgDet'><thead><tr><th>信号日</th><th class='l'>品种</th><th class='l'>信号</th><th>方向</th><th>入场价<br><span class='sm'>次日开盘·加权</span></th><th>1日</th><th>5日</th><th>20日</th><th>主力连续<br><span class='sm'>5日对照</span></th><th class='l'>备注</th></tr></thead><tbody></tbody></table></div>
<button class='lg-more' id='lgMore' hidden>再显示 100 条</button>
<div class='lg-note'>结果已按方向调整并扣成本：正数=方向做对赚钱。<span class='vb'>待定</span> = 还没走够天数。<span class='vb warn'>换月</span> = 持有期间主力合约换月，主力连续的数字含假跳空，以加权为准。</div></div>"""
    cross = f"""<div class='card'><h3 class='blue'>交叉核对：为什么用加权、不用主力连续</h3>
<p style='font-size:13px'>主力连续是把不同月份合约硬拼起来的，换月当天两个合约的价差会变成一根假涨跌。2018 年以来 54 个品种共有 <b>{roll_n}</b> 个这样的跳空日（同日主力连续与加权涨跌幅差超过 {L['jump']} 个百分点），最大一次是 {escape(L['names'].get(roll_max_sym[0], roll_max_sym[0]))} 的 <b>{roll_max_sym[1][1]}%</b>。
加权指数是全部在市合约按持仓加权，不存在拼接跳空，所以结果用加权算；主力连续保留作对照：</p>
<div class='tbl' style='border-radius:6px;margin-top:8px'><table id='lgCross'><thead><tr><th class='l'>信号</th><th>两边方向一致</th><th>持有期遇到换月</th><th>遇换月时两边平均差</th><th>主力连续算的平均</th><th>加权算的平均</th></tr></thead><tbody></tbody></table></div>
<div class='lg-note'>5 日口径。跌势将尽、涨势将尽遇换月的比例明显偏高（约 11%，其他约 3-7%）：换月时主力合约持仓骤降，会被当成「减仓」，所以这两种形态里有一部分其实是换月造成的，不是真的资金离场。</div></div>"""
    method = f"""<details><summary>口径说明 · 和 aa-futures-research-ranking 的区别</summary><div class='card' style='border-radius:0 0 6px 6px;font-size:13px'>
<ul>
<li><b>记什么</b>：网站每天发布的有方向含义的信号——八种形态里的高富帅、跌势将尽（看多）和白富美、涨势将尽（看空）；MACD 八策略的首发买卖点；两者同日同向的「双重共振」。判定规则原样调用每日扫描的代码，输入也是同一份主力连续日线，等于「网站当天说了什么就记什么」。上涨乏力、下跌乏力、虚涨分歧、虚跌分歧没有明确方向，不记。</li>
<li><b>人工方向</b>：每周方向清单和库存同比板块，记在仓库 <code>ledger/manual_signals.csv</code>，每期一个品种一行（信号日、品种、多/空、来源、备注），提交后下次建站自动算账。</li>
<li><b>入场和结果</b>：信号日收盘后才发布，所以按下一交易日开盘价入场（含夜盘），第 N 日结果 = 第 N 个交易日收盘价 ÷ 入场价 − 1，看空取负，再扣往返成本 {L['cost']}%。</li>
<li><b>基准</b>：同一品种、同一持有天数，「每天都同方向做一次」的平均结果和胜率。信号要比这个好才算有用；期货长期偏涨或偏跌的品种，单看胜率会骗人。</li>
<li><b>可信度</b>：同一天几十个品种一起出信号、20 日窗口互相重叠，直接算 t 值会虚高；这里先按日期取平均再用 Newey-West 修正。</li>
<li><b>和那个仓库比</b>：它用新浪「品种0」主力连续算 1/5/20 日（会吃进换月假跳空），「具体合约交叉验证」只写了缓存脚本、还没接进回测，也没有基准和成本，研报观点从标题关键词提取；本页这四点都补上了。那个仓库没有许可证，本页只借了「事后记账 + 1/5/20 日 + 排名表」的思路，代码是重写的。</li>
<li><b>和「历史战绩」页的区别</b>：战绩页用信号日收盘价入场、不扣成本、主力连续、1/3/5 日，适合看形态本身；本页是能不能拿来交易的口径。比如高富帅「优选」，战绩页早期 400 天样本是 5 日胜率 55.1%，放到 2018 年以来 2,274 条、次日开盘入场扣成本后是 50.6%。</li>
</ul></div></details>"""
    js = """<script>(function(){
var D=null,G='全部',H='5',SYM='',SHOW=30;
var VC={'有效':'ok','反着用':'rev','近一年失灵':'warn'};
function $(id){return document.getElementById(id)}
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function sg(v,d){if(v==null)return '<span class="vb">待定</span>';var c=v>0?'up':v<0?'down':'';return '<span class="'+c+'">'+(v>0?'+':'')+v.toFixed(d==null?2:d)+'%</span>'}
function tname(k){var t=D.types.find(function(x){return x.key===k});return t?t.name:k}
function tdir(k,d){return d>0?'<span class="up">多</span>':'<span class="down">空</span>'}
function group(){return SYM||G}
function board(){
  var g=group(),A=D.agg[g]||{},rows=[];
  D.types.forEach(function(t){var x=(A[t.key]||{})[H];if(x)rows.push([t,x])});
  var ord={'有效':0,'近一年失灵':1,'看不出':2,'反着用':3,'样本不足':4};
  rows.sort(function(a,b){return (ord[a[1].v]-ord[b[1].v])||(b[1].ex-a[1].ex)});
  $('lgBoardSub').textContent='｜'+(SYM?(D.names[SYM]||SYM):(G==='池'?'我的6个品种':'全部54个品种'))+' · '+H+' 日后';
  $('lgBoard').tBodies[0].innerHTML=rows.length?rows.map(function(r){var t=r[0],x=r[1];
    var dir=t.dir?tdir(t.key,t.dir):'<span class="muted">多/空</span>';
    return '<tr><td class="l"><b>'+esc(t.name)+'</b> <span class="sm">'+esc(t.group)+'</span><div class="sm">'+esc(t.desc)+'</div></td><td>'+dir+'</td><td>'+x.n.toLocaleString()+'</td>'+
    '<td><span class="hitc">'+x.hit.toFixed(1)+'%<i title="随便做的胜率 '+x.base_hit+'%"><b style="width:'+Math.min(100,x.hit)+'%"></b><s style="left:'+Math.min(100,x.base_hit)+'%"></s></i></span></td>'+
    '<td>'+sg(x.avg)+'</td><td><b>'+sg(x.ex)+'</b></td><td>'+(x.ex12==null?'<span class="muted">—</span>':sg(x.ex12)+' <span class="sm">'+x.n12+'条</span>')+'</td>'+
    '<td>'+(x.t==null?'<span class="muted">—</span>':x.t.toFixed(1))+'</td><td><span class="vb '+(VC[x.v]||'')+'">'+x.v+'</span></td></tr>'}).join(''):'<tr><td colspan="9" class="muted">这个品种暂无记账数据</td></tr>';
}
function month(){
  var g=SYM?'池':G,M=D.monthly[g]||{},ms=D.months;
  $('lgMonthSub').textContent='｜'+(g==='池'?'我的6个品种':'全部54个品种')+(SYM?'（单品种样本太少，显示6个品种合计）':'');
  $('lgMonth').tHead.innerHTML='<tr><th class="l">信号</th>'+ms.map(function(m){return '<th>'+m.slice(2)+'</th>'}).join('')+'</tr>';
  $('lgMonth').tBodies[0].innerHTML=D.types.filter(function(t){return M[t.key]}).map(function(t){
    return '<tr><td class="l">'+esc(t.name)+'</td>'+ms.map(function(m){var c=M[t.key][m];if(!c)return '<td class="muted">·</td>';
      var a=Math.min(1,Math.abs(c[2])/2),bg=c[2]>0?'rgba(216,50,58,'+(0.08+a*0.5)+')':'rgba(23,138,76,'+(0.08+a*0.5)+')';
      return '<td class="c" style="background:'+bg+'" title="'+c[0]+' 条，胜率 '+c[1]+'%">'+(c[2]>0?'+':'')+c[2].toFixed(1)+'</td>'}).join('')+'</tr>'}).join('');
}
function detail(){
  var ty=$('lgType').value,g=group(),pool=D.pool;
  var rows=D.recent.filter(function(r){return (!ty||r[2]===ty)&&(g==='全部'||(g==='池'?pool.indexOf(r[1])>=0:r[1]===g))});
  $('lgDetSub').textContent='共 '+rows.length+' 条';
  $('lgDet').tBodies[0].innerHTML=rows.slice(0,SHOW).map(function(r){
    var roll=r[9]?' <span class="vb warn">换月</span>':'';
    return '<tr><td>'+r[0]+'</td><td class="l">'+esc(D.names[r[1]]||r[1])+' <span class="sm">'+r[1].replace(/0$/,'')+'</span></td><td class="l">'+esc(tname(r[2]))+'</td><td>'+tdir(r[2],r[3])+'</td>'+
    '<td>'+(r[4]==null?'<span class="vb">待开盘</span>':r[4])+'</td><td>'+sg(r[5])+'</td><td>'+sg(r[6])+'</td><td>'+sg(r[7])+'</td><td>'+(r[8]==null?'<span class="muted">—</span>':sg(r[8]))+roll+'</td><td class="l sm">'+esc(r[10])+'</td></tr>'}).join('')||'<tr><td colspan="10" class="muted">没有符合条件的信号</td></tr>';
  $('lgMore').hidden=rows.length<=SHOW;
}
function cross(){
  $('lgCross').tBodies[0].innerHTML=D.types.filter(function(t){return (D.cross[t.key]||{})['5']}).map(function(t){var x=D.cross[t.key]['5'];
    return '<tr><td class="l">'+esc(t.name)+'</td><td>'+x.agree+'%</td><td>'+x.roll_pct+'%</td><td>'+(x.gap_roll==null?'—':x.gap_roll+' 个百分点')+'</td><td>'+sg(x.avg_m)+'</td><td>'+sg(x.avg_w)+'</td></tr>'}).join('');
}
function all(){board();month();detail()}
function bind(){
  document.querySelectorAll('.lg-bar button[data-g]').forEach(function(b){b.onclick=function(){G=b.dataset.g;SYM='';$('lgSym').value='';SHOW=30;
    document.querySelectorAll('.lg-bar button[data-g]').forEach(function(x){x.classList.toggle('on',x===b)});all()}});
  document.querySelectorAll('.lg-bar button[data-h]').forEach(function(b){b.onclick=function(){H=b.dataset.h;
    document.querySelectorAll('.lg-bar button[data-h]').forEach(function(x){x.classList.toggle('on',x===b)});board()}});
  var syms=Object.keys(D.agg).filter(function(k){return k!=='全部'&&k!=='池'}).sort(function(a,b){return (D.names[a]||a).localeCompare(D.names[b]||b,'zh-CN')});
  $('lgSym').innerHTML='<option value="">单个品种…</option>'+syms.map(function(s){return '<option value="'+s+'">'+esc(D.names[s]||s)+' '+s.replace(/0$/,'')+'</option>'}).join('');
  $('lgSym').onchange=function(){SYM=this.value;SHOW=30;document.querySelectorAll('.lg-bar button[data-g]').forEach(function(x){x.classList.toggle('on',!SYM&&x.dataset.g===G)});all()};
  $('lgType').innerHTML='<option value="">全部信号</option>'+D.types.map(function(t){return '<option value="'+t.key+'">'+esc(t.name)+'</option>'}).join('');
  $('lgType').onchange=function(){SHOW=30;detail()};
  $('lgMore').onclick=function(){SHOW+=100;detail()};
}
fetch('ledger.json',{cache:'no-cache'}).then(function(r){return r.json()}).then(function(d){D=d;bind();all();cross()}).catch(function(){
  $('lgBoard').tBodies[0].innerHTML='<tr><td colspan="9" class="muted">记账数据加载失败，请刷新重试</td></tr>'});
})();</script>"""
    view = f"<div class='view' style='font-family:var(--sans)'>{_summary(L)}</div>"
    return css + head + kpis + view + controls + board + month + detail + cross + method + js
