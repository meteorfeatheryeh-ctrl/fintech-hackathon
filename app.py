import boto3
from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory

load_dotenv()  # 讀取 .env 裡的 AWS_BEARER_TOKEN_BEDROCK

app = Flask(__name__)
client = boto3.client("bedrock-runtime", region_name="us-west-2")


# 1. 打開首頁時，直接顯示你們的 index.html
@app.route("/")
def home():
    return send_from_directory(".", "index.html")


# 2. 接收網頁傳來的文字，轉交給 AWS AI 並把回答傳回網頁
@app.route("/api/chat", methods=["POST"])
def chat():
    user_msg = request.json.get("message", "")
    response = client.converse(
        modelId = "us.anthropic.claude-sonnet-4-20250514-v1:0",
        messages=[{"role": "user", "content": [{"text": user_msg}]}],
    )
    reply = response["output"]["message"]["content"][0]["text"]
    return jsonify({"reply": reply})


if __name__ == "__main__":
    app.run(debug=True, port=5000)