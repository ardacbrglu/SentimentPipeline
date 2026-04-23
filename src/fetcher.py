# src/fetcher.py
# =========================================================================
# STEP 1: Raw News Collection
#
# Birden fazla kaynaktan haber toplar ve raw/ dizinine kaydeder.
# Her kaynak ayri bir fonksiyon, standart format:
#   ticker, title, text, published, source, url
#
# Bu adimda SADECE toplama yapilir.
# Filtreleme, dedup, relevance check → Step 2 (filter.py)
# =========================================================================

import re
import sys
import feedparser
import yfinance as yf
import finnhub
import pandas as pd
from newsapi import NewsApiClient
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent.parent))
from config import (
    NEWSAPI_KEY, FINNHUB_KEY, LOOKBACK_DAYS, NEWS_MAX_ITEMS,
    SOURCE_BLACKLIST, DEAL_NOISE_RE, MIN_TEXT_LENGTH,
    TICKERS, RAW_DIR, file_path, get_ticker_name,
    is_relevant, is_deal_noise,
)


# =========================================================================
# KAYNAKLAR
# =========================================================================

def fetch_yfinance(ticker: str) -> list[dict]:
    """yfinance uzerinden ticker haberleri."""
    try:
        stock = yf.Ticker(ticker)
        raw_news = stock.news or []
    except Exception:
        raw_news = []

    if not raw_news:
        print(f"  [·] yfinance         →   0 haber")
        return []

    articles = []
    for item in raw_news:
        if not isinstance(item, dict):
            continue
        title = item.get("title", "")
        ts    = item.get("providerPublishTime", 0)
        url   = item.get("link", "")

        # yfinance v2 format
        if not title and "content" in item:
            c     = item.get("content", {})
            title = c.get("title", "")
            url   = c.get("canonicalUrl", {}).get("url", "")
            ts    = 0

        title = str(title).strip()
        if not title:
            continue

        pub = (datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
               if ts else datetime.now(tz=timezone.utc).isoformat())

        articles.append({
            "ticker"   : ticker,
            "title"    : title,
            "text"     : title,
            "published": pub,
            "source"   : "yfinance",
            "url"      : url,
        })

    print(f"  [✓] yfinance         → {len(articles):3d} haber")
    return articles


def fetch_yahoo_rss(ticker: str) -> list[dict]:
    """Yahoo Finance RSS feed uzerinden ticker haberleri."""
    url = (f"https://feeds.finance.yahoo.com/rss/2.0/headline"
           f"?s={ticker}&region=US&lang=en-US")
    try:
        feed     = feedparser.parse(url)
        articles = []

        for entry in feed.entries:
            title   = entry.get("title", "").strip()
            summary = entry.get("summary", "").strip()
            pub_str = entry.get("published", "")

            if not title:
                continue

            text = f"{title} {summary}".strip()

            try:
                from email.utils import parsedate_to_datetime
                pub = parsedate_to_datetime(pub_str).isoformat()
            except Exception:
                pub = datetime.now(tz=timezone.utc).isoformat()

            articles.append({
                "ticker"   : ticker,
                "title"    : title,
                "text"     : text,
                "published": pub,
                "source"   : "yahoo_rss",
                "url"      : entry.get("link", ""),
            })

        print(f"  [✓] Yahoo RSS        → {len(articles):3d} haber")
        return articles

    except Exception as e:
        print(f"  [✗] Yahoo RSS hata   → {e}")
        return []


def fetch_newsapi(ticker: str, company: str, days: int = LOOKBACK_DAYS) -> list[dict]:
    """NewsAPI uzerinden sirket adiyla arama."""
    if not NEWSAPI_KEY:
        print("  [·] NewsAPI key yok, atlaniyor")
        return []

    try:
        client    = NewsApiClient(api_key=NEWSAPI_KEY)
        from_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

        response = client.get_everything(
            q          = company,
            from_param = from_date,
            language   = "en",
            sort_by    = "publishedAt",
            page_size  = NEWS_MAX_ITEMS,
        )

        articles = []
        for a in response.get("articles", []):
            title   = (a.get("title") or "").strip()
            desc    = (a.get("description") or "").strip()
            content = (a.get("content") or "").strip()

            if not title or title == "[Removed]":
                continue

            text = " ".join(filter(None, [title, desc, content]))

            articles.append({
                "ticker"   : ticker,
                "title"    : title,
                "text"     : text,
                "published": a.get("publishedAt", datetime.now().isoformat()),
                "source"   : a.get("source", {}).get("name", "NewsAPI"),
                "url"      : a.get("url", ""),
            })

        print(f"  [✓] NewsAPI          → {len(articles):3d} haber")
        return articles

    except Exception as e:
        print(f"  [✗] NewsAPI hata     → {e}")
        return []


