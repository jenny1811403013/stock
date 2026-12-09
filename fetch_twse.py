import os
import json
import time
import re
import ssl
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

TZ_TW = timezone(timedelta(hours=8))
NOW_TW = datetime.now(TZ_TW)
TODAY_STR = NOW_TW.strftime("%Y-%m-%d")

DATA_DIR = "data"
MARKET_FILE = os.path.join(DATA_DIR, "market_data.json")
KLINE_FILE = os.path.join(DATA_DIR, "history_kline.json")

STOCKS = [
    {"code": "2880", "name": "華南金", "market": "TWSE"},
    {"code": "2881", "name": "富邦金", "market": "TWSE"},
    {"code": "2882", "name": "國泰金", "market": "TWSE"},
    {"code": "2883", "name": "凱基金", "market": "TWSE"},
    {"code": "2884", "name": "玉山金", "market": "TWSE"},
    {"code": "2885", "name": "元大金", "market": "TWSE"},
    {"code": "2886", "name": "兆豐金", "market": "TWSE"},
    {"code": "2887", "name": "台新新光金", "market": "TWSE"},
    {"code": "2889", "name": "國票金", "market": "TWSE"},
    {"code": "2890", "name": "永豐金", "market": "TWSE"},
    {"code": "2891", "name": "中信金", "market": "TWSE"},
    {"code": "2892", "name": "第一金", "market": "TWSE"},
    {"code": "5880", "name": "合庫金", "market": "TWSE"},
    {"code": "2801", "name": "彰銀", "market": "TWSE"},
    {"code": "2812", "name": "台中銀", "market": "TWSE"},
    {"code": "2834", "name": "臺企銀", "market": "TWSE"},
    {"code": "2836", "name": "高雄銀", "market": "TWSE"},
    {"code": "2838", "name": "聯邦銀", "market": "TWSE"},
    {"code": "2845", "name": "遠東銀", "market": "TWSE"},
    {"code": "2849", "name": "安泰銀", "market": "TWSE"},
    {"code": "2897", "name": "王道銀行", "market": "TWSE"},
    {"code": "5876", "name": "上海商銀", "market": "TWSE"},
    {"code": "2816", "name": "旺旺保", "market": "TWSE"},
    {"code": "2832", "name": "台產", "market": "TWSE"},
    {"code": "2850", "name": "新產", "market": "TWSE"},
    {"code": "2851", "name": "中再保", "market": "TWSE"},
    {"code": "2852", "name": "第一保", "market": "TWSE"},
    {"code": "5878", "name": "台名", "market": "TPEx"},
    {"code": "2820", "name": "華票", "market": "TWSE"},
    {"code": "2855", "name": "統一證", "market": "TWSE"},
    {"code": "5864", "name": "致和證", "market": "TPEx"},
    {"code": "6005", "name": "群益證", "market": "TWSE"},
    {"code": "6015", "name": "宏遠證", "market": "TPEx"},
    {"code": "6016", "name": "康和證", "market": "TPEx"},
    {"code": "6020", "name": "大展證", "market": "TPEx"},
    {"code": "6021", "name": "美好證", "market": "TPEx"},
    {"code": "6023", "name": "元大期", "market": "TPEx"},
    {"code": "6024", "name": "群益期", "market": "TWSE"},
    {"code": "6026", "name": "福邦證", "market": "TPEx"},
    {"code": "5871", "name": "中租-KY", "market": "TWSE"},
]

