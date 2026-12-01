import json
import os
import re
import ssl
from datetime import datetime, timezone, timedelta
import urllib.request
import xml.etree.ElementTree as ET

TW_TZ = timezone(timedelta(hours=8))
NOW_TW = datetime.now(TW_TZ)

TARGET_CODES = [
    # 13 檔金控
    "2880", "2881", "2882", "2883", "2884", "2885", "2886", "2887", "2889", "2890", "2891", "2892", "5880",
    # 10 檔銀行
    "2801", "2809", "2812", "2834", "2836", "2838", "2845", "2849", "2897", "5876",
    # 7 檔保險/保經
    "2816", "2832", "2850", "2851", "2852", "2867", "5878",
    # 12 檔證券期貨/租賃
    "2820", "2855", "5864", "6005", "6015", "6016", "6020", "6021", "6023", "6024", "6026", "5871"
]

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

def fetch_json(url):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json, text/plain, */*"
        }
    )
    with urllib.request.urlopen(req, timeout=30, context=CTX) as resp:
        return json.loads(resp.read().decode("utf-8-sig"))

def safe_float(val, default=0.0):
    if val is None:
        return default
    s = re.sub(r"<[^>]+>", "", str(val)).replace(",", "").replace("+", "").strip()
    if s in ("", "-", "--", "X", "除權", "除息", "除權息"):
        return default
    try:
        return float(s)
    except ValueError:
        return default

def parse_roc_date(roc_str):
    digits = re.sub(r"\D", "", str(roc_str or ""))
    if len(digits) == 7:
        return f"{int(digits[:3]) + 1911}-{digits[3:5]}-{digits[5:7]}"
    if len(digits) == 8:
        return f"{digits[:4]}-{digits[4:6]}-{digits[6:8]}"
    return NOW_TW.strftime("%Y-%m-%d")

def fetch_twse_mi_index():
    """第一順位：證交所 MI_INDEX 每日收盤行情（最穩定）"""
    url = "https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?type=ALLBUT0999&response=json"
    data = fetch_json(url)
    if data.get("stat") != "OK":
        return {}, None

    trade_date = parse_roc_date(data.get("date"))
    result = {}

    for table in data.get("tables", []):
        fields = table.get("fields", [])
        if "證券代號" in fields and "收盤價" in fields:
            idx_code = fields.index("證券代號")
            idx_vol = fields.index("成交股數") if "成交股數" in fields else -1
            idx_open = fields.index("開盤價") if "開盤價" in fields else -1
            idx_high = fields.index("最高價") if "最高價" in fields else -1
            idx_low = fields.index("最低價") if "最低價" in fields else -1
            idx_close = fields.index("收盤價")
            idx_sign = fields.index("漲跌(+/-)") if "漲跌(+/-)" in fields else -1
            idx_diff = fields.index("漲跌價差") if "漲跌價差" in fields else -1

            for row in table.get("data", []):
                code = str(row[idx_code]).strip()
                if code not in TARGET_CODES:
                    continue
                close_p = safe_float(row[idx_close])
                if close_p <= 0:
                    continue
                diff = safe_float(row[idx_diff]) if idx_diff >= 0 else 0.0
                sign_raw = str(row[idx_sign]) if idx_sign >= 0 else ""
                chg = -diff if "-" in sign_raw else diff
                prev_close = close_p - chg
                chg_pct = round((chg / prev_close) * 100, 2) if prev_close > 0 else 0.0

                result[code] = {
                    "close": close_p,
                    "open": safe_float(row[idx_open], close_p) if idx_open >= 0 else close_p,
                    "high": safe_float(row[idx_high], close_p) if idx_high >= 0 else close_p,
                    "low": safe_float(row[idx_low], close_p) if idx_low >= 0 else close_p,
                    "volume": int(safe_float(row[idx_vol]) // 1000) if idx_vol >= 0 else 0,
                    "change": round(chg, 2),
                    "changePct": chg_pct
                }
    return result, trade_date

def fetch_twse_openapi_fallback():
    """第二順位備援：證交所 OpenAPI STOCK_DAY_ALL"""
    rows = fetch_json("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL")
    result = {}
    trade_date = None
    for row in rows:
        code = str(row.get("Code", "")).strip()
        if code not in TARGET_CODES:
            continue
        close_p = safe_float(row.get("ClosingPrice"))
        if close_p <= 0:
            continue
        chg = safe_float(row.get("Change"))
        prev_close = close_p - chg
        chg_pct = round((chg / prev_close) * 100, 2) if prev_close > 0 else 0.0
        if row.get("Date"):
            trade_date = parse_roc_date(row.get("Date"))

        result[code] = {
            "close": close_p,
            "open": safe_float(row.get("OpeningPrice"), close_p),
            "high": safe_float(row.get("HighestPrice"), close_p),
            "low": safe_float(row.get("LowestPrice"), close_p),
            "volume": int(safe_float(row.get("TradeVolume")) // 1000),
            "change": round(chg, 2),
            "changePct": chg_pct
        }
    return result, trade_date

def main():
    os.makedirs("data", exist_ok=True)
    stocks_map = {}
    trade_date_str = NOW_TW.strftime("%Y-%m-%d")

    # 1. 上市（TWSE）收盤價（MI_INDEX 優先，失敗則切 OpenAPI）
    try:
        stocks_map, d_str = fetch_twse_mi_index()
        if d_str:
            trade_date_str = d_str
        print(f"MI_INDEX fetched: {len(stocks_map)} stocks")
    except Exception as e:
        print("MI_INDEX error:", e)

    if len(stocks_map) < 20:
        try:
            fb_map, d_str = fetch_twse_openapi_fallback()
            stocks_map.update(fb_map)
            if d_str:
                trade_date_str = d_str
            print(f"OpenAPI fallback fetched: {len(fb_map)} stocks")
        except Exception as e:
            print("OpenAPI fallback error:", e)

    # 2. 上櫃（TPEx）每日收盤行情
    try:
        tpex_quotes = fetch_json("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes")
        for row in tpex_quotes:
            code = str(row.get("SecuritiesCompanyCode", "")).strip()
            if code not in TARGET_CODES:
                continue
            close_p = safe_float(row.get("Close"))
            if close_p <= 0:
                continue
            chg = safe_float(row.get("Change"))
            prev_close = close_p - chg
            chg_pct = round((chg / prev_close) * 100, 2) if prev_close > 0 else 0.0

            stocks_map[code] = {
                "close": close_p,
                "open": safe_float(row.get("Open"), close_p),
                "high": safe_float(row.get("High"), close_p),
                "low": safe_float(row.get("Low"), close_p),
                "volume": int(safe_float(row.get("TradingShares")) // 1000),
                "change": round(chg, 2),
                "changePct": chg_pct
            }
    except Exception as e:
        print("TPEx quotes error:", e)

    # 3. 上市估值（本益比、殖利率、股價淨值比）
    try:
        bwibbu = fetch_json("https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL")
        for row in bwibbu:
            code = str(row.get("Code", "")).strip()
            if code in stocks_map:
                yld = safe_float(row.get("DividendYield"))
                pe = safe_float(row.get("PEratio"))
                pb = safe_float(row.get("PBratio"))
                if yld > 0:
                    stocks_map[code]["dividendYield"] = yld
                if pe > 0:
                    stocks_map[code]["peRatio"] = pe
                if pb > 0:
                    stocks_map[code]["pbRatio"] = pb
    except Exception as e:
        print("BWIBBU error:", e)

    # 4. 上市三大法人買賣超（T86）
    try:
        t86 = fetch_json("https://openapi.twse.com.tw/v1/fund/T86_ALL")
        for row in t86:
            code = str(row.get("Code", "")).strip()
            if code in stocks_map:
                foreign = int(safe_float(row.get("ForeignInvestorsNetBuySell")) // 1000)
                trust = int(safe_float(row.get("InvestmentTrustNetBuySell")) // 1000)
                dealer = int(safe_float(row.get("DealerNetBuySell")) // 1000)
                stocks_map[code]["institutional"] = {
                    "foreign": foreign,
                    "trust": trust,
                    "dealer": dealer,
                    "total": foreign + trust + dealer
                }
    except Exception as e:
        print("T86 error:", e)

    # 5. 上市月營收（t187ap05_L）
    try:
        rev_list = fetch_json("https://openapi.twse.com.tw/v1/opendata/t187ap05_L")
        for row in rev_list:
            code = str(row.get("公司代號", "")).strip()
            if code in stocks_map:
                rev_k = safe_float(row.get("營業收入-當月營收"))
                yoy = safe_float(row.get("營業收入-去年同月增減(%)"))
                if rev_k > 0:
                    stocks_map[code]["revenue"] = {
                        "monthlyBillion": round(rev_k / 100000, 2),
                        "yoyPct": round(yoy, 2)
                    }
    except Exception as e:
        print("Revenue error:", e)

    # 6. Yahoo 奇摩股市即時新聞 RSS
    news_items = []
    try:
        rss_url = "https://tw.stock.yahoo.com/rss?category=tw-market"
        req = urllib.request.Request(rss_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15, context=CTX) as resp:
            root = ET.fromstring(resp.read())
            for item in root.findall("./channel/item")[:10]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                pub = (item.findtext("pubDate") or "")[:16]
                if title and link:
                    news_items.append({
                        "tag": "台股焦點",
                        "title": title,
                        "published": pub,
                        "link": link
                    })
    except Exception as e:
        print("RSS error:", e)

    market_payload = {
        "tradeDate": trade_date_str,
        "updatedAt": NOW_TW.strftime("%Y-%m-%d %H:%M:%S"),
        "stocks": stocks_map,
        "news": news_items
    }
    with open("data/market_data.json", "w", encoding="utf-8") as f:
        json.dump(market_payload, f, ensure_ascii=False, indent=2)

    # 累積歷史 K 線至 history_kline.json
    kline_path = "data/history_kline.json"
    history_kline = {}
    if os.path.exists(kline_path):
        try:
            with open(kline_path, "r", encoding="utf-8") as f:
                history_kline = json.load(f)
        except Exception:
            history_kline = {}

    for code, info in stocks_map.items():
        bars = history_kline.setdefault(code, [])
        new_bar = {
            "date": trade_date_str,
            "open": info["open"],
            "high": info["high"],
            "low": info["low"],
            "close": info["close"],
            "volume": info["volume"]
        }
        if bars and bars[-1].get("date") == trade_date_str:
            bars[-1] = new_bar
        else:
            bars.append(new_bar)
        history_kline[code] = bars[-60:]

    with open(kline_path, "w", encoding="utf-8") as f:
        json.dump(history_kline, f, ensure_ascii=False)

    print(f"Total updated: {len(stocks_map)} stocks for {trade_date_str}")

if __name__ == "__main__":
    main()
