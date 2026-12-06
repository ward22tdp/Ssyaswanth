"""
extra.json తయారు చేసే స్క్రిప్ట్: ఫండమెంటల్స్ (వారానికి ఒకసారి) + న్యూస్ హెడ్‌లైన్స్ (రోజూ).
data.json లోని స్టాక్స్ కోసం నడుస్తుంది, కాబట్టి build_data.py తర్వాత నడపాలి.
Run:  pip install yfinance   ->   python build_extra.py
ఇది ఫెయిల్ అయినా మిగతా డేటా మీద ప్రభావం ఉండదు.
"""
import datetime as dt
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

FUND_REFRESH_DAYS = 7     # ఫండమెంటల్స్ ఎన్ని రోజులకు ఒకసారి కొత్తగా తీసుకోవాలి
SLEEP = 0.4               # రిక్వెస్ట్‌ల మధ్య విరామం (సెకన్లు)
MAX_FAILS = 12            # వరుసగా ఇన్ని ఫెయిల్ అయితే ఆపేస్తుంది
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                         "AppleWebKit/537.36 Chrome/120 Safari/537.36"}

POS = ["surge", "surges", "jump", "jumps", "rally", "rallies", "gain", "gains",
       "soar", "soars", "rise", "rises", "beat", "beats", "record", "upgrade",
       "upgrades", "buy", "bullish", "order win", "wins order", "bags order",
       "profit rises", "profit jumps", "strong", "outperform", "breakout",
       "dividend", "expansion", "growth"]
NEG = ["fall", "falls", "plunge", "plunges", "slump", "slumps", "drop", "drops",
       "loss", "losses", "probe", "fraud", "downgrade", "downgrades", "sell",
       "bearish", "penalty", "ban", "default", "resigns", "raid", "fine",
       "misses", "weak", "cut", "cuts", "decline", "declines", "crash",
       "lawsuit", "scam", "slips", "tumbles", "concern", "warning"]
POS_RE = re.compile(r"\b(" + "|".join(map(re.escape, POS)) + r")\b")
NEG_RE = re.compile(r"\b(" + "|".join(map(re.escape, NEG)) + r")\b")


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def headline_score(title):
    t = title.lower()
    p, n = bool(POS_RE.search(t)), bool(NEG_RE.search(t))
    return 1 if p and not n else -1 if n and not p else 0


def parse_rss(xml_text, limit=8):
    items = []
    root = ET.fromstring(xml_text)
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        if not title:
            continue
        pub = (it.findtext("pubDate") or "")[5:16]
        items.append({"t": title, "u": (it.findtext("link") or "").strip(), "d": pub})
        if len(items) >= limit:
            break
    return items


def fetch_news(query):
    q = urllib.parse.quote(query + " when:7d")
    url = f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
    req = urllib.request.Request(url, headers=HEADERS)
    return parse_rss(urllib.request.urlopen(req, timeout=20).read())


def news_entry(items):
    if not items:
        return {"s": 0, "c": 0, "h": []}
    sc = [headline_score(i["t"]) for i in items]
    return {"s": round(sum(sc) / len(sc), 2), "c": len(items), "h": items[:3]}


def fetch_fund(sym):
    import yfinance as yf
    info = yf.Ticker(sym + ".NS").info or {}

    def g(key, mul=1):
        v = info.get(key)
        return None if v is None else round(float(v) * mul, 2)
    de = info.get("debtToEquity")
    mc = info.get("marketCap")
    out = {"name": info.get("shortName") or info.get("longName") or sym,
           "pe": g("trailingPE"), "pb": g("priceToBook"),
           "roe": g("returnOnEquity", 100),
           "de": None if de is None else round(float(de) / 100, 2),
           "rg": g("revenueGrowth", 100), "pm": g("profitMargins", 100),
           "mc": None if not mc else round(float(mc) / 1e7)}
    return out if any(out[k] is not None for k in ("pe", "roe", "de", "rg", "pm")) else None


def main():
    today = dt.date.today()
    syms = [r["s"] for r in load_json("data.json", {}).get("rows", [])]
    if not syms:
        print("data.json లో స్టాక్స్ లేవు")
        return
    old = load_json("extra.json", {})
    funds, fdate = old.get("f", {}), old.get("f_updated")
    stale = not fdate or (today - dt.date.fromisoformat(fdate)).days >= FUND_REFRESH_DAYS

    if stale:
        print("ఫండమెంటల్స్ అప్‌డేట్ అవుతున్నాయి...")
        fails, got = 0, 0
        for s in syms:
            try:
                d = fetch_fund(s)
                if d:
                    funds[s] = d
                    got += 1
                    fails = 0
                else:
                    fails += 1
            except Exception as e:
                fails += 1
                print("  ఫండమెంటల్స్ ఫెయిల్:", s, str(e)[:80])
            if fails >= MAX_FAILS:
                print("  వరుస ఫెయిల్స్, ఫండమెంటల్స్ ఆపేశాం (పాత డేటా ఉంచాం)")
                break
            time.sleep(SLEEP)
        print("ఫండమెంటల్స్ దొరికినవి:", got)
        if got:
            fdate = today.isoformat()

    news, fails = {}, 0
    print("న్యూస్ తీసుకుంటున్నాం...")
    for s in syms:
        q = (funds.get(s, {}).get("name") or s) + " stock"
        try:
            news[s] = news_entry(fetch_news(q))
            fails = 0
        except Exception as e:
            fails += 1
            print("  న్యూస్ ఫెయిల్:", s, str(e)[:80])
            if fails >= MAX_FAILS:
                print("  వరుస ఫెయిల్స్, న్యూస్ ఆపేశాం")
                break
        time.sleep(SLEEP)
    if not news:
        news = old.get("n", {})

    with open("extra.json", "w") as f:
        json.dump({"updated": today.isoformat(), "f_updated": fdate,
                   "f": funds, "n": news}, f, separators=(",", ":"))
    print("extra.json సేవ్ అయింది. ఫండమెంటల్స్:", len(funds), "న్యూస్:", len(news))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("build_extra ఫెయిల్ అయింది (ఇతర డేటా ప్రభావితం కాదు):", e)
