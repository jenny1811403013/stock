import json
import os
import time
from datetime import datetime, timedelta, timezone
import feedparser
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# 完整 42 檔上市櫃金融股清單
TARGET_STOCKS = {
    "2880": "華南金", "2881": "富邦金", "2882": "國泰金", "2883": "凱基金",
    "2884": "玉山金", "2885": "元大金", "2886": "兆豐金", "2887": "台新新光金",
    "2889": "國票金", "2890": "永豐金", "2891": "中信金", "2892": "第一金",
    "5880": "合庫金", "2801": "彰銀", "2809": "京城銀", "2812": "台中銀",
    "2834": "臺企銀", "2836": "高雄銀", "2838": "聯邦銀", "2845": "遠東銀",
    "2849": "安泰銀", "2897": "王道銀行", "5876": "上海商銀", "2816": "旺旺保",
    "2832": "台產", "2850": "新產", "2851": "中再保", "2852": "第一保",
    "2867": "三商壽", "5878": "台名", "2820": "華票", "2855": "統一證",
    "5864": "致和證", "6005": "群益證", "6015": "宏遠證", "6016": "康和證",
    "6020": "大展證", "6021": "美好證", "6023": "元大期", "6024": "群益期",
    "6026": "福邦證", "5871": "中租-KY"
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

def safe_float(val, default=0.0):
    if val is None:
        return default
    s = str(val).replace(",", "").replace("+", "").strip()
    if s in ("", "-", "--", "N/A", "除息", "除權", "不適用"):
        return default
    try:
        return float(s)
    except ValueError:
        return default

def safe_int(val, default=0):
    return int(round(safe_float(val, default)))

def fetch_twse_daily():
    """1. 抓取上市（TWSE）每日收盤行情與估值指標"""
    data = {}
    url_price = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
    res = requests.get(url_price, headers=HEADERS, verify=False, timeout=20)
    if res.status_code == 200:
        for row in res.json():
            code = row.get("Code", "").strip()
            if code in TARGET_STOCKS:
                close_p = safe_float(row.get("ClosingPrice"))
                change_p = safe_float(row.get("Change"))
                prev_close = close_p - change_p
                pct = round((change_p / prev_close * 100), 2) if prev_close > 0 else 0.0
                data[code] = {
                    "code": code,
                    "name": TARGET_STOCKS[code],
                    "market": "TWSE",
                    "open": safe_float(row.get("OpeningPrice")),
                    "high": safe_float(row.get("HighestPrice")),
                    "low": safe_float(row.get("LowestPrice")),
                    "close": close_p,
                    "change": round(change_p, 2),
                    "changePct": pct,
                    "volumeLots": round(safe_int(row.get("TradeVolume")) / 1000),
                }

    url_val = "https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL"
    res_val = requests.get(url_val, headers=HEADERS, verify=False, timeout=20)
    if res_val.status_code == 200:
        for row in res_val.json():
            code = row.get("Code", "").strip()
            if code in data:
                data[code]["peRatio"] = safe_float(row.get("PEratio"))
                data[code]["dividendYield"] = safe_float(row.get("DividendYield"))
                data[code]["pbRatio"] = safe_float(row.get("PBratio"))
    return data

def fetch_tpex_daily():
    """2. 抓取上櫃（TPEx）每日收盤行情"""
    data = {}
    url = "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes"
    res = requests.get(url, headers=HEADERS, verify=False, timeout=20)
    if res.status_code == 200:
        for row in res.json():
            code = row.get("SecuritiesCompanyCode", "").strip()
            if code in TARGET_STOCKS:
                close_p = safe_float(row.get("Close"))
                change_p = safe_float(row.get("Change"))
                prev_close = close_p - change_p
                pct = round((change_p / prev_close * 100), 2) if prev_close > 0 else 0.0
                data[code] = {
                    "code": code,
                    "name": TARGET_STOCKS[code],
                    "market": "TPEx",
                    "open": safe_float(row.get("Open")),
                    "high": safe_float(row.get("High")),
                    "low": safe_float(row.get("Low")),
                    "close": close_p,
                    "change": round(change_p, 2),
                    "changePct": pct,
                    "volumeLots": round(safe_int(row.get("TradingShares")) / 1000),
                }
    return data

def fetch_twse_institutional(data, trade_date_str):
    """3. 抓取上市三大法人買賣超 (單位: 張)"""
    url = f"https://www.twse.com.tw/rwd/zh/fund/T86?date={trade_date_str}&selectType=ALLBUT0999&response=json"
    res = requests.get(url, headers=HEADERS, verify=False, timeout=20)
    if res.status_code == 200:
        payload = res.json()
        if payload.get("stat") == "OK":
            for row in payload.get("data", []):
                code = row[0].strip()
                if code in data:
                    foreign_net = round(safe_int(row[4]) / 1000)
                    trust_net = round(safe_int(row[10]) / 1000)
                    dealer_net = round(safe_int(row[11]) / 1000)
                    data[code]["institutional"] = {
                        "foreign": foreign_net,
                        "trust": trust_net,
                        "dealer": dealer_net,
                        "total": foreign_net + trust_net + dealer_net
                    }

def fetch_monthly_revenue(data):
    """4. 抓取公開資訊觀測站（MOPS）上市公司每月營業收入彙總表"""
    url = "https://openapi.twse.com.tw/v1/opendata/t187ap05_L"
    res = requests.get(url, headers=HEADERS, verify=False, timeout=25)
    if res.status_code == 200:
        for row in res.json():
            code = row.get("公司代號", "").strip()
            if code in data:
                # 單位：千元 -> 換算為億元
                curr_rev_k = safe_float(row.get("營業收入-當月營收"))
                cum_rev_k = safe_float(row.get("累計營業收入-當月累計營收"))
                data[code]["revenue"] = {
                    "ym": row.get("資料年月", ""),
                    "monthlyBillion": round(curr_rev_k / 100000, 2),
                    "momPct": round(safe_float(row.get("營業收入-上月比較增減(%)")), 2),
                    "yoyPct": round(safe_float(row.get("營業收入-去年同月增減(%)")), 2),
                    "cumBillion": round(cum_rev_k / 100000, 2),
                    "cumYoyPct": round(safe_float(row.get("累計營業收入-前期比較增減(%)")), 2),
                    "note": row.get("備註", "").strip()
                }

def fetch_financial_news():
    """5. 抓取即時台股與金融股財經新聞 RSS（Yahoo 奇摩股市 / 鉅亨網）"""
    rss_urls = [
        "https://tw.stock.yahoo.com/rss?category=tw-market",
        "https://news.cnyes.com/api/v3/news/category/tw_stock/rss"
    ]
    collected = []
    keywords = ["金控", "銀行", "金融", "壽險", "產險", "證券", "央行", "降息", "升息", "股利", "殖利率"] + list(TARGET_STOCKS.values())
    
    for url in rss_urls:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:30]:
                title = entry.get("title", "").strip()
                link = entry.get("link", "")
                published = entry.get("published", "")
                # 優先篩選與金融股相關的新聞，若不足則保留大盤焦點
                matched_stocks = [code for code, name in TARGET_STOCKS.items() if name in title or code in title]
                is_fin = any(kw in title for kw in keywords)
                if is_fin or len(collected) < 12:
                    collected.append({
                        "title": title,
                        "link": link,
                        "published": published,
                        "relatedCodes": matched_stocks,
                        "tag": "金融焦點" if is_fin else "台股快訊"
                    })
        except Exception as e:
            print(f"RSS 抓取略過 ({url}): {e}")
    return collected[:25]

