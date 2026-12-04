"""Run existing models against explicitly synthetic inputs for the demo."""
from functools import lru_cache
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@lru_cache
def payer_model():
    import numpy as np
    from train_prayer_twin_11d import PayerDigitalTwin11D

    weights = json.loads((ROOT / "payer_twin_11d_weights.json").read_text())
    model = PayerDigitalTwin11D()
    model.threshold = weights["threshold"]
    for key in ("means", "stds", "W1", "b1", "W2", "b2", "W3", "b3", "W4", "b4"):
        setattr(model, key, np.array(weights[key]))
    return model


def score_models(transfer):
    import logging
    import math

    result = {}
    amount = float(transfer.amount)
    try:
        import pandas as pd
        from predict_fraud import predict_transactions

        sample = pd.DataFrame([{"step": 12, "type": "TRANSFER", "amount": amount,
                                "oldbalanceOrg": 286450, "oldbalanceDest": 8000}])
        score = predict_transactions(sample).iloc[0]
        result["forest"] = {"score": float(score.risk_score), "high": bool(score.prediction)}
    except Exception:
        logging.getLogger(__name__).exception("Demo Random Forest unavailable")
        result["forest"] = None
    try:
        model = payer_model()
        features = model.means.copy()
        features[7] = math.log1p(amount / 286450)
        features[10] = int(not transfer.designated)
        score = model.predict_payload(features)
        result["payer"] = {"score": score["risk_score"], "high": bool(score["prediction"])}
    except Exception:
        logging.getLogger(__name__).exception("Demo payer model unavailable")
        result["payer"] = None
    return result
