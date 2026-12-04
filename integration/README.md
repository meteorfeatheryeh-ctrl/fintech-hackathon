# Finfinity 模擬網銀

在同一個介面內填寫虛構轉帳、查看各風險訊號、進行追加驗證與查看模擬處理結果。專案以華南銀行的紅白色系為靈感，畫面使用 Finfinity 識別。所有帳戶、轉帳、客服與人工轉介都屬於競賽展示。

## 啟動

從 Repository 根目錄使用 Python 3.12，建立獨立環境：

```sh
python3.12 -m venv .finfinity-venv
source .finfinity-venv/bin/activate
python -m pip install -r integration/requirements.txt
python -m uvicorn integration.main:app --host 127.0.0.1 --port 8080 --workers 1
```

開啟 [Finfinity 網銀](http://127.0.0.1:8080/) 或 [API 文件](http://127.0.0.1:8080/docs)。預設是 Mock，不需要 AWS 或 ffmpeg。原有的 `index.html`（NFC）、`account-risk-analyzer.html`（收款端）、根目錄語音入口和客服頁仍可各自操作。

## 三個 Demo

每次從總覽按「載入 200 元聚餐案例」，按「送出並分析」，查看各模組，再按「繼續」。以下各用一筆新交易：

| 情境 | 操作 | 預期 |
| --- | --- | --- |
| A | 選「口述一致」 | 模擬口述「與朋友聚餐」與表單「吃飯」均為 `food/dining`。金額是 200 元，驗證一致，進入模擬交易完成。 |
| B | 選「金額不符」 | 口述 2,000 元、表單 200 元，交易暫緩。可開啟客服並取得本筆交易的原因摘要。 |
| C | 選「資訊不足」 | 逐欄顯示缺少金額與目的，保留待確認狀態。可重新核對或轉介客服。 |

NFC 展示從同一筆案例改選「約定收款人」及「模擬高風險帳戶」。語音一致後可開啟 NFC 原型，選「模擬合法實體卡碰觸」，再看最終結果。模擬風險資料與 NFC 感應均為展示用途。

## 模組與暫定規則

| 模組 | 整合狀態 |
| --- | --- |
| Random Forest | 呼叫現有 `predict_fraud.py`，使用本筆金額與合成 PaySim 時間、餘額。 |
| 發款端 Autoencoder | 載入團隊匯出的權重 JSON，呼叫原本的 `predict_payload`，輸入是模型基線、本筆金額比例和首次收款人標記。 |
| 收款端 | 重用原型的加權標準化與 Sigmoid 程式，帳戶特徵由可選的合成情境提供。 |
| 瀏覽器行為 | 填表期間統計貼上、視窗切換次數，並可主動測試瀏覽器方向事件是否可用。只顯示訊號，不保存內容、角度或用於決策。隊友的陀螺儀分類仍是獨立原型。 |
| 語音 | Mock 用已知擷取結果執行正式 Python verifier。Live 代理到已驗收的 Whisper／Nova Lite `/process`。 |
| 客服 | Mock 用固定的協助回覆。Live 呼叫既有 `/api/chat`，附本筆虛構交易 ID、金額、遮罩帳號與原因。 |
| NFC | 原型嵌入交易流程並回傳展示成敗。整合介面使用模擬感應。實體 Web NFC、晶片卡授權與銀行端驗收未進行。 |
| 人工／分行 | 展示轉介說明，沒有實際服務連線。 |

風險模型標記異常或收款端達到門檻時，非約定轉帳暫緩，約定轉帳需語音和 NFC。低風險非約定轉帳走語音核對，低風險約定轉帳進入模擬完成。分析缺失轉人工確認。由 `FINFINITY_PAYEE_THRESHOLD` 調整收款端門檻，預設 70。模型分數融合、門檻、感測器欄位校準和真人覆核規則需要團隊確認。介面流程只供本機 Demo，沒有銀行付款、身份驗證或持久化交易。

## API 與 Live 模式

整合服務只綁定本機。每筆交易建立後保存於單一程序的記憶體，保留最近 100 筆；重新啟動後需重填。語音與客服用交易 ID 讀取原始資料。

| 路由 | 輸入與輸出 |
| --- | --- |
| `POST /api/transactions` | JSON 接收 `recipient`、`account`（`DEMO-####`）、`amount`（字串）、`currency`、`purpose`、`intent`（`transfer`）、`designated`。回傳固定交易資料與 `id`。 |
| `GET /api/transactions/{id}/risk` | 回傳 `forest`、`payer` 分數與 `high`，缺少結果時回傳 `null`。 |
| `POST /api/transactions/{id}/voice/mock?scenario=match` | 選 `match`、`mismatch`、`unclear`，回傳 `transcript`、`transaction_intent`、`verification`。 |
| `POST /api/transactions/{id}/voice` | Live 接受 multipart `file`。後端從原始交易組出 `bank_recipient`、`bank_amount`、`bank_currency`、`bank_purpose`、`bank_transaction_type` 並送至已驗收的 `/process`。 |
| `POST /api/transactions/{id}/support` | JSON 接收 `reason` 和 `question`，回傳 `reply`；只提供理解與下一步。 |

語音結果使用 `verification.overall_status` 和 `comparisons`。逾時、限流、非預期回應均保留待確認，`transaction_authorized` 維持 `false`。語音的獨立 API 模式另見 [語音模組 README](../voice_transaction_verification/README.md)。

需要 Live 前先協調全隊並取得同意。環境以根目錄忽略的 `.env` 設定 `AWS_BEARER_TOKEN_BEDROCK`、`AWS_DEFAULT_REGION=us-east-1`、`AWS_REGION=us-east-1`、`BEDROCK_MODEL_ID=amazon.nova-lite-v1:0`、`BEDROCK_REQUESTS_PER_MINUTE=1`。使用三個 Terminal 並啟用同一虛擬環境：

```sh
# Terminal 1，在 voice_transaction_verification/，ffmpeg 已在 PATH
python -m uvicorn main:app --host 127.0.0.1 --port 8001 --workers 1

# Terminal 2，在 repository 根目錄，客服整合停用 SDK 重試
FINFINITY_SINGLE_ATTEMPT=1 python -m uvicorn app.main:app --host 127.0.0.1 --port 8002 --workers 1

# Terminal 3，在 repository 根目錄
FINFINITY_MODE=live python -m uvicorn integration.main:app --host 127.0.0.1 --port 8080 --workers 1
```

整合入口對語音與客服共用單筆呼叫及完成後 65 秒冷卻。此規則只涵蓋經此程序代理的請求。測試期間由一個人操作，不從其他頁面直接呼叫兩支上游 API。重新啟動後仍需遵守前一筆呼叫的間隔。保留本機地址，只上傳完全合成的音檔與虛構文字。

## 驗收與已知限制

從根目錄可執行 `python -m pytest -q integration/test_api.py`。語音回歸測試請在 `voice_transaction_verification/` 執行 `python -m pytest -q`，避免根目錄和子專案內的同名模組混用。三個瀏覽器案例已用 Mock 驗收，以及客服轉介、手機尺寸畫面與 NFC 模擬回傳。整合版 Live 路徑已用 Mock 上游測試，先前獨立語音服務的真實 AWS 驗收位於 `5ce85a1`。競賽期間僅在團隊確認時另做 Live 整合彩排。

請用 `integration/requirements.txt` 安裝整合環境。舊的 `requirements_risk.txt` 仍有既有的合併衝突標記，整合流程無須依賴它。