def update_kline_history(stocks_data, trade_date_str):
    """6. 歷史日 K 線自動累積器（保留最近 240 個交易日）"""
    history_path = os.path.join("data", "history_kline.json")
    if os.path.exists(history_path):
        with open(history_path, "r", encoding="utf-8") as f:
            history = json.load(f)
    else:
        history = {}

    for code, info in stocks_data.items():
        if info.get("close", 0) <= 0:
            continue
        if code not in history:
            history[code] = []
        
        # 檢查當天日期是否已存在，避免重複寫入
        records = history[code]
        new_bar = {
            "date": trade_date_str,
            "open": info["open"],
            "high": info["high"],
            "low": info["low"],
            "close": info["close"],
            "volume": info["volumeLots"]
        }
        if records and records[-1]["date"] == trade_date_str:
            records[-1] = new_bar
        else:
            records.append(new_bar)
        
        # 最多保留近 240 根日 K（約一年交易日）
        history[code] = records[-240:]

    with open(history_path, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False)
    print(f"歷史 K 線資料庫已更新，共 {len(history)} 檔標的。")

def main():
    tz_tw = timezone(timedelta(hours=8))
    now_tw = datetime.now(tz_tw)
    today_compact = now_tw.strftime("%Y%m%d")
    today_iso = now_tw.strftime("%Y-%m-%d")

    print(f"[{now_tw.strftime('%Y-%m-%d %H:%M:%S')}] 開始執行台股金融股全自動資料管線...")
    os.makedirs("data", exist_ok=True)

    stocks_data = {}
    stocks_data.update(fetch_twse_daily())
    time.sleep(1.5)
    stocks_data.update(fetch_tpex_daily())
    time.sleep(1.5)
    fetch_twse_institutional(stocks_data, today_compact)
    time.sleep(1.5)
    fetch_monthly_revenue(stocks_data)
    
    news_list = fetch_financial_news()
    update_kline_history(stocks_data, today_iso)

    output = {
        "updatedAt": now_tw.strftime("%Y-%m-%d %H:%M:%S CST"),
        "tradeDate": today_iso,
        "totalCount": len(stocks_data),
        "stocks": stocks_data,
        "news": news_list
    }

    output_path = os.path.join("data", "market_data.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"全數完成！共更新 {len(stocks_data)} 檔金融股與 {len(news_list)} 則即時新聞。")

if __name__ == "__main__":
    main()
