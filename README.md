# AI Transaction Security Customer Service

華南金融科技黑客松專案：**AI 智慧交易安全客服**。

透過動態多輪對話釐清異常交易用途與潛在詐騙風險，並自動產出結構化 JSON 案件摘要交由真人審核專員覆核。
> **重要原則**：AI 不會自行核准或放行任何交易，最終決策一律由真人審核人員執行。

## Features

- AI-powered customer service（銀行金融科技風格互動介面，支援桌面與手機 RWD）
- Dynamic LLM conversation（多輪對話記憶與動態追問）
- Fraud scenario identification（詐騙情境辨識：假投資、假檢警、解除分期付款等）
- Transaction intent investigation（交易用途與收款人關係釐清）
- Automatic case summary generation（一鍵生成結構化 JSON 案件摘要）
- Human review support（人工覆核檢視視窗與一鍵複製 JSON）

## Tech Stack

- **Backend**: Python + FastAPI
- **Frontend**: HTML + CSS + JavaScript
- **LLM**: AWS Bedrock + Claude Sonnet 4.6 (`us.anthropic.claude-sonnet-4-6`)

## Project Structure

```text
ai_customer_service/
├── app/
│   ├── __init__.py
│   ├── main.py
│   └── static/
│       ├── index.html
│       ├── styles.css
│       └── app.js
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Installation & Run

### Windows PowerShell

```powershell
# 1. 建立虛擬環境
python -m venv .venv

# 2. 啟動虛擬環境
.venv\Scripts\Activate.ps1

# 3. 安裝套件
python -m pip install -r requirements.txt

# 4. 建立環境變數檔並填入你的 AWS Bedrock API Key
Copy-Item .env.example .env

# 5. 啟動網站
uvicorn app.main:app --reload
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

啟動後開啟瀏覽器前往：`http://127.0.0.1:8000`

> 若你已透過 AWS CLI 設定好 IAM Credentials，也可以不使用 `AWS_BEARER_TOKEN_BEDROCK`，讓 `boto3` 自動讀取本機 AWS 憑證。

## Push to GitHub

推送前請先執行 `git status`，確認 `.env` **沒有**出現在待推送清單中（`.gitignore` 已預設排除 `.env`）。

```powershell
git init
git add .
git status
git commit -m "Add AI customer service module"
git branch -M main
git remote add origin <你的GitHub網址>
git push -u origin main
```

## Current Scope & Notes

1. 目前版本的對話歷史僅儲存在前端瀏覽器記憶體中，重新整理頁面即會清空；案件摘要亦尚未串接銀行資料庫。
2. 正式部署前須補齊身份驗證、案件權限、稽核紀錄、個資保護與真人審核簽核流程。黑客松 Demo 請使用虛構交易資料。
