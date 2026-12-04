
from pathlib import Path
import json
import warnings

import joblib
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from sklearn.base import clone
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.svm import LinearSVC

from sklearn.metrics import (
    precision_score,
    recall_score,
    f1_score,
    precision_recall_curve,
    average_precision_score,
    roc_auc_score,
)

warnings.filterwarnings("ignore")

# ============================================================
# 1. 路徑與基本設定
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "data" / "PaySim.csv"
OUTPUT_DIR = BASE_DIR / "outputs"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

RANDOM_STATE = 42
NORMAL_FRAUD_RATIO = 50

print("=" * 65)
print("PaySim Fraud Detection - Model & Parameter Comparison")
print("=" * 65)


# ============================================================
# 2. 載入資料
# ============================================================

print("\n[1/7] Loading dataset...")

if not DATA_PATH.exists():
    raise FileNotFoundError(
        f"找不到資料集：{DATA_PATH}\n"
        "請確認 PaySim.csv 是否放在 risk_analysis/data/ 裡。"
    )

df = pd.read_csv(DATA_PATH)

required_columns = [
    "step",
    "type",
    "amount",
    "oldbalanceOrg",
    "oldbalanceDest",
    "isFraud",
]

missing = [c for c in required_columns if c not in df.columns]

if missing:
    raise ValueError(f"資料集缺少必要欄位：{missing}")

df = df[required_columns].copy()

df = df.replace([np.inf, -np.inf], np.nan)
df = df.dropna(subset=required_columns)

df["isFraud"] = df["isFraud"].astype(int)

print(f"Total transactions: {len(df):,}")
print(f"Fraud transactions: {df['isFraud'].sum():,}")
print(f"Fraud rate: {df['isFraud'].mean():.4%}")


# ============================================================
# 3. Feature Engineering
# ============================================================

print("\n[2/7] Creating features...")

# 交易時間
df["hour"] = df["step"] % 24

df["hour_sin"] = np.sin(2 * np.pi * df["hour"] / 24)
df["hour_cos"] = np.cos(2 * np.pi * df["hour"] / 24)

# 金額特徵
df["log_amount"] = np.log1p(df["amount"])

# 交易前餘額特徵
df["log_oldbalanceOrg"] = np.log1p(df["oldbalanceOrg"])
df["log_oldbalanceDest"] = np.log1p(df["oldbalanceDest"])

# 交易金額相對於交易前餘額的比例
df["amount_to_origin_balance"] = (
    df["amount"] / (df["oldbalanceOrg"] + 1)
)

df["amount_to_destination_balance"] = (
    df["amount"] / (df["oldbalanceDest"] + 1)
)

# 交易類型 One-hot Encoding
type_dummies = pd.get_dummies(
    df["type"],
    prefix="type",
    dtype=np.int8
)

df = pd.concat([df, type_dummies], axis=1)

feature_columns = [
    "step",
    "amount",
    "log_amount",
    "hour_sin",
    "hour_cos",
    "oldbalanceOrg",
    "oldbalanceDest",
    "log_oldbalanceOrg",
    "log_oldbalanceDest",
    "amount_to_origin_balance",
    "amount_to_destination_balance",
] + list(type_dummies.columns)

X = df[feature_columns].astype(np.float32)
y = df["isFraud"].to_numpy()

steps = df["step"].to_numpy()

print(f"Number of features: {len(feature_columns)}")


# ============================================================
# 4. 時間切分：Train / Validation / Test
# ============================================================

print("\n[3/7] Splitting dataset by time...")

unique_steps = np.sort(df["step"].unique())

train_cutoff = np.quantile(unique_steps, 0.70)
val_cutoff = np.quantile(unique_steps, 0.85)

train_mask = steps <= train_cutoff
val_mask = (steps > train_cutoff) & (steps <= val_cutoff)
test_mask = steps > val_cutoff

X_train_full = X.loc[train_mask].reset_index(drop=True)
y_train_full = y[train_mask]

X_val = X.loc[val_mask].reset_index(drop=True)
y_val = y[val_mask]

