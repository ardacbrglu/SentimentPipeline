# src/scorer.py
# =========================================================================
# STEP 3: Sentiment Scoring
#
# filtered/ → scored/
#
# Her haberi FinBERT'ten gecirir:
#   positive, negative, neutral  — softmax olasiliklari
#   label                        — en yuksek sinif
#   confidence                   — max(pos, neg, neu)
#   polarity                     — positive - negative  [-1, +1]
#
# Model degistirmek icin sadece bu dosyayi guncellemek yeterli.
# Pipeline'in geri kalani label/confidence/polarity sutunlarina bakar.
# =========================================================================

import sys
import torch
import numpy as np
import pandas as pd
from transformers import AutoTokenizer, AutoModelForSequenceClassification
from tqdm import tqdm
from datetime import datetime

sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent.parent))
from config import (
    FINBERT_MODEL, MAX_TOKEN_LEN,
    FILTERED_DIR, SCORED_DIR, TICKERS,
    file_path, get_ticker_name,
)


class SentimentScorer:
    """
    FinBERT tabanli sentiment scorer.
    Ileride farkli bir model kullanmak icin bu sinifi degistir
    veya ayni interface'i saglayan yeni bir sinif yaz.
    """

    def __init__(self, model_name: str = FINBERT_MODEL):
        print(f"  [>] Model yukleniyor: {model_name}")
        self.device    = "cuda" if torch.cuda.is_available() else "cpu"
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.model     = AutoModelForSequenceClassification.from_pretrained(model_name)
        self.model.to(self.device)
        self.model.eval()
        # FinBERT etiket sirasi: positive=0, negative=1, neutral=2
        self.labels = ["positive", "negative", "neutral"]
        print(f"  [✓] Model hazir (device: {self.device})")

    def score_text(self, text: str) -> dict:
        """
        Tek bir metni skorlar.

        Returns:
            positive, negative, neutral : float [0,1]
            label      : str
            confidence : float [0,1]
            polarity   : float [-1,+1]
        """
        inputs = self.tokenizer(
            text,
            return_tensors = "pt",
            truncation     = True,
            max_length     = MAX_TOKEN_LEN,
            padding        = True,
        ).to(self.device)

        with torch.no_grad():
            outputs = self.model(**inputs)
            logits  = outputs.logits
            probs   = torch.softmax(logits, dim=1)[0].cpu().numpy()

        pos, neg, neu = float(probs[0]), float(probs[1]), float(probs[2])
        label      = self.labels[int(np.argmax(probs))]
        confidence = float(np.max(probs))
        polarity   = round(pos - neg, 6)

        return {
            "positive"  : round(pos, 6),
            "negative"  : round(neg, 6),
            "neutral"   : round(neu, 6),
            "label"     : label,
            "confidence": round(confidence, 6),
            "polarity"  : polarity,
        }

    def score_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Tum DataFrame'i skorlar. 'text' sutununu kullanir."""
        results = []
        for text in tqdm(df["text"].fillna(""), desc="  FinBERT"):
            results.append(self.score_text(str(text)))

        scored = df.copy()
        for col in ["positive", "negative", "neutral", "label", "confidence", "polarity"]:
            scored[col] = [r[col] for r in results]

        return scored


def run_scorer(ticker: str, target_date: str, scorer: SentimentScorer = None) -> pd.DataFrame:
    """
    filtered/ dosyasini okur, skorlar, scored/ dizinine yazar.
    """
    company    = get_ticker_name(ticker)
    filt_path  = file_path(FILTERED_DIR, ticker, target_date)

    print(f"\n{'='*60}")
    print(f"  STEP 3: SCORE — {ticker} ({company}) — {target_date}")
    print(f"{'='*60}")

    if not filt_path.exists():
        print(f"  [✗] Filtered dosya bulunamadi: {filt_path.name}")
        print(f"      Once Step 2 (filter) calistirilmali.")
        return pd.DataFrame()

    df = pd.read_csv(filt_path)
    print(f"  {len(df)} haber skorlanacak")

    if df.empty:
        return df

    # Scorer olustur (model yukle)
    if scorer is None:
        scorer = SentimentScorer()

    # Skorla
    df_scored = scorer.score_dataframe(df)

    # Kaydet
    out_path = file_path(SCORED_DIR, ticker, target_date)
    df_scored.to_csv(out_path, index=False)
    print(f"  [✓] Kaydedildi: {out_path.name}")

    # Ozet
    n_pos = (df_scored["label"] == "positive").sum()
    n_neg = (df_scored["label"] == "negative").sum()
    n_neu = (df_scored["label"] == "neutral").sum()
    avg_p = df_scored["polarity"].mean()
    print(f"  [✓] Sonuc: +{n_pos} / -{n_neg} / ~{n_neu}  "
          f"(ort. polarity: {avg_p:+.3f})")

    return df_scored


# =========================================================================
# CLI
# =========================================================================

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Step 3: Score news with FinBERT")
    parser.add_argument("ticker", help="Hisse kodu")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"),
                        help="Hedef tarih (YYYY-MM-DD)")
    args = parser.parse_args()

    ticker = args.ticker.upper()
    if ticker not in TICKERS:
        print(f"[!] Bilinmeyen ticker: {ticker}")
        sys.exit(1)

    df = run_scorer(ticker, args.date)
