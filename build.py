"""Fetch prices, write site/data.json, update state.json, and write out/email.json (subject + html)."""
import datetime as dt
import html
import json
import os
import pathlib
import urllib.request
from zoneinfo import ZoneInfo

import yaml

ROOT = pathlib.Path(__file__).parent
STATE = ROOT / "state.json"


def side(price, below, above):
    if below is not None and price < below:
        return "below"
    if above is not None and price > above:
        return "above"
    return "inside"


def crossed(prev_side, new_side):
    """Alert only on entering 'above'/'below' from somewhere else, so one email per crossing."""
    return new_side if new_side != "inside" and new_side != prev_side else None


def from_yahoo(symbol):
    import yfinance as yf

    h = yf.Ticker(symbol).history(period="1y")["Close"].dropna()
    if len(h) < 2:
        raise ValueError("no data from Yahoo")
    last, prev = float(h.iloc[-1]), float(h.iloc[-2])
    six = h[h.index >= h.index[-1] - dt.timedelta(days=183)]
    return {
        "last_close": round(last, 2), "prev_close": prev, "as_of": str(h.index[-1].date()),
        "high_52w": round(float(h.max()), 2), "low_52w": round(float(h.min()), 2),
        "history": [[str(d.date()), round(float(v), 2)] for d, v in six.items()],
    }


def from_finnhub(symbol):
    key = os.environ.get("FINNHUB_API_KEY")
    if not key:
        raise ValueError("no Finnhub key")
    url = f"https://finnhub.io/api/v1/quote?symbol={symbol}&token={key}"
    q = json.load(urllib.request.urlopen(url, timeout=20))
    if not q.get("c"):
        raise ValueError("no data from Finnhub")
    # Price only: Finnhub's free plan has no history, so no chart / yearly range that day.
    return {"last_close": round(q["c"], 2), "prev_close": q["pc"], "as_of": str(dt.date.fromtimestamp(q["t"])),
            "high_52w": None, "low_52w": None, "history": []}


def fetch(symbol):
    errors = []
    for source in (from_yahoo, from_finnhub):
        try:
            return source(symbol)
        except Exception as e:  # any source failure falls through to the next one
            errors.append(f"{source.__name__}: {e}")
    raise RuntimeError("; ".join(errors))


def main():
    cfg = yaml.safe_load((ROOT / "config.yml").read_text())
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    tickers = []
    for t in cfg["tickers"]:
        sym, below, above = t["symbol"], t.get("below"), t.get("above")
        row = {"symbol": sym, "name": t.get("name", sym), "about": t.get("about", ""), "below": below, "above": above, "alert": None, "error": None}
        try:
            d = fetch(sym)
        except Exception as e:
            print(f"{sym}: {e}")
            row.update(error="data unavailable", history=[])
            tickers.append(row)
            continue
        prev = d.pop("prev_close")
        row.update(d, change=round(d["last_close"] - prev, 2), change_pct=round((d["last_close"] / prev - 1) * 100, 2))
        new_side = side(d["last_close"], below, above)
        row["alert"] = crossed(state.get(sym), new_side)
        state[sym] = new_side
        tickers.append(row)

    now = dt.datetime.now(dt.timezone.utc)
    site = ROOT / "site"
    (site / "data.json").write_text(json.dumps({"generated_at": now.isoformat(timespec="seconds"), "tickers": tickers}))
    STATE.write_text(json.dumps(state, indent=1) + "\n")

    alerts = [t for t in tickers if t["alert"]]
    date = now.astimezone(ZoneInfo("America/New_York")).strftime("%b %-d")
    subject = f"Daily Stock Dashboard — {date}"
    if alerts:
        subject = "ALERT: " + ", ".join(f"{t['symbol']} {t['alert']} ${t[t['alert']]:,}" for t in alerts) + " — " + subject
    (ROOT / "out").mkdir(exist_ok=True)
    (ROOT / "out" / "email.json").write_text(json.dumps({"subject": subject, "html": email_html(tickers)}))
    print(subject)


def email_html(tickers):
    url = os.environ.get("PAGES_URL", "")
    rows = []
    for t in tickers:
        if t["error"]:
            rows.append(f"<tr><td><b>{html.escape(t['name'])}</b></td><td colspan=3>⚠️ data unavailable</td></tr>")
            continue
        arrow = "▲" if t["change"] > 0 else "▼" if t["change"] < 0 else "■"
        color = "#1a7f37" if t["change"] > 0 else "#c62828" if t["change"] < 0 else "#555"
        alert = {"above": f"🔺 above ${t['above']:,}", "below": f"🔻 below ${t['below']:,}"}.get(t["alert"], "")
        rows.append(
            f"<tr><td><b>{html.escape(t['name'])}</b></td><td>${t['last_close']:,.2f}</td>"
            f"<td style='color:{color}'>{arrow} {abs(t['change_pct']):.1f}%</td><td><b>{alert}</b></td></tr>")
    return (
        "<div style='font-family:-apple-system,Segoe UI,sans-serif;font-size:15px'>"
        "<table cellpadding=6 style='border-collapse:collapse'>"
        "<tr style='color:#555;text-align:left'><th>Stock</th><th>Last close</th><th>Day</th><th>Alert</th></tr>"
        + "".join(rows) + "</table>"
        f"<p><a href='{html.escape(url)}' style='font-size:17px'>Open the full dashboard →</a></p></div>")


if __name__ == "__main__":
    main()
