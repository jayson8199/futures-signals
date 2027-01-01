#!/usr/bin/env python3
"""
研报记账：期货公司公开研报里的多空观点，发布后 1/5/20 个交易日对不对。

数据：research_collect.py 采下来的 data/research/reports.csv（交易可查汇总 + 中信/国泰君安/华泰/南华官网的公开研报列表，只有标题）。
思路借鉴 fuge0xsol/aa-futures-research-ranking（无许可证，只借思路，代码重写）。和它的区别：
  - 只记「一份报告只讲一个品种、且写了明确方向」的观点；一份报告讲几个品种的（如"三油两粕"）不拆、不猜；
  - 方向词分强弱两档，「震荡」「观望」这类没方向的不记；多空词同时出现且打平的不记；
  - 方向词要说的是价格本身：「运费上涨」「基差走强」「库存回落」这类不算；带问号的标题不算；
  - 结果用加权指数算、次日开盘入场、扣成本、对比「同品种随便同方向做」的基准（同 signal_ledger.py）；
  - 同一机构同一天对同一品种只记一次，避免日报+周报重复刷样本。
用法：python scanner/research_ledger.py   # 打印覆盖率和汇总，便于核对
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scanner"))
import signal_ledger as SL  # noqa: E402
from scan import SYMBOLS  # noqa: E402

CSV = ROOT / "data" / "research" / "reports.csv"
HORIZONS = SL.HORIZONS
MIN_N = 30

# 品种别名（长词优先匹配）。股指、集运不记：研报多讲大盘，和单一合约对不上。
ALIAS = {
    "RB0": ["螺纹钢", "螺纹"], "HC0": ["热轧卷板", "热卷"], "SS0": ["不锈钢"], "I0": ["铁矿石", "铁矿"], "J0": ["焦炭"], "JM0": ["焦煤"],
    "SF0": ["硅铁"], "SM0": ["锰硅", "硅锰"],
    "CU0": ["沪铜", "铜"], "AL0": ["沪铝", "电解铝", "铝"], "ZN0": ["沪锌", "锌"], "PB0": ["沪铅", "铅"], "NI0": ["沪镍", "镍"], "SN0": ["沪锡", "锡"],
    "AU0": ["黄金", "沪金"], "AG0": ["白银", "沪银"],
    "SC0": ["原油"], "FU0": ["高硫燃料油", "燃料油", "燃油"], "LU0": ["低硫燃料油", "低硫燃油"], "BU0": ["沥青"], "PG0": ["液化石油气", "液化气", "LPG"],
    "TA0": ["PTA"], "MA0": ["甲醇"], "EG0": ["乙二醇", "MEG"], "EB0": ["苯乙烯"], "V0": ["PVC", "聚氯乙烯"], "L0": ["塑料", "LLDPE", "聚乙烯"],
    "PP0": ["聚丙烯"], "RU0": ["天然橡胶", "天胶"], "NR0": ["20号胶"], "SP0": ["纸浆"], "PF0": ["短纤"], "PX0": ["对二甲苯", "PX"], "SH0": ["烧碱"],
    "SA0": ["纯碱"], "FG0": ["玻璃"], "UR0": ["尿素"],
    "M0": ["豆粕"], "Y0": ["豆油"], "P0": ["棕榈油", "棕榈"], "OI0": ["菜籽油", "菜油"], "RM0": ["菜粕"], "C0": ["玉米"], "SR0": ["白糖"],
    "CF0": ["棉花"], "AP0": ["苹果"], "PK0": ["花生"], "SI0": ["工业硅"], "LC0": ["碳酸锂"],
}
# 这些词出现时，对应的短别名不算（"铜"不能命中"铜箔"、"铝"不能命中"氧化铝"、"玉米"不能命中"玉米淀粉"）
BLOCK = ["氧化铝", "铸造铝", "铝合金", "多晶硅", "玉米淀粉", "合成橡胶", "丁二烯橡胶", "顺丁橡胶", "瓶片", "纯苯", "红枣", "生猪", "鸡蛋", "国债", "股指",
         "期权", "原木", "胶版", "双胶", "铜箔", "铝箔", "PX-TA", "PX/TA"]
BLOCK_KEEP = {}
# 一份报告讲多个品种的常见叫法：出现即不记
MULTI = ["三油两粕", "油脂油料", "油脂", "油料", "双焦", "煤焦", "聚烯烃", "贵金属", "有色", "黑色", "能化", "化工", "农产品", "软商品", "养殖", "聚酯", "钢材", "钢矿",
         "双硅", "铁合金", "合金", "粕类", "蛋白粕", "汇总", "早报", "晨报", "早评", "早班车", "交易指引", "日评", "策略日报", "期现日报", "综述", "Summary", "合集", "早盘解读", "周报汇总"]

# 方向词：(词, 方向, 强度)。强=明确表态；弱=偏向性描述
STRONG = [("看涨", 1), ("看多", 1), ("做多", 1), ("偏多", 1), ("逢低买入", 1), ("逢低做多", 1), ("逢低布局多", 1), ("多单持有", 1), ("多配", 1),
          ("看跌", -1), ("看空", -1), ("做空", -1), ("偏空", -1), ("逢高卖出", -1), ("逢高做空", -1), ("逢高沽空", -1), ("逢高空", -1), ("空单持有", -1), ("空配", -1)]
WEAK = [("偏强", 1), ("走强", 1), ("上行", 1), ("上涨", 1), ("反弹", 1), ("拉涨", 1), ("企稳回升", 1), ("探底回升", 1), ("触底反弹", 1), ("止跌", 1), ("回暖", 1), ("震荡上", 1), ("重心上移", 1), ("上移", 1),
        ("强势", 1), ("易涨难跌", 1), ("支撑较强", 1), ("支撑强", 1), ("突破上", 1), ("新高", 1), ("延续涨", 1), ("涨势", 1), ("修复", 1), ("抬升", 1),
        ("偏弱", -1), ("走弱", -1), ("下行", -1), ("下跌", -1), ("回落", -1), ("承压", -1), ("弱势", -1), ("震荡下", -1), ("重心下移", -1), ("下移", -1),
        ("易跌难涨", -1), ("压力较大", -1), ("压制", -1), ("新低", -1), ("延续跌", -1), ("跌势", -1), ("下探", -1), ("探底", -1), ("回调", -1), ("累库", -1)]
NEG = ["难", "不宜", "谨慎", "乏力", "受限", "有限", "放缓", "空间不大", "不追", "未改", "警惕", "不足", "或", "存疑", "待", "防", "勿", "不"]   # 紧跟在方向词前后时，该词不算


# 方向词前面若是这些主语，说的不是期货价格本身（运费涨、基差走强、库存回落……），不算
NON_PRICE = ["运费", "基差", "月差", "价差", "升水", "贴水", "升贴水", "库存", "仓单", "需求", "内需", "外需", "消费", "供应", "供给", "产量", "开工", "产能", "成本", "利润",
             "股市", "美元", "美股", "汇率", "利率", "出口", "进口", "到港", "发运", "情绪", "预期", "风险", "压力", "支撑", "外盘", "现货", "煤价", "油价", "原料",
             "下游", "上游", "宏观", "政策", "资金", "持仓", "成交", "波动", "估值", "加工费", "溢价", "排产", "检修", "负荷", "补库", "去库", "销区", "产区", "港口",
             "正套", "反套", "供需", "合成胶", "丙烯", "丁二烯", "纯苯", "钢厂", "铁水", "终端", "旺季", "淡季", "天气", "降雨", "地缘", "关税", "美联储", "美豆", "伦"]
QUESTION = ["？", "?", "何时", "能否", "多久", "是否", "吗", "几何", "怎么", "如何", "还是"]


def find_symbol(text):
    """只在整段文字指向唯一品种时返回代码"""
    if any(m in text for m in MULTI):
        return None
    t = text
    hits = set()
    pairs = sorted(((nm, sym) for sym, names in ALIAS.items() for nm in names), key=lambda x: -len(x[0]))
    for b in sorted(BLOCK, key=len, reverse=True):      # 先摘掉容易误伤的长词
        if b in t and b not in BLOCK_KEEP:
            if b in ("期权", "国债", "股指"):
                return None
            hits.add("?" + b)
            t = t.replace(b, "□")
    for nm, sym in pairs:
        if nm in t:
            hits.add(sym)
            t = t.replace(nm, "□")
    for other in ("丙烯", "橡胶", "淀粉", "硅", "LPG"):
        if other in t:
            hits.add("?" + other)
    return next(iter(hits)) if len(hits) == 1 and not next(iter(hits)).startswith("?") else None


def find_direction(text):
    """返回 (方向, 档位, 命中的词)；无方向返回 (0, '', '')。按逗号/空格切成小句，逐句判断方向词说的是不是价格"""
    if any(q in text for q in QUESTION):
        return 0, "", ""
    score, words, strong = 0, [], False
    for clause in re.split(r"[，,；;：:。、\s\-—|｜/]+", text):
        t = clause
        for table, w in ((STRONG, 2), (WEAK, 1)):
            for word, d in table:
                for m in re.finditer(re.escape(word), t):
                    before, after = t[max(0, m.start() - 8):m.start()], t[m.end():m.end() + 8]
                    if any(n in before[-4:] + after for n in NEG) or any(n in before for n in NON_PRICE):
                        continue
                    score += d * w
                    words.append(word)
                    strong = strong or w == 2
                t = t.replace(word, "□" * len(word))
    if score == 0:
        return 0, "", ""
    return (1 if score > 0 else -1), ("明确" if strong else "偏向"), "、".join(dict.fromkeys(words))


def _clean_title(t):
    t = re.sub(r"\.pdf$", "", str(t or "").strip(), flags=re.I)
    t = re.sub(r"20\d{6}|2\d{5}|\d{4}-\d{2}-\d{2}|\d{2}-\d{2}-\d{2}", "", t)
    return re.sub(r"[【\[（(]?(银河|五矿|格林大华|光大|光期|瑞达|广发|申万|申银万国|中泰|长江|紫金天风|国联|国信|南华|东海|华泰|方正中期|大越|中信|国泰君安)(期货)?(研究院|研究所)?[】\]）)]?", "", t)


def load_reports():
    """读 data/research/reports.csv -> [{broker, date, title, source}]"""
    import csv
    if not CSV.exists():
        return []
    with open(CSV, encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.DictReader(f) if r.get("broker") and r.get("title") and r.get("date")]


def extract(reports):
    """返回观点列表；同一机构同一天同一品种只留一条（方向打架的丢弃）"""
    views = defaultdict(list)
    funnel = Counter()
    for r in reports:
        funnel["全部研报"] += 1
        title = _clean_title(r["title"])
        sym = find_symbol(title)
        if not sym:
            funnel["讲多个品种或认不出品种"] += 1
            continue
        d, lvl, words = find_direction(title)
        if not d:
            funnel["单品种但没写方向"] += 1
            continue
        funnel["有明确方向"] += 1
        views[(r["broker"], r["date"], sym)].append((d, lvl, words, r["title"], r["source"]))
    out = []
    for (broker, dt, sym), vs in views.items():
        if len({v[0] for v in vs}) > 1:
            funnel["同日自相矛盾丢弃"] += 1
            continue
        v = sorted(vs, key=lambda x: x[1] != "明确")[0]
        out.append({"broker": broker, "date": dt, "sym": sym, "dir": v[0], "lvl": v[1], "words": v[2], "title": v[3], "source": v[4]})
    funnel["入账观点"] = len(out)
    return out, dict(funnel)


def _agg(rows):
    if not rows:
        return None
    r = np.array([x["r"] for x in rows])
    return {"n": len(rows), "hit": round(float((r > 0).mean() * 100), 1), "base_hit": round(float(np.mean([x["bh"] for x in rows]) * 100), 1),
            "avg": round(float(r.mean()), 3), "ex": round(float(np.mean([x["ex"] for x in rows])), 3)}


def verdict(a, t):
    if not a or a["n"] < MIN_N or t is None:
        return "样本不足"
    if a["ex"] > 0 and t >= 2:
        return "说得准"
    if a["ex"] < 0 and t <= -2:
        return "常说反"
    return "看不出"


def compute():
    reports = load_reports()
    views, funnel = extract(reports)
    by_sym = defaultdict(list)
    for v in views:
        by_sym[v["sym"]].append(v)
    recs, detail, asof = [], [], ""
    for sym, vs in by_sym.items():
        w_rows = SL.load_weighted(sym)
        if len(w_rows) < 200:
            continue
        W = SL.Series(w_rows)
        asof = max(asof, W.dates[-1])
        s0 = max(0, len(W.c) - 750)      # 基准取近三年
        base = {}
        for h in HORIZONS:
            arr = np.array([x for x in (W.ret(e, h) for e in range(s0, len(W.c))) if x is not None])
            base[h] = (float(arr.mean()), float((arr > SL.COST).mean()), float((-arr > SL.COST).mean()))
        for v in vs:
            e = W.next_idx(v["date"])
            row = dict(v, entry=round(float(W.o[e]), 2) if e is not None else None, r={})
            for h in HORIZONS:
                rw = W.ret(e, h)
                if rw is None:
                    continue
                r = v["dir"] * rw - SL.COST
                row["r"][h] = round(r, 2)
                recs.append({"broker": v["broker"], "sym": sym, "date": v["date"], "h": h, "dir": v["dir"], "lvl": v["lvl"], "r": r,
                             "ex": r - v["dir"] * base[h][0], "bh": base[h][1] if v["dir"] > 0 else base[h][2]})
            detail.append(row)

    def table(key, rows_filter=lambda x: True):
        out = {}
        groups = defaultdict(lambda: defaultdict(list))
        for x in recs:
            if rows_filter(x):
                groups[key(x)][x["h"]].append(x)
        for g, hs in groups.items():
            th = {}
            for h, rows in hs.items():
                a = _agg(rows)
                t = SL.nw_t([(x["date"], x["ex"]) for x in rows], h)
                a["t"] = None if t is None else round(t, 2)
                a["v"] = verdict(a, t)
                a["long_pct"] = round(float(np.mean([x["dir"] > 0 for x in rows]) * 100))
                th[h] = a
            out[g] = th
        return out

    sector = {}
    try:
        from build_site import SECTOR as _S
        sector = dict(_S)
    except Exception:
        pass
    sec = lambda x: sector.get(x["sym"], "其他")  # noqa: E731
    secs = sorted({sec(x) for x in recs})
    brokers = {"全部": table(lambda x: x["broker"])}
    for s in secs:
        brokers[s] = table(lambda x: x["broker"], lambda x, s=s: sec(x) == s)
    brokers["明确表态"] = table(lambda x: x["broker"], lambda x: x["lvl"] == "明确")
    detail.sort(key=lambda r: (r["date"], r["broker"], r["sym"]), reverse=True)
    dates = sorted(v["date"] for v in views) or [""]
    return {"asof": asof, "span": (dates[0], dates[-1]), "funnel": funnel, "n_reports": len(reports), "n_brokers": len({r["broker"] for r in reports}), "n_views": len(views),
            "horizons": list(HORIZONS), "cost": SL.COST, "names": {s: v[0] for s, v in SYMBOLS.items()}, "sectors": secs,
            "brokers": brokers, "all": table(lambda x: "全部机构"), "by_sym": table(lambda x: x["sym"]),
            "by_dir": table(lambda x: "看多" if x["dir"] > 0 else "看空"), "by_lvl": table(lambda x: x["lvl"]),
            "detail": [[r["date"], r["broker"], r["sym"], r["dir"], r["lvl"], r["words"], r["title"][:60], r["entry"],
                        r["r"].get(1), r["r"].get(5), r["r"].get(20)] for r in detail[:1500]]}


if __name__ == "__main__":
    L = compute()
    print("研报", L["n_reports"], "观点", L["n_views"], "区间", L["span"], "价格截至", L["asof"])
    print("漏斗", L["funnel"])

    def show(title, tb):
        print(f"\n== {title} ==  n 胜率(基准) 平均 超额 t 结论 | 1日 / 5日 / 20日")
        for g, th in sorted(tb.items(), key=lambda kv: -(kv[1].get(5, {}).get("n", 0))):
            print(f"{str(g):<8}", " | ".join(f"{a['n']:>5} {a['hit']:5.1f}({a['base_hit']:4.1f}) {a['avg']:+.2f} {a['ex']:+.2f} t={a['t']} {a['v']} 多{a['long_pct']}%"
                                             for h in HORIZONS for a in [th.get(h)] if a))
    show("全部", L["all"]); show("多空", L["by_dir"]); show("档位", L["by_lvl"]); show("机构", L["brokers"]["全部"]); show("品种", L["by_sym"])
    import random
    random.seed(3)
    print("\n抽查 40 条：")
    for r in random.sample(L["detail"], min(40, len(L["detail"]))):
        print(r[0], r[1], L["names"].get(r[2]), "多" if r[3] > 0 else "空", r[4], f"[{r[5]}]", "|", r[6])
