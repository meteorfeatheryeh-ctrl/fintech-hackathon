import json
import pickle
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score, precision_recall_fscore_support

np.random.seed(2026)

FEATURES = [
    "accel_jitter", "gyro_rot_rate", "hold_pitch", "dwell_ms", "flight_std",
    "bulk_paste_score", "switch_burst", "log_amount_ratio",
    "hour_sin", "hour_cos", "first_time_payee"
]
MIN_STDS = np.array([0.03, 0.40, 3.0, 8.0, 8.0, 0.18, 0.15, 0.20, 0.25, 0.25, 0.30])


def hour_to_sincos(hours):
    rad = 2 * np.pi * (hours % 24) / 24.0
    return np.sin(rad), np.cos(rad)


def generate_dataset():
    def everyday(n):
        zh, zt = np.random.normal(0, 1, n), np.random.normal(0, 1, n)
        h_s, h_c = hour_to_sincos(np.clip(np.random.normal(15.5, 3.6, n), 8.0, 23.0))
        return np.column_stack([
            np.clip(0.32 + 0.055 * zh + np.random.normal(0, 0.02, n), 0.14, 0.58),
            np.clip(4.40 + 0.75 * zh + np.random.normal(0, 0.28, n), 2.0, 7.8),
            np.clip(45.0 - 3.0 * zh + np.random.normal(0, 4.5, n), 28.0, 62.0),
            np.clip(115.0 + 13.0 * zt + np.random.normal(0, 6.0, n), 75.0, 165.0),
            np.clip(68.0 + 11.0 * zt + np.random.normal(0, 6.0, n), 35.0, 115.0),
            np.where(np.random.rand(n) < 0.10, np.random.uniform(0.1, 0.35, n), 0.0),
            np.where(np.random.rand(n) < 0.08, np.random.uniform(0.1, 0.35, n), 0.0),
            np.clip(np.random.normal(0.0, 0.22, n), -0.6, 0.65),
            h_s, h_c, (np.random.rand(n) < 0.12).astype(float),
        ])

    def legit_paste(n):
        zh, zt = np.random.normal(0, 1, n), np.random.normal(0, 1, n)
        h_s, h_c = hour_to_sincos(np.clip(np.random.normal(14.5, 3.5, n), 8.5, 22.5))
        return np.column_stack([
            np.clip(0.31 + 0.05 * zh + np.random.normal(0, 0.02, n), 0.16, 0.52),
            np.clip(4.20 + 0.65 * zh + np.random.normal(0, 0.25, n), 2.2, 7.2),
            np.clip(44.0 - 2.5 * zh + np.random.normal(0, 4.0, n), 30.0, 58.0),
            np.clip(112.0 + 11.0 * zt + np.random.normal(0, 6.0, n), 78.0, 155.0),
            np.clip(74.0 + 12.0 * zt + np.random.normal(0, 8.0, n), 42.0, 125.0),
            np.random.uniform(0.65, 1.0, n), np.random.uniform(0.30, 0.45, n),
            np.clip(np.random.normal(0.25, 0.20, n), -0.2, 0.65),
            h_s, h_c, (np.random.rand(n) < 0.35).astype(float),
        ])

    def commute(n):
        zh = np.random.normal(0.8, 0.7, n)
        hrs = np.where(np.random.rand(n) < 0.5, np.random.normal(8.5, 1.0, n), np.random.normal(18.5, 1.3, n))
        h_s, h_c = hour_to_sincos(hrs)
        return np.column_stack([
            np.clip(0.46 + 0.08 * zh + np.random.normal(0, 0.04, n), 0.28, 0.85),
            np.clip(5.90 + 0.90 * zh + np.random.normal(0, 0.40, n), 3.6, 9.5),
            np.clip(48.0 + np.random.normal(0, 5.5, n), 32.0, 66.0),
            np.clip(122.0 + np.random.normal(0, 15.0, n), 82.0, 170.0),
            np.clip(80.0 + np.random.normal(0, 14.0, n), 45.0, 130.0),
            np.where(np.random.rand(n) < 0.15, np.random.uniform(0.1, 0.3, n), 0.0),
            np.where(np.random.rand(n) < 0.12, np.random.uniform(0.1, 0.3, n), 0.0),
            np.clip(np.random.normal(-0.05, 0.22, n), -0.6, 0.55),
            h_s, h_c, (np.random.rand(n) < 0.15).astype(float),
        ])

    def dto_basic(n):
        h_s, h_c = hour_to_sincos(np.random.uniform(0.5, 5.0, n))
        return np.column_stack([
            np.clip(np.random.normal(0.006, 0.004, n), 0.0, 0.02),
            np.clip(np.random.normal(0.03, 0.025, n), 0.0, 0.12),
            np.clip(np.random.normal(1.2, 1.0, n), 0.0, 4.5),
            np.clip(np.random.normal(2.8, 1.5, n), 0.5, 8.0),
            np.clip(np.random.normal(0.8, 0.6, n), 0.1, 3.0),
            np.random.uniform(0.85, 1.0, n), np.random.uniform(0.0, 0.15, n),
            np.random.uniform(0.75, 1.45, n), h_s, h_c, np.ones(n),
        ])

    def dto_stealth(n):
        h_s, h_c = hour_to_sincos(np.random.uniform(10.0, 22.0, n))
        return np.column_stack([
            np.clip(np.random.normal(0.02, 0.015, n), 0.0, 0.07),
            np.clip(np.random.normal(0.14, 0.08, n), 0.0, 0.38),
            np.clip(np.random.normal(3.8, 2.5, n), 0.0, 12.0),
            np.clip(np.random.normal(98.0, 10.0, n), 75.0, 125.0),
            np.clip(np.random.normal(58.0, 8.0, n), 40.0, 80.0),
            np.random.uniform(0.75, 1.0, n), np.random.uniform(0.0, 0.2, n),
            np.random.uniform(0.40, 1.10, n), h_s, h_c, np.ones(n),
        ])

    def scam_switch(n):
        h_s, h_c = hour_to_sincos(np.random.uniform(10.0, 23.5, n))
        return np.column_stack([
            np.clip(np.random.normal(0.19, 0.05, n), 0.08, 0.35),
            np.clip(np.random.normal(2.30, 0.60, n), 0.8, 3.8),
            np.clip(np.random.normal(28.0, 6.0, n), 14.0, 44.0),
            np.clip(np.random.normal(180.0, 26.0, n), 125.0, 255.0),
            np.clip(np.random.normal(235.0, 42.0, n), 145.0, 350.0),
            np.random.uniform(0.75, 1.0, n), np.random.uniform(0.65, 1.0, n),
            np.random.uniform(0.70, 1.35, n), h_s, h_c, np.ones(n),
        ])

    def scam_manual(n):
        zh = np.random.normal(0, 0.8, n)
        hrs = np.where(np.random.rand(n) < 0.65, np.random.uniform(0.0, 5.5, n), np.random.uniform(22.5, 24.0, n))
        h_s, h_c = hour_to_sincos(hrs)
        return np.column_stack([
            np.clip(0.28 + 0.045 * zh + np.random.normal(0, 0.02, n), 0.16, 0.48),
            np.clip(3.85 + 0.55 * zh + np.random.normal(0, 0.25, n), 2.2, 6.2),
            np.clip(42.0 + np.random.normal(0, 4.5, n), 30.0, 56.0),
            np.clip(np.random.normal(132.0, 14.0, n), 95.0, 175.0),
            np.clip(np.random.normal(92.0, 15.0, n), 55.0, 135.0),
            np.zeros(n), np.zeros(n), np.random.uniform(0.85, 1.50, n),
            h_s, h_c, np.ones(n),
        ])

    train_parts = [("Train_Normal", everyday(480), 0), ("Train_LegitPaste", legit_paste(72), 0), ("Train_Commute", commute(48), 0)]
    test_parts = [
        ("Normal_Everyday", everyday(180), 0), ("HardNeg_LegitPaste", legit_paste(60), 0),
        ("HardNeg_Commute", commute(60), 0), ("Attack_DTO_Basic", dto_basic(80), 1),
        ("Attack_DTO_Stealth", dto_stealth(70), 1), ("Attack_Scam_Switch", scam_switch(80), 1),
        ("Attack_Scam_Manual", scam_manual(70), 1),
    ]

    frames = []
    for split_tag, parts in [("train", train_parts), ("test", test_parts)]:
        for scenario, arr, label in parts:
            df = pd.DataFrame(arr, columns=FEATURES)
            df["split"] = split_tag
            df["scenario"] = scenario
            df["is_anomaly"] = label
            frames.append(df)
    return pd.concat(frames, ignore_index=True)


