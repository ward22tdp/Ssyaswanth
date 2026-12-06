"""
data.json (స్కానర్ కోసం) మరియు history.json (బ్యాక్‌టెస్ట్ కోసం) తయారు చేసే స్క్రిప్ట్.
Nifty 200 లిస్ట్ NSE నుండి ఆటోమేటిక్‌గా తీసుకుంటుంది + stocks.txt లోని స్టాక్స్ కూడా చేరుస్తుంది.
Run:  pip install yfinance pandas   ->   python build_data.py
"""
import csv
import io
import json
import urllib.request

import pandas as pd
import yfinance as yf

PERIOD = "2y"
BENCH = "^NSEI"
N = 120                 # చార్ట్ కోసం చూపే రోజులు
HIST_DAYS = 500         # బ్యాక్‌టెస్ట్ కోసం దాచే రోజులు
USE_NIFTY200 = True     # False చేస్తే stocks.txt మాత్రమే వాడుతుంది
CHUNK = 50              # ఒకేసారి డౌన్‌లోడ్ చేసే స్టాక్స్ సంఖ్య
NIFTY200_URLS = [
    "https://nsearchives.nseindia.com/content/indices/ind_nifty200list.csv",
    "https://www.niftyindices.com/IndexConstituent/ind_nifty200list.csv",
]


def rsi(c, n=14):
    d = c.diff()
    g = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    l = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + g / l)


def atr(df, n=14):
    pc = df["Close"].shift(1)
    tr = pd.concat([df["High"] - df["Low"], (df["High"] - pc).abs(),
                    (df["Low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def norm_index(obj):
    obj = obj[~obj.index.duplicated(keep="last")].copy()
    obj.index = pd.DatetimeIndex(obj.index).tz_localize(None).normalize()
    return obj


def fetch_nifty200():
    for url in NIFTY200_URLS:
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                              "AppleWebKit/537.36 Chrome/120 Safari/537.36",
                "Accept": "text/csv,*/*"})
            txt = urllib.request.urlopen(req, timeout=30).read().decode("utf-8-sig")
            syms = []
            for row in csv.DictReader(io.StringIO(txt)):
                row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
                if row.get("Symbol"):
                    syms.append(row["Symbol"].upper())
            if len(syms) >= 100:
                print("Nifty 200 లిస్ట్ దొరికింది:", len(syms), "స్టాక్స్")
                return syms
        except Exception as e:
            print("  Nifty 200 డౌన్‌లోడ్ కాలేదు:", url, e)
    print("  Nifty 200 లిస్ట్ దొరకలేదు, stocks.txt మాత్రమే వాడుతున్నాం.")
    return []


def read_stocks_file():
    try:
        with open("stocks.txt") as f:
            return [x.strip().upper() for x in f
                    if x.strip() and not x.startswith("#")]
    except FileNotFoundError:
        return []


def download(tickers):
    frames = {}
    for i in range(0, len(tickers), CHUNK):
        chunk = tickers[i:i + CHUNK]
        print("డౌన్‌లోడ్:", i + 1, "-", i + len(chunk))
        try:
            d = yf.download(chunk, period=PERIOD, auto_adjust=True,
                            group_by="ticker", progress=False, threads=True)
        except Exception as e:
            print("  చంక్ ఫెయిల్:", e)
            continue
        for t in chunk:
            try:
                frames[t] = d if len(chunk) == 1 else d[t]
            except Exception:
                pass
    return frames


def build_rows(symbols, frames, bench):
    b_ret = bench.iloc[-1] / bench.iloc[-61] - 1
    rows = []
    for s in symbols:
        try:
            df = frames[s + ".NS"].dropna()
            if len(df) < 210:
                print("  దాటవేశాం (డేటా తక్కువ):", s)
                continue
            c, v = df["Close"], df["Volume"]
            p = float(c.iloc[-1])
            e50s = c.ewm(span=50, adjust=False).mean()
            e200s = c.ewm(span=200, adjust=False).mean()
            rows.append({
                "s": s,
                "p": round(p, 2),
                "chg": round((p / float(c.iloc[-2]) - 1) * 100, 2),
                "e50": round(float(e50s.iloc[-1]), 2),
                "e200": round(float(e200s.iloc[-1]), 2),
                "rsi": round(float(rsi(c).iloc[-1]), 1),
                "vr": round(float(v.iloc[-1] / v.iloc[-21:-1].mean()), 2),
                "tv": round(float((c * v).iloc[-20:].mean() / 1e7), 1),
                "rs": round(float((p / c.iloc[-61] - 1 - b_ret) * 100), 1),
                "atr": round(float(atr(df).iloc[-1]), 2),
                "h20": round(float(df["High"].iloc[-21:-1].max()), 2),
                "h50": round(float(df["High"].iloc[-51:-1].max()), 2),
                "l10": round(float(df["Low"].iloc[-10:].min()), 2),
                "c": [round(float(x), 2) for x in c.iloc[-N:]],
                "a": [round(float(x), 2) for x in e50s.iloc[-N:]],
                "b": [round(float(x), 2) for x in e200s.iloc[-N:]],
                "v": [int(x / 1000) for x in v.iloc[-N:]],
            })
        except Exception as e:
            print("  దాటవేశాం:", s, e)
    return rows


def build_history(symbols, frames, bench, days=HIST_DAYS):
    idx = bench.index[-days:]
    stocks = {}
    for s in symbols:
        df = frames.get(s + ".NS")
        if df is None:
            continue
        d = norm_index(df).reindex(idx)
        if d["Close"].notna().sum() < 210:
            continue

        def pr(col):
            return [None if pd.isna(x) else round(float(x), 2) for x in d[col]]
        stocks[s] = {
            "o": pr("Open"), "h": pr("High"), "l": pr("Low"), "c": pr("Close"),
            "v": [None if pd.isna(x) else int(x / 1000) for x in d["Volume"]],
        }
    return {"dates": [x.strftime("%Y-%m-%d") for x in idx],
            "b": [round(float(x), 2) for x in bench.iloc[-days:]],
            "stocks": stocks}


def main():
    symbols = (fetch_nifty200() if USE_NIFTY200 else []) + read_stocks_file()
    symbols = list(dict.fromkeys(symbols))
    print(len(symbols), "స్టాక్స్ మొత్తం")

    frames = download([s + ".NS" for s in symbols])
    bench = yf.download(BENCH, period=PERIOD, auto_adjust=True,
                        progress=False)["Close"]
    if isinstance(bench, pd.DataFrame):
        bench = bench.iloc[:, 0]
    bench = norm_index(bench.dropna())

    rows = build_rows(symbols, frames, bench)
    last_date = bench.index[-1].strftime("%d-%b-%Y")
    with open("data.json", "w") as f:
        json.dump({"updated": last_date,
                   "dates": [d.strftime("%d-%b-%y") for d in bench.index[-N:]],
                   "rows": rows}, f)
    print(len(rows), "స్టాక్స్ data.json లో సేవ్ అయ్యాయి. డేటా తేదీ:", last_date)

    hist = build_history([r["s"] for r in rows], frames, bench)
    with open("history.json", "w") as f:
        json.dump(hist, f, separators=(",", ":"))
    print(len(hist["stocks"]), "స్టాక్స్ history.json లో సేవ్ అయ్యాయి.")


if __name__ == "__main__":
    main()
