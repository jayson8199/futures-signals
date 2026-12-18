#!/usr/bin/env python3
"""
信号事后记账（ledger.html 的数据）

思路借鉴 fuge0xsol/aa-futures-research-ranking（研报观点发布后 1/5/20 日回测排名；该仓库未声明许可证，只借思路，未复制代码）。
在它的基础上改了三处，原因见 ledger_page.py 方法说明：
  1. 结果用「加权指数」(data/weighted) 算，不用主力连续——主力连续换月当天有假跳空（实测纯碱单日最大 21%）；
  2. 主力连续只做交叉核对：同一条信号两边方向是否一致，窗口里有换月跳空的标「换月」；
  3. 每类信号都和「同品种、同周期、随便哪天同方向做」的基准比，算超额；显著性用按日期聚合 + Newey-West t 值（20 日窗口重叠会虚高 t 值）。

信号来源：
  八种形态（有方向含义的 4 种）、MACD 八策略、两者同日同向「双重共振」——判定规则原样调用 scan.py / stats.py / macd8.py，
  输入用网站发布时同样的主力连续日线（data/long 2018 起 + data/history 每日续接），即「当天网站发布了什么就记什么」。
  人工方向（每周方向清单、库存同比板块）：ledger/manual_signals.csv，每期手工追加一行一个品种。

入场：信号日 T 收盘后发布，按 T+1 开盘价（加权）入场；第 h 日结果 = T+h 收盘价 / 入场价 - 1，空单取负，再扣往返成本 COST。
用法：python scanner/signal_ledger.py   # 打印汇总，便于本地核对；网页由 ledger_page.py 调用 compute()
"""
import csv
import math
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scanner"))
import macd8  # noqa: E402
import stats as stats_mod  # noqa: E402
from scan import SYMBOLS  # noqa: E402

HORIZONS = (1, 5, 20)
COST = 0.05          # 往返成本（%），手续费+滑点的保守估计
JUMP = 1.0           # 主力连续与加权同日涨跌幅相差超过 1 个百分点，视为换月跳空
MIN_N = 30           # 样本少于此数只列观察
POOL = ["RB0", "SA0", "MA0", "TA0", "M0", "V0"]   # 四顺现用品种池
RECENT_DAYS = 40     # 明细只展示最近 40 个交易日
MANUAL = ROOT / "ledger" / "manual_signals.csv"

PAT_DIR = {"高富帅": 1, "跌势将尽": 1, "白富美": -1, "涨势将尽": -1}
PAT_DESC = {"高富帅": "上涨·放量·增仓", "跌势将尽": "下跌·缩量·减仓", "白富美": "下跌·放量·增仓", "涨势将尽": "上涨·缩量·减仓"}

TYPES = (
    [{"key": f"P_{p}", "name": p, "group": "八种形态", "dir": d, "desc": PAT_DESC[p]} for p, d in PAT_DIR.items()]
    + [{"key": f"M{i + 1}", "name": macd8.STRAT_SHORT[i], "group": "MACD买卖点", "dir": 1 if macd8.STRAT_DIR[i] == "多" else -1,
        "desc": macd8.STRAT_MEANING[i]} for i in range(8)]
    + [{"key": "R_L", "name": "双重共振·多", "group": "共振", "dir": 1, "desc": "MACD 多头买点 + 高富帅/跌势将尽 同日"},
       {"key": "R_S", "name": "双重共振·空", "group": "共振", "dir": -1, "desc": "MACD 空头卖点 + 白富美/涨势将尽 同日"}]
)
MANUAL_TYPES = {"方向清单": "每周方向清单（人工研判）", "库存板块": "库存同比方向板块（规则）"}


def _read_csv(path):
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def load_main(sym):
    """主力连续：data/long 打底，data/history 覆盖（同为新浪主力连续）"""
    by = {}
    for sub in ("long", "history"):
        for r in _read_csv(ROOT / "data" / sub / f"{sym}.csv"):
            try:
                by[r["date"]] = (r["date"], float(r["open"]), float(r["close"]), int(float(r["volume"])), int(float(r["oi"])))
            except (KeyError, ValueError):
                continue
    return [by[d] for d in sorted(by)]


