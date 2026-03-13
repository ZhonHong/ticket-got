# Ticket-Got 搶票機器人系統

自動搶票機器人，支援 KKTIX、寬宏售票、拓元售票、Ticket Plus 四大售票平台。

## 功能

- 自動登入售票平台帳號
- 關鍵字比對自動選擇票種/區域/票數
- 驗證碼自動辨識（ddddocr 本地 OCR + 圖片增強前處理）
- 票售完自動刷票重試（指數退避 + 隨機抖動 + 超時控制）
- 搶到票後停留付款頁面供手動完成付款
- 搶票成功桌面通知 + 音效提醒
- 仿人類操作（隨機延遲、貝茲曲線滑鼠軌跡、隨機打字速度、自然滾動）
- 反偵測（playwright-stealth、隨機 UA/視窗、WebDriver 特徵隱藏、WebGL 偽裝）
- Web 前端即時監控搶票狀態 + WebSocket 即時日誌

## 技術

| 項目 | 技術 |
|------|------|
| 後端 | Python 3.9+ / FastAPI / WebSocket |
| 前端 | React 18 / TypeScript / Vite / Tailwind CSS |
| 瀏覽器自動化 | Playwright + playwright-stealth |
| 驗證碼辨識 | ddddocr (本地 OCR) |

## 快速開始

### 1. 後端

```bash
cd backend
python3 -m venv venv
source venv/bin/activate    # Windows: venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
python main.py
```

後端啟動於 http://127.0.0.1:8000

### 2. 前端

```bash
cd frontend
npm install
npm run dev
```

前端啟動於 http://localhost:5173

### 3. 使用

1. 開啟 http://localhost:5173
2. 選擇售票平台（拓元/KKTIX/寬宏/Ticket Plus）
3. 貼上活動網址
4. 輸入票種關鍵字（如「VIP」「A區」）和票數
5. 輸入該平台的帳號密碼
6. 點擊「建立任務」→「開始搶票」
7. 搶到票後在彈出的瀏覽器中手動完成付款

## 環境變數

可在 `backend/.env` 設定（或使用 `TG_` 前綴的環境變數）：

| 變數 | 預設值 | 說明 |
|------|--------|------|
| TG_DEBUG | false | 開啟除錯模式 |
| TG_BROWSER_HEADLESS | false | 無頭模式（建議保持 false） |
| TG_CAPTCHA_MAX_RETRIES | 5 | 驗證碼最大重試次數 |
| TG_RETRY_MAX_ATTEMPTS | 100 | 刷票最大重試次數 |
| TG_RETRY_BASE_DELAY | 0.5 | 重試基礎延遲（秒） |
| TG_RETRY_MAX_DELAY | 5.0 | 重試最大延遲（秒） |

## 專案結構

```
ticket-got/
├── backend/
│   ├── main.py              # FastAPI 進入點
│   ├── config.py            # 設定管理（pydantic-settings）
│   ├── requirements.txt
│   ├── core/
│   │   ├── browser.py       # Playwright 瀏覽器管理 + 反偵測
│   │   ├── humanize.py      # 仿人類操作（貝茲曲線滑鼠、隨機打字）
│   │   ├── captcha.py       # ddddocr 驗證碼辨識 + 圖片前處理
│   │   └── retry.py         # 刷票重試引擎（指數退避 + 超時）
│   ├── platforms/
│   │   ├── base.py          # 搶票流程抽象基底類別
│   │   ├── tixcraft.py      # 拓元售票
│   │   ├── kktix.py         # KKTIX
│   │   ├── kham.py          # 寬宏售票
│   │   └── ticketplus.py    # Ticket Plus
│   ├── api/
│   │   ├── routes.py        # REST API + WebSocket
│   │   └── websocket.py     # WebSocket 連線管理
│   └── models/
│       └── schemas.py       # Pydantic 資料模型
├── frontend/
│   ├── src/
│   │   ├── pages/Dashboard.tsx     # 主控台
│   │   ├── components/
│   │   │   ├── TaskForm.tsx        # 搶票任務表單
│   │   │   ├── TaskCard.tsx        # 任務卡片（即時狀態）
│   │   │   ├── LogViewer.tsx       # 操作日誌
│   │   │   └── StatusBar.tsx       # 連線狀態
│   │   ├── hooks/
│   │   │   ├── useWebSocket.ts     # WebSocket（自動重連）
│   │   │   └── useNotification.ts  # 桌面通知 + 音效
│   │   ├── services/api.ts         # HTTP API 客戶端
│   │   └── types.ts                # TypeScript 型別
│   └── ...
└── README.md
```

## 注意事項

- 本工具僅供學習研究用途
- 請遵守各售票平台的使用條款
- 驗證碼辨識準確率約 70-85%，複雜驗證碼可能需要多次重試
- 各平台介面可能會更新，需要定期維護選擇器
- Google reCAPTCHA 需手動在瀏覽器中解決