class PayerDigitalTwin11D:
    def __init__(self, hidden=6, latent=3, lr=0.012, noise=0.06, l2=1e-4, epochs=240, seed=42):
        self.hidden, self.latent = hidden, latent
        self.lr, self.noise, self.l2, self.epochs, self.seed = lr, noise, l2, epochs, seed

    def fit(self, X_raw):
        self.means = X_raw.mean(axis=0)
        self.stds = np.maximum(MIN_STDS, X_raw.std(axis=0))
        X_tr = self._norm(X_raw)
        rng = np.random.default_rng(self.seed)
        D, H, Z = X_tr.shape[1], self.hidden, self.latent

        self.W1 = rng.uniform(-0.3, 0.3, (H, D)); self.b1 = np.zeros(H)
        self.W2 = rng.uniform(-0.3, 0.3, (Z, H)); self.b2 = np.zeros(Z)
        self.W3 = rng.uniform(-0.3, 0.3, (H, Z)); self.b3 = np.zeros(H)
        self.W4 = rng.uniform(-0.3, 0.3, (D, H)); self.b4 = np.zeros(D)

        for _ in range(self.epochs):
            for i in rng.permutation(len(X_tr)):
                xc = X_tr[i]
                xi = xc + rng.normal(0, self.noise, D)
                a1 = np.tanh(self.W1 @ xi + self.b1)
                a2 = self.W2 @ a1 + self.b2
                a3 = np.tanh(self.W3 @ a2 + self.b3)
                xh = self.W4 @ a3 + self.b4

                d4 = xh - xc
                d3 = (self.W4.T @ d4) * (1.0 - a3 ** 2)
                d2 = self.W3.T @ d3
                d1 = (self.W2.T @ d2) * (1.0 - a1 ** 2)

                self.b4 -= self.lr * d4; self.W4 -= self.lr * (np.outer(d4, a3) + self.l2 * self.W4)
                self.b3 -= self.lr * d3; self.W3 -= self.lr * (np.outer(d3, a2) + self.l2 * self.W3)
                self.b2 -= self.lr * d2; self.W2 -= self.lr * (np.outer(d2, a1) + self.l2 * self.W2)
                self.b1 -= self.lr * d1; self.W1 -= self.lr * (np.outer(d1, xi) + self.l2 * self.W1)

        tr_scores, _ = self.score(X_raw)
        self.threshold = float(np.percentile(tr_scores, 97))
        return self

    def _norm(self, X_raw):
        return np.clip((X_raw - self.means) / self.stds, -4.0, 4.0)

    def score(self, X_raw):
        Xn = self._norm(X_raw)
        a1 = np.tanh(Xn @ self.W1.T + self.b1)
        a2 = a1 @ self.W2.T + self.b2
        a3 = np.tanh(a2 @ self.W3.T + self.b3)
        xh = a3 @ self.W4.T + self.b4
        dim_err = (xh - Xn) ** 2

        # 非對稱物理與金額權重（避免搭捷運晃動與轉小額零錢誤報）
        w = np.ones_like(dim_err)
        moving_human = (Xn[:, 0] > 0.6) & (Xn[:, 1] > 0.6)
        w[:, 0] = np.where(Xn[:, 0] > 0.5, 0.15, 1.0)
        w[:, 1] = np.where(Xn[:, 1] > 0.5, 0.15, 1.0)
        w[:, 2] = np.where(moving_human & (Xn[:, 2] > -0.5), 0.35, 1.0)
        w[:, 7] = np.where(Xn[:, 7] < 0.0, 0.15, 1.25)
        return np.mean(dim_err * w, axis=1), dim_err

    def predict_payload(self, x_single):
        score_arr, dim_err = self.score(np.atleast_2d(x_single))
        mse = float(score_arr[0])
        is_high = mse > self.threshold
        risk_100 = int(np.clip(round(100 / (1 + np.exp(-2.6 * (mse / self.threshold - 0.85)))), 1, 99))
        top_idx = np.argsort(dim_err[0])[::-1][:2]
        return {
            "risk_score": risk_100,
            "prediction": int(is_high),
            "risk_level": "HIGH_RISK" if is_high else "NORMAL",
            "reconstruction_mse": round(mse, 4),
            "threshold": round(self.threshold, 4),
            "top_drivers": [FEATURES[i] for i in top_idx],
        }


