
from pathlib import Path
import argparse

import joblib
import numpy as np
import pandas as pd


# ============================================================
# 1. 路徑設定
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

MODEL_PATH = BASE_DIR / "outputs" / "best_fraud_model.joblib"


# ============================================================
# 2. 載入模型
# ============================================================

if not MODEL_PATH.exists():
    raise FileNotFoundError(
        f"找不到模型檔案：{MODEL_PATH}\n"
        "請先執行 train_fraud_models.py。"
    )

artifact = joblib.load(MODEL_PATH)

model = artifact["model"]
model_name = artifact["model_name"]
threshold = artifact["threshold"]
feature_columns = artifact["feature_columns"]

print(f"Loaded model: {model_name}")
print(f"Decision threshold: {threshold:.6f}")


# ============================================================
# 3. 定義使用者必須輸入的欄位
# ============================================================

REQUIRED_COLUMNS = [
    "step",
    "type",
    "amount",
    "oldbalanceOrg",
    "oldbalanceDest",
]


# ============================================================
# 4. 特徵工程
# ============================================================

def prepare_features(input_df):

    missing = [
        column
        for column in REQUIRED_COLUMNS
        if column not in input_df.columns
    ]

    if missing:
        raise ValueError(
            f"缺少必要輸入欄位：{missing}"
        )

    df = input_df[REQUIRED_COLUMNS].copy()

    # 確保數值欄位格式正確
    numeric_columns = [
        "step",
        "amount",
        "oldbalanceOrg",
        "oldbalanceDest",
    ]

    for column in numeric_columns:
        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    if df[numeric_columns].isna().any().any():
        raise ValueError(
            "step、amount、oldbalanceOrg、oldbalanceDest "
            "必須是有效數字。"
        )

    if (df[numeric_columns] < 0).any().any():
        raise ValueError("交易數值欄位不可為負數。")

    if df["type"].isna().any():
        raise ValueError("交易類型 type 不可為空。")

    df["type"] = df["type"].astype(str)

    # 時間特徵
    hour = df["step"] % 24

    df["hour_sin"] = np.sin(
        2 * np.pi * hour / 24
    )

    df["hour_cos"] = np.cos(
        2 * np.pi * hour / 24
    )

    # 金額特徵
    df["log_amount"] = np.log1p(df["amount"])

    # 交易前餘額特徵
    df["log_oldbalanceOrg"] = np.log1p(
        df["oldbalanceOrg"]
    )

    df["log_oldbalanceDest"] = np.log1p(
        df["oldbalanceDest"]
    )

    # 金額與交易前餘額的比例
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

    df = pd.concat(
        [df, type_dummies],
        axis=1
    )

    # 對齊訓練時的特徵欄位與順序
    # 未出現的類型欄位補 0
    X = df.reindex(
        columns=feature_columns,
        fill_value=0
    )

    return X


# ============================================================
# 5. 風險預測
# ============================================================

def predict_transactions(input_df):

    X = prepare_features(input_df)

    if not hasattr(model, "predict_proba"):
        raise TypeError(
            "目前儲存的模型不支援 predict_proba，"
            "請確認最佳模型是否為 Random Forest。"
        )

    # 模型輸出的詐欺類別分數
    scores = model.predict_proba(X)[:, 1]

    # 使用訓練時選出的 threshold
    predictions = (scores >= threshold).astype(int)

    results = input_df.copy()

    results["risk_score"] = np.round(
        scores * 100,
        2
    )

    results["prediction"] = predictions

    results["risk_level"] = np.where(
        predictions == 1,
        "HIGH_RISK",
        "NORMAL"
    )

    return results


# ============================================================
# 6. 命令列執行
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description="PaySim Fraud Detection Prediction"
    )

    parser.add_argument(
        "input",
        help="輸入交易 CSV 檔案路徑"
    )

    parser.add_argument(
        "--output",
        default="prediction_results.csv",
        help="輸出結果 CSV 檔案路徑"
    )

    args = parser.parse_args()

    input_path = Path(args.input)

    if not input_path.exists():
        raise FileNotFoundError(
            f"找不到輸入檔案：{input_path}"
        )

    input_df = pd.read_csv(input_path)

    results = predict_transactions(input_df)

    output_path = Path(args.output)

    results.to_csv(
        output_path,
        index=False
    )

    print("\n" + "=" * 55)
    print("FRAUD DETECTION RESULTS")
    print("=" * 55)

    print(f"Model: {model_name}")
    print(f"Total transactions: {len(results)}")

    print(
        f"High-risk transactions: "
        f"{(results['prediction'] == 1).sum()}"
    )

    print(
        f"Normal transactions: "
        f"{(results['prediction'] == 0).sum()}"
    )

    print(f"\nResults saved to: {output_path.resolve()}")

    print("\nPreview:")
    print(
        results[
            [
                "risk_score",
                "prediction",
                "risk_level"
            ]
        ].head(10).to_string(index=False)
    )


if __name__ == "__main__":
    main()
