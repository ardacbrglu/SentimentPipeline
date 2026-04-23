# config.py
# =========================================================================
# Tum pipeline ayarlari tek dosyada.
# .env dosyasindan API key'leri yuklenir.
# =========================================================================

import os
import re
import pathlib
from dotenv import load_dotenv

load_dotenv()

# -------------------------------------------------------------------------
# API Keys
# -------------------------------------------------------------------------
NEWSAPI_KEY  = os.getenv("NEWSAPI_KEY", "")
FINNHUB_KEY  = os.getenv("FINNHUB_API_KEY", "")

# -------------------------------------------------------------------------
# Hedef Hisseler
# ticker -> (sirket_adi, [anahtar_kelimeler])
#
# Anahtar kelimeler:
#   - Regex word boundary (\b) ile eslestirilir
#   - Kisa/genel kelimelerden kacinildi (mac, thy, prime, solar, pixel)
#   - Her keyword haberin DOGRUDAN bu sirketle ilgili oldugunu gosterir
# -------------------------------------------------------------------------
TICKERS = {
    "NVDA": {
        "name": "Nvidia",
        "keywords": [
            "nvidia", "nvda", "jensen huang", "geforce", "cuda",
            "rtx", "blackwell", "hopper", "gtc",
            "ai chip", "gpu", "h100", "h200", "b200",
        ],
    },
    "AAPL": {
        "name": "Apple Inc",
        "keywords": [
            "apple", "aapl", "iphone", "ipad", "macbook", "imac",
            "mac mini", "mac pro", "mac studio",
            "tim cook", "app store", "ios", "macos", "airpods",
        ],
    },
    "AMZN": {
        "name": "Amazon",
        "keywords": [
            "amazon", "amzn", "aws", "bezos",
            "whole foods", "alexa", "kindle", "amazon prime",
            "andy jassy",
        ],
    },
    "GOOGL": {
        "name": "Google Alphabet",
        "keywords": [
            "google", "alphabet", "googl", "youtube", "android",
            "gemini", "deepmind", "waymo", "chrome", "sundar pichai",
        ],
    },
    "THYAO": {
        "name": "Turkish Airlines",
        "keywords": [
            "turkish airlines", "thyao", "turk hava",
            "istanbul airport",
        ],
    },
    "ENPH": {
        "name": "Enphase Energy",
        "keywords": [
            "enphase", "enph", "microinverter", "iq battery",
        ],
    },
}

# -------------------------------------------------------------------------
# Haber Kalite Filtreleri
# -------------------------------------------------------------------------

# Gurultu kaynaklari — haber degil, urun firsatlari / paket yayinlari
SOURCE_BLACKLIST = {
    # Bot / paket yayinlari
    "Pypi.org", "npmjs.com", "crates.io",
    # Alisveris / firsat siteleri
    "Slickdeals.net", "Dealnews.com", "9to5Toys",
    "CNET", "PhoneArena", "GSMArena.com",
    # Diger gurultu
    "Anime News Network",
}

# Alisveris/firsat haberi tespiti icin regex pattern'ler
# Baslikta bunlardan biri varsa haber atilir
DEAL_NOISE_PATTERNS = [
    r'\$\d+\.?\d*\*?\s*\|',         # "$14.99 | Product at Amazon"
    r'\$\d+\.?\d*.*free shipping',   # "$20.19 ... free shipping"
    r'coupon code',                  # "Apply coupon code..."
    r'\bw/ S&S\b',                   # "w/ S&S + Free Shipping"
    r'\bw/ Prime\b',                 # "w/ Prime or on $35+"
    r'Buy Now at',                   # "Buy Now at Amazon"
]
DEAL_NOISE_RE = re.compile('|'.join(DEAL_NOISE_PATTERNS), re.IGNORECASE)

# Minimum metin uzunlugu (karakter)
MIN_TEXT_LENGTH = 50

# -------------------------------------------------------------------------
# Fetcher Ayarlari
# -------------------------------------------------------------------------
LOOKBACK_DAYS  = 3       # Kaynaklardan kac gunluk haber cekilsin
NEWS_MAX_ITEMS = 50      # NewsAPI: sayfa basina max haber

# -------------------------------------------------------------------------
# Scorer Ayarlari
# -------------------------------------------------------------------------
FINBERT_MODEL  = "ProsusAI/finbert"
MAX_TOKEN_LEN  = 512

# -------------------------------------------------------------------------
# Aggregator Ayarlari
# -------------------------------------------------------------------------
ALPHA        = 0.7       # Scalar score: weighted_polarity agirligi
BETA         = 0.3       # Scalar score: max_intensity agirligi
DECAY_LAMBDA = 0.1       # Temporal decay: e^(-lambda * hours)
COSINE_SIM_THRESHOLD = 0.92  # Cosine similarity esigi (dedup icin)

# -------------------------------------------------------------------------
# Dosya Yollari
# -------------------------------------------------------------------------
PROJECT_DIR = pathlib.Path(__file__).parent
DATA_DIR    = PROJECT_DIR / "data"
RAW_DIR     = DATA_DIR / "raw"
FILTERED_DIR = DATA_DIR / "filtered"
SCORED_DIR  = DATA_DIR / "scored"
DAILY_DIR   = DATA_DIR / "daily"
MAP_DIR     = DATA_DIR / "map"

for d in [RAW_DIR, FILTERED_DIR, SCORED_DIR, DAILY_DIR, MAP_DIR]:
    d.mkdir(parents=True, exist_ok=True)


# -------------------------------------------------------------------------
# Yardimci Fonksiyonlar
# -------------------------------------------------------------------------
def get_ticker_name(ticker: str) -> str:
    """Ticker'in sirket adini dondurur."""
    return TICKERS.get(ticker, {}).get("name", ticker)


def get_ticker_keywords(ticker: str) -> list[str]:
    """Ticker'in keyword listesini dondurur."""
    return TICKERS.get(ticker, {}).get("keywords", [ticker.lower()])


def is_relevant(text: str, ticker: str) -> bool:
    """
    Haber metninde ticker'a ait keyword var mi?
    Word boundary ile eslestirme yapar.
    """
    keywords   = get_ticker_keywords(ticker)
    text_lower = text.lower()
    return any(re.search(r'\b' + re.escape(kw) + r'\b', text_lower) for kw in keywords)


def is_deal_noise(title: str) -> bool:
    """Baslik bir alisveris/firsat haberi mi?"""
    return bool(DEAL_NOISE_RE.search(title))


def file_path(directory: pathlib.Path, ticker: str, date: str, suffix: str = "csv") -> pathlib.Path:
    """Standart dosya ismi olusturur: NVDA_2026-04-17.csv"""
    return directory / f"{ticker}_{date}.{suffix}"
