# TruthCourt AI

TruthCourt AI 是一個 `FastAPI + React` 的多代理假訊息查核法庭 demo。  
使用者貼上一段可疑訊息後，系統會依序執行：

1. `Claim Extractor`
2. `Rhetoric Analyzer`
3. `Evidence Searcher`
4. `Evidence Verifier`
5. `Red Team`
6. `Judge Agent`

前端會即時顯示每個 agent 的狀態，後端則透過 SSE 串流中間結果與最終報告。

## Backend

```powershell
cd C:\Users\Hao\Desktop\AI
.\.venv\Scripts\activate
cd backend
uvicorn app.main:app --reload
```

API:

- `POST /api/analyze`
- `GET /api/analyze/{job_id}`
- `GET /api/analyze/{job_id}/stream`

## Frontend

```powershell
cd C:\Users\Hao\Desktop\AI\frontend
npm install
npm run dev
```

預設前端網址為 `http://localhost:5173`，後端網址為 `http://127.0.0.1:8000`。

## Tests

```powershell
cd C:\Users\Hao\Desktop\AI
.\.venv\Scripts\python -m pytest backend\tests
```

## Notes

- 第一版採白名單可信來源過濾。
- 沒找到證據時，系統會保留「證據不足」而不是直接判定為假。
- 此專案定位為查核輔助與媒體識讀展示原型，不提供法律或醫療定論。
