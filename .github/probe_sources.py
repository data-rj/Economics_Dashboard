"""Temporary: print small samples of the Treasury, OMB and FRED sources the
new Government charts will use, so their formats can be checked. Never
prints the FRED key.
"""
import io
import json
import os
import re
import zipfile

import pandas as pd
import requests

KEY = os.environ.get("FRED_API_KEY", "")
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
FD = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/mts/mts_table_9"


def section(title):
    print("\n" + "=" * 20, title, "=" * 20, flush=True)


def safe(fn):
    try:
        fn()
    except Exception as exc:  # report and continue with the next probe
        print("ERROR:", type(exc).__name__, str(exc).replace(KEY, "***")[:500])


def treasury():
    section("Treasury MTS Table 9: FY2026 year-end rows")
    r = requests.get(FD, params={"filter": "record_date:eq:2026-09-30", "page[size]": 300}, timeout=60)
    print("status", r.status_code)
    body = r.json()
    print("meta:", json.dumps(body.get("meta", {}))[:1200])
    print("links:", body.get("links"))
    rows = body.get("data", [])
    if rows:
        print("fields:", list(rows[0].keys()))
        for row in rows:
            print(json.dumps(row))
    section("Treasury MTS Table 9: Net Interest, most recent and earliest")
    for sort in ("-record_date", "record_date"):
        r = requests.get(FD, params={"filter": "classification_desc:eq:Net Interest", "sort": sort, "page[size]": 4}, timeout=60)
        print("sort", sort, "status", r.status_code, "total-count", r.json().get("meta", {}).get("total-count"))
        for row in r.json().get("data", []):
            print(json.dumps(row))
    section("Treasury MTS Table 9: earliest record_date overall")
    r = requests.get(FD, params={"sort": "record_date", "page[size]": 3, "fields": "record_date,classification_desc"}, timeout=60)
    print(r.status_code, r.text[:600])


def omb():
    section("OMB Historical Tables page")
    page = requests.get("https://www.whitehouse.gov/omb/information-resources/budget/historical-tables/", headers=UA, timeout=60)
    print("status", page.status_code, "length", len(page.text))
    links = sorted(set(re.findall(r'href="([^"]+\.(?:xlsx?|zip))"', page.text, re.I)))
    for link in links:
        print("link:", link)
    target = next((l for l in links if re.search(r"hist08z4", l, re.I)), None)
    if target is None:
        zips = [l for l in links if l.lower().endswith(".zip")]
        print("no hist08z4 link; zips:", zips)
        if not zips:
            return
        z = zipfile.ZipFile(io.BytesIO(requests.get(zips[0], headers=UA, timeout=120).content))
        names = z.namelist()
        print("zip members (first 40):", names[:40])
        member = next(n for n in names if re.search(r"08z4", n, re.I))
        raw, target = z.read(member), member
    else:
        resp = requests.get(target, headers=UA, timeout=120)
        print("table status", resp.status_code, "bytes", len(resp.content), "content-type", resp.headers.get("content-type"))
        raw = resp.content
    section(f"OMB Table 8.4 ({target})")
    xls = pd.ExcelFile(io.BytesIO(raw))
    print("sheets:", xls.sheet_names)
    sheet = xls.parse(xls.sheet_names[0], header=None)
    print("shape:", sheet.shape)
    with pd.option_context("display.max_columns", 40, "display.width", 400, "display.max_colwidth", 40):
        print(sheet.head(12).to_string())
        print("...")
        print(sheet.iloc[50:72].to_string())
        print("...")
        print(sheet.tail(12).to_string())


def fred():
    section("FRED series metadata and latest observations")
    base = "https://api.stlouisfed.org/fred"
    for sid in ["MTSR133FMS", "MTSO133FMS", "MTSDS133FMS", "GDP", "FYONGDA188S", "FYFRGDA188S", "FYOIGDA188S"]:
        meta = requests.get(f"{base}/series", params={"series_id": sid, "api_key": KEY, "file_type": "json"}, timeout=60).json()
        s = (meta.get("seriess") or [{}])[0]
        obs = requests.get(f"{base}/series/observations", params={"series_id": sid, "api_key": KEY, "file_type": "json", "sort_order": "desc", "limit": 3}, timeout=60).json()
        print(sid, "|", s.get("title"), "|", s.get("units"), "|", s.get("frequency"), "|", s.get("seasonal_adjustment_short"),
              "|", s.get("observation_start"), "->", s.get("observation_end"), "| latest:",
              [(o["date"], o["value"]) for o in obs.get("observations", [])])
    section("FRED search: Monthly Treasury Statement interest")
    for text in ["Monthly Treasury Statement interest", "federal outlays net interest monthly"]:
        res = requests.get(f"{base}/series/search", params={"search_text": text, "api_key": KEY, "file_type": "json", "limit": 25}, timeout=60).json()
        for s in res.get("seriess", []):
            print(text, "->", s["id"], "|", s["title"], "|", s["frequency_short"], "|", s["observation_start"], "->", s["observation_end"])


for probe in (treasury, omb, fred):
    safe(probe)
