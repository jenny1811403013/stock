import os
import json
import time
import urllib.request
import urllib.parse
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

VERIFIED_OVERRIDES = {
    "2881": {
        "yield": 3.28,
        "annualEps": {"2026": 8.80, "2025": 8.37, "2024": 10.77, "2023": 4.80, "2022": 3.54},
        "divHistory": {
            "2026": {"cash": 4.25, "stock": 0.0, "exPrevClose": 129.50, "fillDays": None},
            "2025": {"cash": 4.25, "stock": 0.0, "exPrevClose": 129.50, "fillDays": 21},
            "2024": {"cash": 4.50, "stock": 0.25, "exPrevClose": 92.50, "fillDays": 18},
            "2023": {"cash": 2.50, "stock": 0.50, "exPrevClose": 82.80, "fillDays": 27},
            "2022": {"cash": 1.50, "stock": 0.50, "exPrevClose": 62.60, "fillDays": 29},
            "2021": {"cash": 3.50, "stock": 0.50, "exPrevClose": 60.40, "fillDays": 24}
        }
    }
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
    """將 '115/12/08' 或 '115/12/08＊' 轉為 '2026-12-08'"""
    s = str(roc_date_str).replace("＊", "").replace("*", "").strip()
    parts = s.split("/")
    if len(parts) != 3:
        return None
    try:
        y = int(parts[0]) + 1911
        m = int(parts[1])
        d = int(parts[2])
        return f"{y:04d}-{m:02d}-{d:02d}"
    except ValueError:
        return None


def get_recent_month_anchors(months_back=3):
    """取得最近 months_back 個月的每月 1 號 datetime 物件（由舊到新）"""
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
    """
    針對歷史 K 線筆數不足 45 筆的個股，自動向 TWSE (STOCK_DAY) 與 TPEx (st43_result)
    抓取最近 3 個月份的真實歷史日成交開高低收與成交張數。
    """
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
                        # 欄位: [日期, 成交股數, 成交金額, 開盤價, 最高價, 最低價, 收盤價, 漲跌價差, 成交筆數]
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
                    # 欄位: [日期, 成交仟股, 成交仟元, 開盤, 最高, 最低, 收盤, 漲跌, 筆數]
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
    # 1. TWSE 每日收盤價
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

    # 2. TWSE 本益比 / 殖利率 / 股價淨值比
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

    # 3. TPEx 上櫃每日收盤與估值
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


def normalize_date_str(raw_d):
    s = str(raw_d).strip().replace("/", "-")
    if len(s) == 7 and s.isdigit():
        y = int(s[:3]) + 1911
        return f"{y}-{s[3:5]}-{s[5:7]}"
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    return s


def compute_fill_days(code, ex_date_raw, target_price, kline_data):
    bars = kline_data.get(code, [])
    if not bars or target_price <= 0:
        return None
    ex_iso = normalize_date_str(ex_date_raw)
    trading_days = 0
    for b in bars:
        b_date = b.get("date", "")
        if b_date > ex_iso:
            trading_days += 1
            if to_float(b.get("high")) >= target_price or to_float(b.get("close")) >= target_price:
                return trading_days
    return None


def fetch_official_dividends_and_fill_days(stocks_map, kline_data):
    twse_divs = fetch_json("https://openapi.twse.com.tw/v1/exchangeReport/TWT49U") or []
    for row in twse_divs:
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

        if ex_prev > 0:
            st = stocks_map.setdefault(code, {})
            dh = st.setdefault("divHistory", {})
            dh[str(earnings_year)] = {
                "cash": round(cash_div, 2),
                "stock": round(stock_div, 2),
                "exPrevClose": round(ex_prev, 2),
                "exDate": ex_date_raw,
                "fillDays": compute_fill_days(code, ex_date_raw, ex_prev, kline_data)
            }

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
        if ex_prev > 0:
            st = stocks_map.setdefault(code, {})
            dh = st.setdefault("divHistory", {})
            dh[str(earnings_year)] = {
                "cash": round(cash_div, 2),
                "stock": round(stock_div, 2),
                "exPrevClose": round(ex_prev, 2),
                "exDate": ex_date_raw,
                "fillDays": compute_fill_days(code, ex_date_raw, ex_prev, kline_data)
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


def apply_verified_overrides(stocks_map):
    for code, ov in VERIFIED_OVERRIDES.items():
        st = stocks_map.setdefault(code, {})
        if "yield" in ov:
            st["dividendYield"] = ov["yield"]
        if "annualEps" in ov:
            st.setdefault("annualEps", {}).update(ov["annualEps"])
        if "divHistory" in ov:
            dh = st.setdefault("divHistory", {})
            for yr, item in ov["divHistory"].items():
                dh[yr] = item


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

    # 1. 先補齊近 3 個月真實歷史日 K 線
    backfill_real_kline(kline_data)

    # 2. 更新最新盤後報價、財報 EPS、除權息與填息天數、法人與營收
    fetch_daily_quotes_and_valuation(stocks_map)
    fetch_official_eps(stocks_map)
    fetch_official_dividends_and_fill_days(stocks_map, kline_data)
    fetch_institutional_and_revenue(stocks_map)
    apply_verified_overrides(stocks_map)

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

    print(f"[OK] Synced {len(stocks_map)} stocks & real K-lines on {trade_date}")


if __name__ == "__main__":
    main()