X_test = X.loc[test_mask].reset_index(drop=True)
y_test = y[test_mask]

print(f"Train:      {len(X_train_full):,}")
print(f"Validation: {len(X_val):,}")
print(f"Test:       {len(X_test):,}")

print("\nFraud rate by split:")
print(f"Train:      {y_train_full.mean():.4%}")
print(f"Validation: {y_val.mean():.4%}")
print(f"Test:       {y_test.mean():.4%}")

if min(y_train_full.sum(), y_val.sum(), y_test.sum()) == 0:
    raise ValueError("其中一個資料集沒有詐欺樣本，請檢查時間切分。")


# ============================================================
# 5. Train 下採樣
# ============================================================

print("\n[4/7] Downsampling training data...")

train_data = X_train_full.copy()
train_data["target"] = y_train_full

fraud_data = train_data[train_data["target"] == 1]
normal_data = train_data[train_data["target"] == 0]

normal_sample_size = min(
    len(normal_data),
    len(fraud_data) * NORMAL_FRAUD_RATIO
)

normal_sample = normal_data.sample(
    n=normal_sample_size,
    random_state=RANDOM_STATE
)

sampled_train = pd.concat(
    [fraud_data, normal_sample],
    axis=0
).sample(
    frac=1,
    random_state=RANDOM_STATE
).reset_index(drop=True)

X_train = sampled_train[feature_columns]
y_train = sampled_train["target"].to_numpy()

print(f"Sampled training size: {len(X_train):,}")
print(f"Fraud: {y_train.sum():,}")
print(f"Normal: {(y_train == 0).sum():,}")
print(f"Normal / Fraud ratio: {(y_train == 0).sum() / y_train.sum():.1f}:1")


# ============================================================
# 6. 建立四種模型與參數組合
# ============================================================

print("\n[5/7] Preparing 12 model configurations...")

models = {
    # Logistic Regression：調整 C
    "Logistic_C0.1": Pipeline([
        ("scaler", StandardScaler()),
        ("model", LogisticRegression(
            C=0.1,
            max_iter=3000,
            random_state=RANDOM_STATE
        ))
    ]),

    "Logistic_C1": Pipeline([
        ("scaler", StandardScaler()),
        ("model", LogisticRegression(
            C=1,
            max_iter=3000,
            random_state=RANDOM_STATE
        ))
    ]),

    "Logistic_C10": Pipeline([
        ("scaler", StandardScaler()),
        ("model", LogisticRegression(
            C=10,
            max_iter=3000,
            random_state=RANDOM_STATE
        ))
    ]),

    # Random Forest：調整 max_depth
    "RandomForest_depth8": RandomForestClassifier(
        n_estimators=300,
        max_depth=8,
        min_samples_leaf=2,
        n_jobs=-1,
        random_state=RANDOM_STATE
    ),

    "RandomForest_depth12": RandomForestClassifier(
        n_estimators=300,
        max_depth=12,
        min_samples_leaf=2,
        n_jobs=-1,
        random_state=RANDOM_STATE
    ),

    "RandomForest_depth18": RandomForestClassifier(
        n_estimators=300,
        max_depth=18,
        min_samples_leaf=2,
        n_jobs=-1,
        random_state=RANDOM_STATE
    ),

    # HistGradientBoosting：調整 max_leaf_nodes
    "HistGradient_leaf15": HistGradientBoostingClassifier(
        max_iter=200,
        max_leaf_nodes=15,
        learning_rate=0.1,
        random_state=RANDOM_STATE
    ),

    "HistGradient_leaf31": HistGradientBoostingClassifier(
        max_iter=200,
        max_leaf_nodes=31,
        learning_rate=0.1,
        random_state=RANDOM_STATE
    ),

    "HistGradient_leaf63": HistGradientBoostingClassifier(
        max_iter=200,
        max_leaf_nodes=63,
        learning_rate=0.1,
        random_state=RANDOM_STATE
    ),

    # Linear SVM：調整 C
    "LinearSVM_C0.01": Pipeline([
        ("scaler", StandardScaler()),
        ("model", LinearSVC(
            C=0.01,
            max_iter=10000,
            random_state=RANDOM_STATE
        ))
    ]),

    "LinearSVM_C0.1": Pipeline([
        ("scaler", StandardScaler()),
        ("model", LinearSVC(
            C=0.1,
            max_iter=10000,
            random_state=RANDOM_STATE
        ))
    ]),

    "LinearSVM_C1": Pipeline([
        ("scaler", StandardScaler()),
        ("model", LinearSVC(
            C=1,
            max_iter=10000,
            random_state=RANDOM_STATE
        ))
    ]),
}


