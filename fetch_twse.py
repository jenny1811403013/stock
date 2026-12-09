import os
import json
import time
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
import xml.etree.ElementTree as ET
import requests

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
    "Accept": "application/json, text/plain, */*",
}


def safe_float(val, default=0.0):
    if val is None:
        return default
    s = str(val).replace(",", "").replace("+", "").replace("%", "").strip()
    if s in ("", "-", "--", "---", "N/A", "NaN", "除息", "除權", "除權息"):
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


def fetch_json(url, timeout=20):
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout)
        if r.status_code == 200:
            return r.json()
    except Exception as e:
        print(f"Fetch error [{url}]: {e}")
    return None


def parse_roc_date(roc_str):
    # 例: "115/07/02" or "115年07月02日"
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


def sync_daily_quotes_and_valuation(stocks_data):
    # 1. 上市每日收盤行情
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

    # 2. 上市殖利率、本益比、股價淨值比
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

    # 3. 上櫃每日收盤與估值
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
    # 上市三大法人 T86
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

    # 上櫃三大法人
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


def sync_revenue_and_eps(stocks_data):
    # 單月營收（公開資訊觀測站 OpenAPI）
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

    # 綜合損益表 EPS（公開資訊觀測站 OpenAPI）
    for api_url in [
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_basi",  # 金融業
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_ins",   # 保險業
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_bd",    # 證券期貨業
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_ci",    # 一般業(中租-KY)
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap06_O_bd",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap06_O_ci",
    ]:
        rows = fetch_json(api_url) or []
        for r in rows:
            code = str(r.get("公司代號", "")).strip()
            if code not in stocks_data:
                continue
            yr_roc = safe_int(r.get("年度"))
            qtr = safe_int(r.get("季別"))
            eps = safe_float(r.get("基本每股盈餘（元）") or r.get("基本每股盈餘(元)"))
            if yr_roc > 0:
                ad_year = yr_roc + 1911
                if qtr == 4:
                    # 保護 2881 已手動核對的年度 EPS
                    if code == "2881" and str(ad_year) in stocks_data[code].get("annualEps", {}):
                        continue
                    stocks_data[code].setdefault("annualEps", {})[str(ad_year)] = round(eps, 2)
                elif qtr in (1, 2, 3):
                    stocks_data[code]["latestEps"] = {
                        "year": ad_year,
                        "quarter": qtr,
                        "eps": round(eps, 2),
                    }


def sync_kline(kline_data):
    # 抓取近 3 個月日 K 線（證交所 STOCK_DAY / 櫃買中心）
    months = []
    for i in range(2, -1, -1):
        dt = NOW_TW.replace(day=15) - timedelta(days=30 * i)
        months.append((dt.year, dt.month))
    months = sorted(list(set(months)))

    for s in STOCKS:
        code = s["code"]
        bars_by_date = {b["date"]: b for b in kline_data.get(code, [])}

        if s["market"] == "TWSE":
            for y, m in months:
                ymd = f"{y}{m:02d}01"
                res = fetch_json(f"https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY?date={ymd}&stockNo={code}&response=json")
                if res and res.get("stat") == "OK":
                    for row in res.get("data", []):
                        d_str = parse_roc_date(row[0])
                        o, h, l, c = safe_float(row[3]), safe_float(row[4]), safe_float(row[5]), safe_float(row[6])
                        vol = round(safe_int(row[1]) / 1000)
                        if d_str and c > 0:
                            bars_by_date[d_str] = {
                                "date": d_str,
                                "open": o,
                                "high": h,
                                "low": l,
                                "close": c,
                                "volume": vol,
                            }
                time.sleep(0.25)
        else:
            for y, m in months:
                roc_ym = f"{y - 1911}/{m:02d}"
                res = fetch_json(f"https://www.tpex.org.tw/web/stock/aftertrading/daily_trading_info/st43_result.php?l=zh-tw&o=json&d={roc_ym}&stkno={code}")
                if res and isinstance(res.get("aaData"), list):
                    for row in res["aaData"]:
                        d_str = parse_roc_date(row[0])
                        o, h, l, c = safe_float(row[3]), safe_float(row[4]), safe_float(row[5]), safe_float(row[6])
                        vol = safe_int(row[1])
                        if d_str and c > 0:
                            bars_by_date[d_str] = {
                                "date": d_str,
                                "open": o,
                                "high": h,
                                "low": l,
                                "close": c,
                                "volume": vol,
                            }
                time.sleep(0.25)

        sorted_bars = sorted(bars_by_date.values(), key=lambda x: x["date"])[-90:]
        kline_data[code] = sorted_bars


def calc_fill_days(bars, ex_date, ex_prev_close):
    if not bars or not ex_date or ex_prev_close <= 0:
        return None
    after = [b for b in bars if b["date"] >= ex_date]
    if not after:
        return None
    for idx, b in enumerate(after, start=1):
        if b["high"] >= ex_prev_close:
            return idx
    return None


