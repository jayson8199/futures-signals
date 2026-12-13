#!/usr/bin/env python3
"""
期货公司公开研报采集（研报记账的数据源）。只采列表页的公开信息：机构、日期、标题、摘要、链接。
来源：交易可查（多家机构汇总）、中信期货、国泰君安期货、华泰期货、南华期货官网的公开研报列表接口。
接口地址参考 fuge0xsol/aa-futures-research-ranking 的说明（该仓库无许可证，代码为重写）。

输出：data/research/raw/<source>.json（原始响应，便于核对字段）；合并与方向识别见 research_ledger.py。
用法：python scanner/research_collect.py
"""
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "research" / "raw"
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


def main():
    s = requests.Session()
    s.headers.update(UA)
    status = {}
    for name, fn in (("jykc", jykc), ("citic", citic), ("gtja", gtja), ("huatai", huatai), ("nanhua", nanhua)):
        t0 = time.time()
        try:
            obj = fn(s)
            _save(name, obj)
            status[name] = {"ok": True, "bytes": len(json.dumps(obj, ensure_ascii=False)), "sec": round(time.time() - t0, 1)}
        except Exception as e:  # 单个来源失败不影响其他来源
            status[name] = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}", "sec": round(time.time() - t0, 1)}
        print(name, status[name], flush=True)
    status["_time"] = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    _save("_status", status)
    return 0 if any(v.get("ok") for k, v in status.items() if not k.startswith("_")) else 1


if __name__ == "__main__":
    sys.exit(main())
