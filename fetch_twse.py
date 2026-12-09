import os
import re
import json
import time
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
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

STOCK_NAMES = {
    "2880": "華南金", "2881": "富邦金", "2882": "國泰金", "2883": "凱基金",
    "2884": "玉山金", "2885": "元大金", "2886": "兆豐金", "2887": "台新新光金",
    "2889": "國票金", "2890": "永豐金", "2891": "中信金", "2892": "第一金",
    "5880": "合庫金", "2801": "彰銀", "2812": "台中銀", "2834": "臺企銀",
    "2836": "高雄銀", "2838": "聯邦銀", "2845": "遠東銀", "2849": "安泰銀",
    "2897": "王道銀行", "5876": "上海商銀", "2816": "旺旺保", "2832": "台產",
    "2850": "新產", "2851": "中再保", "2852": "第一保", "5878": "台名",
    "2820": "華票", "2855": "統一證", "5864": "致和證", "6005": "群益證",
    "6015": "宏遠證", "6016": "康和證", "6020": "大展證", "6021": "美好證",
    "6023": "元大期", "6024": "群益期", "6026": "福邦證", "5871": "中租-KY"
}

STOCK_ALIASES = {
    "2880": ["華南銀行", "華南永昌"],
    "2881": ["富邦人壽", "台北富邦", "富邦產險", "富邦證券"],
    "2882": ["國泰人壽", "國泰世華", "國泰產險", "國泰證券"],
    "2883": ["開發金", "凱基人壽", "凱基銀行", "凱基證券"],
    "2884": ["玉山銀行", "玉山證券"],
    "2885": ["元大證券", "元大銀行", "元大投信"],
    "2886": ["兆豐銀行", "兆豐票券", "兆豐產險"],
    "2887": ["台新金", "新光金", "台新銀行", "新光人壽", "台新證券"],
    "2889": ["國際票券", "國票證券"],
    "2890": ["永豐銀行", "永豐金證券"],
    "2891": ["中國信託", "中信銀", "台灣人壽"],
    "2892": ["第一銀行", "第一金證券"],
    "5880": ["合作金庫", "合庫銀"],
    "2897": ["王道銀"],
    "5871": ["中租迪和", "中租"]
}