# ============================================================
# 7. 評估函式
# ============================================================

def get_scores(model, X_data):
    """
    Logistic Regression / Random Forest / HGB 使用 predict_proba。
    Linear SVM 使用 decision_function。
    """

    if hasattr(model, "predict_proba"):
        return model.predict_proba(X_data)[:, 1]

    return model.decision_function(X_data)


def find_best_threshold(y_true, scores):
    """
    只在 Validation 上尋找 F1 最高的 threshold。
    """

    precision, recall, thresholds = precision_recall_curve(
        y_true,
        scores
    )

    if len(thresholds) == 0:
        return 0.0

    f1_values = (
        2 * precision[:-1] * recall[:-1]
        / (precision[:-1] + recall[:-1] + 1e-12)
    )

    best_index = int(np.nanargmax(f1_values))

    return float(thresholds[best_index])


def calculate_metrics(y_true, scores, threshold):
    predictions = (scores >= threshold).astype(int)

    return {
        "precision": float(
            precision_score(y_true, predictions, zero_division=0)
        ),
        "recall": float(
            recall_score(y_true, predictions, zero_division=0)
        ),
        "f1": float(
            f1_score(y_true, predictions, zero_division=0)
        ),
        "AP": float(
            average_precision_score(y_true, scores)
        ),
        "ROC_AUC": float(
            roc_auc_score(y_true, scores)
        ),
    }


# ============================================================
# 8. 訓練與比較 12 組模型
# ============================================================

print("\n[6/7] Training and evaluating models...")

results = []
trained_models = {}

for model_name, model in models.items():

    print("\n" + "-" * 60)
    print(f"Training: {model_name}")

    model.fit(X_train, y_train)

    # Validation
    val_scores = get_scores(model, X_val)

    threshold = find_best_threshold(
        y_val,
        val_scores
    )

    val_metrics = calculate_metrics(
        y_val,
        val_scores,
        threshold
    )

    # Test：使用 Validation 決定的 threshold
    test_scores = get_scores(model, X_test)

    test_metrics = calculate_metrics(
        y_test,
        test_scores,
        threshold
    )

    result = {
        "model": model_name,
        "threshold": threshold,

        "val_precision": val_metrics["precision"],
        "val_recall": val_metrics["recall"],
        "val_f1": val_metrics["f1"],
        "val_AP": val_metrics["AP"],

        "test_precision": test_metrics["precision"],
        "test_recall": test_metrics["recall"],
        "test_f1": test_metrics["f1"],
        "test_AP": test_metrics["AP"],
        "test_ROC_AUC": test_metrics["ROC_AUC"],
    }

    results.append(result)
    trained_models[model_name] = model

    print(
        f"Validation | "
        f"Precision: {val_metrics['precision']:.4f} | "
        f"Recall: {val_metrics['recall']:.4f} | "
        f"F1: {val_metrics['f1']:.4f}"
    )

    print(
        f"Test       | "
        f"Precision: {test_metrics['precision']:.4f} | "
        f"Recall: {test_metrics['recall']:.4f} | "
        f"F1: {test_metrics['f1']:.4f}"
    )


# ============================================================
# 9. 輸出比較結果
# ============================================================

results_df = pd.DataFrame(results)

results_df = results_df.sort_values(
    by="val_f1",
    ascending=False
).reset_index(drop=True)

csv_path = OUTPUT_DIR / "model_comparison.csv"
results_df.to_csv(csv_path, index=False)