if __name__ == "__main__":
    df = generate_dataset()
    df.to_csv("payer_11d_dataset.csv", index=False)

    X_tr = df[df["split"] == "train"][FEATURES].values
    df_te = df[df["split"] == "test"]
    X_te, y_te = df_te[FEATURES].values, df_te["is_anomaly"].values

    model = PayerDigitalTwin11D().fit(X_tr)
    scores, _ = model.score(X_te)
    preds = (scores > model.threshold).astype(int)
    prec, rec, f1, _ = precision_recall_fscore_support(y_te, preds, average="binary")

    print(f"ROC-AUC: {roc_auc_score(y_te, scores):.4f} | F1: {f1:.4f} | Prec: {prec:.3f} | Rec: {rec:.3f}")
    with open("payer_twin_11d.joblib", "wb") as f:
        pickle.dump(model, f)

    weights = {
        "features": FEATURES,
        "means": model.means.round(4).tolist(),
        "stds": model.stds.round(4).tolist(),
        "threshold": round(model.threshold, 4),
        "W1": model.W1.round(4).tolist(), "b1": model.b1.round(4).tolist(),
        "W2": model.W2.round(4).tolist(), "b2": model.b2.round(4).tolist(),
        "W3": model.W3.round(4).tolist(), "b3": model.b3.round(4).tolist(),
        "W4": model.W4.round(4).tolist(), "b4": model.b4.round(4).tolist(),
    }
    with open("payer_twin_11d_weights.json", "w", encoding="utf-8") as f:
        json.dump(weights, f, ensure_ascii=False, indent=2)
    print("已匯出 payer_11d_dataset.csv、payer_twin_11d.joblib 與 payer_twin_11d_weights.json")