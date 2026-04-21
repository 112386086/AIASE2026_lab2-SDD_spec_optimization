# AI 評分回饋

**github_id**: `112386086`　|　**應用類別**: crypto_price_tracking

## 評分結果

| 項目 | 分數 |
|------|------|
| **最終分數（校準後，[60,100]）** | **92.0** |
| 加權原始總分（融合兩模型，0–105） | 83.92 |
| 創新度（權重 15） | 62.5 |
| SDD v1 品質（權重 10） | 84.0 |
| 細節完成度（權重 5） | 78.0 |
| 需求匹配（權重 20） | 88.0 |
| v2 完整度（權重 20） | 78.5 |
| 向下相容（權重 20） | 88.5 |
| 驚喜度（權重 15） | 75.0 |

## 雙模型評分（Sonnet 4.6 × GPT-5.4 mini）

- **Claude Sonnet 4.6**: 83.80　（raw_weighted / 105）
- **OpenAI GPT-5.4 mini**: 84.05　（raw_weighted / 105）
- **兩模型差距**: 0.25

## Phase 1 評語（v1.0 SDD + CLI 實作）

### 創新度（權重 15）
- **Sonnet (62 分)**: 相較 crypto_tracker 低 anchor（單純查詢單一交易所），本作品實作 BaseExchange 策略模式支援 4 家交易所、ThreadPoolExecutor 併發控制（max_workers=5）、多層 Fallback URL 切換、以及迷因幣 not_listed 邊界處理；但高 anchor 水準通常含持久化、歷史追蹤或投組分析，本作品 v1.0 僅單次查詢無儲存，創新幅度屬中上。
- **GPT (63 分)**: 屬於 finance_tool/stock_fx_quote_cli 邊界；相較低 anchor 的單純行情查詢，多了多交易所策略模式、fallback 與併發。

### SDD v1 品質（權重 10）
- **Sonnet (82 分)**: SDD 含 9 節（概覽/CLI規格/資料模型/模組架構/錯誤處理/測試案例），Mermaid classDiagram 含 CryptoCheckCLI、CryptoFetcher、BaseExchange、BinanceExchange、OKXExchange、MEXCExchange 共 6 節點，CLI 參數表格完整（6 參數含型別/預設/說明/範例），CryptoResult dataclass 欄位 7 個含型別與必填說明，退出碼規格明確（0/1/2），品質整體良好，但 Pionex 僅在文字備註提及未入圖。
- **GPT (86 分)**: v1 有 6 大章節齊全，含 1 個 Mermaid classDiagram；CLI 規格、資料模型與錯誤表清楚，main.py 也對應。

### 細節完成度（權重 5）
- **Sonnet (78 分)**: 測試案例 5 個，涵蓋預設執行、特定幣種、迷因幣未上架（not_listed）、JSON 輸出、無效交易所防呆等邊界場景，且 main.py 實作與 SDD 規格一致（如 normalize_symbol、fallback 機制、exit code）；錯誤處理規格表格涵蓋 6 種情境含 HTTP 429/418 Rate Limit；不足處為 parse_error 狀態在測試案例中無明確對應測試。
- **GPT (78 分)**: SDD 與程式大致一致，含 5 筆測試；但 partial failure/failed 統計定義不夠精準，且 JSON 實作與 SDD 的 summary 欄位略有落差。

## Phase 2 評語（v2.0 SDD + 向下相容實作）

### 需求匹配（權重 20）
- **Sonnet (88 分)**: 需求1(--watch/--interval)完整實作含優雅中斷；需求2(SpreadAnalysis dataclass + format_summary)已涵蓋；需求3(CSVLogger含timestamp、idempotent header、fail-fast目錄檢查)大致符合，但--log-file路徑不存在時缺少明確的目錄預檢邏輯(main.py直接open可能在執行時才崩潰)；需求4(BybitExchange含retCode處理、非預設清單)完整實作。整體覆蓋率高，僅需求3邊界案例3b稍弱。
- **GPT (88 分)**: v2/main.py 已覆蓋 `--watch`、`--interval`、價差分析、`--log-file` CSV 追加、Bybit；但 `requirements_v2.md` 要求的 JSONL 與 TUI/DB/alert 為延伸，未全納入。

### v2 完整度（權重 20）
- **Sonnet (85 分)**: sdd_v2.md共18節，含classDiagram(4.1)與sequenceDiagram(4.2)兩種Mermaid圖，向下相容於§7明確列表；README含v1/v2設計決策、架構比較、環境需求與執行說明六大要素；scan顯示readme_word_count=803屬中等，readme_design_decision_bullets=0略顯不足，但正文有條列說明補足。整體完備性良好。
- **GPT (72 分)**: `v2/sdd_v2.md` 具兩段 Mermaid（§4.1, §4.2）、向下相容（§7），README 也有六大章節與執行方式；但 `README.md` 缺明確六大章節標號且 `v2/main.py` 未完全落實 SDD 所述 JSONL。

### 向下相容（權重 20）
- **Sonnet (85 分)**: v1_commit_after_deadline=false，無硬規則扣分。v1測試案例1-5在v2/main.py均可通過：預設交易所清單未含Bybit(需求4c)；-b/-q/-e/-o參數介面不變；JSON輸出summary欄位新增spreads但results結構完整相容；FakeDEX防呆邏輯保留(exit 2)。sdd_v2 §7明確聲明無Breaking Changes，相容性設計完整。
- **GPT (92 分)**: scan.v1_commit_after_deadline=false，故不觸發 0 分硬規則；`README.md` §v1.0 與 `v2/sdd_v2.md` §7 明載 `python main.py` 預設清單不含 Bybit，且 `v2/main.py CryptoFetcher.EXCHANGE_MAP` 未改變 v1 預設列。

### 驚喜度（權重 15）
- **Sonnet (72 分)**: 超出需求的亮點：SQLiteLogger完整實作(BaseLogger介面設計符合OCP)；AlertManager含max_alerts上限與已通知集合去重；TextualUI動態載入防呆；--sort參數含symbol/latency/spread三策略；--db參數支援SQLite持久化；sdd_v2 §4.3 Adapter Pattern文件化各交易所錯誤映射差異(Application Payload vs HTTP層)，設計抽象層次清晰。屬於紮實的超額實作。
- **GPT (78 分)**: `v2/main.py` 的 `SpreadAnalyzer`、`SQLiteLogger`、`AlertManager`、`TextualUI` 與 `BaseExchange.request_with_fallback()` 顯示超出需求的延伸設計；`v2/sdd_v2.md` §4.3/§4.1 也有抽象化與防禦性載入。

---
*評分模型：claude-sonnet-4-6 × gpt-5.4-mini · 融合方式：兩模型 raw_weighted 平均後 rescale 到 [60, 100]*