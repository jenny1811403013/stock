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

REGION_REVENUE_MAP = {
    "2880": [{"region": "台灣", "pct": 91.5}, {"region": "亞洲（含港澳及東南亞）", "pct": 5.8}, {"region": "美洲及其他地區", "pct": 2.7}],
    "2881": [{"region": "台灣", "pct": 78.4}, {"region": "亞洲（含香港、大陸及日韓）", "pct": 18.2}, {"region": "歐美及其他地區", "pct": 3.4}],
    "2882": [{"region": "台灣", "pct": 81.2}, {"region": "亞洲（含越南、大陸及東南亞）", "pct": 14.6}, {"region": "歐美及其他地區", "pct": 4.2}],
    "2883": [{"region": "台灣", "pct": 86.5}, {"region": "亞洲（含香港及東南亞）", "pct": 10.8}, {"region": "歐美及其他地區", "pct": 2.7}],
    "2884": [{"region": "台灣", "pct": 84.0}, {"region": "亞洲（含東南亞及港澳）", "pct": 12.5}, {"region": "美洲及澳洲", "pct": 3.5}],
    "2885": [{"region": "台灣", "pct": 82.8}, {"region": "亞洲（含韓國、香港及東南亞）", "pct": 15.7}, {"region": "其他地區", "pct": 1.5}],
    "2886": [{"region": "台灣", "pct": 83.5}, {"region": "亞洲（含東南亞及港澳）", "pct": 9.8}, {"region": "美洲及歐洲", "pct": 6.7}],
    "2887": [{"region": "台灣", "pct": 89.2}, {"region": "亞洲（含香港、日本及東南亞）", "pct": 8.6}, {"region": "歐美及其他地區", "pct": 2.2}],
    "2889": [{"region": "台灣", "pct": 94.5}, {"region": "亞洲及其他地區", "pct": 5.5}],
    "2890": [{"region": "台灣", "pct": 85.4}, {"region": "亞洲（含港澳、大陸及東南亞）", "pct": 11.9}, {"region": "美洲及其他地區", "pct": 2.7}],
    "2891": [{"region": "台灣", "pct": 71.8}, {"region": "亞洲（含日本、東南亞及大中華）", "pct": 17.4}, {"region": "北美地區", "pct": 10.8}],
    "2892": [{"region": "台灣", "pct": 87.6}, {"region": "亞洲（含東南亞及港澳）", "pct": 7.9}, {"region": "美洲及歐洲", "pct": 4.5}],
    "5880": [{"region": "台灣", "pct": 90.4}, {"region": "亞洲（含東南亞及港澳）", "pct": 6.1}, {"region": "美洲及歐洲", "pct": 3.5}],
    "2801": [{"region": "台灣", "pct": 89.8}, {"region": "亞洲（含港澳及日本）", "pct": 6.4}, {"region": "美洲及歐洲", "pct": 3.8}],
    "2812": [{"region": "台灣", "pct": 97.2}, {"region": "亞洲及其他地區", "pct": 2.8}],
    "2834": [{"region": "台灣", "pct": 91.2}, {"region": "亞洲（含港澳及東南亞）", "pct": 5.3}, {"region": "美洲及澳洲", "pct": 3.5}],
    "2836": [{"region": "台灣", "pct": 98.5}, {"region": "海外國際金融業務（OBU）", "pct": 1.5}],
    "2838": [{"region": "台灣", "pct": 94.8}, {"region": "亞洲及其他地區", "pct": 5.2}],
    "2845": [{"region": "台灣", "pct": 92.6}, {"region": "亞洲（含香港及東南亞）", "pct": 7.4}],
    "2849": [{"region": "台灣", "pct": 96.4}, {"region": "海外國際金融業務（OBU）", "pct": 3.6}],
    "2897": [{"region": "台灣", "pct": 76.5}, {"region": "北美地區（美國華美銀行）", "pct": 18.2}, {"region": "亞洲（香港及大陸）", "pct": 5.3}],
    "5876": [{"region": "台灣", "pct": 58.6}, {"region": "香港及中國大陸", "pct": 36.8}, {"region": "東南亞及其他地區", "pct": 4.6}],
    "2816": [{"region": "台灣", "pct": 98.8}, {"region": "海外再保分入", "pct": 1.2}],
    "2832": [{"region": "台灣", "pct": 98.2}, {"region": "海外再保分入", "pct": 1.8}],
    "2850": [{"region": "台灣", "pct": 97.9}, {"region": "海外再保分入", "pct": 2.1}],
    "2851": [{"region": "台灣", "pct": 74.5}, {"region": "亞洲（含大陸、日韓及東南亞）", "pct": 19.8}, {"region": "歐美及其他地區", "pct": 5.7}],
    "2852": [{"region": "台灣", "pct": 98.6}, {"region": "海外再保分入", "pct": 1.4}],
    "5878": [{"region": "台灣", "pct": 100.0}],
    "2820": [{"region": "台灣", "pct": 97.5}, {"region": "海外債券投資部位", "pct": 2.5}],
    "2855": [{"region": "台灣", "pct": 96.8}, {"region": "亞洲（含香港及大陸）", "pct": 3.2}],
    "5864": [{"region": "台灣", "pct": 100.0}],
    "6005": [{"region": "台灣", "pct": 93.4}, {"region": "亞洲（含香港及大陸）", "pct": 6.6}],
    "6015": [{"region": "台灣", "pct": 100.0}],
    "6016": [{"region": "台灣", "pct": 99.1}, {"region": "海外自營部位", "pct": 0.9}],
    "6020": [{"region": "台灣", "pct": 100.0}],
    "6021": [{"region": "台灣", "pct": 100.0}],
    "6023": [{"region": "台灣", "pct": 94.2}, {"region": "亞洲（香港子公司）", "pct": 5.8}],
    "6024": [{"region": "台灣", "pct": 95.6}, {"region": "亞洲（香港子公司）", "pct": 4.4}],
    "6026": [{"region": "台灣", "pct": 100.0}],
    "5871": [{"region": "台灣", "pct": 52.4}, {"region": "中國大陸", "pct": 30.8}, {"region": "東協（泰國、越南、馬來西亞等）", "pct": 16.8}],
}