STOCK_MAP = {s["code"]: s for s in STOCKS}
NAME_ALIASES = {
    "2883": ["凱基金", "開發金"],
    "2887": ["台新新光金", "台新金", "新光金"],
    "2897": ["王道銀行", "王道銀"],
    "5871": ["中租-KY", "中租"],
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Accept": "application/json, application/xml, text/xml, text/plain, */*",
}

SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE


def safe_float(val, default=0.0):
    if val is None:
        return default
    s = str(val).replace(",", "").replace("+", "").replace("%", "").strip()
    if s in ("", "-", "--", "---", "N/A", "NaN", "None", "除息", "除權", "除權息"):
        return default
    try:
        return float(s)
    except ValueError:
        return default


def safe_int(val, default=0):
    return int(round(safe_float(val, default)))


def load_existing():
    market = {"tradeDate": TODAY_STR, "stocks": {}, "news": [], "literature": []}
    kline = {}
    if os.path.exists(MARKET_FILE):
        try:
            with open(MARKET_FILE, "r", encoding="utf-8") as f:
                market = json.load(f)
        except Exception as e:
            print("Load existing market_data error:", e)
    if os.path.exists(KLINE_FILE):
        try:
            with open(KLINE_FILE, "r", encoding="utf-8") as f:
                kline = json.load(f)
        except Exception as e:
            print("Load existing history_kline error:", e)
    return market, kline


def fetch_bytes(url, timeout=25):
    try:
        req = Request(url, headers=HEADERS)
        with urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
            if resp.status == 200:
                return resp.read()
    except Exception as e:
        print(f"Fetch error [{url}]: {e}")
    return None


def fetch_json(url, timeout=25):
    raw = fetch_bytes(url, timeout=timeout)
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8", errors="ignore"))
    except Exception as e:
        print(f"JSON decode error [{url}]: {e}")
    return None


def fetch_finmind(dataset, data_id, start_date="2021-01-01", end_date=TODAY_STR):
    params = urlencode({
        "dataset": dataset,
        "data_id": data_id,
        "start_date": start_date,
        "end_date": end_date,
    })
    url = f"https://api.finmindtrade.com/api/v4/data?{params}"
    res = fetch_json(url, timeout=25)
    if res and res.get("msg") == "success" and isinstance(res.get("data"), list):
        return res["data"]
    return []


def parse_roc_date(roc_str):
    m = re.search(r"(\d{2,3})[年/](\d{1,2})[月/](\d{1,2})", str(roc_str))
    if not m:
        return None
    y = int(m.group(1)) + 1911
    mo = int(m.group(2))
    d = int(m.group(3))
    return f"{y:04d}-{mo:02d}-{d:02d}"


def get_latest_trading_date_twse():
    data = fetch_json("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL")
    if isinstance(data, list) and len(data) > 0:
        d = data[0].get("Date", "")
        if len(d) == 7:
            return f"{int(d[:3]) + 1911}-{d[3:5]}-{d[5:7]}"
    return TODAY_STR


def sync_finmind_history(stocks_data, kline_data):
    for idx, s in enumerate(STOCKS, start=1):
        code = s["code"]
        sdata = stocks_data[code]
        print(f"[{idx}/{len(STOCKS)}] FinMind syncing {code} {s['name']}...")

        # 1. 歷史每日價格與 K 線
        prices = fetch_finmind("TaiwanStockPrice", code, start_date="2021-01-01", end_date=TODAY_STR)
        price_bars = []
        for p in prices:
            d_str = str(p.get("date", "")).strip()
            c_val = safe_float(p.get("close"))
            if d_str and c_val > 0:
                price_bars.append({
                    "date": d_str,
                    "open": round(safe_float(p.get("open"), c_val), 2),
                    "high": round(safe_float(p.get("max"), c_val), 2),
                    "low": round(safe_float(p.get("min"), c_val), 2),
                    "close": round(c_val, 2),
                    "volume": round(safe_int(p.get("Trading_Volume")) / 1000),
                })

        if price_bars:
            kline_data[code] = price_bars[-90:]

        # 2. 歷年真實現金股利、股票股利、除息前一日收盤價與填息天數
        divs = fetch_finmind("TaiwanStockDividend", code, start_date="2021-01-01", end_date=TODAY_STR)
        div_hist = sdata.setdefault("divHistory", {})

        for d in divs:
            yr_raw = str(d.get("year", "")).strip()
            m_yr = re.search(r"(\d{3,4})", yr_raw)
            ex_date = str(d.get("CashExDividendTradingDate") or d.get("StockExDividendTradingDate") or "").strip()

            earn_year = None
            if m_yr:
                y_num = int(m_yr.group(1))
                earn_year = y_num + 1911 if y_num < 1911 else y_num
            elif len(ex_date) >= 4 and ex_date[:4].isdigit():
                earn_year = int(ex_date[:4]) - 1

            if not earn_year or not (2021 <= earn_year <= 2026):
                continue

            cash = round(
                safe_float(d.get("CashEarningsDistribution"))
                + safe_float(d.get("CashStatutorySurplus")),
                2,
            )
            stock = round(
                safe_float(d.get("StockEarningsDistribution"))
                + safe_float(d.get("StockStatutorySurplus")),
                2,
            )

            rec = div_hist.setdefault(str(earn_year), {"cash": 0.0, "stock": 0.0})
            if rec.get("_exDate") and ex_date and rec["_exDate"] != ex_date:
                rec["cash"] = round(rec.get("cash", 0.0) + cash, 2)
                rec["stock"] = round(rec.get("stock", 0.0) + stock, 2)
            else:
                rec["cash"] = cash
                rec["stock"] = stock
                if ex_date:
                    rec["_exDate"] = ex_date

            target_ex = ex_date or rec.get("_exDate", "")
            if target_ex and price_bars:
                ex_idx = None
                for i, b in enumerate(price_bars):
                    if b["date"] >= target_ex:
                        ex_idx = i
                        break
                if ex_idx is not None and ex_idx > 0:
                    prev_close = price_bars[ex_idx - 1]["close"]
                    rec["exPrevClose"] = prev_close
                    if cash > 0:
                        for day_cnt, b in enumerate(price_bars[ex_idx:], start=1):
                            if b["high"] >= prev_close:
                                rec["fillDays"] = day_cnt
                                break

        fill_list = []
        for yr_k, rec in div_hist.items():
            rec.pop("_exDate", None)
            if isinstance(rec.get("fillDays"), (int, float)) and rec["fillDays"] > 0:
                fill_list.append(rec["fillDays"])
        if fill_list:
            sdata["fillDays"] = round(sum(fill_list) / len(fill_list))

        # 3. 歷年每季財報 EPS 加總
        stmts = fetch_finmind("TaiwanStockFinancialStatements", code, start_date="2021-01-01", end_date=TODAY_STR)
        q_eps_by_year = {}
        for st in stmts:
            if str(st.get("type", "")).strip() == "EPS":
                d_str = str(st.get("date", "")).strip()
                val = safe_float(st.get("value"), default=None)
                if len(d_str) >= 7 and val is not None:
                    yr_str = d_str[:4]
                    mo_str = d_str[5:7]
                    q_eps_by_year.setdefault(yr_str, {})[mo_str] = val

        ann_eps = sdata.setdefault("annualEps", {})
        for yr_str, q_map in sorted(q_eps_by_year.items()):
            yr_int = int(yr_str)
            if not (2021 <= yr_int <= 2026):
                continue
            tot_eps = round(sum(q_map.values()), 2)
            if len(q_map) == 4:
                ann_eps[yr_str] = tot_eps
            elif len(q_map) > 0:
                sdata["latestEps"] = {
                    "year": yr_int,
                    "quarter": len(q_map),
                    "eps": tot_eps,
                }

        time.sleep(0.2)


def sync_daily_quotes_and_valuation(stocks_data):
    twse_day = fetch_json("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL") or []
    for row in twse_day:
        code = str(row.get("Code", "")).strip()
        if code in stocks_data:
            close_p = safe_float(row.get("ClosingPrice"))
            chg = safe_float(row.get("Change"))
            if close_p > 0:
                prev_p = close_p - chg
                chg_pct = round((chg / prev_p) * 100, 2) if prev_p > 0 else 0.0
                stocks_data[code]["close"] = close_p
                stocks_data[code]["change"] = round(chg, 2)
                stocks_data[code]["changePct"] = chg_pct

    twse_val = fetch_json("https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL") or []
    for row in twse_val:
        code = str(row.get("Code", "")).strip()
        if code in stocks_data:
            yld = safe_float(row.get("DividendYield"))
            pe = safe_float(row.get("PEratio"))
            pb = safe_float(row.get("PBratio"))
            if yld > 0:
                stocks_data[code]["dividendYield"] = yld
            if pe > 0:
                stocks_data[code]["peRatio"] = pe
            if pb > 0:
                stocks_data[code]["pbRatio"] = pb

    tpex_day = fetch_json("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes") or []
    for row in tpex_day:
        code = str(row.get("SecuritiesCompanyCode", "")).strip()
        if code in stocks_data:
            close_p = safe_float(row.get("Close"))
            chg = safe_float(row.get("Change"))
            if close_p > 0:
                prev_p = close_p - chg
                chg_pct = round((chg / prev_p) * 100, 2) if prev_p > 0 else 0.0
                stocks_data[code]["close"] = close_p
                stocks_data[code]["change"] = round(chg, 2)
                stocks_data[code]["changePct"] = chg_pct

    tpex_val = fetch_json("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_peratio_analysis") or []
    for row in tpex_val:
        code = str(row.get("SecuritiesCompanyCode", "")).strip()
        if code in stocks_data:
            yld = safe_float(row.get("DividendYield"))
            pe = safe_float(row.get("PriceEarningRatio"))
            pb = safe_float(row.get("PriceBookRatio"))
            if yld > 0:
                stocks_data[code]["dividendYield"] = yld
            if pe > 0:
                stocks_data[code]["peRatio"] = pe
            if pb > 0:
                stocks_data[code]["pbRatio"] = pb


def sync_institutional(stocks_data, trade_date):
    ymd = trade_date.replace("-", "")
    t86 = fetch_json(f"https://www.twse.com.tw/rwd/zh/fund/T86?date={ymd}&selectType=ALLBUT0999&response=json")
    if t86 and t86.get("stat") == "OK":
        for row in t86.get("data", []):
            code = str(row[0]).strip()
            if code in stocks_data and len(row) >= 19:
                foreign = round(safe_int(row[4]) / 1000)
                trust = round(safe_int(row[10]) / 1000)
                dealer = round(safe_int(row[11]) / 1000)
                total = round(safe_int(row[18]) / 1000)
                stocks_data[code]["institutional"] = {
                    "foreign": foreign,
                    "trust": trust,
                    "dealer": dealer,
                    "total": total,
                }

    roc_y = int(trade_date[:4]) - 1911
    roc_d = f"{roc_y}/{trade_date[5:7]}/{trade_date[8:10]}"
    tpex_inst = fetch_json(f"https://www.tpex.org.tw/web/stock/3insti/daily_trade/3itrade_hedge_result.php?l=zh-tw&o=json&se=EW&t=D&d={roc_d}")
    if tpex_inst and isinstance(tpex_inst.get("aaData"), list):
        for row in tpex_inst["aaData"]:
            code = str(row[0]).strip()
            if code in stocks_data and len(row) >= 16:
                foreign = round(safe_int(row[4]) / 1000)
                trust = round(safe_int(row[10]) / 1000)
                dealer = round(safe_int(row[13]) / 1000)
                total = round(safe_int(row[15]) / 1000)
                stocks_data[code]["institutional"] = {
                    "foreign": foreign,
                    "trust": trust,
                    "dealer": dealer,
                    "total": total,
                }


def sync_revenue(stocks_data):
    for api_url in [
        "https://openapi.twse.com.tw/v1/opendata/t187ap05_L",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O",
    ]:
        rows = fetch_json(api_url) or []
        for r in rows:
            code = str(r.get("公司代號", "")).strip()
            if code in stocks_data:
                rev_k = safe_float(r.get("營業收入-當月營收"))
                yoy = safe_float(r.get("營業收入-去年同月增減(%)"))
                if rev_k > 0:
                    stocks_data[code]["revenue"] = {
                        "monthlyBillion": round(rev_k / 100000, 2),
                        "yoyPct": round(yoy, 2),
                    }


def match_affected_stocks(text):
    matched = []
    for s in STOCKS:
        code = s["code"]
        aliases = NAME_ALIASES.get(code, [s["name"]])
        if code in text or any(a in text for a in aliases):
            matched.append({"code": code, "name": s["name"]})
    return matched


def parse_pub_datetime(pub_str):
    pub_str = (pub_str or "").strip()
    if not pub_str:
        return int(NOW_TW.timestamp()), NOW_TW.strftime("%Y/%m/%d %H:%M")
    try:
        dt = datetime.strptime(pub_str, "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=timezone.utc).astimezone(TZ_TW)
        return int(dt.timestamp()), dt.strftime("%Y/%m/%d %H:%M")
    except Exception:
        pass
    try:
        m = re.search(r"([+-]\d{2}):?(\d{2})$", pub_str)
        if m:
            clean = re.sub(r"([+-]\d{2}):(\d{2})$", r"\1\2", pub_str)
            dt = datetime.strptime(clean, "%a, %d %b %Y %H:%M:%S %z").astimezone(TZ_TW)
            return int(dt.timestamp()), dt.strftime("%Y/%m/%d %H:%M")
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(pub_str.replace("Z", "+00:00")).astimezone(TZ_TW)
        return int(dt.timestamp()), dt.strftime("%Y/%m/%d %H:%M")
    except Exception:
        pass
    return int(NOW_TW.timestamp()), NOW_TW.strftime("%Y/%m/%d %H:%M")


def sync_two_month_news(existing_news):
    """
    全媒體來源聚合（官方 RSS + 網域定向檢索 when:60d）：
    - 中央社（CNA）：官方產經證券 RSS (https://feeds.feedburner.com/rsscna/finance)
    - FTNN新聞網、聚財網、時報新聞／工商時報、經濟日報、鉅亨網、Yahoo股市：標準 RSS 聚合端點針對近 60 日 (when:60d) 精準抓取
    - 證交所／櫃買中心官方重訊：當日 OpenAPI 快照 + 近 60 日重訊歷史紀錄補抓，保留完整 60 天不洗掉
    - 保存視窗 60 天，單次最高 2,000 則完整收錄，僅標記受影響具體個股
    """
    sixty_days_ago = int((NOW_TW - timedelta(days=60)).timestamp())
    news_by_key = {}

    # 1. 完整保留現有 market_data.json 中近 60 天的所有新聞與官方重訊
    for item in existing_news:
        ts = item.get("timestamp", 0)
        if ts == 0 or ts >= sixty_days_ago:
            key = item.get("title", "").strip()
            if key:
                if item.get("source") == "官方重訊":
                    item["source"] = "證交所重訊"
                news_by_key[key] = item

    # 2. 證交所／櫃買中心當日重大訊息快照（t187ap04_L / mopsfin_t187ap04_O）
    mops_sources = [
        ("證交所重訊", "https://openapi.twse.com.tw/v1/opendata/t187ap04_L"),
        ("櫃買重訊", "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap04_O"),
    ]
    for src_label, mops_url in mops_sources:
        mops_news = fetch_json(mops_url) or []
        for r in mops_news:
            code = str(r.get("公司代號", "")).strip()
            if code in STOCK_MAP:
                subj = str(r.get("主旨", "")).strip()
                d_str = parse_roc_date(r.get("發言日期", "")) or TODAY_STR
                t_raw = str(r.get("發言時間", "")).strip()
                hhmm = f"{t_raw[:2]}:{t_raw[2:4]}" if len(t_raw) >= 4 and t_raw[:4].isdigit() else "00:00"
                d_slash = d_str.replace("-", "/")
                ts = int(datetime.strptime(f"{d_str} {hhmm}", "%Y-%m-%d %H:%M").replace(tzinfo=TZ_TW).timestamp())
                if ts >= sixty_days_ago and subj:
                    title = f"[{STOCK_MAP[code]['name']}] {subj}"
                    news_by_key[title] = {
                        "title": title,
                        "source": src_label,
                        "published": f"{d_slash} {hhmm}",
                        "timestamp": ts,
                        "link": f"https://mops.twse.com.tw/mops/web/t05st01?co_id={code}",
                        "affectedStocks": [{"code": code, "name": STOCK_MAP[code]["name"]}],
                    }

    # 3. 補抓近 60 日（when:60d）公開資訊觀測站／證交所重大訊息歷史紀錄
    mops_hist_queries = [
        f"https://news.google.com/rss/search?q={quote('site:mops.twse.com.tw (富邦金 OR 國泰金 OR 凱基金 OR 玉山金 OR 元大金 OR 兆豐金 OR 中信金 OR 第一金 OR 合庫金 OR 華南金 OR 永豐金 OR 台新新光金 OR 國票金) when:60d')}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant",
        f"https://news.google.com/rss/search?q={quote('site:mops.twse.com.tw (彰銀 OR 台中銀 OR 臺企銀 OR 高雄銀 OR 聯邦銀 OR 遠東銀 OR 安泰銀 OR 王道銀行 OR 上海商銀 OR 旺旺保 OR 台產 OR 新產 OR 中再保 OR 第一保 OR 中租-KY) when:60d')}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant",
        f"https://news.google.com/rss/search?q={quote('\"重訊\" (金控 OR 銀行 OR 產險 OR 證券) when:60d')}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant",
    ]
    for mops_q_url in mops_hist_queries:
        raw_xml = fetch_bytes(mops_q_url, timeout=18)
        if raw_xml:
            try:
                root = ET.fromstring(raw_xml)
                for item in root.findall(".//item"):
                    raw_title = (item.findtext("title") or "").strip()
                    link = (item.findtext("link") or "").strip()
                    pub_date = (item.findtext("pubDate") or "").strip()
                    clean_title = raw_title.rsplit(" - ", 1)[0].strip() if " - " in raw_title else raw_title
                    ts, pub_fmt = parse_pub_datetime(pub_date)
                    if ts < sixty_days_ago or not clean_title:
                        continue
                    affected = match_affected_stocks(clean_title)
                    if not affected:
                        continue
                    src_tag = "櫃買重訊" if any(STOCK_MAP[a["code"]]["market"] == "TPEx" for a in affected) else "證交所重訊"
                    news_by_key[clean_title] = {
                        "title": clean_title,
                        "source": src_tag,
                        "published": pub_fmt,
                        "timestamp": ts,
                        "link": link,
                        "affectedStocks": affected,
                    }
            except Exception as e:
                print("MOPS history RSS error:", e)
        time.sleep(0.25)

    # 4. 全媒體來源聚合（官方 RSS + 網域定向檢索 when:60d）
    rss_sources = [
        ("中央社", "https://feeds.feedburner.com/rsscna/finance"),
        ("中央社", f"https://news.google.com/rss/search?q={quote('site:cna.com.tw (金控 OR 金融股 OR 銀行 OR 產險 OR 壽險 OR 股利 OR 法說會 OR 金管會) when:60d')}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"),
        ("FTNN新聞網", f"https://news.google.com/rss/search?q={quote('site:ftnn.com.tw (金控 OR 金融股 OR 銀行 OR 產險 OR 股利 OR 配息 OR 法說會 OR 金管會) when:60d')}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"),
        ("聚財網", f"https://news.google.com/rss/search?q={quote('site:wearn.com (金控 OR 金融股 OR 銀行 OR 股利 OR 配息 OR 法說會 OR 金管會) when:60d')}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"),
        ("時報新聞", f"https://news.google.com/rss/search?q={quote('site:chinatimes.com (金控 OR 金融股 OR 銀行 OR 產險 OR 股利 OR 法說會 OR 金管會) when:60d')}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"),
        ("經濟日報", f"https://news.google.com/rss/search?q={quote('site:money.udn.com (金控 OR 金融股 OR 銀行 OR 產險 OR 股利 OR 法說會 OR 金管會) when:60d')}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"),
        ("鉅亨網", f"https://news.google.com/rss/search?q={quote('site:cnyes.com (金控 OR 金融股 OR 銀行 OR 產險 OR 股利 OR 法說會 OR 金管會) when:60d')}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"),
        ("Yahoo股市", "https://tw.stock.yahoo.com/rss?category=tw-market"),
        ("Yahoo股市", f"https://news.google.com/rss/search?q={quote('site:tw.stock.yahoo.com (金控 OR 金融股 OR 銀行 OR 產險 OR 股利 OR 法說會 OR 金管會) when:60d')}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"),
        ("", f"https://news.google.com/rss/search?q={quote('(旺旺保 OR 台產 OR 新產 OR 中再保 OR 第一保 OR 台名 OR 華票 OR 統一證 OR 群益證 OR 元大期 OR 群益期 OR 中租-KY) when:60d')}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"),
    ]

    for fixed_src, rss_url in rss_sources:
        raw_xml = fetch_bytes(rss_url, timeout=18)
        if raw_xml:
            try:
                root = ET.fromstring(raw_xml)
                for item in root.findall(".//item"):
                    raw_title = (item.findtext("title") or "").strip()
                    link = (item.findtext("link") or "").strip()
                    pub_date = (item.findtext("pubDate") or "").strip()
                    src_el = item.find("source")
                    raw_pub_name = (src_el.text or "").strip() if src_el is not None else ""

                    clean_title = raw_title
                    if " - " in raw_title:
                        parts = raw_title.rsplit(" - ", 1)
                        clean_title = parts[0].strip()
                        if not raw_pub_name:
                            raw_pub_name = parts[1].strip()

                    final_src = fixed_src
                    if fixed_src == "時報新聞" and "工商" in raw_pub_name:
                        final_src = "工商時報"
                    elif not final_src:
                        if "經濟日報" in raw_pub_name or "money.udn" in link:
                            final_src = "經濟日報"
                        elif "工商時報" in raw_pub_name:
                            final_src = "工商時報"
                        elif "中央社" in raw_pub_name or "cna.com" in link:
                            final_src = "中央社"
                        elif "鉅亨" in raw_pub_name or "cnyes.com" in link:
                            final_src = "鉅亨網"
                        elif "時報" in raw_pub_name or "chinatimes.com" in link:
                            final_src = "時報新聞"
                        elif "FTNN" in raw_pub_name or "ftnn.com" in link:
                            final_src = "FTNN新聞網"
                        elif "Yahoo" in raw_pub_name or "yahoo.com" in link:
                            final_src = "Yahoo股市"
                        elif "聚財" in raw_pub_name or "wearn.com" in link:
                            final_src = "聚財網"
                        else:
                            final_src = raw_pub_name or "財經新聞網"

                    ts, pub_fmt = parse_pub_datetime(pub_date)
                    if ts < sixty_days_ago or not clean_title:
                        continue

                    affected = match_affected_stocks(clean_title)
                    if not affected:
                        continue

                    news_by_key[clean_title] = {
                        "title": clean_title,
                        "source": final_src,
                        "published": pub_fmt,
                        "timestamp": ts,
                        "link": link,
                        "affectedStocks": affected,
                    }
            except Exception as e:
                print(f"RSS parse error [{fixed_src or 'general'}]:", e)
        time.sleep(0.25)

    merged = sorted(news_by_key.values(), key=lambda x: x.get("timestamp", 0), reverse=True)
    return merged[:2000]


def sync_openalex_literature(existing_lit):
    url = (
        "https://api.openalex.org/works?"
        "search=bank+dividend+policy+OR+insurance+claims+litigation+OR+financial+holding+capital"
        "&filter=from_publication_date:2024-01-01,type:article"
        "&sort=publication_date:desc&per-page=8"
    )
    res = fetch_json(url)
    if not res or not isinstance(res.get("results"), list):
        return existing_lit

    articles = []
    for w in res["results"]:
        title = w.get("title")
        doi = w.get("doi") or w.get("id")
        yr = w.get("publication_year", 2026)
        loc = w.get("primary_location") or {}
        src = loc.get("source") or {}
        journal = src.get("display_name") or "Peer-Reviewed Finance Journal"
        authors_list = [
            a.get("author", {}).get("display_name", "")
            for a in (w.get("authorships") or [])[:3]
        ]
        authors = ", ".join([a for a in authors_list if a]) or "Academic Authors"
        if title and doi:
            articles.append({
                "topic": "金融與保險實證研究",
                "journal": journal,
                "year": yr,
                "title": title,
                "authors": authors,
                "url": doi,
            })
    return articles if articles else existing_lit


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    market_data, kline_data = load_existing()

    stocks_data = market_data.setdefault("stocks", {})
    for s in STOCKS:
        stocks_data.setdefault(s["code"], {"name": s["name"], "market": s["market"]})

    trade_date = get_latest_trading_date_twse()
    market_data["tradeDate"] = trade_date

    sync_finmind_history(stocks_data, kline_data)
    sync_daily_quotes_and_valuation(stocks_data)
    sync_institutional(stocks_data, trade_date)
    sync_revenue(stocks_data)

    market_data["news"] = sync_two_month_news(market_data.get("news", []))
    market_data["literature"] = sync_openalex_literature(market_data.get("literature", []))

    with open(MARKET_FILE, "w", encoding="utf-8") as f:
        json.dump(market_data, f, ensure_ascii=False, indent=2)

    with open(KLINE_FILE, "w", encoding="utf-8") as f:
        json.dump(kline_data, f, ensure_ascii=False, indent=2)

    print(f"Sync completed for {trade_date}. Stocks: {len(stocks_data)}, News: {len(market_data['news'])}")


if __name__ == "__main__":
    main()
