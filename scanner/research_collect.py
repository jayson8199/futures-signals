#!/usr/bin/env python3
"""
期货公司公开研报采集（研报记账的数据源）。只采列表页的公开信息：机构、日期、标题、摘要、链接。
来源：交易可查（多家机构汇总）、中信期货、国泰君安期货、华泰期货、南华期货官网的公开研报列表接口。
接口地址参考 fuge0xsol/aa-futures-research-ranking 的说明（该仓库无许可证，代码为重写）。

输出：data/research/reports.csv（broker,date,title,source；按 机构+日期+标题 去重后增量合并，只增不删）。
      加 --raw 时另存原始响应到 data/research/raw/（调试用，已 gitignore，不入库）。方向识别和算账见 research_ledger.py。
用法：python scanner/research_collect.py [--raw]
"""
import csv
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "research" / "raw"
CSV = ROOT / "data" / "research" / "reports.csv"
COLS = ["broker", "date", "title", "source"]
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
      "Accept-Language": "zh-CN,zh;q=0.9"}
TIMEOUT = 40


def _save(name, obj):
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / f"{name}.json").write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def jykc(s):
    r = s.post("https://www.jiaoyikecha.com/ajax/report_list.php", data="page=1&limit=20000", timeout=90,
               headers={"Referer": "https://www.jiaoyikecha.com/", "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                        "X-Requested-With": "XMLHttpRequest"})
    return r.json()


def citic(s):
    out = []
    for page in range(1, 11):
        r = s.post("https://inst.citicsf.com/icsp-data-provider/api/t0/reportsQuery",
                   json={"pageNum": page, "pageSize": 100, "reportTypes": ["normal", "vip"]}, timeout=TIMEOUT,
                   headers={"Referer": "https://inst.citicsf.com/research-report/researchReportQuery", "Origin": "https://inst.citicsf.com"})
        d = r.json()
        out.append(d)
        items = d.get("data", d)
        if isinstance(items, dict):
            items = items.get("list") or items.get("records") or []
        if not items:
            break
        time.sleep(0.3)
    return out


def gtja(s):
    out = {}
    for cat in ("农林产品", "有色金属", "能源化工", "黑色金属"):
        pages = []
        for page in range(1, 6):
            html = s.get(f"https://www.gtjaqh.com/pc/report?page={page}&catType={quote(cat)}", timeout=TIMEOUT).text
            m = re.search(r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>', html, re.S)
            if not m:
                break
            pp = json.loads(m.group(1)).get("props", {}).get("pageProps", {})
            pages.append(pp)
            time.sleep(0.3)
        out[cat] = pages
    return out


def huatai(s):
    out = []
    for page in range(1, 8):
        r = s.post("https://www.htfc.com/servlet/json", data={"funcNo": "944351", "catalogId": "11452", "pageNum": page, "pageSize": 100}, timeout=TIMEOUT)
        d = r.json()
        out.append(d)
        time.sleep(0.3)
        if len(json.dumps(d)) < 300:
            break
    return out


def nanhua(s):
    out = {}
    page_url = "https://mall.nanhua.net/mall/r/w/reportNew/report-list.html"
    for t1 in ("DAY", "WEEK", "PRO", "HOT"):
        for sec in ("agri", "nonfe", "enchem", "black"):
            code, pages = f"{t1}_{sec}", []
            for page in range(1, 6):
                r = s.post("https://mall.nanhua.net/mall/nh/api/report/getPage.json", json={"type1Code": t1, "type2Code": code, "pageNo": page, "pageSize": 100},
                           timeout=TIMEOUT, headers={"Referer": page_url, "Origin": "https://mall.nanhua.net"})
                d = r.json()
                pages.append(d)
                if len(((d.get("data") or {}).get("result")) or []) < 100:
                    break
                time.sleep(0.2)
            out[code] = pages
    return out


def _broker(name):
    name = str(name or "").strip().replace("申银万国", "申万期货")
    return name if not name or name.endswith("期货") or name in ("格林大华", "紫金天风") else name + "期货"


def normalize(raw, today=None):
    """各来源原始响应 -> [(broker, date, title, source)]"""
    from datetime import date
    today = today or date.today()
    out = []
    j = raw.get("jykc")
    for x in (j.get("data") or []) if isinstance(j, dict) else []:
        md = str(x.get("report_date") or "")
        if re.fullmatch(r"\d{2}-\d{2}", md):      # 只有月-日：晚于今天的算去年
            y = today.year - (1 if (int(md[:2]), int(md[3:])) > (today.month, today.day + 1) else 0)
            out.append((_broker(x.get("broker_name")), f"{y}-{md}", x.get("title"), "交易可查"))
    for page in raw.get("citic") or []:
        for x in page.get("list") or []:
            d = str(x.get("rptDate") or "")
            if len(d) >= 8:
                out.append(("中信期货", f"{d[:4]}-{d[4:6]}-{d[6:8]}", x.get("rptAllTitle"), "官网"))
    for pages in (raw.get("gtja") or {}).values():
        for pp in pages:
            t = pp.get("TYBREPORT")
            for x in t if isinstance(t, list) else []:
                out.append(("国泰君安期货", str(x.get("time") or "")[:10], x.get("title"), "官网"))
    for page in raw.get("huatai") or []:
        for res in page.get("results") or []:
            for x in res.get("data") or []:
                out.append(("华泰期货", str(x.get("publish_date") or x.get("create_date") or "")[:10], x.get("title"), "官网"))
    for pages in (raw.get("nanhua") or {}).values():
        for page in pages:
            for x in (page.get("data") or {}).get("result") or []:
                out.append(("南华期货", str(x.get("date") or "")[:10], x.get("title") or x.get("fileName"), "官网"))
    rows = []
    for b, d, t, src in out:
        t = re.sub(r"\s+", " ", str(t or "")).strip()
        if b and t and re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            rows.append((b, d, t, src))
    return rows


def merge(rows):
    old = []
    if CSV.exists():
        with open(CSV, encoding="utf-8-sig", newline="") as f:
            old = [tuple(r[c] for c in COLS) for r in csv.DictReader(f)]
    seen = {r[:3] for r in old}
    new = []
    for r in rows:
        if r[:3] not in seen:
            seen.add(r[:3])
            new.append(r)
    allr = sorted(old + new, key=lambda r: (r[1], r[0], r[2]))
    CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        w.writerows(allr)
    return len(new), len(allr)


def main():
    keep_raw = "--raw" in sys.argv
    s = requests.Session()
    s.headers.update(UA)
    status, raw = {}, {}
    for name, fn in (("jykc", jykc), ("citic", citic), ("gtja", gtja), ("huatai", huatai), ("nanhua", nanhua)):
        t0 = time.time()
        try:
            raw[name] = fn(s)
            if keep_raw:
                _save(name, raw[name])
            status[name] = {"ok": True, "sec": round(time.time() - t0, 1)}
        except Exception as e:  # 单个来源失败不影响其他来源
            status[name] = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}", "sec": round(time.time() - t0, 1)}
        print(name, status[name], flush=True)
    rows = normalize(raw)
    added, total = merge(rows)
    print(f"本次解析 {len(rows)} 条，新增 {added} 条，库内共 {total} 条")
    return 0 if rows else 1


if __name__ == "__main__":
    sys.exit(main())