def sync_dividends_by_ex_year(stocks_data, kline_data, preserved_2881_divs):
    """
    方法 A：全部統一以「除權息發放年度 (2021~2026)」儲存至 divHistory[str(ex_year)]。
    """
    # 1. 上市除權息計算結果表 (TWT49U) — 依除權息日期所屬年份 ex_year 歸檔
    for ex_year in range(2021, 2027):
        start_ymd = f"{ex_year}0101"
        end_ymd = f"{ex_year}1231"
        res = fetch_json(f"https://www.twse.com.tw/rwd/zh/exRight/TWT49U?strDate={start_ymd}&endDate={end_ymd}&response=json")
        if res and res.get("stat") == "OK":
            for row in res.get("data", []):
                code = str(row[1]).strip()
                if code not in stocks_data:
                    continue
                ex_date = parse_roc_date(row[0])
                ex_prev_close = safe_float(row[3])
                right_div_val = safe_float(row[5])
                kind = str(row[6]).strip()

                hist = stocks_data[code].setdefault("divHistory", {})
                rec = hist.setdefault(str(ex_year), {"cash": 0.0, "stock": 0.0})
                if ex_prev_close > 0:
                    rec["exPrevClose"] = round(ex_prev_close, 2)
                if ex_date:
                    rec["exDate"] = ex_date

                if "息" in kind:
                    rec["cash"] = round(rec.get("cash", 0.0) + right_div_val, 2)
                elif "權" in kind:
                    # 權值換算股票股利（每股配股 = 權值 / 10 * 參考價近似，若後續有公開資訊觀測站股利分派明細則以明細覆寫）
                    if rec.get("stock", 0.0) == 0.0 and ex_prev_close > 0:
                        est_stk = round((right_div_val / (ex_prev_close - right_div_val)) * 10, 2) if ex_prev_close > right_div_val else 0.0
                        rec["stock"] = est_stk

                f_days = calc_fill_days(kline_data.get(code, []), ex_date, ex_prev_close)
                if f_days:
                    rec["fillDays"] = f_days
        time.sleep(0.3)

    # 2. 公開資訊觀測站股利分派明細（精準現金股利與股票股利，依發放／除權息年度對齊）
    for api_url in [
        "https://openapi.twse.com.tw/v1/opendata/t187ap45_L",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap45_O",
    ]:
        rows = fetch_json(api_url) or []
        for r in rows:
            code = str(r.get("公司代號", "")).strip()
            if code not in stocks_data:
                continue
            ex_d_raw = r.get("除息交易日") or r.get("除權交易日") or ""
            ex_date = parse_roc_date(ex_d_raw)
            if ex_date:
                ex_year = int(ex_date[:4])
            else:
                earn_roc = safe_int(r.get("股利所屬年度"))
                if earn_roc <= 0:
                    continue
                ex_year = earn_roc + 1911 + 1  # 盈餘所屬年度 + 1 = 除權息發放年度

            if not (2021 <= ex_year <= 2026):
                continue

            cash = safe_float(r.get("股東配發-盈餘分配之現金股利(元/股)")) + safe_float(r.get("股東配發-法定盈餘公積、資本公積發放之現金(元/股)"))
            stock = safe_float(r.get("股東配發-盈餘轉增資配股(元/股)")) + safe_float(r.get("股東配發-法定盈餘公積、資本公積轉增資配股(元/股)"))

            hist = stocks_data[code].setdefault("divHistory", {})
            rec = hist.setdefault(str(ex_year), {})
            rec["cash"] = round(cash, 2)
            rec["stock"] = round(stock, 2)
            if ex_date:
                rec["exDate"] = ex_date

    # 3. 保留富邦金 (2881) 已手動核對校正的歷年發放年度數據，不被自動化腳本覆蓋
    if "2881" in stocks_data and preserved_2881_divs:
        stocks_data["2881"].setdefault("divHistory", {}).update(preserved_2881_divs)

    # 更新平均填息天數指標
    for code, sdata in stocks_data.items():
        days_list = [
            v["fillDays"]
            for v in sdata.get("divHistory", {}).values()
            if isinstance(v.get("fillDays"), (int, float)) and v["fillDays"] > 0
        ]
        if days_list:
            sdata["fillDays"] = round(sum(days_list) / len(days_list))


def match_affected_stocks(text):
    matched = []
    for s in STOCKS:
        code = s["code"]
        aliases = NAME_ALIASES.get(code, [s["name"]])
        if code in text or any(a in text for a in aliases):
            matched.append({"code": code, "name": s["name"]})
    return matched


