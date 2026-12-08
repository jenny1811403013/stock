import json
import os
import re
import ssl
import time
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET

TW_TZ = timezone(timedelta(hours=8))
NOW_TW = datetime.now(TW_TZ)
SEVEN_DAYS_AGO = NOW_TW - timedelta(days=7)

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

STOCK_NAMES = {
    "2880": "華南金", "2881": "富邦金", "2882": "國泰金", "2883": "凱基金", "2884": "玉山金",
    "2885": "元大金", "2886": "兆豐金", "2887": "台新新光金", "2889": "國票金", "2890": "永豐金",
    "2891": "中信金", "2892": "第一金", "5880": "合庫金",
    "2801": "彰銀", "2809": "京城銀", "2812": "台中銀", "2834": "臺企銀", "2836": "高雄銀",
    "2838": "聯邦銀", "2845": "遠東銀", "2849": "安泰銀", "2897": "王道銀行", "5876": "上海商銀",
    "2816": "旺旺保", "2832": "台產", "2850": "新產", "2851": "中再保", "2852": "第一保",
    "2867": "三商壽", "5878": "台名",
    "2820": "華票", "2855": "統一證", "5864": "致和證", "6005": "群益證", "6015": "宏遠證",
    "6016": "康和證", "6020": "大展證", "6021": "美好證", "6023": "元大期", "6024": "群益期",
    "6026": "福邦證", "5871": "中租-KY"
}

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

def fetch_json(url):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://www.twse.com.tw/"
        }
    )
    with urllib.request.urlopen(req, timeout=30, context=CTX) as resp:
        return json.loads(resp.read().decode("utf-8-sig"))