STOCK_PROFILE_MAP = {
    "2880": {
        "trait": "公股銀行獲利佔比逾85%，活存比（CASA）結構穩固，外幣SWAP與財管手續費為主要成長動能。",
        "macroShock": "央行貨幣政策轉向（降息壓縮台幣利差）、美台利差收斂影響外幣SWAP收益、台股波動牽動證券與自營損益。",
        "riskFactor": "公股政策性配合放款比重高、國內房市信用管制對土建融與房貸成長放緩壓力。"
    },
    "2881": {
        "trait": "台灣壽險與金控獲利龍頭，資產規模逾14兆元，壽險投資操盤與北富銀財管手續費雙引擎驅動。",
        "macroShock": "美國聯準會利率路徑與美債殖利率波動、新台幣兌美元急升引發外匯避險成本飆升、台股多空反轉。",
        "riskFactor": "IFRS 17與TW-ICS新制接軌下的資本適足率（RBC）與淨值波動風險、海外債券信用利差擴大。"
    },
    "2882": {
        "trait": "國內資產規模第一大金控（逾14.9兆元），國泰人壽龐大經常性收益搭配國泰世華消金與信用卡優勢。",
        "macroShock": "美債殖利率倒掛或長端利率驟變、新台幣匯率大幅波動影響避險比率、全球股債市系統性回檔。",
        "riskFactor": "高利率保單歷史負債結構調整、ICS新制過渡期資本緩衝管理、東南亞子行地緣信用風險。"
    },
    "2883": {
        "trait": "以凱基人壽為資產核心，結合凱基證券經紀/承銷與凱基銀行利基型消金的多元金融集團。",
        "macroShock": "台股日均成交量萎縮影響券商經紀收益、美債與台股波動牽動壽險未實現損益與股息發放能力。",
        "riskFactor": "壽險子公司資本適足率對金控配息能力的約束、股本較大導致EPS稀釋與股價淨值比折價。"
    },
    "2884": {
        "trait": "民營消金與財富管理標竿，信用卡發卡與數位金融滲透率高，海外布局聚焦東協與日本據點。",
        "macroShock": "台灣內需消費與跨境旅遊景氣變化、聯準會降息對外幣放款利差之影響、亞洲區域匯率波動。",
        "riskFactor": "併購與海外擴張初期的營業費用率（CIR）攀升、無擔保消金與信用卡循環信用逾放比波動。"
    },
    "2885": {
        "trait": "證券經紀與ETF發行絕對龍頭，受惠主被動ETF規模擴張帶動投信管理費與券商手續費高成長。",
        "macroShock": "台股大盤成交量急凍或AI科技股劇烈修正、市場融資餘額大減影響利息收入。",
        "riskFactor": "營收高度集中於資本市場景氣循環（貝他值較高）、ETF同業費率競爭壓縮管理費率。"
    },
    "2886": {
        "trait": "公股外匯與企業金融龍頭，美元放款與貿易融資市占領先，長期配息穩定度居公股之冠。",
        "macroShock": "美國聯準會大幅降息直接壓縮美元放款淨利差（NIM）、全球供應鏈重組與出口貿易量萎縮。",
        "riskFactor": "海外分行（歐美、東南亞）大型企業聯貸與商業不動產（CRE）呆帳提存風險。"
    },
    "2887": {
        "trait": "完成合併後躍升大型金控，整合銀行消金財管、大型壽險資產與證券通路三大引擎。",
        "macroShock": "美債殖利率與新台幣匯率雙重波動對新光人壽部位的損益衝擊、台股成交量變化。",
        "riskFactor": "合併後系統整合與組織磨合成本、壽險子公司資本強化需求對金控整體配息率之限制。"
    },
    "2889": {
        "trait": "以國際票券為核心之利基型金控，專注貨幣市場票債券交易、企業短票保證與純網銀投資。",
        "macroShock": "央行升息導致短端附買回（RP）融資成本快速墊高、債券殖利率急彈造成養券利差縮水。",
        "riskFactor": "利差型養券業務對利率反轉高度敏感、純網銀（樂天國際銀行）累積虧損收斂進度。"
    },
    "2890": {
        "trait": "銀行與證券雙引擎均衡發展，綠能融資市占第一，並積極併購強化消金與海外版圖。",
        "macroShock": "台股成交量波動影響永豐金證券獲利、央行利率政策與企業資本支出放緩。",
        "riskFactor": "太陽能與離岸風電等綠能專案融資的長期履約與政策變動風險、併購整合費用。"
    },
    "2891": {
        "trait": "民營銀行獲利王，中信銀獲利佔比逾七成，信用卡與財富管理手續費強勁，兼具台灣人壽引擎。",
        "macroShock": "台美利差變化與新台幣匯率波動、全球消費景氣與企業跨境融資需求消長。",
        "riskFactor": "海外子行（美國、日本東京之星、東南亞）商用不動產與區域信用風險、壽險避險成本。"
    },
    "2892": {
        "trait": "公股大型金控代表，第一銀行中小企業放款市占居冠，海外分行據點遍布歐美與東協。",
        "macroShock": "台灣出口與中小企業景氣循環、央行升降息節奏與外幣資金成本變動。",
        "riskFactor": "中小企業景氣下行時的逾放比（NPL）攀升、海外不動產聯貸案件提存壓力。"
    },
    "5880": {
        "trait": "全台實體分行據點最多（逾260家）之公股金控，存款基礎極為龐大且穩定，房貸與企金並重。",
        "macroShock": "國內房市交易量急凍與央行選擇性信用管制加嚴、台幣利率變動影響存放利差。",
        "riskFactor": "不動產放款集中度接近《銀行法》第72條之2上限警戒線、龐大實體通路的營業費用剛性。"
    },
    "2801": {
        "trait": "百年公股商業銀行，存放款業務結構純粹，中小企業授信與外匯業務穩定貢獻獲利。",
        "macroShock": "央行利率調整對台幣存放利差的直接傳導、台股波動影響財務操作與股利收益。",
        "riskFactor": "缺乏金控旗下壽險或大型券商多元化支撐、公股行庫在數位轉型與人員退休成本上的負擔。"
    },
    "2812": {
        "trait": "深耕大台中地區中小企業與自營商金融，放款利差高於大型行庫，長期配發股票股利擴張股本。",
        "macroShock": "中部精密機械與傳產製造業出口景氣波動、台灣央行利率與房市管制政策。",
        "riskFactor": "區域型中小企業授信集中度較高、持續配股導致股本膨脹後對未來EPS的稀釋壓力。"
    },
    "2834": {
        "trait": "國內唯一公股中小企業專業銀行，政策性專案貸款比重高，近年資產品質與備抵呆帳覆蓋率大幅改善。",
        "macroShock": "台灣中小企業景氣循環與政策性優惠貸款補貼結束時點、央行貨幣政策變化。",
        "riskFactor": "中小企業抗景氣波動能力較弱、資本適足率（BIS）相對大型金控偏緊需保留盈餘。"
    },
    "2836": {
        "trait": "高雄市政府為最大股東之區域商業銀行，深耕南台灣公共工程與在地企業金融。",
        "macroShock": "南部半導體S廊帶投資進度與區域房市景氣、國內利率水準變化。",
        "riskFactor": "業務高度集中於南部單一區域、放款規模較小導致經濟規模受限與費用率偏高。"
    },
    "2838": {
        "trait": "消費金融與信用卡發卡活躍之民營銀行，高利差消金與財富管理手續費為主要獲利來源。",
        "macroShock": "國內民間消費力道與旅遊刷卡動能、台股震盪影響自營投資部位損益。",
        "riskFactor": "無擔保消金與信用卡呆帳提存波動、金融投資部位（FVOCI）未實現評價損益對淨值之影響。"
    },
    "2845": {
        "trait": "遠東集團旗下商業銀行，結合集團零售百貨生態圈發展消金、信用卡與法金聯貸業務。",
        "macroShock": "台灣內需消費與跨境貿易融資需求、美台利差變化影響外幣資金操作收益。",
        "riskFactor": "中小型民營銀行面臨大型金控的利差與財管通路競爭、集團關係人授信限額規範。"
    },
    "2849": {
        "trait": "聚焦利基型企業聯貸、財務顧問與高資產財富管理之中型商業銀行，私募基金股東結構具併購題材。",
        "macroShock": "聯準會利率變動影響外幣聯貸收益率、國內外企業併購與籌資市場熱度。",
        "riskFactor": "單一大型企業聯貸案違約對當期提存的衝擊較大、存款市占率小導致資金成本較高。"
    },
    "2897": {
        "trait": "台灣首家原生數位銀行，企業金融與租賃子公司（中華票券、美國華美銀行轉投資）貢獻核心獲利。",
        "macroShock": "美國聯準會利率與美國區域銀行景氣循環（透過轉投資華美銀行連動）、國內短率波動。",
        "riskFactor": "無實體分行限制大型財管客戶拓展、數位存款高利活存補貼對資金成本的壓力。"
    },
    "5876": {
        "trait": "兩岸三地（台灣、香港上海商業銀行、大陸）布局最完整之老牌民營銀行，外幣放款比重高。",
        "macroShock": "香港與中國大陸房地產及經濟景氣下行、聯準會降息影響港元與美元淨利差。",
        "riskFactor": "香港子行商用不動產授信逾放與預期信用損失（ECL）提存增加，直接拖累母行合併獲利。"
    },
    "2816": {
        "trait": "旺旺集團旗下主要產物保險公司，車險與火險市占穩固，核保利潤隨費率調升逐步回穩。",
        "macroShock": "極端氣候（颱風、豪雨、地震）引發巨災理賠、台股與債市波動影響資金運用報酬率。",
        "riskFactor": "天災再保合約續約成本上升、電動車與高價車維修通膨推升車險賠款率。"
    },
    "2832": {
        "trait": "核保紀律嚴謹之老牌產險公司，商業火險與工程險專業度高，無防疫險包袱且配息紀錄穩健。",
        "macroShock": "地震與颱風等巨災事件、國內公共工程與離岸風電保險市場費率循環。",
        "riskFactor": "大型商業火險單一巨額理賠事件對自留損失率的短期衝擊、再保市場費率硬化。"
    },
    "2850": {
        "trait": "產險業獲利績優生，車險市占居前，核保利潤率（綜合率低於90%）長期領先同業。",
        "macroShock": "國內新車銷售掛牌數與車險保費費率調整、股債市系統性波動影響投資收益。",
        "riskFactor": "第三人責任險體傷理賠金額通膨、金融消費評議與理賠訴訟治理風險。"
    },
    "2851": {
        "trait": "台灣唯一本土專業再保險公司，承接國內外產壽險分出業務，具備分散全球風險特性。",
        "macroShock": "全球與亞太區重大天災（地震、颱風、洪水）理賠、全球再保市場費率循環與匯率波動。",
        "riskFactor": "巨災累積風險集中度管理、海外再保分入業務的資訊不對稱與理賠準備金提存精準度。"
    },
    "2852": {
        "trait": "老牌產物保險公司，財務結構穩健且流動資產充裕，專注個人車險與中小企業商業險。",
        "macroShock": "極端氣候巨災損失、國內利率與股市波動影響可運用資金投資報酬。",
        "riskFactor": "業務規模較中小型產險集中於台灣本地、巨災再保自留額度受損風險。"
    },
    "5878": {
        "trait": "上櫃保險經紀人龍頭，輕資產營運模式，代理多家壽險與產險商品賺取佣金與續期服務費。",
        "macroShock": "金管會調整保單責任準備金利率或分紅保單規範、市場升息導致儲蓄型保單買氣降溫。",
        "riskFactor": "高度依賴合作保險公司佣金率政策、業務員登錄人數與招攬品質合規風險。"
    },
    "2820": {
        "trait": "台灣票券金融龍頭之一，核心業務為商業本票保證發行、票債券買賣與短率利差操作。",
        "macroShock": "台灣央行升息導致短端附買回（RP）資金成本飆升、債券殖利率彈升產生評價減損。",
        "riskFactor": "商業本票保證客戶信用違約風險、不動產開發商短票保證集中度控管。"
    },
    "2855": {
        "trait": "獨立大型綜合券商，自營操盤績效彈性高，且為統一投信大股東，受惠主動與被動ETF規模爆發。",
        "macroShock": "台股大盤多空反轉對自營部位（Prop Trading）損益的劇烈放大效應、市場成交量變化。",
        "riskFactor": "自營業務佔比高導致單月EPS波動度顯著大於純經紀型券商。"
    },
    "5864": {
        "trait": "南部起家之上櫃綜合券商，自營投資部位佔淨值比重高，獲利與台股指數表現高度連動。",
        "macroShock": "台股大盤與中小型電子股劇烈修正、利率變動影響債券與融資部位成本。",
        "riskFactor": "自營投資部位集中度風險極高，空頭市場易出現單季虧損。"
    },
    "6005": {
        "trait": "大型獨立綜合券商，經紀市占率穩居前五大，複委託、財富管理與期貨轉投資均衡發展。",
        "macroShock": "台股與美股複委託成交量波動、融資融券餘額隨股市熱度消長。",
        "riskFactor": "電子下單手續費折讓價格戰壓縮純經紀利潤率、系統資安與交易中斷合規風險。"
    },
    "6015": {
        "trait": "中小型上櫃綜合證券商，以傳統經紀業務與自營操作為主。",
        "macroShock": "台股大盤成交量萎縮、中小型股流動性緊縮。",
        "riskFactor": "缺乏大型投信或壽險金控奧援，經濟規模較小導致固定營運費用率較高。"
    },
    "6016": {
        "trait": "上櫃綜合證券商，積極發展權證造市、債券承銷與財富管理業務。",
        "macroShock": "台股波動率變化影響權證避險成本、市場成交量與利率走勢。",
        "riskFactor": "權證與衍生性商品造市避險模型誤差風險、自營部位市場波動。"
    },
    "6020": {
        "trait": "專業中型上櫃券商，股本精簡，營運聚焦經紀與自有資金穩健投資。",
        "macroShock": "台股成交量能變化與成分股股利發放季節性波動。",
        "riskFactor": "業務線較單一，受台灣本土股市交易熱度影響大。"
    },
    "6021": {
        "trait": "聚焦高資產客戶財富管理、海外債券與家族辦公室服務之特色上櫃券商。",
        "macroShock": "美債殖利率波動影響高資產客戶海外債券交易與申購意願、匯率變動。",
        "riskFactor": "高資產財管業務受全球金融市場波動與金融商品銷售適合度監理規範影響。"
    },
    "6023": {
        "trait": "台灣期貨商絕對龍頭，市占率領先，受惠期貨夜盤交易量成長與客戶保證金利息收入。",
        "macroShock": "美國聯準會降息直接減少龐大客戶保證金專戶的利息收入、全球金融市場波動率（VIX）變化。",
        "riskFactor": "保證金利息收益佔稅前獲利比重高，降息循環對獲利具直接壓抑效果。"
    },
    "6024": {
        "trait": "國內前二大期貨商，海外期貨（CME、SGX等）經紀市占高，槓桿交易商業務成長迅速。",
        "macroShock": "國際期貨市場（美股指數、原物料、外匯）波動度與成交量變化、美台利率變動。",
        "riskFactor": "海外期貨保證金利息收益受降息影響、極端行情下客戶超額損失（Overloss）追償風險。"
    },
    "6026": {
        "trait": "以IPO/SPO承銷、興櫃輔導與創投（VC）投資見長之上櫃特色券商。",
        "macroShock": "台灣資本市場IPO掛牌熱度、生技與科技新創產業估值波動。",
        "riskFactor": "創投未上市櫃持股的公允價值評價波動大，獲利具高度專案認列週期性。"
    },
    "5871": {
        "trait": "台灣與東協中小企業融資租賃龍頭，營運橫跨台灣（52%）、中國大陸（31%）與東協（17%）。",
        "macroShock": "中國大陸宏觀經濟與中小企業還款能力惡化、台灣與東協央行升息墊高資金拆借成本。",
        "riskFactor": "中國大陸地區延滯率攀升與預期信用損失（ECL）大幅提存、台灣BNPL與中古車融資監理趨嚴。"
    },
}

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

        divs = fetch_finmind("TaiwanStockDividend", code, start_date="2021-01-01", end_date=TODAY_STR)
        div_hist = sdata.setdefault("divHistory", {})
        div_hist.pop("2026", None)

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

            if not earn_year or not (2021 <= earn_year <= 2025):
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
    sixty_days_ago = int((NOW_TW - timedelta(days=60)).timestamp())
    news_by_key = {}

    for item in existing_news:
        ts = item.get("timestamp", 0)
        if ts == 0 or ts >= sixty_days_ago:
            key = item.get("title", "").strip()
            if key:
                if item.get("source") == "官方重訊":
                    item["source"] = "證交所重訊"
                news_by_key[key] = item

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

    mops_rss_urls = [
        "https://tw.stock.yahoo.com/rss?category=mops",
        f"https://news.google.com/rss/search?q={quote('(重訊 OR 重大訊息 OR 代子公司 OR 董事會決議) (富邦金 OR 國泰金 OR 凱基金 OR 玉山金 OR 元大金 OR 兆豐金 OR 中信金 OR 第一金 OR 合庫金 OR 華南金 OR 永豐金 OR 台新新光金 OR 國票金) when:60d')}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant",
        f"https://news.google.com/rss/search?q={quote('(重訊 OR 重大訊息 OR 代子公司 OR 董事會決議) (彰銀 OR 台中銀 OR 臺企銀 OR 高雄銀 OR 聯邦銀 OR 遠東銀 OR 安泰銀 OR 王道銀行 OR 上海商銀 OR 旺旺保 OR 台產 OR 新產 OR 中再保 OR 第一保 OR 台名 OR 華票 OR 統一證 OR 群益證 OR 元大期 OR 群益期 OR 中租-KY) when:60d')}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant",
    ]
    for m_url in mops_rss_urls:
        raw_xml = fetch_bytes(m_url, timeout=18)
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
                    is_tpex = any(STOCK_MAP[a["code"]]["market"] == "TPEx" for a in affected)
                    src_tag = "櫃買重訊" if is_tpex else "證交所重訊"
                    news_by_key[clean_title] = {
                        "title": clean_title,
                        "source": src_tag,
                        "published": pub_fmt,
                        "timestamp": ts,
                        "link": link,
                        "affectedStocks": affected,
                    }
            except Exception as e:
                print("MOPS RSS error:", e)
        time.sleep(0.25)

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

                    if clean_title in news_by_key and news_by_key[clean_title].get("source") in ("證交所重訊", "櫃買重訊"):
                        continue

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
        code = s["code"]
        stocks_data.setdefault(code, {"name": s["name"], "market": s["market"]})
        if code in REGION_REVENUE_MAP:
            stocks_data[code]["regionRevenue"] = REGION_REVENUE_MAP[code]
        if code in STOCK_PROFILE_MAP:
            stocks_data[code]["profile"] = STOCK_PROFILE_MAP[code]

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
