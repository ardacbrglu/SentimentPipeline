# src/aggregator.py
# =========================================================================
# STEP 4: Daily Sentiment Aggregation
#
# scored/ → daily/
#
# Scored haberleri alir, o gun icin tek bir sentiment skoru uretir.
#
# Metrikler:
#   score          — Ana skor: α * weighted_polarity + β * max_intensity
#   weighted_pol   — Confidence-weighted polarity ortalamasi
#   max_intensity  — En guclu haberin polarity * confidence (isaret korunur)
#   volatility     — Polarity standart sapmasi (haberler arasi uyumsuzluk)
#   net_pos_ratio  — (n_pos - n_neg) / n_total
#   n_articles     — Skorlanan haber sayisi
#   avg_confidence — Ortalama model guveni
# =========================================================================

import sys
import json
import numpy as np
import pandas as pd
from datetime import datetime

sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent.parent))
from config import (
    ALPHA, BETA,
    SCORED_DIR, DAILY_DIR, TICKERS,
    file_path, get_ticker_name,
)


def aggregate_scores(df: pd.DataFrame) -> dict:
    """
    Scored DataFrame'den gunluk sentiment metrikleri hesaplar.

    Returns:
        score, weighted_polarity, max_intensity, volatility,
        net_pos_ratio, n_articles, avg_confidence,
        n_positive, n_negative, n_neutral
    """
    if df.empty:
        return {
            "score"             : 0.0,
            "weighted_polarity" : 0.0,
            "max_intensity"     : 0.0,
            "volatility"        : 0.0,
            "net_pos_ratio"     : 0.0,
            "n_articles"        : 0,
            "avg_confidence"    : 0.0,
            "n_positive"        : 0,
            "n_negative"        : 0,
            "n_neutral"         : 0,
        }

    pol  = df["polarity"].values
    conf = df["confidence"].values

    # Weighted polarity (confidence-weighted)
    total_conf = conf.sum() or 1e-9
    w_norm     = conf / total_conf
    weighted_polarity = float(np.dot(pol, w_norm))

    # Max intensity signal (isaret korunur)
    intensity = np.abs(pol) * conf
    max_idx   = int(np.argmax(intensity))
    max_intensity = float(pol[max_idx] * conf[max_idx])

    # Volatility
    volatility = float(np.std(pol)) if len(pol) > 1 else 0.0

    # Net positive ratio
    labels  = df["label"].values
    n_pos   = int(np.sum(labels == "positive"))
    n_neg   = int(np.sum(labels == "negative"))
    n_neu   = int(np.sum(labels == "neutral"))
    n_total = len(labels)
    net_pos = (n_pos - n_neg) / n_total if n_total > 0 else 0.0

    # Final scalar score
    score = float(np.clip(ALPHA * weighted_polarity + BETA * max_intensity, -1.0, 1.0))

    return {
        "score"             : round(score, 4),
        "weighted_polarity" : round(weighted_polarity, 4),
        "max_intensity"     : round(max_intensity, 4),
        "volatility"        : round(volatility, 4),
        "net_pos_ratio"     : round(net_pos, 4),
        "n_articles"        : n_total,
        "avg_confidence"    : round(float(conf.mean()), 4),
        "n_positive"        : n_pos,
        "n_negative"        : n_neg,
        "n_neutral"         : n_neu,
    }


def run_aggregator(ticker: str, target_date: str) -> dict:
    """
    scored/ dosyasini okur, daily/ dizinine JSON olarak yazar.
    """
    company    = get_ticker_name(ticker)
    scored_path = file_path(SCORED_DIR, ticker, target_date)

    print(f"\n{'='*60}")
    print(f"  STEP 4: AGGREGATE — {ticker} ({company}) — {target_date}")
    print(f"{'='*60}")

    if not scored_path.exists():
        print(f"  [✗] Scored dosya bulunamadi: {scored_path.name}")
        return {}

    df = pd.read_csv(scored_path)
    print(f"  {len(df)} skorlu haber yuklendi")

    # Aggregate
    result = aggregate_scores(df)
    result["ticker"] = ticker
    result["date"]   = target_date

    # Yon belirle
    s = result["score"]
    if s > 0.15:
        result["direction"] = "POSITIVE"
    elif s < -0.15:
        result["direction"] = "NEGATIVE"
    else:
        result["direction"] = "NEUTRAL"

    # Kaydet
    out_path = file_path(DAILY_DIR, ticker, target_date, suffix="json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(f"  [✓] Kaydedildi: {out_path.name}")

    # Ozet
    print(f"  [✓] Score: {result['score']:+.4f}  ({result['direction']})")
    print(f"      w.pol: {result['weighted_polarity']:+.4f}  "
          f"max.int: {result['max_intensity']:+.4f}  "
          f"vol: {result['volatility']:.4f}")
    print(f"      +{result['n_positive']} / -{result['n_negative']} / ~{result['n_neutral']}  "
          f"(avg_conf: {result['avg_confidence']:.3f})")

    return result


# =========================================================================
# CLI
# =========================================================================

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Step 4: Aggregate daily score")
    parser.add_argument("ticker", help="Hisse kodu")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    args = parser.parse_args()

    ticker = args.ticker.upper()
    if ticker not in TICKERS:
        print(f"[!] Bilinmeyen ticker: {ticker}")
        sys.exit(1)

    run_aggregator(ticker, args.date)