def load_weighted(sym):
    out = []
    for r in _read_csv(ROOT / "data" / "weighted" / f"{sym}.csv"):
        try:
            out.append((r["date"], float(r["open"]), float(r["close"])))
        except (KeyError, ValueError):
            continue
    return out


class Series:
    """按日期定位的开/收盘价序列，用于算 T+1 开盘入场、T+h 收盘出场"""

    def __init__(self, rows):
        self.dates = [r[0] for r in rows]
        self.o = np.array([r[1] for r in rows], dtype=float)
        self.c = np.array([r[2] for r in rows], dtype=float)
        self.pos = {d: i for i, d in enumerate(self.dates)}

    def next_idx(self, d):
        """严格晚于 d 的第一个交易日下标"""
        import bisect
        i = bisect.bisect_right(self.dates, d)
        return i if i < len(self.dates) else None

    def ret(self, e, h):
        if e is None or e + h - 1 >= len(self.c) or self.o[e] <= 0:
            return None
        x = e + h - 1
        return (self.c[x] / self.o[e] - 1) * 100


def nw_t(dated_vals, lag):
    """按日期聚合成一条序列，再用 Newey-West 标准误算 t 值（处理窗口重叠和同日多品种相关）"""
    by = defaultdict(list)
    for d, v in dated_vals:
        by[d].append(v)
    x = np.array([np.mean(by[d]) for d in sorted(by)])
    m = len(x)
    if m < 10:
        return None
    mu = x.mean()
    e = x - mu
    var = e @ e / m
    for k in range(1, min(lag, m - 1) + 1):
        var += 2 * (1 - k / (lag + 1)) * (e[k:] @ e[:-k]) / m
    return float(mu / math.sqrt(var / m)) if var > 0 else None


def gen_signals(main_rows):
    """返回 [(date, type_key, dir)]：规则与网站完全相同（stats.daily_patterns / macd8.scan_series）"""
    sigs = []
    ser = [(d, c, v, oi) for d, _, c, v, oi in main_rows]
    pat_by_date = {}
    for r in stats_mod.daily_patterns(ser):
        pat_by_date[r["date"]] = r["pattern"]
        if r["pattern"] in PAT_DIR:
            sigs.append((r["date"], f"P_{r['pattern']}", PAT_DIR[r["pattern"]]))
    hist = [{"date": d, "close": c} for d, _, c, _, _ in main_rows]
    res = set()
    for s in macd8.scan_series("", "", "", hist):
        d = 1 if s["direction"] == "多" else -1
        sigs.append((s["date"], f"M{s['sid']}", d))
        p = pat_by_date.get(s["date"])
        if p in PAT_DIR and PAT_DIR[p] == d:
            res.add((s["date"], "R_L" if d > 0 else "R_S", d))
    sigs.extend(sorted(res))
    return sigs


def manual_signals():
    out = []
    for r in _read_csv(MANUAL):
        sym = (r.get("symbol") or "").strip().upper()
        sym = sym if sym.endswith("0") else sym + "0"
        d = {"多": 1, "空": -1}.get((r.get("direction") or "").strip())
        src = (r.get("source") or "").strip()
        if sym in SYMBOLS and d and src in MANUAL_TYPES and r.get("date"):
            out.append((sym, r["date"].strip(), f"W_{src}", d, (r.get("note") or "").strip()))
    return out


def _agg(rows):
    """rows: dict(r, ex, base_hit, date) 列表"""
    n = len(rows)
    if not n:
        return None
    r = np.array([x["r"] for x in rows])
    return {"n": n, "hit": round(float((r > 0).mean() * 100), 1),
            "base_hit": round(float(np.mean([x["bh"] for x in rows]) * 100), 1),
            "avg": round(float(r.mean()), 3), "ex": round(float(np.mean([x["ex"] for x in rows])), 3)}


def verdict(full, recent, t):
    if not full or full["n"] < MIN_N or t is None:
        return "样本不足"
    if full["ex"] > 0 and t >= 2:
        return "有效" if (recent is None or recent["n"] < 10 or recent["ex"] > 0) else "近一年失灵"
    if full["ex"] < 0 and t <= -2:
        return "反着用"
    return "看不出"


