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


def fetch_finmind(dataset, data_id, start_date="2021-01-01"):
    params = urllib.parse.urlencode({
        "dataset": dataset,
        "data_id": data_id,
        "start_date": start_date
    })
    url = f"https://api.finmindtrade.com/api/v4/data?{params}"
    res = fetch_json(url, timeout=20)
    if res and res.get("status") == 200:
        return res.get("data", [])
    return []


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


def sync_all_stocks_5yr_history(stocks_map, kline_data):
    """
    透過 FinMind 免費公開端點一次補齊 40 檔上市櫃金融股 2021~2026 的：
    1. 真實歷史日 K 線 (TaiwanStockPrice) -> 用於 K 線圖 + 除息前一日收盤價 + 精準填息天數
    2. 真實歷年現金股利與股票股利 (TaiwanStockDividend) -> 按盈餘所屬年度對齊
    3. 真實歷年財報 EPS (TaiwanStockFinancialStatements) -> 逐季加總為年度 EPS
    """
    for idx, (code, market) in enumerate(STOCK_CODES.items(), 1):
        print(f"[{idx}/40] Syncing 5-year official history for {code} ({market})...")
        st = stocks_map.setdefault(code, {})

        # 1. 抓 2021-01-01 至今每日股價
        prices = fetch_finmind("TaiwanStockPrice", code, start_date="2021-01-01")
        price_by_date = {}
        sorted_dates = []
        bars_all = []

        for p in prices:
            d = p.get("date")
            close_p = to_float(p.get("close"))
            if not d or close_p <= 0:
                continue
            open_p = to_float(p.get("open"), close_p) or close_p
            high_p = to_float(p.get("max"), close_p) or close_p
            low_p = to_float(p.get("min"), close_p) or close_p
            vol_lots = round(to_float(p.get("Trading_Volume")) / 1000)
            bar = {
                "date": d,
                "open": round(open_p, 2),
                "high": round(high_p, 2),
                "low": round(low_p, 2),
                "close": round(close_p, 2),
                "volume": vol_lots
            }
            price_by_date[d] = bar
            sorted_dates.append(d)
            bars_all.append(bar)

        if bars_all:
            kline_data[code] = bars_all[-120:]
            last_bar = bars_all[-1]
            st["close"] = last_bar["close"]
            st["open"] = last_bar["open"]
            st["high"] = last_bar["high"]
            st["low"] = last_bar["low"]
            st["volume"] = last_bar["volume"]
            if len(bars_all) >= 2:
                prev_close = bars_all[-2]["close"]
                chg = round(last_bar["close"] - prev_close, 2)
                st["change"] = chg
                st["changePct"] = round((chg / prev_close) * 100, 2) if prev_close > 0 else 0.0

        # 2. 抓 2021-01-01 至今財報 EPS
        fin_rows = fetch_finmind("TaiwanStockFinancialStatements", code, start_date="2021-01-01")
        quarterly_eps = {}
        for r in fin_rows:
            if r.get("type") == "EPS":
                d = r.get("date", "")
                val = to_float(r.get("value"), default=None)
                if len(d) >= 7 and val is not None:
                    yr = d[:4]
                    q_key = d[:7]
                    quarterly_eps.setdefault(yr, {})[q_key] = val

        ann_eps = st.setdefault("annualEps", {})
        for yr, q_map in quarterly_eps.items():
            # FinMind 損益表為單季 EPS，加總該年度已公布各季即為年度累計 EPS
            total_eps = round(sum(q_map.values()), 2)
            ann_eps[yr] = total_eps
            if yr == str(NOW.year) or yr == str(NOW.year - 1):
                st["latestEps"] = {
                    "year": int(yr),
                    "quarter": str(len(q_map)),
                    "eps": total_eps
                }

        # 3. 抓 2022-01-01 至今除權息紀錄（2022 發放對應 2021 盈餘年度）
        div_rows = fetch_finmind("TaiwanStockDividend", code, start_date="2022-01-01")
        dh = st.setdefault("divHistory", {})

        for r in div_rows:
            ex_cash_date = str(r.get("CashExDividendTradingDate") or "").strip()
            ex_stock_date = str(r.get("StockExDividendTradingDate") or "").strip()
            ex_date = ex_cash_date or ex_stock_date
            if len(ex_date) < 10:
                continue

            pay_year = int(ex_date[:4])
            # 確認盈餘所屬年度（若 API 有提供 year 欄位則優先解析，否則以發放年 - 1）
            raw_yr = str(r.get("year") or "").strip()
            if raw_yr.isdigit():
                y_num = int(raw_yr)
                earnings_year = y_num + 1911 if y_num < 1911 else y_num
            else:
                earnings_year = pay_year - 1

            cash_div = round(
                to_float(r.get("CashEarningsDistribution")) + to_float(r.get("CashStatutorySurplus")),
                2
            )
            stock_div = round(
                to_float(r.get("StockEarningsDistribution")) + to_float(r.get("StockStatutorySurplus")),
                2
            )

            # 尋找除息交易日「前一個交易日」的真實收盤價，並計算實際填息天數
            ex_prev_close = 0.0
            fill_days = None
            if sorted_dates:
                prev_dates = [d for d in sorted_dates if d < ex_date]
                if prev_dates:
                    prev_d = prev_dates[-1]
                    ex_prev_close = price_by_date[prev_d]["close"]

                if ex_prev_close > 0:
                    after_dates = [d for d in sorted_dates if d >= ex_date]
                    for day_idx, ad in enumerate(after_dates, 1):
                        b = price_by_date[ad]
                        if b["high"] >= ex_prev_close or b["close"] >= ex_prev_close:
                            fill_days = day_idx
                            break

            yr_key = str(earnings_year)
            existing_rec = dh.get(yr_key)
            if existing_rec:
                existing_rec["cash"] = round(existing_rec["cash"] + cash_div, 2)
                existing_rec["stock"] = round(existing_rec["stock"] + stock_div, 2)
                if ex_prev_close > 0 and existing_rec.get("exPrevClose", 0) == 0:
                    existing_rec["exPrevClose"] = ex_prev_close
                if fill_days and not existing_rec.get("fillDays"):
                    existing_rec["fillDays"] = fill_days
            else:
                dh[yr_key] = {
                    "cash": cash_div,
                    "stock": stock_div,
                    "exPrevClose": ex_prev_close,
                    "exDate": ex_date,
                    "fillDays": fill_days
                }

        days_list = [v["fillDays"] for v in dh.values() if isinstance(v.get("fillDays"), (int, float)) and v["fillDays"] > 0]
        if days_list:
            st["fillDays"] = round(sum(days_list) / len(days_list))

        time.sleep(0.35)


def fetch_daily_quotes_and_valuation(stocks_map):
    """用證交所與櫃買中心最新盤後 API 更新當日最新收盤價、殖利率、PE、PB"""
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

    # 1. 一次補齊 40 檔上市櫃 2021~2026 真實日 K 線、財報 EPS、現金/股票股利與填息天數
    sync_all_stocks_5yr_history(stocks_map, kline_data)

    # 2. 用證交所 / 櫃買中心最新盤後 API 覆蓋當日最新收盤價、殖利率、PE、PB
    fetch_daily_quotes_and_valuation(stocks_map)

    # 3. 補齊三大法人買賣超與單月營收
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

    print(f"[OK] Synced all {len(stocks_map)} stocks (5-year EPS, dividends, fill days & K-lines) on {trade_date}")


if __name__ == "__main__":
    main()
