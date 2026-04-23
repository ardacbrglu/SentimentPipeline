# src/filter.py
# =========================================================================
# STEP 2: Filter & Deduplicate
#
# raw/ → filtered/
#
# Islemler:
#   1. Tarih filtresi   — sadece hedef gune ait haberleri al
#   2. Title dedup      — ayni baslikli haberleri ele
#   3. Fuzzy dedup      — benzer baslikli haberleri ele (SequenceMatcher)
#   4. Relevance check  — haberin dogrudan ticker ile ilgili oldugunu dogrula
#
# Not: Cosine similarity ile daha guclu dedup, scorer'dan sonra
#      FinBERT embedding'leri ile yapilabilir. Burada lightweight
#      yaklasim kullaniyoruz (string similarity).
# =========================================================================

import sys
import pandas as pd
from difflib import SequenceMatcher
from datetime import datetime

sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent.parent))
from config import (
    RAW_DIR, FILTERED_DIR, TICKERS,
    file_path, is_relevant, get_ticker_name,
)

# Fuzzy dedup esigi: 0 = tamamen farkli, 1 = ayni
# 0.85 = basliklar %85+ benzer ise ayni haber sayilir
FUZZY_THRESHOLD = 0.85


def filter_by_date(df: pd.DataFrame, target_date: str) -> pd.DataFrame:
    """
    Sadece hedef tarihteki haberleri filtreler.
    Hedef tarihte haber yoksa en yakin tarihi kullanir.
    """
    date_str = df["published"].dt.strftime("%Y-%m-%d")
    df_day   = df[date_str == target_date].copy()

    if df_day.empty:
        available = date_str.unique()
        if len(available) == 0:
            return df_day

        # En yakin tarihi bul
        closest = min(available, key=lambda d: abs(
            (datetime.strptime(d, "%Y-%m-%d") - datetime.strptime(target_date, "%Y-%m-%d")).days
        ))
        print(f"  [!] {target_date} tarihli haber yok")
        print(f"      En yakin tarih kullaniliyor: {closest}")
        df_day = df[date_str == closest].copy()

    return df_day.reset_index(drop=True)


def fuzzy_dedup(df: pd.DataFrame, threshold: float = FUZZY_THRESHOLD) -> pd.DataFrame:
    """
    Benzer baslikli haberleri ele.
    SequenceMatcher ile O(n^2) karsilastirma.
    Benzer cift bulunursa metni daha uzun olani kalir.
    """
    if len(df) <= 1:
        return df

    titles = df["title"].tolist()
    keep   = [True] * len(df)

    for i in range(len(titles)):
        if not keep[i]:
            continue
        for j in range(i + 1, len(titles)):
            if not keep[j]:
                continue
            ratio = SequenceMatcher(None, titles[i].lower(), titles[j].lower()).ratio()
            if ratio >= threshold:
                # Metni daha uzun olani koru
                if len(df.iloc[i]["text"]) >= len(df.iloc[j]["text"]):
                    keep[j] = False
                else:
                    keep[i] = False
                    break

    filtered = df[keep].reset_index(drop=True)
    removed  = len(df) - len(filtered)

    if removed > 0:
        print(f"  [FUZZY] {removed} benzer haber elendi "
              f"(esik: {threshold})")

    return filtered


def verify_relevance(df: pd.DataFrame, ticker: str) -> pd.DataFrame:
    """
    Her haberin dogrudan ticker ile ilgili oldugunu dogrula.
    config.is_relevant ile keyword + word boundary eslesme.
    """
    mask     = df["text"].apply(lambda t: is_relevant(str(t), ticker))
    removed  = (~mask).sum()

    if removed > 0:
        print(f"  [REL]   {removed} alakasiz haber elendi")

    return df[mask].reset_index(drop=True)


def run_filter(ticker: str, target_date: str) -> pd.DataFrame:
    """
    raw/ dosyasini okur, filtreler, filtered/ dizinine yazar.

    Pipeline:
        raw CSV → tarih filtresi → title dedup → fuzzy dedup → relevance → filtered CSV
    """
    company  = get_ticker_name(ticker)
    raw_path = file_path(RAW_DIR, ticker, target_date)

    print(f"\n{'='*60}")
    print(f"  STEP 2: FILTER — {ticker} ({company}) — {target_date}")
    print(f"{'='*60}")

    if not raw_path.exists():
        print(f"  [✗] Raw dosya bulunamadi: {raw_path.name}")
        print(f"      Once Step 1 (fetcher) calistirilmali.")
        return pd.DataFrame()

    # Raw yukle
    df = pd.read_csv(raw_path)
    df["published"] = pd.to_datetime(df["published"], utc=True, errors="coerce")
    df = df.dropna(subset=["published"])
    n_raw = len(df)
    print(f"  Raw: {n_raw} haber yuklendi")

    # 1. Tarih filtresi
    df = filter_by_date(df, target_date)
    n_after_date = len(df)
    print(f"  Tarih filtresi: {n_raw} → {n_after_date} ({target_date})")

    if df.empty:
        print(f"  [✗] Filtreleme sonrasi haber kalmadi!")
        return df

    # 2. Title dedup (tam eslesme)
    n_before = len(df)
    df = df.drop_duplicates(subset="title").reset_index(drop=True)
    n_title_dedup = n_before - len(df)
    if n_title_dedup > 0:
        print(f"  [DEDUP] {n_title_dedup} ayni baslikli haber elendi")

    # 3. Fuzzy dedup (benzer basliklar)
    df = fuzzy_dedup(df)

    # 4. Relevance check
    df = verify_relevance(df, ticker)

    # Sonuc
    n_final = len(df)
    print(f"  {'─'*54}")
    print(f"  [✓] {n_final} haber filtrelendi "
          f"(raw: {n_raw}, tarih: {n_after_date}, final: {n_final})")

    # Kaydet
    if not df.empty:
        out_path = file_path(FILTERED_DIR, ticker, target_date)
        df.to_csv(out_path, index=False)
        print(f"  [✓] Kaydedildi: {out_path.name}")

    return df


# =========================================================================
# CLI
# =========================================================================

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Step 2: Filter news")
    parser.add_argument("ticker", help="Hisse kodu")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"),
                        help="Hedef tarih (YYYY-MM-DD)")
    args = parser.parse_args()

    ticker = args.ticker.upper()
    if ticker not in TICKERS:
        print(f"[!] Bilinmeyen ticker: {ticker}")
        sys.exit(1)

    df = run_filter(ticker, args.date)
    if not df.empty:
        print(f"\n  Filtrelenmis haberler ({len(df)}):")
        for _, row in df.iterrows():
            print(f"    [{row['source']:<12}] {row['title'][:60]}")
