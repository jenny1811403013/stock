import os
import json
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

TZ_TW = timezone(timedelta(hours=8))
NOW = datetime.now(TZ_TW)

STOCK_CODES = {
    # 金控 (13)
    "2880": "TWSE", "2881": "TWSE", "2882": "TWSE", "2883": "TWSE",
    "2884": "TWSE", "2885": "TWSE", "2886": "TWSE", "2887": "TWSE",
    "2889": "TWSE", "2890": "TWSE", "2891": "TWSE", "2892": "TWSE",
    "5880": "TWSE",
    # 銀行 (9)
    "2801": "TWSE", "2812": "TWSE", "2834": "TWSE", "2836": "TWSE",
    "2838": "TWSE", "2845": "TWSE", "2849": "TWSE", "2897": "TWSE",
    "5876": "TWSE",
    # 保險/保經 (6)
    "2816": "TWSE", "2832": "TWSE", "2850": "TWSE", "2851": "TWSE",
    "2852": "TWSE", "5878": "TPEx",
    # 證券/期貨/票券/租賃 (12)
    "2820": "TWSE", "2855": "TWSE", "5864": "TPEx", "6005": "TWSE",
    "6015": "TPEx", "6016": "TPEx", "6020": "TPEx", "6021": "TPEx",
    "6023": "TPEx", "6024": "TWSE", "6026": "TPEx", "5871": "TWSE"
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json, text/plain, */*"
}


def fetch_json(url, timeout=20):
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
            return json.loads(raw)
    except Exception as e:
        print(f"[WARN] Fetch JSON failed ({url}): {e}")
        return None


def to_float(val, default=0.0):
    if val is None:
        return default
    s = str(val).replace(",", "").replace("%", "").replace("+", "").strip()
    if s in ("", "-", "--", "X", "N/A", "null", "None"):
        return default
    try:
        return float(s)
    except ValueError:
        return default


def to_int(val, default=0):
    return int(round(to_float(val, default)))


def roc_to_ad_year(roc_str):
    s = str(roc_str).strip()
    if not s:
        return None
    if "/" in s:
        part = s.split("/")[0]
    elif "-" in s:
        part = s.split("-")[0]
    elif "年" in s:
        part = s.split("年")[0]
    elif len(s) >= 7 and s.isdigit():
        part = s[:3]
    else:
        part = s
    try:
        y = int(part)
        return y + 1911 if y < 1911 else y
    except ValueError:
        return None


def roc_date_to_iso(roc_date_str):
    """將 '115/12/08' 或 '115年07月10日' 轉為 '2026-12-08'"""
    s = str(roc_date_str).replace("＊", "").replace("*", "").replace("年", "/").replace("月", "/").replace("日", "").strip()
    parts = s.split("/")
    if len(parts) != 3:
        return None
    try:
        y = int(parts[0])
        if y < 1911:
            y += 1911
        m = int(parts[1])
        d = int(parts[2])
        return f"{y:04d}-{m:02d}-{d:02d}"
    except ValueError:
        return None


def get_recent_month_anchors(months_back=3):
    anchors = []
    y, m = NOW.year, NOW.month
    for _ in range(months_back):
        anchors.append(datetime(y, m, 1, tzinfo=TZ_TW))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    anchors.reverse()
    return anchors


def load_existing_data():
    os.makedirs("data", exist_ok=True)
    market_data = {"tradeDate": NOW.strftime("%Y-%m-%d"), "stocks": {}, "news": [], "literature": []}
    kline_data = {}
    if os.path.exists("data/market_data.json"):
        try:
            with open("data/market_data.json", "r", encoding="utf-8") as f:
                market_data = json.load(f)
        except Exception:
            pass
    if os.path.exists("data/history_kline.json"):
        try:
            with open("data/history_kline.json", "r", encoding="utf-8") as f:
                kline_data = json.load(f)
        except Exception:
            pass
    return market_data, kline_data


def backfill_real_kline(kline_data):
    """向 TWSE (STOCK_DAY) 與 TPEx (st43_result) 回補近 3 個月真實歷史日 K 線"""
    month_anchors = get_recent_month_anchors(months_back=3)

    for code, market in STOCK_CODES.items():
        existing_bars = kline_data.get(code, [])
        if len(existing_bars) >= 45:
            continue

        bar_map = {b["date"]: b for b in existing_bars if b.get("date")}
        print(f"[INFO] Backfilling 3-month real K-line for {code} ({market})...")

        if market == "TWSE":
            for dt in month_anchors:
                ymd = dt.strftime("%Y%m%d")
                url = f"https://www.twse.com.tw/exchangeReport/STOCK_DAY?response=json&date={ymd}&stockNo={code}"
                res = fetch_json(url, timeout=15)
                if res and res.get("stat") == "OK":
                    for row in res.get("data", []):
                        if len(row) < 7:
                            continue
                        iso_d = roc_date_to_iso(row[0])
                        close_p = to_float(row[6])
                        if iso_d and close_p > 0:
                            open_p = to_float(row[3], close_p) or close_p
                            high_p = to_float(row[4], close_p) or close_p
                            low_p = to_float(row[5], close_p) or close_p
                            vol_lots = round(to_float(row[1]) / 1000)
                            bar_map[iso_d] = {
                                "date": iso_d,
                                "open": round(open_p, 2),
                                "high": round(high_p, 2),
                                "low": round(low_p, 2),
                                "close": round(close_p, 2),
                                "volume": vol_lots
                            }
                time.sleep(0.6)
        else:
            for dt in month_anchors:
                roc_ym = f"{dt.year - 1911}/{dt.month:02d}"
                url = f"https://www.tpex.org.tw/web/stock/aftertrading/daily_trading_info/st43_result.php?l=zh-tw&d={roc_ym}&stkno={code}"
                res = fetch_json(url, timeout=15)
                rows = (res or {}).get("aaData") or []
                for row in rows:
                    if len(row) < 7:
                        continue
                    iso_d = roc_date_to_iso(row[0])
                    close_p = to_float(row[6])
                    if iso_d and close_p > 0:
                        open_p = to_float(row[3], close_p) or close_p
                        high_p = to_float(row[4], close_p) or close_p
                        low_p = to_float(row[5], close_p) or close_p
                        vol_lots = to_int(row[1])
                        bar_map[iso_d] = {
                            "date": iso_d,
                            "open": round(open_p, 2),
                            "high": round(high_p, 2),
                            "low": round(low_p, 2),
                            "close": round(close_p, 2),
                            "volume": vol_lots
                        }
                time.sleep(0.6)

        sorted_bars = [bar_map[k] for k in sorted(bar_map.keys())]
        if sorted_bars:
            kline_data[code] = sorted_bars[-120:]


def fetch_daily_quotes_and_valuation(stocks_map):
    twse_day = fetch_json("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL") or []
    for row in twse_day:
        code = str(row.get("Code", "")).strip()
        if code in STOCK_CODES:
            close_p = to_float(row.get("ClosingPrice"))
            chg = to_float(row.get("Change"))
            prev_p = close_p - chg
            chg_pct = round((chg / prev_p) * 100, 2) if prev_p > 0 else 0.0
            st = stocks_map.setdefault(code, {})
            if close_p > 0:
                st["close"] = close_p
                st["change"] = round(chg, 2)
                st["changePct"] = chg_pct
                st["open"] = to_float(row.get("OpeningPrice"), close_p)
                st["high"] = to_float(row.get("HighestPrice"), close_p)
                st["low"] = to_float(row.get("LowestPrice"), close_p)
                st["volume"] = round(to_float(row.get("TradeVolume")) / 1000)

    twse_bwibbu = fetch_json("https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL") or []
    for row in twse_bwibbu:
        code = str(row.get("Code", "")).strip()
        if code in STOCK_CODES:
            st = stocks_map.setdefault(code, {})
            yld = to_float(row.get("DividendYield"))
            pe = to_float(row.get("PEratio"))
            pb = to_float(row.get("PBratio"))
            if yld > 0:
                st["dividendYield"] = yld
            if pe > 0:
                st["peRatio"] = pe
            if pb > 0:
                st["pbRatio"] = pb

    tpex_day = fetch_json("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes") or []
    for row in tpex_day:
        code = str(row.get("SecuritiesCompanyCode", "")).strip()
        if code in STOCK_CODES:
            close_p = to_float(row.get("Close"))
            chg = to_float(row.get("Change"))
            prev_p = close_p - chg
            chg_pct = round((chg / prev_p) * 100, 2) if prev_p > 0 else 0.0
            st = stocks_map.setdefault(code, {})
            if close_p > 0:
                st["close"] = close_p
                st["change"] = round(chg, 2)
                st["changePct"] = chg_pct
                st["open"] = to_float(row.get("Open"), close_p)
                st["high"] = to_float(row.get("High"), close_p)
                st["low"] = to_float(row.get("Low"), close_p)
                st["volume"] = round(to_float(row.get("TradingShares")) / 1000)

    tpex_val = fetch_json("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_peratio_analysis") or []
    for row in tpex_val:
        code = str(row.get("SecuritiesCompanyCode", "")).strip()
        if code in STOCK_CODES:
            st = stocks_map.setdefault(code, {})
            yld = to_float(row.get("DividendYield"))
            pe = to_float(row.get("PriceEarningRatio"))
            pb = to_float(row.get("PriceBookRatio"))
            if yld > 0:
                st["dividendYield"] = yld
            if pe > 0:
                st["peRatio"] = pe
            if pb > 0:
                st["pbRatio"] = pb


def fetch_official_eps(stocks_map):
    """抓取公開資訊觀測站官方財報基本每股盈餘（EPS）"""
    eps_endpoints = [
        "https://openapi.twse.com.tw/v1/opendata/t187ap14_L",
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_basi",
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_ins",
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_bd",
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_fh",
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_ci",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap14_O",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap06_O_bd",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap06_O_ci"
    ]

    for url in eps_endpoints:
        rows = fetch_json(url) or []
        for row in rows:
            code = str(row.get("公司代號") or row.get("SecuritiesCompanyCode") or "").strip()
            if code not in STOCK_CODES:
                continue
            ad_year = roc_to_ad_year(row.get("年度") or row.get("Year"))
            quarter = str(row.get("季別") or row.get("Quarter") or "").strip()
            eps_val = None
            for k, v in row.items():
                if "基本每股盈餘" in k or "每股盈餘" in k:
                    parsed = to_float(v, default=None)
                    if parsed is not None:
                        eps_val = parsed
                        break
            if ad_year and eps_val is not None:
                st = stocks_map.setdefault(code, {})
                ann = st.setdefault("annualEps", {})
                if quarter in ("4", "04", ""):
                    ann[str(ad_year)] = round(eps_val, 2)
                else:
                    if str(ad_year) not in ann:
                        ann[str(ad_year)] = round(eps_val, 2)
                    st["latestEps"] = {
                        "year": ad_year,
                        "quarter": quarter,
                        "eps": round(eps_val, 2)
                    }


def compute_fill_days(code, ex_iso_date, target_price, kline_data):
    bars = kline_data.get(code, [])
    if not bars or not ex_iso_date or target_price <= 0:
        return None
    trading_days = 0
    for b in bars:
        b_date = b.get("date", "")
        if b_date > ex_iso_date:
            trading_days += 1
            if to_float(b.get("high")) >= target_price or to_float(b.get("close")) >= target_price:
                return trading_days
    return None


def fetch_official_dividends_and_fill_days(stocks_map, kline_data):
    """
    直接向證交所歷史除權息結果表 API (20220101 ~ 今日) 與櫃買除權息 API 抓取近 5 年真實股利與除息前一日收盤價。
    台灣市場慣例：於 Y 年除權息者，其所屬盈餘年度為 Y - 1。
    """
    end_ymd = NOW.strftime("%Y%m%d")
    hist_url = f"https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20220101&endDate={end_ymd}&response=json"
    res = fetch_json(hist_url, timeout=25)

    if res and res.get("stat") == "OK":
        fields = res.get("fields", [])
        idx_date = next((i for i, f in enumerate(fields) if "資料日期" in f or "日期" in f), 0)
        idx_code = next((i for i, f in enumerate(fields) if "股票代號" in f or "代號" in f), 1)
        idx_prev = next((i for i, f in enumerate(fields) if "除權息前收盤價" in f), 3)
        idx_ref = next((i for i, f in enumerate(fields) if "除權息參考價" in f), 4)
        idx_type = next((i for i, f in enumerate(fields) if "權/息" in f or "權息" in f), 5)

        for row in res.get("data", []):
            if len(row) <= max(idx_date, idx_code, idx_prev, idx_ref):
                continue
            code = str(row[idx_code]).strip()
            if code not in STOCK_CODES:
                continue

            iso_d = roc_date_to_iso(row[idx_date])
            if not iso_d:
                continue
            pay_year = int(iso_d[:4])
            earnings_year = pay_year - 1

            ex_prev = to_float(row[idx_prev])
            ex_ref = to_float(row[idx_ref])
            ex_type = str(row[idx_type]).strip() if len(row) > idx_type else ""

            if ex_prev <= 0:
                continue

            st = stocks_map.setdefault(code, {})
            dh = st.setdefault("divHistory", {})
            rec = dh.setdefault(str(earnings_year), {
                "cash": 0.0,
                "stock": 0.0,
                "exPrevClose": round(ex_prev, 2),
                "exDate": iso_d,
                "fillDays": None
            })

            # 判斷該筆除權息事件為「息(現金股利)」或「權(股票股利)」
            if "息" in ex_type and "權" not in ex_type:
                cash_div = round(max(0.0, ex_prev - ex_ref), 2)
                if cash_div > 0:
                    rec["cash"] = round(rec["cash"] + cash_div, 2)
                    rec["exPrevClose"] = round(ex_prev, 2)
                    rec["exDate"] = iso_d
            elif "權" in ex_type and "息" not in ex_type:
                # 除權參考價 = 前收盤 / (1 + 配股率)，反推每股股票股利 = (前收盤 / 參考價 - 1) * 10
                if ex_ref > 0 and ex_prev > ex_ref:
                    stk_div = round(((ex_prev / ex_ref) - 1.0) * 10.0, 2)
                    if stk_div > 0:
                        rec["stock"] = round(rec["stock"] + stk_div, 2)
                        if rec["cash"] == 0:
                            rec["exPrevClose"] = round(ex_prev, 2)
            else:
                # 權息同日除權息時，先以差額估算現金股利並保留紀錄
                diff = round(max(0.0, ex_prev - ex_ref), 2)
                if diff > 0 and rec["cash"] == 0:
                    rec["cash"] = diff
                    rec["exPrevClose"] = round(ex_prev, 2)
                    rec["exDate"] = iso_d

            rec["fillDays"] = compute_fill_days(code, rec["exDate"], rec["exPrevClose"], kline_data)

    # 補充最新年度 OpenAPI TWT49U（含明確 CashDividend / StockDividendRatio 欄位）
    twse_latest = fetch_json("https://openapi.twse.com.tw/v1/exchangeReport/TWT49U") or []
    for row in twse_latest:
        code = str(row.get("Code", "")).strip()
        if code not in STOCK_CODES:
            continue
        ex_date_raw = str(row.get("Date", "")).strip()
        pay_year = roc_to_ad_year(ex_date_raw)
        if not pay_year:
            continue
        earnings_year = pay_year - 1
        ex_prev = to_float(row.get("ClosingPriceBeforeExDividend"))
        ex_ref = to_float(row.get("ExDividendReferencePrice"))
        cash_div = to_float(row.get("CashDividend"))
        if cash_div == 0 and ex_prev > 0 and ex_ref > 0 and ex_prev > ex_ref:
            cash_div = round(ex_prev - ex_ref, 2)
        stock_div = to_float(row.get("StockDividendRatio"))
        iso_d = roc_date_to_iso(ex_date_raw) or ex_date_raw

        if ex_prev > 0:
            st = stocks_map.setdefault(code, {})
            dh = st.setdefault("divHistory", {})
            dh[str(earnings_year)] = {
                "cash": round(cash_div, 2),
                "stock": round(stock_div, 2),
                "exPrevClose": round(ex_prev, 2),
                "exDate": iso_d,
                "fillDays": compute_fill_days(code, iso_d, ex_prev, kline_data)
            }

    # TPEx 上櫃除權息
    tpex_divs = fetch_json("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_exright_daily") or []
    for row in tpex_divs:
        code = str(row.get("SecuritiesCompanyCode", "")).strip()
        if code not in STOCK_CODES:
            continue
        ex_date_raw = str(row.get("ExDate", "")).strip()
        pay_year = roc_to_ad_year(ex_date_raw)
        if not pay_year:
            continue
        earnings_year = pay_year - 1
        ex_prev = to_float(row.get("PreviousClose"))
        cash_div = to_float(row.get("CashDividend"))
        stock_div = to_float(row.get("StockDividend"))
        iso_d = roc_date_to_iso(ex_date_raw) or ex_date_raw
        if ex_prev > 0:
            st = stocks_map.setdefault(code, {})
            dh = st.setdefault("divHistory", {})
            dh[str(earnings_year)] = {
                "cash": round(cash_div, 2),
                "stock": round(stock_div, 2),
                "exPrevClose": round(ex_prev, 2),
                "exDate": iso_d,
                "fillDays": compute_fill_days(code, iso_d, ex_prev, kline_data)
            }

    for code, st in stocks_map.items():
        dh = st.get("divHistory", {})
        days_list = [v["fillDays"] for v in dh.values() if isinstance(v.get("fillDays"), (int, float)) and v["fillDays"] > 0]
        if days_list:
            st["fillDays"] = round(sum(days_list) / len(days_list))


def fetch_institutional_and_revenue(stocks_map):
    date_str = NOW.strftime("%Y%m%d")
    t86 = fetch_json(f"https://www.twse.com.tw/rwd/zh/fund/T86?date={date_str}&selectType=ALLBUT0999&response=json")
    if t86 and t86.get("stat") == "OK":
        for row in t86.get("data", []):
            code = str(row[0]).strip()
            if code in STOCK_CODES:
                foreign = round(to_float(row[4]) / 1000)
                trust = round(to_float(row[10]) / 1000)
                dealer = round(to_float(row[11]) / 1000)
                stocks_map.setdefault(code, {})["institutional"] = {
                    "foreign": foreign,
                    "trust": trust,
                    "dealer": dealer,
                    "total": foreign + trust + dealer
                }

    rev_urls = [
        "https://openapi.twse.com.tw/v1/opendata/t187ap05_L",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O"
    ]
    for url in rev_urls:
        rows = fetch_json(url) or []
        for row in rows:
            code = str(row.get("公司代號") or row.get("SecuritiesCompanyCode") or "").strip()
            if code in STOCK_CODES:
                rev_k = to_float(row.get("營業收入-當月營收"))
                yoy = to_float(row.get("營業收入-去年同月增減(%)"))
                if rev_k > 0:
                    stocks_map.setdefault(code, {})["revenue"] = {
                        "monthlyBillion": round(rev_k / 100000, 2),
                        "yoyPct": round(yoy, 2)
                    }


def update_kline_latest_bar(stocks_map, kline_data, trade_date):
    for code, st in stocks_map.items():
        close_p = to_float(st.get("close"))
        if close_p <= 0:
            continue
        bars = kline_data.setdefault(code, [])
        bar_obj = {
            "date": trade_date,
            "open": to_float(st.get("open"), close_p),
            "high": to_float(st.get("high"), close_p),
            "low": to_float(st.get("low"), close_p),
            "close": close_p,
            "volume": to_int(st.get("volume"), 0)
        }
        if bars and bars[-1].get("date") == trade_date:
            bars[-1] = bar_obj
        elif not bars or bars[-1].get("date", "") < trade_date:
            bars.append(bar_obj)
        kline_data[code] = bars[-120:]


def fetch_news():
    news_list = []
    rss_sources = [
        ("金融專題", "https://news.google.com/rss/search?q=%E9%87%91%E6%8E%A7+OR+%E9%8A%80%E8%A1%8C+OR+%E5%A3%BD%E9%9A%AA+%E8%82%A1%E5%88%A9+OR+%E7%9B%88%E9%A4%98+when:7d&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"),
        ("台股快訊", "https://news.google.com/rss/search?q=%E5%8F%B0%E8%82%A1+%E9%87%91%E8%9E%8D%E8%82%A1+when:7d&hl=zh-TW&gl=TW&ceid=TW:zh-Hant")
    ]
    for tag, url in rss_sources:
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=15) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            for item in root.findall(".//item")[:10]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                pub = (item.findtext("pubDate") or "").strip()
                if title and link:
                    news_list.append({
                        "tag": tag,
                        "title": title,
                        "link": link,
                        "published": pub[:16],
                        "publishedAt": pub
                    })
        except Exception as e:
            print(f"[WARN] RSS fetch failed: {e}")
    return news_list[:20]


def fetch_openalex_literature():
    url = "https://api.openalex.org/works?search=bank+dividend+policy+capital+insurance+claims&filter=type:article,from_publication_date:2022-01-01&sort=cited_by_count:desc&per-page=8"
    data = fetch_json(url)
    results = []
    if data and "results" in data:
        for w in data["results"]:
            title = w.get("title")
            src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or "Peer-Reviewed Journal"
            yr = w.get("publication_year")
            doi = w.get("doi") or w.get("id")
            auths = [a.get("author", {}).get("display_name", "") for a in (w.get("authorships") or [])[:3]]
            if title and doi:
                results.append({
                    "topic": "金融實證期刊",
                    "title": title,
                    "authors": ", ".join([a for a in auths if a]) or "Academic Authors",
                    "year": yr,
                    "journal": src,
                    "url": doi
                })
    return results


def main():
    market_data, kline_data = load_existing_data()
    stocks_map = market_data.get("stocks", {})

    backfill_real_kline(kline_data)
    fetch_daily_quotes_and_valuation(stocks_map)
    fetch_official_eps(stocks_map)
    fetch_official_dividends_and_fill_days(stocks_map, kline_data)
    fetch_institutional_and_revenue(stocks_map)

    trade_date = NOW.strftime("%Y-%m-%d")
    update_kline_latest_bar(stocks_map, kline_data, trade_date)

    news = fetch_news()
    lit = fetch_openalex_literature()

    market_data["tradeDate"] = trade_date
    market_data["stocks"] = stocks_map
    if news:
        market_data["news"] = news
    if lit:
        market_data["literature"] = lit

    with open("data/market_data.json", "w", encoding="utf-8") as f:
        json.dump(market_data, f, ensure_ascii=False, indent=2)
    with open("data/history_kline.json", "w", encoding="utf-8") as f:
        json.dump(kline_data, f, ensure_ascii=False, indent=2)

    print(f"[OK] Synced {len(stocks_map)} stocks from TWSE/TPEx/MOPS on {trade_date}")


if __name__ == "__main__":
    main()