print("\n" + "=" * 65)
print("MODEL COMPARISON")
print("=" * 65)

print(
    results_df[
        [
            "model",
            "val_precision",
            "val_recall",
            "test_precision",
            "test_recall",
        ]
    ].to_string(index=False)
)


# ============================================================
# 10. 找出 Validation F1 最佳模型並儲存
# ============================================================

best_model_name = results_df.iloc[0]["model"]
best_model = trained_models[best_model_name]
best_threshold = float(results_df.iloc[0]["threshold"])

joblib.dump(
    {
        "model": best_model,
        "model_name": best_model_name,
        "threshold": best_threshold,
        "feature_columns": feature_columns,
    },
    OUTPUT_DIR / "best_fraud_model.joblib"
)

joblib.dump(
    trained_models,
    OUTPUT_DIR / "all_12_models.joblib"
)

summary = {
    "best_model_by_validation_f1": best_model_name,
    "best_validation_f1": float(results_df.iloc[0]["val_f1"]),
    "best_model_test_precision": float(
        results_df.iloc[0]["test_precision"]
    ),
    "best_model_test_recall": float(
        results_df.iloc[0]["test_recall"]
    ),
    "number_of_models": len(results_df),
    "train_size": len(X_train),
    "validation_size": len(X_val),
    "test_size": len(X_test),
    "train_cutoff_step": float(train_cutoff),
    "validation_cutoff_step": float(val_cutoff),
}

with open(
    OUTPUT_DIR / "model_comparison_summary.json",
    "w",
    encoding="utf-8"
) as f:
    json.dump(summary, f, indent=4, ensure_ascii=False)


# ============================================================
# 11. 畫 Precision-Recall 比較圖
# ============================================================

print("\n[7/7] Plotting Precision-Recall comparison...")

plt.figure(figsize=(13, 9))

family_styles = {
    "Logistic": "o",
    "RandomForest": "s",
    "HistGradient": "^",
    "LinearSVM": "D",
}

for _, row in results_df.iterrows():

    name = row["model"]

    if name.startswith("Logistic"):
        family = "Logistic"
    elif name.startswith("RandomForest"):
        family = "RandomForest"
    elif name.startswith("HistGradient"):
        family = "HistGradient"
    else:
        family = "LinearSVM"

    plt.scatter(
        row["test_recall"],
        row["test_precision"],
        marker=family_styles[family],
        s=110,
        label=name
    )

    plt.annotate(
        name,
        (
            row["test_recall"],
            row["test_precision"]
        ),
        xytext=(6, 6),
        textcoords="offset points",
        fontsize=8
    )

plt.xlabel("Recall", fontsize=13)
plt.ylabel("Precision", fontsize=13)

plt.title(
    "Fraud Detection Models: Precision vs Recall",
    fontsize=16
)

plt.xlim(0, 1.02)
plt.ylim(0, 1.02)

plt.grid(True, alpha=0.3)
plt.legend(
    fontsize=9,
    loc="lower left"
)

plt.tight_layout()

plot_path = OUTPUT_DIR / "precision_recall_comparison.png"

plt.savefig(
    plot_path,
    dpi=300,
    bbox_inches="tight"
)

plt.close()


# ============================================================
# 12. 完成
# ============================================================

print("\n" + "=" * 65)
print("EXPERIMENT COMPLETED")
print("=" * 65)

print(f"\nBest model: {best_model_name}")
print(f"Validation F1: {summary['best_validation_f1']:.4f}")
print(f"Test Precision: {summary['best_model_test_precision']:.4f}")
print(f"Test Recall: {summary['best_model_test_recall']:.4f}")

print("\nOutput files:")
print(f"1. {csv_path}")
print(f"2. {plot_path}")
print(f"3. {OUTPUT_DIR / 'model_comparison_summary.json'}")
print(f"4. {OUTPUT_DIR / 'best_fraud_model.joblib'}")
print(f"5. {OUTPUT_DIR / 'all_12_models.joblib'}")

print("\nAll experiments finished!")