def compute():
    types = list(TYPES) + [{"key": f"W_{k}", "name": k, "group": "人工方向", "dir": 0, "desc": v} for k, v in MANUAL_TYPES.items()]
    recs = []            # 每条信号 × 每个周期一行
    pending = []         # 明细用
    roll_stats = {}
    manual = defaultdict(list)
    for sym, d, k, dr, note in manual_signals():
        manual[sym].append((d, k, dr, note))
    asof = ""
    all_dates = set()
    for sym in SYMBOLS:
        main_rows, w_rows = load_main(sym), load_weighted(sym)
        if len(main_rows) < 200 or len(w_rows) < 200:
            continue
        W, M = Series(w_rows), Series([(d, o, c) for d, o, c, _, _ in main_rows])
        asof = max(asof, W.dates[-1])
        all_dates.update(W.dates[-RECENT_DAYS:])
        # 换月跳空日：同日主力连续与加权涨跌幅相差 > JUMP
        jump, gmax = set(), 0.0
        for i in range(1, len(M.dates)):
            d = M.dates[i]
            j = W.pos.get(d)
            pd_ = M.pos.get(W.dates[j - 1]) if j else None
            if j and pd_ is not None and pd_ == i - 1:
                rm = (M.c[i] / M.c[i - 1] - 1) * 100
                rw = (W.c[j] / W.c[j - 1] - 1) * 100
                if abs(rm - rw) > JUMP:
                    jump.add(d)
                    gmax = max(gmax, abs(rm - rw))
        roll_stats[sym] = [len(jump), round(gmax, 1)]
        # 基准：同期每天都按同方向做的结果
        start = main_rows[0][0]
        s0 = W.next_idx(start) or 0
        base = {}
        for h in HORIZONS:
            arr = np.array([v for v in (W.ret(e, h) for e in range(s0, len(W.c))) if v is not None])
            base[h] = (float(arr.mean()), float((arr > COST).mean()), float((-arr > COST).mean())) if len(arr) else (0.0, .5, .5)
        sigs = [(d, k, dr, "") for d, k, dr in gen_signals(main_rows)] + manual.get(sym, [])
        for d, k, dr, note in sigs:
            e = W.next_idx(d)
            em = M.next_idx(d)
            row = {"sym": sym, "date": d, "type": k, "dir": dr, "entry": round(float(W.o[e]), 2) if e is not None else None,
                   "note": note, "r": {}, "m": {}, "roll": {}}
            for h in HORIZONS:
                rw = W.ret(e, h)
                if rw is None:
                    continue
                r = dr * rw - COST
                rm = M.ret(em, h)
                rm = None if rm is None else dr * rm - COST
                x = e + h - 1
                rolled = any(W.dates[i] in jump for i in range(e, x + 1))
                row["r"][h], row["m"][h], row["roll"][h] = r, rm, rolled
                recs.append({"sym": sym, "date": d, "type": k, "h": h, "r": r, "rm": rm, "roll": rolled,
                             "ex": dr * rw - COST - dr * base[h][0],
                             "bh": base[h][1] if dr > 0 else base[h][2]})
            pending.append(row)

    cut12 = (date.fromisoformat(asof) - timedelta(days=365)).isoformat() if asof else ""
    groups = {"全部": None, "池": set(POOL)}
    groups.update({s: {s} for s in SYMBOLS})
    idx = defaultdict(list)
    for x in recs:
        idx[(x["type"], x["h"])].append(x)
    agg = {}
    for g, syms in groups.items():
        ga = {}
        for t in types:
            th = {}
            for h in HORIZONS:
                rows = [x for x in idx[(t["key"], h)] if syms is None or x["sym"] in syms]
                if not rows:
                    continue
                full = _agg(rows)
                rec = _agg([x for x in rows if x["date"] >= cut12])
                tv = nw_t([(x["date"], x["ex"]) for x in rows], h)
                full["t"] = None if tv is None else round(tv, 2)
                full["n12"], full["ex12"], full["hit12"] = (rec["n"], rec["ex"], rec["hit"]) if rec else (0, None, None)
                full["v"] = verdict(full, rec, tv)
                th[h] = full
            if th:
                ga[t["key"]] = th
        if ga:
            agg[g] = ga

    # 月度（5 日结果），最近 12 个月
    months = sorted({x["date"][:7] for x in recs})[-12:]
    monthly = {}
    for g in ("全部", "池"):
        syms = groups[g]
        mg = {}
        for t in types:
            cells = {}
            for mth in months:
                rows = [x for x in idx[(t["key"], 5)] if x["date"].startswith(mth) and (syms is None or x["sym"] in syms)]
                if rows:
                    cells[mth] = [len(rows), round(float(np.mean([x["r"] > 0 for x in rows]) * 100)), round(float(np.mean([x["ex"] for x in rows])), 2)]
            if cells:
                mg[t["key"]] = cells
        monthly[g] = mg

    # 交叉核对：主力连续 vs 加权
    cross = {}
    for t in types:
        th = {}
        for h in HORIZONS:
            rows = [x for x in idx[(t["key"], h)] if x["rm"] is not None]
            if rows:
                same = np.mean([(x["rm"] > 0) == (x["r"] > 0) for x in rows]) * 100
                rolled = [x for x in rows if x["roll"]]
                th[h] = {"agree": round(float(same), 1), "roll_pct": round(len(rolled) / len(rows) * 100, 1),
                         "gap_roll": round(float(np.mean([abs(x["rm"] - x["r"]) for x in rolled])), 2) if rolled else None,
                         "avg_m": round(float(np.mean([x["rm"] for x in rows])), 3), "avg_w": round(float(np.mean([x["r"] for x in rows])), 3)}
        if th:
            cross[t["key"]] = th

    # 明细：最近 RECENT_DAYS 个交易日（人工方向全部保留）
    first = min(all_dates) if all_dates else ""
    recent = []
    for row in pending:
        if row["date"] >= first or row["type"].startswith("W_"):
            f = lambda v: None if v is None else round(v, 2)  # noqa: E731
            recent.append([row["date"], row["sym"], row["type"], row["dir"], row["entry"],
                           *[f(row["r"].get(h)) for h in HORIZONS], f(row["m"].get(5)),
                           1 if any(row["roll"].values()) else 0, row["note"]])
    recent.sort(key=lambda r: (r[0], r[1], r[2]), reverse=True)

    span = (min(x["date"] for x in recs), max(x["date"] for x in recs)) if recs else ("", "")
    n_sig = len({(x["sym"], x["date"], x["type"]) for x in recs})
    return {"asof": asof, "span": span, "n_signals": n_sig, "cost": COST, "jump": JUMP, "horizons": list(HORIZONS),
            "pool": POOL, "names": {s: v[0] for s, v in SYMBOLS.items()}, "types": types, "agg": agg,
            "months": months, "monthly": monthly, "cross": cross, "recent": recent, "roll_days": roll_stats,
            "cut12": cut12}


if __name__ == "__main__":
    import time
    t0 = time.time()
    L = compute()
    print(f"耗时 {time.time() - t0:.1f}s  截至 {L['asof']}  区间 {L['span']}  信号 {L['n_signals']}  明细 {len(L['recent'])}")
    for g in ("全部", "池"):
        print(f"\n== {g} ==  信号 | 方向 | 1日 / 5日 / 20日: n 胜率(基准) 平均 超额 t 结论")
        for t in L["types"]:
            a = L["agg"].get(g, {}).get(t["key"])
            if not a:
                continue
            cells = []
            for h in HORIZONS:
                x = a.get(h)
                if x:
                    cells.append(f"{x['n']:>6} {x['hit']:5.1f}({x['base_hit']:4.1f}) {x['avg']:+.2f} {x['ex']:+.2f} t={x['t']} {x['v']}")
            print(f"{t['name']:<8} | " + " | ".join(cells))
    print("\n交叉核对(5日)：")
    for k, v in L["cross"].items():
        if 5 in v:
            print(k, v[5])
