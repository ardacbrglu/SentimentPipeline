# Financial Sentiment Pipeline

Hisse senedi haberlerinden sentiment skoru cikaran ve hisse fiyatiyla eslestiren modular pipeline.

## Amac

Belirli bir hisse icin (ornegin NVDA) secilen tarihteki haberleri topla, filtrele, skorla ve gunluk bir sentiment degeri uret. Bu degeri o gunun acilis fiyatiyla eslestir. Gun gun biriktirilen bu veri uzerinden sentiment-fiyat korelasyonu analiz et.

## Pipeline Adimlari

```
Step 1: FETCH     →  data/raw/NVDA_2026-04-17.csv
Step 2: FILTER    →  data/filtered/NVDA_2026-04-17.csv
Step 3: SCORE     →  data/scored/NVDA_2026-04-17.csv
Step 4: AGGREGATE →  data/daily/NVDA_2026-04-17.json
Step 5: MAP       →  data/map/NVDA_daily_map.csv
```

### Step 1: Fetch (`src/fetcher.py`)
Birden fazla kaynaktan haber toplar:
- yfinance (ticker bazli)
- Yahoo Finance RSS (ticker bazli)
- NewsAPI (sirket adi ile arama)
- Finnhub (ticker bazli, zengin metadata)

Temel temizlik yapar: kaynak blacklist, deal noise filtresi, keyword relevance.

### Step 2: Filter (`src/filter.py`)
- Hedef tarihe gore filtreler
- Ayni baslikli haberleri eler (exact dedup)
- Benzer baslikli haberleri eler (fuzzy dedup, %85 esik)
- Haberin dogrudan ticker ile ilgili oldugunu dogrular

### Step 3: Score (`src/scorer.py`)
Her haberi FinBERT'ten gecirerek:
- `positive`, `negative`, `neutral` olasiliklari
- `label` (en yuksek olasilikli sinif)
- `confidence` (model guveni)
- `polarity` (positive - negative, [-1, +1])

### Step 4: Aggregate (`src/aggregator.py`)
Tum skorlari tek bir gunluk degere indirger:
- `score`: α × weighted_polarity + β × max_intensity
- `weighted_polarity`: confidence-weighted ortalama
- `max_intensity`: en guclu haberin sinyali
- `volatility`: haberler arasi uyumsuzluk
- `net_pos_ratio`: (pozitif - negatif) / toplam

### Step 5: Map (`src/mapper.py`)
Gunluk sentiment skorunu hisse fiyatiyla esler:
- yfinance'ten acilis ve kapanis fiyati cekilir
- `NVDA_daily_map.csv`'ye yeni satir eklenir
- Gun gun biriktirilir

## Kurulum

```bash
git clone <repo-url>
cd sentiment-pipeline
pip install -r requirements.txt

# API key'leri ayarla
cp .env.example .env
# .env dosyasini duzenle
```

## Kullanim

```bash
# Tam pipeline (tek gun)
python run.py NVDA --date 2026-04-17

# Sadece haber topla (Step 1)
python run.py NVDA --date 2026-04-17 --step 1

# Sadece filtrele (Step 2, oncesinde Step 1 calistirilmis olmali)
python run.py NVDA --date 2026-04-17 --step 2

# Tarih araligi (her gun icin tam pipeline)
python run.py NVDA --range 2026-04-14 2026-04-17

# Her step tek basina da calistirilabilir:
python src/fetcher.py NVDA --date 2026-04-17
python src/filter.py NVDA --date 2026-04-17
python src/scorer.py NVDA --date 2026-04-17
python src/aggregator.py NVDA --date 2026-04-17
python src/mapper.py NVDA --date 2026-04-17
```

## Desteklenen Hisseler

| Ticker | Sirket |
|--------|--------|
| NVDA   | Nvidia |
| AAPL   | Apple Inc |
| AMZN   | Amazon |
| GOOGL  | Google Alphabet |
| THYAO  | Turkish Airlines |
| ENPH   | Enphase Energy |

Yeni hisse eklemek icin `config.py`'deki `TICKERS` sozlugune ekle.

## Proje Yapisi

```
sentiment_project/
├── config.py              # Tum ayarlar
├── run.py                 # Ana orkestrator
├── requirements.txt
├── .env.example
├── src/
│   ├── fetcher.py         # Step 1: Raw haber toplama
│   ├── filter.py          # Step 2: Dedup + relevance
│   ├── scorer.py          # Step 3: FinBERT skorlama
│   ├── aggregator.py      # Step 4: Gunluk skor
│   └── mapper.py          # Step 5: Sentiment-fiyat eslestirme
└── data/
    ├── raw/               # Ham haberler
    ├── filtered/          # Filtrelenmis haberler
    ├── scored/            # Skorlanmis haberler
    ├── daily/             # Gunluk JSON skorlari
    └── map/               # Sentiment-fiyat CSV'leri
```