def sync_two_month_news(existing_news):
    sixty_days_ago = int((NOW_TW - timedelta(days=60)).timestamp())
    news_by_key = {}

    for item in existing_news:
        ts = item.get("timestamp", 0)
        if ts == 0 or ts >= sixty_days_ago:
            key = item.get("title", "").strip()
            if key:
                news_by_key[key] = item

    # 1. 證交所重大訊息
    mops_news = fetch_json("https://openapi.twse.com.tw/v1/opendata/t187ap04_L") or []
    for r in mops_news:
        code = str(r.get("公司代號", "")).strip()
        if code in STOCK_MAP:
            subj = str(r.get("主旨", "")).strip()
            d_str = parse_roc_date(r.get("發言日期", "")) or TODAY_STR
            ts = int(datetime.strptime(d_str, "%Y-%m-%d").replace(tzinfo=TZ_TW).timestamp())
            if ts >= sixty_days_ago and subj:
                title = f"[{STOCK_MAP[code]['name']}] {subj}"
                news_by_key[title] = {
                    "title": title,
                    "source": "證交所重訊",
                    "published": d_str,
                    "timestamp": ts,
                    "link": f"https://mops.twse.com.tw/mops/web/t05st01?co_id={code}",
                    "affectedStocks": [{"code": code, "name": STOCK_MAP[code]["name"]}],
                }

    # 2. Google News RSS 金融股新聞彙整（Yahoo、FTNN新聞、聚財網、時報新聞、中央社、經濟日報）
    queries = [
        "台灣 金控 股利 OR 法說 OR 營收",
        "富邦金 OR 國泰金 OR 中信金 OR 兆豐金 OR 玉山金",
        "第一金 OR 合庫金 OR 華南金 OR 元大金 OR 永豐金",
        "台新新光金 OR 凱基金 OR 彰銀 OR 臺企銀 OR 中租-KY",
        "產險 OR 壽險 OR 證券 金融股",
    ]
    for q in queries:
        rss_url = f"https://news.google.com/rss/search?q={quote(q)}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
        try:
            resp = requests.get(rss_url, headers=HEADERS, timeout=15)
            if resp.status_code == 200:
                root = ET.fromstring(resp.content)
                for item in root.findall(".//item"):
                    raw_title = (item.findtext("title") or "").strip()
                    link = (item.findtext("link") or "").strip()
                    pub_date = (item.findtext("pubDate") or "").strip()
                    src_el = item.find("source")
                    src_name = (src_el.text or "").strip() if src_el is not None else ""

                    clean_title = raw_title
                    if " - " in raw_title:
                        parts = raw_title.rsplit(" - ", 1)
                        clean_title = parts[0].strip()
                        if not src_name:
                            src_name = parts[1].strip()

                    try:
                        dt = datetime.strptime(pub_date, "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=timezone.utc).astimezone(TZ_TW)
                        ts = int(dt.timestamp())
                        pub_fmt = dt.strftime("%Y-%m-%d %H:%M")
                    except Exception:
                        ts = int(NOW_TW.timestamp())
                        pub_fmt = TODAY_STR

                    if ts < sixty_days_ago or not clean_title:
                        continue

                    affected = match_affected_stocks(clean_title)
                    if not affected:
                        continue

                    news_by_key[clean_title] = {
                        "title": clean_title,
                        "source": src_name or "財經新聞網",
                        "published": pub_fmt,
                        "timestamp": ts,
                        "link": link,
                        "affectedStocks": affected,
                    }
        except Exception as e:
            print("RSS error:", e)
        time.sleep(0.3)

    merged = sorted(news_by_key.values(), key=lambda x: x.get("timestamp", 0), reverse=True)
    return merged[:400]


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

    # 備份富邦金 (2881) 已手動核對校正的 divHistory（確保發放年度 2021~2026 完整保留）
    preserved_2881_divs = {}
    if "2881" in stocks_data and isinstance(stocks_data["2881"].get("divHistory"), dict):
        raw_2881 = stocks_data["2881"]["divHistory"]
        if "2026" in raw_2881:
            preserved_2881_divs = json.loads(json.dumps(raw_2881))

    trade_date = get_latest_trading_date_twse()
    market_data["tradeDate"] = trade_date

    sync_daily_quotes_and_valuation(stocks_data)
    sync_institutional(stocks_data, trade_date)
    sync_revenue_and_eps(stocks_data)
    sync_kline(kline_data)
    sync_dividends_by_ex_year(stocks_data, kline_data, preserved_2881_divs)

    market_data["news"] = sync_two_month_news(market_data.get("news", []))
    market_data["literature"] = sync_openalex_literature(market_data.get("literature", []))

    with open(MARKET_FILE, "w", encoding="utf-8") as f:
        json.dump(market_data, f, ensure_ascii=False, indent=2)

    with open(KLINE_FILE, "w", encoding="utf-8") as f:
        json.dump(kline_data, f, ensure_ascii=False, indent=2)

    print(f"Sync completed for {trade_date}. Stocks: {len(stocks_data)}, News: {len(market_data['news'])}")


if __name__ == "__main__":
    main()