def fetch_xml(url):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/rss+xml, application/xml, text/xml, */*"
        }
    )
    with urllib.request.urlopen(req, timeout=20, context=CTX) as resp:
        return ET.fromstring(resp.read())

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

def parse_rss_datetime(pub_str):
    if not pub_str:
        return None
    try:
        dt = parsedate_to_datetime(pub_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(TW_TZ)
    except Exception:
        return None

def parse_iso_datetime(iso_str):
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(iso_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TW_TZ)
        return dt.astimezone(TW_TZ)
    except Exception:
        return None

def fetch_twse_mi_index():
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
                    "code": code,
                    "name": STOCK_NAMES.get(code, code),
                    "market": "TWSE",
                    "open": safe_float(row[idx_open], close_p) if idx_open >= 0 else close_p,
                    "high": safe_float(row[idx_high], close_p) if idx_high >= 0 else close_p,
                    "low": safe_float(row[idx_low], close_p) if idx_low >= 0 else close_p,
                    "close": close_p,
                    "change": round(chg, 2),
                    "changePct": chg_pct,
                    "volumeLots": int(safe_float(row[idx_vol]) // 1000) if idx_vol >= 0 else 0
                }
    return result, trade_date

def fetch_real_eps(stocks_map, old_stocks):
    for code, s in stocks_map.items():
        if code in old_stocks and isinstance(old_stocks[code].get("annualEps"), dict):
            s["annualEps"] = dict(old_stocks[code]["annualEps"])

    endpoints = [
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_fh",
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_basi",
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_ins",
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_ci",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap06_O_basi",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap06_O_ci"
    ]
    count = 0
    for ep in endpoints:
        try:
            rows = fetch_json(ep)
            if not isinstance(rows, list):
                continue
            for r in rows:
                code = str(r.get("公司代號") or r.get("SecuritiesCompanyCode") or "").strip()
                if code not in stocks_map:
                    continue
                eps_val = None
                for k, v in r.items():
                    if "基本每股盈餘" in k:
                        eps_val = safe_float(v, None)
                        break
                if eps_val is not None and eps_val != 0:
                    roc_yr = str(r.get("年度") or "").strip()
                    ad_yr = int(roc_yr) + 1911 if roc_yr.isdigit() else NOW_TW.year
                    qtr = str(r.get("季別") or "").strip()
                    rounded_eps = round(eps_val, 2)
                    stocks_map[code]["latestEps"] = {
                        "eps": rounded_eps,
                        "year": ad_yr,
                        "quarter": qtr
                    }
                    if qtr in ("4", "04", ""):
                        ann = stocks_map[code].setdefault("annualEps", {})
                        ann[str(ad_yr)] = rounded_eps
                    count += 1
        except Exception as e:
            print(f"EPS endpoint error ({ep}):", e)
    print(f"Real EPS fetched for {count} stocks")

def fetch_twse_ex_dividend_latest(stocks_map, old_stocks):
    for code, s in stocks_map.items():
        if code in old_stocks and isinstance(old_stocks[code].get("divHistory"), dict):
            s["divHistory"] = dict(old_stocks[code]["divHistory"])

    try:
        rows = fetch_json("https://openapi.twse.com.tw/v1/exchangeReport/TWT49U")
        if isinstance(rows, list):
            for r in rows:
                code = str(r.get("Code") or "").strip()
                if code not in stocks_map:
                    continue
                ex_date = parse_roc_date(r.get("Date"))
                yr = ex_date[:4]
                prev_close = safe_float(r.get("ClosingPriceBeforeExDividend"))
                cash_div = safe_float(r.get("CashDividend"))
                stk_div = safe_float(r.get("StockDividend"))
                if prev_close > 0 and (cash_div > 0 or stk_div > 0):
                    hist = stocks_map[code].setdefault("divHistory", {})
                    hist[yr] = {
                        "cash": round(cash_div, 2),
                        "stock": round(stk_div, 2),
                        "exPrevClose": round(prev_close, 2)
                    }
    except Exception as e:
        print("TWT49U OpenAPI error:", e)

def fetch_finmind_5y_history(stocks_map):
    """
    透過 FinMind 免費公開 API 一次性補齊 2022~2026 真實歷年股利、除息前一日收盤價與歷年財報 EPS。
    已寫入 market_data.json 的歷史年度會自動快取保留，不重複請求。
    """
    base_url = "https://api.finmindtrade.com/api/v4/data"
    synced_count = 0

    for code, s in stocks_map.items():
        hist = s.setdefault("divHistory", {})
        ann_eps = s.setdefault("annualEps", {})

        has_div_5y = all(str(y) in hist and hist[str(y)].get("exPrevClose", 0) > 0 for y in (2022, 2023, 2024, 2025))
        has_eps_4y = all(str(y) in ann_eps for y in (2022, 2023, 2024, 2025))
        if has_div_5y and has_eps_4y:
            continue

        # 1. 補齊近 5 年真實股利與除息前一日收盤價
        if not has_div_5y:
            try:
                q_div = urllib.parse.urlencode({
                    "dataset": "TaiwanStockDividend",
                    "data_id": code,
                    "start_date": "2022-01-01"
                })
                res_div = fetch_json(f"{base_url}?{q_div}")
                for row in res_div.get("data", []):
                    yr_raw = str(row.get("year") or "")
                    # FinMind year 欄位可能為 '111年' 或 '2022' 或從 CashExDividendTradingDate 取年份
                    ex_date_str = str(row.get("CashExDividendTradingDate") or row.get("StockExDividendTradingDate") or "")
                    if len(ex_date_str) >= 4 and ex_date_str[:4].isdigit():
                        yr = ex_date_str[:4]
                    elif yr_raw.isdigit() and len(yr_raw) == 4:
                        yr = yr_raw
                    else:
                        continue

                    if int(yr) < 2022:
                        continue

                    cash = safe_float(row.get("CashEarningsDistribution")) + safe_float(row.get("CashStatutorySurplus"))
                    stk = safe_float(row.get("StockEarningsDistribution")) + safe_float(row.get("StockStatutorySurplus"))
                    # ReferencePrice 為除息參考價，還原除息前一日收盤價 = ReferencePrice + cash
                    ref_p = safe_float(row.get("ReferencePrice"))
                    prev_close = round(ref_p + cash, 2) if ref_p > 0 else 0.0

                    if (cash > 0 or stk > 0) and prev_close > 0:
                        # 若證交所官方當年度已有更精準數據則優先保留
                        if yr not in hist or hist[yr].get("exPrevClose", 0) <= 0:
                            hist[yr] = {
                                "cash": round(cash, 2),
                                "stock": round(stk, 2),
                                "exPrevClose": prev_close
                            }
            except Exception as e:
                print(f"FinMind dividend error ({code}):", e)

        # 2. 補齊 2022~2025 全年真實財報 EPS
        if not has_eps_4y:
            try:
                q_fs = urllib.parse.urlencode({
                    "dataset": "TaiwanStockFinancialStatements",
                    "data_id": code,
                    "start_date": "2022-10-01"
                })
                res_fs = fetch_json(f"{base_url}?{q_fs}")
                for row in res_fs.get("data", []):
                    if str(row.get("type")) != "EPS":
                        continue
                    dt_str = str(row.get("date") or "")
                    # 第4季年報日期為 YYYY-12-31
                    if dt_str.endswith("-12-31"):
                        yr = dt_str[:4]
                        val = safe_float(row.get("value"), None)
                        if val is not None and yr not in ann_eps:
                            ann_eps[yr] = round(val, 2)
            except Exception as e:
                print(f"FinMind EPS error ({code}):", e)

        synced_count += 1
        time.sleep(0.25)

    print(f"FinMind 5-year history synced for {synced_count} stocks")

def fetch_financial_news_7d(existing_news):
    candidates = []
    stock_name_set = set(STOCK_NAMES.values())
    fin_keywords = ("金控", "金融股", "銀行", "產險", "壽險", "券商", "金管會", "殖利率", "配息", "除息")
    mops_keywords = ("重訊", "重大訊息", "自結", "法說", "董事會", "股利", "盈餘", "EPS", "營收", "增資", "合併", "公開資訊觀測站", "澄清")

    for item in (existing_news or []):
        dt = parse_iso_datetime(item.get("publishedAt"))
        if dt and dt >= SEVEN_DAYS_AGO:
            candidates.append(item)

    mops_endpoints = [
        ("證交所", "https://openapi.twse.com.tw/v1/opendata/t187ap04_L"),
        ("櫃買中心", "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap04_O")
    ]
    for mkt_label, ep in mops_endpoints:
        try:
            mops_rows = fetch_json(ep)
            if isinstance(mops_rows, list):
                for r in mops_rows:
                    code = str(r.get("公司代號") or r.get("SecuritiesCompanyCode") or "").strip()
                    if code not in TARGET_CODES:
                        continue
                    name = STOCK_NAMES.get(code, str(r.get("公司簡稱") or r.get("CompanyName") or code).strip())
                    subject = re.sub(r"\s+", " ", str(r.get("主旨") or r.get("Subject") or "").strip())
                    if not subject:
                        continue
                    pub_date_str = parse_roc_date(r.get("發言日期") or r.get("Date"))
                    time_digits = re.sub(r"\D", "", str(r.get("發言時間") or r.get("Time") or "")).zfill(6)
                    try:
                        dt = datetime.strptime(
                            f"{pub_date_str} {time_digits[:2]}:{time_digits[2:4]}:{time_digits[4:6]}",
                            "%Y-%m-%d %H:%M:%S"
                        ).replace(tzinfo=TW_TZ)
                    except Exception:
                        dt = NOW_TW

                    if dt < SEVEN_DAYS_AGO:
                        continue

                    candidates.append({
                        "tag": "官方重訊",
                        "title": f"【{code} {name}】{subject}",
                        "published": f"{mkt_label} · {dt.strftime('%Y-%m-%d %H:%M')}",
                        "publishedAt": dt.isoformat(),
                        "link": f"https://mops.twse.com.tw/mops/web/t05st01?co_id={code}"
                    })
        except Exception as e:
            print(f"MOPS endpoint error ({mkt_label}):", e)

    try:
        start_ts = int(SEVEN_DAYS_AGO.timestamp())
        end_ts = int(NOW_TW.timestamp())
        cnyes_url = f"https://api.cnyes.com/media/api/v1/newslist/category/tw_stock?limit=60&startAt={start_ts}&endAt={end_ts}"
        c_data = fetch_json(cnyes_url)
        items = ((c_data.get("items") or {}).get("data")) or []
        for it in items:
            title = (it.get("title") or "").strip()
            news_id = it.get("newsId")
            pub_ts = it.get("publishAt")
            if not title or not news_id or not pub_ts:
                continue
            dt = datetime.fromtimestamp(int(pub_ts), tz=TW_TZ)
            if dt < SEVEN_DAYS_AGO:
                continue

            matched_stock = next((nm for nm in stock_name_set if nm in title), None)
            is_fin = matched_stock is not None or any(k in title for k in fin_keywords)
            if not is_fin:
                continue

            is_mops_like = any(k in title for k in mops_keywords)
            tag_label = "官方重訊" if (matched_stock and is_mops_like) else "金融專題"
            candidates.append({
                "tag": tag_label,
                "title": title,
                "published": f"鉅亨網 · {dt.strftime('%Y-%m-%d %H:%M')}",
                "publishedAt": dt.isoformat(),
                "link": f"https://news.cnyes.com/news/id/{news_id}"
            })
    except Exception as e:
        print("Anue (cnyes) API error:", e)

    core_symbols = ["2881", "2882", "2891", "2886", "2884", "2892", "2880", "5880", "2850", "2832"]
    for sym in core_symbols:
        try:
            y_sym_url = f"https://tw.stock.yahoo.com/rss?s={sym}.TW"
            root = fetch_xml(y_sym_url)
            for item in root.findall("./channel/item")[:5]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                dt = parse_rss_datetime(item.findtext("pubDate"))
                if not title or not link or not dt or dt < SEVEN_DAYS_AGO:
                    continue
                is_mops_like = any(k in title for k in mops_keywords)
                candidates.append({
                    "tag": "官方重訊" if is_mops_like else "金融專題",
                    "title": f"【{sym} {STOCK_NAMES[sym]}】{title}" if STOCK_NAMES[sym] not in title else title,
                    "published": f"Yahoo股市 · {dt.strftime('%Y-%m-%d %H:%M')}",
                    "publishedAt": dt.isoformat(),
                    "link": link
                })
        except Exception as e:
            print(f"Yahoo symbol RSS error ({sym}):", e)

    try:
        rss_url = "https://tw.stock.yahoo.com/rss?category=tw-market"
        root = fetch_xml(rss_url)
        for item in root.findall("./channel/item")[:10]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            dt = parse_rss_datetime(item.findtext("pubDate"))
            if not title or not link or not dt or dt < SEVEN_DAYS_AGO:
                continue
            candidates.append({
                "tag": "台股快訊",
                "title": title,
                "published": f"Yahoo股市 · {dt.strftime('%Y-%m-%d %H:%M')}",
                "publishedAt": dt.isoformat(),
                "link": link
            })
    except Exception as e:
        print("Yahoo market RSS error:", e)

    candidates.sort(key=lambda x: x.get("publishedAt", ""), reverse=True)
    deduped = []
    seen_titles = set()
    for item in candidates:
        t = item.get("title", "")
        if t and t not in seen_titles:
            seen_titles.add(t)
            deduped.append(item)
        if len(deduped) >= 50:
            break

    return deduped

def fetch_academic_literature():
    issns = "0304-405X|0893-9454|0378-4266|0022-4367|1018-5895"
    queries = [
        ("銀行資本與股利", "bank dividend capital"),
        ("保險理賠與訴訟治理", "insurance claims litigation consumer")
    ]
    articles = []
    seen_ids = set()

    for topic_label, kw in queries:
        try:
            encoded_kw = urllib.parse.quote(kw)
            url = (
                f"https://api.openalex.org/works"
                f"?filter=type:article,primary_location.source.issn:{issns},publication_year:>2022"
                f"&search={encoded_kw}&sort=publication_date:desc&per-page=3"
            )
            res = fetch_json(url)
            for w in res.get("results", []):
                wid = w.get("id")
                if not wid or wid in seen_ids:
                    continue
                seen_ids.add(wid)

                title = (w.get("title") or "").strip()
                pub_year = w.get("publication_year") or ""
                source_name = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or "Peer-Reviewed Journal"
                doi_url = w.get("doi") or w.get("id")

                authorships = w.get("authorships") or []
                author_names = [a.get("author", {}).get("display_name", "") for a in authorships if a.get("author")]
                if len(author_names) > 2:
                    authors_str = f"{author_names[0]} et al."
                elif len(author_names) == 2:
                    authors_str = f"{author_names[0]} & {author_names[1]}"
                elif len(author_names) == 1:
                    authors_str = author_names[0]
                else:
                    authors_str = "Academic Authors"

                if title and doi_url:
                    articles.append({
                        "topic": topic_label,
                        "title": title,
                        "authors": authors_str,
                        "year": pub_year,
                        "journal": source_name,
                        "url": doi_url
                    })
        except Exception as e:
            print(f"OpenAlex fetch error ({topic_label}):", e)

    return articles[:6]

def main():
    os.makedirs("data", exist_ok=True)
    market_path = "data/market_data.json"
    existing_news = []
    old_stocks = {}
    if os.path.exists(market_path):
        try:
            with open(market_path, "r", encoding="utf-8") as f:
                old_payload = json.load(f)
                existing_news = old_payload.get("news", [])
                old_stocks = old_payload.get("stocks", {})
        except Exception:
            existing_news = []
            old_stocks = {}

    stocks_map = {}
    trade_date_str = NOW_TW.strftime("%Y-%m-%d")

    try:
        stocks_map, d_str = fetch_twse_mi_index()
        if d_str:
            trade_date_str = d_str
        print(f"MI_INDEX fetched: {len(stocks_map)} stocks on {trade_date_str}")
    except Exception as e:
        print("MI_INDEX error:", e)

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
                "code": code,
                "name": STOCK_NAMES.get(code, code),
                "market": "TPEx",
                "open": safe_float(row.get("Open"), close_p),
                "high": safe_float(row.get("High"), close_p),
                "low": safe_float(row.get("Low"), close_p),
                "close": close_p,
                "change": round(chg, 2),
                "changePct": chg_pct,
                "volumeLots": int(safe_float(row.get("TradingShares")) // 1000)
            }
    except Exception as e:
        print("TPEx quotes error:", e)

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

    try:
        t86_data = fetch_json("https://www.twse.com.tw/rwd/zh/fund/T86?selectType=ALLBUT0999&response=json")
        fields = t86_data.get("fields", [])
        rows = t86_data.get("data", [])
        if fields and rows:
            idx_code = fields.index("證券代號")
            idx_f = next((i for i, f in enumerate(fields) if "外陸資買賣超股數" in f), -1)
            idx_f_dealer = next((i for i, f in enumerate(fields) if "外資自營商買賣超股數" in f), -1)
            idx_t = next((i for i, f in enumerate(fields) if "投信買賣超股數" in f), -1)
            idx_d = next((i for i, f in enumerate(fields) if f == "自營商買賣超股數"), -1)
            idx_tot = next((i for i, f in enumerate(fields) if "三大法人買賣超股數" in f), -1)

            for r in rows:
                code = str(r[idx_code]).strip()
                if code in stocks_map:
                    f_shares = safe_float(r[idx_f]) if idx_f >= 0 else 0.0
                    if idx_f_dealer >= 0:
                        f_shares += safe_float(r[idx_f_dealer])
                    t_shares = safe_float(r[idx_t]) if idx_t >= 0 else 0.0
                    d_shares = safe_float(r[idx_d]) if idx_d >= 0 else 0.0
                    tot_shares = safe_float(r[idx_tot]) if idx_tot >= 0 else (f_shares + t_shares + d_shares)

                    stocks_map[code]["institutional"] = {
                        "foreign": round(f_shares / 1000),
                        "trust": round(t_shares / 1000),
                        "dealer": round(d_shares / 1000),
                        "total": round(tot_shares / 1000)
                    }
    except Exception as e:
        print("TWSE T86 error:", e)

    try:
        tpex_inst = fetch_json("https://www.tpex.org.tw/openapi/v1/tpex_3insti_daily_trading")
        for row in tpex_inst:
            code = str(row.get("SecuritiesCompanyCode", "")).strip()
            if code in stocks_map:
                f_val = safe_float(row.get("ForeignInvestorsIncludeMainlandAreaInvestorsNetBuySellShares"))
                if f_val == 0:
                    f_val = safe_float(row.get("ForeignInvestorsNetBuySellShares"))
                t_val = safe_float(row.get("InvestmentTrustNetBuySellShares"))
                d_val = safe_float(row.get("DealersNetBuySellShares"))
                tot_val = safe_float(row.get("TotalNetBuySellShares")) or (f_val + t_val + d_val)

                stocks_map[code]["institutional"] = {
                    "foreign": round(f_val / 1000),
                    "trust": round(t_val / 1000),
                    "dealer": round(d_val / 1000),
                    "total": round(tot_val / 1000)
                }
    except Exception as e:
        print("TPEx institutional error:", e)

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

    # 7. 官方最新財報 EPS、官方最新除權息、以及 FinMind 5 年歷史股利與財報 EPS 補齊
    fetch_real_eps(stocks_map, old_stocks)
    fetch_twse_ex_dividend_latest(stocks_map, old_stocks)
    fetch_finmind_5y_history(stocks_map)

    # 8. 近 7 日財經新聞與官方重訊
    news_items = fetch_financial_news_7d(existing_news)
    mops_cnt = sum(1 for x in news_items if x.get("tag") == "官方重訊")
    print(f"7-day News fetched: {len(news_items)} total ({mops_cnt} 官方重訊)")

    # 9. OpenAlex 頂尖金融與保險同儕審查期刊最新文獻
    literature_items = fetch_academic_literature()
    print(f"Literature fetched: {len(literature_items)} peer-reviewed articles")

    market_payload = {
        "updatedAt": NOW_TW.strftime("%Y-%m-%d %H:%M:%S CST"),
        "tradeDate": trade_date_str,
        "totalCount": len(stocks_map),
        "stocks": stocks_map,
        "news": news_items,
        "literature": literature_items
    }
    with open(market_path, "w", encoding="utf-8") as f:
        json.dump(market_payload, f, ensure_ascii=False, indent=2)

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
            "volume": info["volumeLots"]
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
