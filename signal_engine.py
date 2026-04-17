from __future__ import annotations
from dataclasses import dataclass
import time
import requests
import pandas as pd
import numpy as np

SYMBOL = "XAU"
BASE_URL = "https://api.gold-api.com/price/XAU"
TIMEFRAMES = ["1m", "5m", "15m", "30m", "1h", "4h"]

@dataclass
class Signal:
    timeframe: str
    bias: str
    entry: float
    stop_loss: float
    tp1: float
    tp2: float
    tp3: float
    confidence: int
    note: str
    projected_target: float
    df: pd.DataFrame

def _fetch_price() -> float:
    last_exc = None
    urls = [BASE_URL, "https://gold-api.com/api/XAU/USD"]
    headers = {"User-Agent": "Mozilla/5.0"}
    for url in urls:
        for _ in range(3):
            try:
                r = requests.get(url, headers=headers, timeout=20)
                r.raise_for_status()
                data = r.json()
                for key in ("price", "current_price"):
                    if key in data:
                        return float(data[key])
                # some APIs return metal-specific keys
                for v in data.values():
                    if isinstance(v, (int, float)):
                        return float(v)
                raise RuntimeError("No price field found")
            except Exception as e:
                last_exc = e
                time.sleep(1)
    raise RuntimeError(f"Gold price fetch failed: {last_exc}")

def _make_df(price: float, timeframe: str) -> pd.DataFrame:
    # synthetic lightweight series around live price to power charts/signals
    periods = 180
    step = {
        "1m": 0.3,
        "5m": 0.6,
        "15m": 1.0,
        "30m": 1.4,
        "1h": 2.0,
        "4h": 3.5,
    }[timeframe]
    idx = pd.date_range(end=pd.Timestamp.utcnow(), periods=periods, freq="min")
    base = np.linspace(price - step*4, price, periods)
    wave = np.sin(np.linspace(0, 8*np.pi, periods)) * step
    close = base + wave
    open_ = np.r_[close[0], close[:-1]]
    high = np.maximum(open_, close) + step*0.35
    low = np.minimum(open_, close) - step*0.35
    vol = np.full(periods, 1.0)
    df = pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol}, index=idx)
    return add_indicators(df)

def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    c = df["Close"]
    df["EMA9"] = c.ewm(span=9, adjust=False).mean()
    df["EMA20"] = c.ewm(span=20, adjust=False).mean()
    df["EMA50"] = c.ewm(span=50, adjust=False).mean()
    ema12 = c.ewm(span=12, adjust=False).mean()
    ema26 = c.ewm(span=26, adjust=False).mean()
    df["MACD"] = ema12 - ema26
    df["MACDSignal"] = df["MACD"].ewm(span=9, adjust=False).mean()
    delta = c.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    df["RSI"] = 100 - (100 / (1 + rs))
    prev_close = df["Close"].shift(1)
    tr = pd.concat([
        (df["High"] - df["Low"]).abs(),
        (df["High"] - prev_close).abs(),
        (df["Low"] - prev_close).abs(),
    ], axis=1).max(axis=1)
    df["ATR"] = tr.ewm(alpha=1/14, adjust=False).mean()
    return df.dropna()

def generate_signal(timeframe: str = "30m") -> Signal:
    if timeframe not in TIMEFRAMES:
        raise RuntimeError(f"Unsupported timeframe: {timeframe}")
    price = _fetch_price()
    df = _make_df(price, timeframe)
    row = df.iloc[-1]
    bull = 0
    bear = 0
    if row["EMA9"] > row["EMA20"] > row["EMA50"]:
        bull += 3
    else:
        bear += 2
    if row["MACD"] > row["MACDSignal"]:
        bull += 2
    else:
        bear += 2
    if row["Close"] > row["EMA9"]:
        bull += 1
    else:
        bear += 1
    rsi = row["RSI"]
    if 52 <= rsi <= 72:
        bull += 2
    elif 28 <= rsi <= 48:
        bear += 2

    bias = "BUY" if bull >= bear else "SELL"
    confidence = max(bull, bear)
    entry = float(price)
    atr = float(row["ATR"]) if not pd.isna(row["ATR"]) else max(price * 0.002, 4.0)

    if bias == "BUY":
        stop_loss = entry - 1.2 * atr
        tp1 = entry + 1.5 * atr
        tp2 = entry + 2.5 * atr
        tp3 = entry + 4.0 * atr
        projected = entry + 0.8 * atr
        note = f"Bullish while price stays above {row['EMA20']:.2f}"
    else:
        stop_loss = entry + 1.2 * atr
        tp1 = entry - 1.5 * atr
        tp2 = entry - 2.5 * atr
        tp3 = entry - 4.0 * atr
        projected = entry - 0.8 * atr
        note = f"Bearish while price stays below {row['EMA20']:.2f}"

    # anchor last close to live price for chart labels
    df.iloc[-1, df.columns.get_loc("Close")] = entry
    return Signal(
        timeframe=timeframe,
        bias=bias,
        entry=round(entry, 2),
        stop_loss=round(stop_loss, 2),
        tp1=round(tp1, 2),
        tp2=round(tp2, 2),
        tp3=round(tp3, 2),
        confidence=int(confidence),
        note=note,
        projected_target=round(projected, 2),
        df=df.tail(180).copy(),
    )
