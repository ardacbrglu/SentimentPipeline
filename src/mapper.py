# src/mapper.py
# =========================================================================
# STEP 5: Sentiment–Price Mapping
#
# daily/ → map/
#
# Gunluk sentiment skorunu o gunun hisse acilis fiyatiyla esler.
# Sonuc: {TICKER}_daily_map.csv dosyasina yeni satir eklenir.
#
# Cikti formati:
#   date, score, direction, open_price, close_price,
#   daily_return, n_articles, weighted_polarity, volatility
#
# Amac:
#   Bu CSV'yi gun gun biriktireceksin.
#   1 aylik veri toplandiktan sonra sentiment-price korelasyonu
#   analiz edilebilir.
# =========================================================================

import sys
import json
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta

sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent.parent))
from config import (
    DAILY_DIR, MAP_DIR, TICKERS,
    file_path, get_ticker_name,
)

# Map CSV sutunlari
MAP_COLUMNS = [
    "date", "ticker", "score", "direction",
    "open_price", "close_price", "daily_return_pct",
    "n_articles", "weighted_polarity", "max_intensity",
    "volatility", "net_pos_ratio", "avg_confidence",
    "n_positive", "n_negative", "n_neutral",
]


def fetch_stock_price(ticker: str, date: str) -> dict:
    """
    Belirtilen tarih icin hisse acilis ve kapanis fiyatini cekar.
    yfinance kullanir.
    """
    try:
        stock = yf.Ticker(ticker)
        # Bir gun sonrasina kadar veri cek
        dt     = datetime.strptime(date, "%Y-%m-%d")
        start  = dt.strftime("%Y-%m-%d")
        end    = (dt + timedelta(days=5)).strftime("%Y-%m-%d")

        hist = stock.history(start=start, end=end)

        if hist.empty:
            print(f"  [!] {date} icin fiyat verisi bulunamadi")
            return {"open_price": None, "close_price": None, "daily_return_pct": None}

        # Ilk islem gunu (tatil/hafta sonu olabilir)
        row        = hist.iloc[0]
        open_price = round(float(row["Open"]), 2)
        close_price = round(float(row["Close"]), 2)
        daily_ret  = round((close_price - open_price) / open_price * 100, 4) if open_price else None

        actual_date = hist.index[0].strftime("%Y-%m-%d")
        if actual_date != date:
            print(f"  [!] {date} piyasa kapali, {actual_date} kullanildi")

        return {
            "open_price"       : open_price,
            "close_price"      : close_price,
            "daily_return_pct" : daily_ret,
        }

    except Exception as e:
        print(f"  [✗] Fiyat cekilemedi: {e}")
        return {"open_price": None, "close_price": None, "daily_return_pct": None}


def run_mapper(ticker: str, target_date: str) -> dict:
    """
    daily/ JSON'u okur, fiyat verisi ile birlestirir,
    map/{TICKER}_daily_map.csv dosyasina satir ekler.
    """
    company    = get_ticker_name(ticker)
    daily_path = file_path(DAILY_DIR, ticker, target_date, suffix="json")

    print(f"\n{'='*60}")
    print(f"  STEP 5: MAP — {ticker} ({company}) — {target_date}")
    print(f"{'='*60}")

    if not daily_path.exists():
        print(f"  [✗] Daily dosya bulunamadi: {daily_path.name}")
        return {}

    # Daily score yukle
    with open(daily_path, "r") as f:
        daily = json.load(f)

    print(f"  Score: {daily['score']:+.4f} ({daily['direction']})")

    # Fiyat cek
    prices = fetch_stock_price(ticker, target_date)
    print(f"  Open: ${prices['open_price']}  Close: ${prices['close_price']}  "
          f"Return: {prices['daily_return_pct']}%"
          if prices["open_price"] else "  Fiyat verisi yok")

    # Satir olustur
    row = {
        "date"              : target_date,
        "ticker"            : ticker,
        "score"             : daily["score"],
        "direction"         : daily["direction"],
        "open_price"        : prices["open_price"],
        "close_price"       : prices["close_price"],
        "daily_return_pct"  : prices["daily_return_pct"],
        "n_articles"        : daily["n_articles"],
        "weighted_polarity" : daily["weighted_polarity"],
        "max_intensity"     : daily["max_intensity"],
        "volatility"        : daily["volatility"],
        "net_pos_ratio"     : daily["net_pos_ratio"],
        "avg_confidence"    : daily["avg_confidence"],
        "n_positive"        : daily["n_positive"],
        "n_negative"        : daily["n_negative"],
        "n_neutral"         : daily["n_neutral"],
    }

    # Map CSV'ye ekle (append mode)
    map_path = MAP_DIR / f"{ticker}_daily_map.csv"

    if map_path.exists():
        existing = pd.read_csv(map_path)
        # Ayni tarih varsa guncelle
        existing = existing[existing["date"] != target_date]
        updated  = pd.concat([existing, pd.DataFrame([row])], ignore_index=True)
    else:
        updated = pd.DataFrame([row])

    updated = updated.sort_values("date").reset_index(drop=True)
    updated.to_csv(map_path, index=False, columns=MAP_COLUMNS)

    n_days = len(updated)
    print(f"  [✓] Map guncellendi: {map_path.name} ({n_days} gun)")

    return row


# =========================================================================
# CLI
# =========================================================================

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Step 5: Map sentiment to price")
    parser.add_argument("ticker", help="Hisse kodu")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    args = parser.parse_args()

    ticker = args.ticker.upper()
    if ticker not in TICKERS:
        print(f"[!] Bilinmeyen ticker: {ticker}")
        sys.exit(1)

    run_mapper(ticker, args.date)