GENERIC_SOURCES = {"金融專題", "台股快訊", "綜合財經", "財經快訊", "財經媒體", "Google新聞", ""}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json, application/xml, text/xml, text/plain, */*"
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
    for _ in range(2):
        res = fetch_json(url, timeout=20)
        if res and res.get("status") == 200:
            return res.get("data", [])
        time.sleep(0.8)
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
    for idx, (code, market) in enumerate(STOCK_CODES.items(), 1):
        print(f"[{idx}/40] Syncing 5-year history for {code} ({market})...")
        st = stocks_map.setdefault(code, {})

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
            total_eps = round(sum(q_map.values()), 2)
            ann_eps[yr] = total_eps
            if yr in (str(NOW.year), str(NOW.year - 1)):
                st["latestEps"] = {
                    "year": int(yr),
                    "quarter": str(len(q_map)),
                    "eps": total_eps
                }

        div_rows = fetch_finmind("TaiwanStockDividend", code, start_date="2022-01-01")
        dh = st.setdefault("divHistory", {})

        for r in div_rows:
            ex_cash_date = str(r.get("CashExDividendTradingDate") or "").strip()
            ex_stock_date = str(r.get("StockExDividendTradingDate") or "").strip()
            ex_date = ex_cash_date or ex_stock_date
            if len(ex_date) < 10:
                continue

            pay_year = int(ex_date[:4])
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

            ex_prev_close = 0.0
            fill_days = None
            if sorted_dates:
                prev_dates = [d for d in sorted_dates if d < ex_date]
                if prev_dates:
                    ex_prev_close = price_by_date[prev_dates[-1]]["close"]

                if ex_prev_close > 0:
                    after_dates = [d for d in sorted_dates if d >= ex_date]
                    for day_idx, ad in enumerate(after_dates, 1):
                        b = price_by_date[ad]
                        if b["high"] >= ex_prev_close or b["close"] >= ex_prev_close:
                            fill_days = day_idx
                            break

            yr_key = str(earnings_year)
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

        time.sleep(0.45)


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


def detect_affected_stocks(text):
    affected = []
    seen = set()
    for code, name in STOCK_NAMES.items():
        aliases = STOCK_ALIASES.get(code, [])
        if code in text or name in text or any(a in text for a in aliases):
            if code not in seen:
                seen.add(code)
                affected.append({"code": code, "name": name})
    return affected


def normalize_publisher_name(raw_name):
    name = str(raw_name or "").strip()
    mapping = {
        "FTNN 新聞網": "FTNN新聞網",
        "FTNN": "FTNN新聞網",
        "中時新聞網": "時報新聞",
        "時報資訊": "時報新聞",
        "旺得富理財網": "時報新聞",
        "工商時報": "工商時報",
        "經濟日報": "經濟日報",
        "聯合新聞網": "聯合新聞網",
        "中央社": "中央社",
        "中央通訊社": "中央社",
        "鉅亨網": "鉅亨網",
        "Anue鉅亨": "鉅亨網",
        "Yahoo奇摩股市": "Yahoo股市",
        "Yahoo奇摩新聞": "Yahoo股市",
        "聚財網": "聚財網"
    }
    return mapping.get(name, name)


def extract_title_and_publisher(raw_title, xml_item, default_source):
    title = " ".join(str(raw_title).split()).strip()
    publisher = default_source

    src_el = xml_item.find("source") if xml_item is not None else None
    if src_el is not None and (src_el.text or "").strip():
        publisher = normalize_publisher_name(src_el.text.strip())

    if " - " in title:
        parts = title.rsplit(" - ", 1)
        tail = parts[1].strip()
        if 2 <= len(tail) <= 18:
            title = parts[0].strip()
            if publisher in GENERIC_SOURCES:
                publisher = normalize_publisher_name(tail)

    publisher = normalize_publisher_name(publisher)
    if publisher in GENERIC_SOURCES:
        publisher = "財經新聞網"
    return title, publisher


def parse_pub_timestamp(pub_str):
    if not pub_str:
        return NOW.timestamp()
    try:
        dt = parsedate_to_datetime(pub_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ_TW)
        return dt.timestamp()
    except Exception:
        try:
            dt = datetime.fromisoformat(pub_str)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=TZ_TW)
            return dt.timestamp()
        except Exception:
            return NOW.timestamp()


def google_news_rss(query):
    encoded_q = urllib.parse.quote(query)
    return f"https://news.google.com/rss/search?q={encoded_q}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"


def fetch_and_merge_60d_news(existing_news):
    """完整保留近兩個月（60 天）內所有新聞，最高上限 2000 則並自動去重與淘汰超過 60 天的舊聞"""
    cutoff_ts = (NOW - timedelta(days=60)).timestamp()
    merged = []
    seen_titles = set()

    def register_news(source, title, link, published_time_only, published_at, timestamp, scan_text="", preset_affected=None):
        clean_title = " ".join(str(title).split()).strip()
        clean_source = normalize_publisher_name(source)
        if not clean_title or clean_title in seen_titles:
            return
        if clean_source in GENERIC_SOURCES:
            return
        if timestamp < cutoff_ts:
            return
        seen_titles.add(clean_title)
        full_text = f"{clean_title} {scan_text}"
        affected = preset_affected if preset_affected is not None else detect_affected_stocks(full_text)
        merged.append({
            "source": clean_source,
            "title": clean_title,
            "link": link,
            "published": published_time_only,
            "publishedAt": published_at,
            "timestamp": timestamp,
            "affectedStocks": affected
        })

    for old in (existing_news or []):
        old_src = normalize_publisher_name(old.get("source") or old.get("tag") or "")
        if old_src in GENERIC_SOURCES:
            continue
        ts = old.get("timestamp") or parse_pub_timestamp(old.get("publishedAt", ""))
        if ts >= cutoff_ts:
            raw_t = old.get("title", "")
            clean_t, resolved_src = extract_title_and_publisher(raw_t, None, old_src)
            dt_str = datetime.fromtimestamp(ts, TZ_TW).strftime("%Y/%m/%d %H:%M")
            register_news(
                resolved_src,
                clean_t,
                old.get("link", ""),
                dt_str,
                old.get("publishedAt", ""),
                ts,
                "",
                old.get("affectedStocks")
            )

    # 1. 證交所每日重大訊息 OpenAPI (t187ap04_L)
    twse_mops = fetch_json("https://openapi.twse.com.tw/v1/opendata/t187ap04_L", timeout=20) or []
    for row in twse_mops:
        code = str(row.get("公司代號", "")).strip()
        if code in STOCK_CODES:
            name = STOCK_NAMES.get(code, str(row.get("公司名稱", "")).strip())
            subj = str(row.get("主旨 ", "") or row.get("主旨", "")).strip()
            if subj:
                dt_str = NOW.strftime("%Y/%m/%d %H:%M")
                register_news(
                    "證交所重訊",
                    f"【{code} {name}】{subj}",
                    f"https://mops.twse.com.tw/mops/web/t05st01?co_id={code}",
                    dt_str,
                    NOW.isoformat(),
                    NOW.timestamp(),
                    "",
                    [{"code": code, "name": name}]
                )

    # 2. 櫃買中心每日重大訊息 OpenAPI
    tpex_mops = fetch_json("https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap04_O", timeout=20) or []
    for row in tpex_mops:
        code = str(row.get("SecuritiesCompanyCode") or row.get("公司代號") or "").strip()
        if code in STOCK_CODES:
            name = STOCK_NAMES.get(code, "")
            subj = str(row.get("Subject") or row.get("主旨") or "").strip()
            if subj:
                dt_str = NOW.strftime("%Y/%m/%d %H:%M")
                register_news(
                    "櫃買重訊",
                    f"【{code} {name}】{subj}",
                    f"https://mops.twse.com.tw/mops/web/t05st01?co_id={code}",
                    dt_str,
                    NOW.isoformat(),
                    NOW.timestamp(),
                    "",
                    [{"code": code, "name": name}]
                )

    # 3. 各大新聞網站 RSS（近 60 天完整抓取）
    rss_sources = [
        ("FTNN新聞網", google_news_rss("site:ftnn.com.tw (金融股 OR 金控 OR 銀行 OR 壽險 OR 股利 OR 配息) when:60d"), False),
        ("時報新聞", google_news_rss("site:chinatimes.com (金控 OR 銀行 OR 壽險 OR 產險 OR 金融股) when:60d"), False),
        ("經濟日報", google_news_rss("site:money.udn.com (金控 OR 銀行 OR 壽險 OR 產險 OR 金融股) when:60d"), False),
        ("聚財網", google_news_rss("site:wearn.com (金融股 OR 金控 OR 銀行 OR 股利 OR 除息) when:60d"), False),
        ("中央社", "https://feeds.feedburner.com/rsscna/finance", True),
        ("鉅亨網", "https://news.cnyes.com/rss/v1/news/category/tw_stock", True),
        ("Yahoo股市", "https://tw.stock.yahoo.com/rss?category=news", True),
        ("Google新聞", google_news_rss("(富邦金 OR 國泰金 OR 中信金 OR 兆豐金 OR 玉山金 OR 元大金) (股利 OR 盈餘 OR 法說會 OR 總資產) when:60d"), False),
        ("Google新聞", google_news_rss("(凱基金 OR 永豐金 OR 第一金 OR 合庫金 OR 華南金 OR 台新新光金) (股利 OR 盈餘 OR 法說會 OR 賣超 OR 買超) when:60d"), False)
    ]

    finance_keywords = (
        "金控", "銀行", "壽險", "產險", "保經", "證券", "期貨", "票券", "租賃",
        "金融股", "股利", "配息", "殖利率", "法說", "自結", "EPS", "外資", "投信",
        "金管會", "央行", "利率", "降息", "升息", "ETF", "除息", "填息"
    ) + tuple(STOCK_NAMES.values())

    for default_src, url, need_kw_filter in rss_sources:
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=15) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            for item in root.findall(".//item"):
                raw_title = (item.findtext("title") or "").strip()
                desc_html = (item.findtext("description") or "").strip()
                desc_clean = re.sub(r"<[^>]+>", " ", desc_html)
                link = (item.findtext("link") or "").strip()
                pub = (item.findtext("pubDate") or "").strip()
                if not raw_title or not link:
                    continue

                clean_title, real_publisher = extract_title_and_publisher(raw_title, item, default_src)
                if need_kw_filter and not any(kw in f"{clean_title} {desc_clean}" for kw in finance_keywords):
                    continue

                ts = parse_pub_timestamp(pub)
                dt_str = datetime.fromtimestamp(ts, TZ_TW).strftime("%Y/%m/%d %H:%M")
                register_news(real_publisher, clean_title, link, dt_str, pub, ts, desc_clean)
        except Exception as e:
            print(f"[WARN] RSS fetch failed ({default_src}): {e}")

    merged.sort(key=lambda x: x.get("timestamp", 0), reverse=True)
    return merged[:2000]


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

    sync_all_stocks_5yr_history(stocks_map, kline_data)
    fetch_daily_quotes_and_valuation(stocks_map)
    fetch_institutional_and_revenue(stocks_map)

    trade_date = NOW.strftime("%Y-%m-%d")
    update_kline_latest_bar(stocks_map, kline_data, trade_date)

    news = fetch_and_merge_60d_news(market_data.get("news", []))
    lit = fetch_openalex_literature()

    market_data["tradeDate"] = trade_date
    market_data["stocks"] = stocks_map
    market_data["news"] = news
    if lit:
        market_data["literature"] = lit

    with open("data/market_data.json", "w", encoding="utf-8") as f:
        json.dump(market_data, f, ensure_ascii=False, indent=2)
    with open("data/history_kline.json", "w", encoding="utf-8") as f:
        json.dump(kline_data, f, ensure_ascii=False, indent=2)

    print(f"[OK] Synced {len(stocks_map)} stocks & {len(news)} rolling 60-day news items on {trade_date}")


if __name__ == "__main__":
    main()
