# run.py
# =========================================================================
# Full Pipeline Orchestrator
#
# Kullanim:
#   python run.py NVDA --date 2026-04-17           # Tek gun
#   python run.py NVDA --date 2026-04-17 --step 1  # Sadece fetch
#   python run.py NVDA --date 2026-04-17 --step 2  # Sadece filter
#   python run.py NVDA --range 2026-04-14 2026-04-17  # Tarih araligi
#
# Her step birbirinden bagimsiz calisabilir.
# Onceki step'in ciktisi sonraki step'in girdisidir.
# =========================================================================

import argparse
import warnings
from datetime import datetime, timedelta

from config import TICKERS
from src.fetcher import collect_raw
from src.filter import run_filter
from src.scorer import run_scorer, SentimentScorer
from src.aggregator import run_aggregator
from src.mapper import run_mapper

warnings.filterwarnings("ignore")


def run_full_pipeline(ticker: str, target_date: str, scorer=None,
                      start_step: int = 1, end_step: int = 5):
    """
    Tam pipeline'i calistirir.

    Steps:
        1. fetch     — raw haber toplama
        2. filter    — dedup + relevance
        3. score     — FinBERT sentiment
        4. aggregate — gunluk skor
        5. map       — sentiment + fiyat eslestirme
    """
    print(f"\n{'#'*60}")
    print(f"  PIPELINE: {ticker} — {target_date}")
    print(f"  Steps: {start_step} → {end_step}")
    print(f"{'#'*60}")

    # Step 1: Fetch
    if start_step <= 1 <= end_step:
        df_raw = collect_raw(ticker, target_date)
        if df_raw.empty:
            print("\n  [✗] Pipeline durdu: haber yok")
            return

    # Step 2: Filter
    if start_step <= 2 <= end_step:
        df_filtered = run_filter(ticker, target_date)
        if df_filtered.empty:
            print("\n  [✗] Pipeline durdu: filtreleme sonrasi haber yok")
            return

    # Step 3: Score
    if start_step <= 3 <= end_step:
        df_scored = run_scorer(ticker, target_date, scorer=scorer)
        if df_scored.empty:
            print("\n  [✗] Pipeline durdu: skorlama basarisiz")
            return

    # Step 4: Aggregate
    if start_step <= 4 <= end_step:
        daily = run_aggregator(ticker, target_date)
        if not daily:
            print("\n  [✗] Pipeline durdu: aggregation basarisiz")
            return

    # Step 5: Map
    if start_step <= 5 <= end_step:
        mapping = run_mapper(ticker, target_date)

    print(f"\n{'#'*60}")
    print(f"  PIPELINE TAMAMLANDI: {ticker} — {target_date}")
    print(f"{'#'*60}\n")


def run_date_range(ticker: str, start_date: str, end_date: str):
    """Tarih araligi icin pipeline calistirir."""
    start = datetime.strptime(start_date, "%Y-%m-%d")
    end   = datetime.strptime(end_date, "%Y-%m-%d")

    # FinBERT'i bir kere yukle, tum gunlerde paylas
    scorer = SentimentScorer()

    current = start
    while current <= end:
        date_str = current.strftime("%Y-%m-%d")
        run_full_pipeline(ticker, date_str, scorer=scorer)
        current += timedelta(days=1)

    print(f"\n  Tarih araligi tamamlandi: {start_date} → {end_date}")


# =========================================================================
# CLI
# =========================================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Sentiment Analysis Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ornekler:
  python run.py NVDA                                  # Bugun, tam pipeline
  python run.py NVDA --date 2026-04-17                # Belirli gun
  python run.py NVDA --date 2026-04-17 --step 1       # Sadece fetch
  python run.py NVDA --range 2026-04-14 2026-04-17    # Tarih araligi
        """)
    parser.add_argument("ticker", help="Hisse kodu (NVDA, AAPL, AMZN, ...)")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"),
                        help="Hedef tarih (YYYY-MM-DD)")
    parser.add_argument("--step", type=int, default=None,
                        help="Sadece belirli bir step calistir (1-5)")
    parser.add_argument("--range", nargs=2, metavar=("START", "END"),
                        help="Tarih araligi (YYYY-MM-DD YYYY-MM-DD)")

    args = parser.parse_args()
    ticker = args.ticker.upper()

    if ticker not in TICKERS:
        print(f"[!] Bilinmeyen ticker: {ticker}")
        print(f"    Mevcut: {', '.join(TICKERS.keys())}")
        exit(1)

    if args.range:
        run_date_range(ticker, args.range[0], args.range[1])
    elif args.step:
        run_full_pipeline(ticker, args.date,
                          start_step=args.step, end_step=args.step)
    else:
        run_full_pipeline(ticker, args.date)
