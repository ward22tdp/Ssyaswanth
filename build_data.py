"""
data.json తయారు చేసే స్క్రిప్ట్.
stocks.txt లోని స్టాక్స్ డేటా డౌన్‌లోడ్ చేసి ఇండికేటర్లు లెక్కిస్తుంది.
Run:  pip install yfinance pandas   ->   python build_data.py
"""
import json
import pandas as pd
import yfinance as yf

PERIOD = "2y"
BENCH = "^NSEI"
N = 120  # చార్ట్ కోసం చూపే రోజులు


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


with open("stocks.txt") as f:
    symbols = [x.strip().upper() for x in f
               if x.strip() and not x.startswith("#")]
tickers = [s + ".NS" for s in symbols]
print(len(tickers), "స్టాక్స్ డౌన్‌లోడ్ అవుతున్నాయి...")

data = yf.download(tickers, period=PERIOD, auto_adjust=True,
                   group_by="ticker", progress=False, threads=True)
bench = yf.download(BENCH, period=PERIOD, auto_adjust=True,
                    progress=False)["Close"]
if isinstance(bench, pd.DataFrame):
    bench = bench.iloc[:, 0]
bench = bench.dropna()
b_ret = bench.iloc[-1] / bench.iloc[-61] - 1

rows, last_date = [], ""
for s, t in zip(symbols, tickers):
    try:
        df = data[t].dropna()
        if len(df) < 210:
            print("  దాటవేశాం (డేటా తక్కువ):", s)
            continue
        c, v = df["Close"], df["Volume"]
        p = float(c.iloc[-1])
        e50s = c.ewm(span=50, adjust=False).mean()
        e200s = c.ewm(span=200, adjust=False).mean()
        last_date = df.index[-1].strftime("%d-%b-%Y")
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

with open("data.json", "w") as f:
    json.dump({"updated": last_date,
               "dates": [d.strftime("%d-%b-%y") for d in bench.index[-N:]],
               "rows": rows}, f)
print(len(rows), "స్టాక్స్ data.json లో సేవ్ అయ్యాయి. డేటా తేదీ:", last_date)