def fetch_finnhub(ticker: str, days: int = LOOKBACK_DAYS) -> list[dict]:
    """Finnhub company news API."""
    if not FINNHUB_KEY:
        print("  [·] Finnhub key yok, atlaniyor")
        return []

    try:
        client    = finnhub.Client(api_key=FINNHUB_KEY)
        date_to   = datetime.now().strftime("%Y-%m-%d")
        date_from = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

        news = client.company_news(ticker, _from=date_from, to=date_to)

        if not news:
            print(f"  [·] Finnhub          →   0 haber")
            return []

        articles = []
        for item in news:
            headline = (item.get("headline") or "").strip()
            summary  = (item.get("summary") or "").strip()
            ts       = item.get("datetime", 0)

            if not headline:
                continue

            text = f"{headline} {summary}".strip()
            pub  = (datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
                    if ts else datetime.now(tz=timezone.utc).isoformat())

            articles.append({
                "ticker"   : ticker,
                "title"    : headline,
                "text"     : text,
                "published": pub,
                "source"   : item.get("source", "finnhub"),
                "url"      : item.get("url", ""),
            })

        print(f"  [✓] Finnhub          → {len(articles):3d} haber")
        return articles

    except Exception as e:
        print(f"  [✗] Finnhub hata     → {e}")
        return []


# =========================================================================
# ANA FONKSIYON
# =========================================================================

def collect_raw(ticker: str, target_date: str) -> pd.DataFrame:
    """
    Tum kaynaklardan haber toplar.
    Temel temizlik yapar (blacklist, deal noise, min uzunluk, dedup).
    Tarih filtrelemesi YAPMAZ — tum haberleri toplar.

    Args:
        ticker:      "NVDA", "AAPL" vb.
        target_date: "2026-04-17" — dosya isimlendirme icin

    Returns:
        DataFrame: ticker, title, text, published, source, url
    """
    company = get_ticker_name(ticker)
    print(f"\n{'='*60}")
    print(f"  STEP 1: RAW NEWS — {ticker} ({company})")
    print(f"{'='*60}")

    # Tum kaynaklardan topla
    all_articles = (
        fetch_yfinance(ticker)
        + fetch_yahoo_rss(ticker)
        + fetch_newsapi(ticker, company)
        + fetch_finnhub(ticker)
    )

    if not all_articles:
        print("  [✗] Hic haber bulunamadi!")
        return pd.DataFrame(columns=["ticker","title","text","published","source","url"])

    df     = pd.DataFrame(all_articles)
    n_total = len(df)

    # --- Kaynak blacklist ---
    if SOURCE_BLACKLIST:
        mask    = df["source"].isin(SOURCE_BLACKLIST)
        n_noise = mask.sum()
        if n_noise > 0:
            df = df[~mask]
            print(f"  [NOISE] {n_noise} gurultu kaynagi elendi")

    # --- Deal noise pattern ---
    deal_mask = df["title"].apply(is_deal_noise)
    n_deals   = deal_mask.sum()
    if n_deals > 0:
        df = df[~deal_mask]
        print(f"  [DEAL]  {n_deals} alisveris haberi elendi")

    # --- Keyword relevance (ilk filtre) ---
    rel_mask  = df["text"].apply(lambda t: is_relevant(t, ticker))
    n_irrelevant = (~rel_mask).sum()
    if n_irrelevant > 0:
        df = df[rel_mask]
        print(f"  [REL]   {n_irrelevant} alakasiz haber elendi")

    # --- Temel temizlik ---
    df = df.drop_duplicates(subset="title")
    df = df[df["text"].str.len() > MIN_TEXT_LENGTH]
    df["published"] = pd.to_datetime(df["published"], utc=True, errors="coerce")
    df = df.dropna(subset=["published"])
    df = df.sort_values("published", ascending=False).reset_index(drop=True)

    n_final = len(df)
    print(f"  {'─'*54}")
    print(f"  [✓] {n_final} haber toplandi (baslangic: {n_total}, "
          f"elenen: {n_total - n_final})")

    # --- Kaydet ---
    out_path = file_path(RAW_DIR, ticker, target_date)
    df.to_csv(out_path, index=False)
    print(f"  [✓] Kaydedildi: {out_path.name}")

    return df


# =========================================================================
# CLI
# =========================================================================

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Step 1: Collect raw news")
    parser.add_argument("ticker", help="Hisse kodu (NVDA, AAPL, AMZN, ...)")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"),
                        help="Hedef tarih (YYYY-MM-DD), default: bugun")
    args = parser.parse_args()

    ticker = args.ticker.upper()
    if ticker not in TICKERS:
        print(f"[!] Bilinmeyen ticker: {ticker}")
        print(f"    Mevcut: {', '.join(TICKERS.keys())}")
        sys.exit(1)

    df = collect_raw(ticker, args.date)
    if not df.empty:
        print(f"\n  Ilk 5 haber:")
        for _, row in df.head(5).iterrows():
            print(f"    [{row['source']:<12}] {row['title'][:60]}")
