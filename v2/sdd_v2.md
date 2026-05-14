**Technical Discovery: before finished Software Design Document (SDD)**
- [ ] 有哪些現成的開源工具或服務做了類似的事？
- [ ] 應該用哪些套件？版本相容性如何？
- [ ] 資料是透過 REST API、WebSocket、還是 HTML 爬取？
- [ ] 回傳的是 JSON、XML、還是需要解析 HTML？
- [ ] 需要 API Key 嗎？有無速率限制（Rate Limit）？
- [ ] 有無 SQL Injection、敏感資料外洩、IP 封鎖等風險？
- [ ] 爬蟲是否違反 ToS (Terms of Service)？資料使用是否合規？
- [ ] 目標環境是本地、Docker、還是雲端？


# Software Design Document (SDD) - CryptoCheck CLI

## 1. 專案概覽（Project Overview）

*   **程式名稱：** CryptoCheck CLI (`main.py`)
*   **版本：** v2.0
*   **一句話描述（Elevator Pitch）：** 一款基於 Python 的輕量級命令列工具，透過併發請求（Concurrent Requests）與智慧容錯機制，即時從 Binance、MEXC、OKX、Pionex 獲取 BTC, ETH, BNB, TRUMP 等加密貨幣對 USDT/USDC 的最新報價。
*   **目標使用者：**
    *   **加密貨幣投資者：** 需快速、跨交易所比對特定交易對（包含迷因幣）最新價格與流動性狀態的使用者。
    *   **學生/初學者：** 作為學習 Python 物件導向設計（OOP）、REST API 串接、併發處理（`ThreadPoolExecutor`）與 CLI 架構設計的優良入門專案。
*   **核心價值：** 打造一支單檔 Python 腳本，具備高內聚、低耦合的模組化設計。支援自訂幣種與交易所，並在終端機以視覺化表格輸出即時價格與狀態。
*   **技術堆疊與規模：**
    *   **CLI 框架：** `argparse`
    *   **程式碼規模：** 約 200–500 行
*   **Architectural & Extensibility Design：**
    1.  **多型與標準化 (Polymorphism & Normalization)：** 實作抽象基礎類別 `BaseExchange`，強制子類別實作 `normalize_symbol(base, quote)` 方法。例如將 `BTC` 與 `USDT` 轉換為 Binance 的 `BTCUSDT`、OKX 的 `BTC-USDT` 或 MEXC 的 `BTC_USDT`。
    2.  **High Availability & Fallback：** 針對公開 REST API 實作 Base URL 切換機制（例如 Binance 的 `api.binance.com`, `api1.binance.com`）。當主節點 Timeout 時，自動重試備用節點。
    3.  **迷因幣邊界處理 (Meme Coin Edge Cases)：** 針對 TRUMP 等可能未在所有交易所上架的幣種，具備優雅的錯誤處理（Error Handling），將狀態標記為 `Not Listed` 而非拋出系統例外。
    4.  **Concurrency & Rate Limiting：** 採用 `concurrent.futures.ThreadPoolExecutor` 平行發送 HTTP 請求以極大化 I/O 吞吐量。同時，為避免觸發交易所的 API 速率限制（Rate Limits），系統將實作**併發上限控制（Concurrency Capping）**，將執行緒池的 `max_workers` 限制在安全範圍（如 5-10），確保在大量查詢時既能保持高效，又不會被伺服器封鎖。

---

## 2. CLI 介面規格（Interface Specification）

Command-line interface follows standard POSIX conventions.

### `python main.py [options]`
| 參數 (短/長) | 型別 | 預設值 | 說明 | 範例 |
|---|---|---|---|---|
| `-b`, `--base` | String | `BTC,ETH,BNB,TRUMP` | 欲查詢的基礎幣種（Base Coin），以逗號分隔 | `-b BTC,SOL,TRUMP` |
| `-q`, `--quote` | String | `USDT,USDC` | 欲查詢的計價幣種（Quote Coin），以逗號分隔 | `-q USDT,FDUSD` |
| `-e`, `--exchange`| String | `Binance,OKX,MEXC,Pionex` | 欲查詢的交易所，以逗號分隔 | `-e Binance,OKX` |
| `-o`, `--output` | String | `table` | output format: `table`, `json`, `csv`（若啟用 `--tui` 則忽略此設定） | `-o json` |
| `-v`, `--verbose` | Flag | `False` | 啟用詳細日誌（輸出 API 切換與錯誤細節至 stderr） | `-v` |
| `-h`, `--help` | Flag | N/A | 顯示說明文件與可用參數 | `-h` |
| `-w`, `--watch`| Flag | `False` | 啟用 daemon mode: according to --interval 設定的週期，持續發起 Polling 並刷新終端機輸出，直到接收到中斷訊號（`SIGINT`）| `-w` |
| `-i`, `--interval`| Integer | 10 | Polling interval in daemon mode, only valid at when -watch is active, 為避免觸發交易所 API 速率限制，系統強制最低下限為 1 秒。| `-i 15`|
| `--tui` | Flag | `False` | 啟用基於 `textual` 的終端機圖形化使用者介面（Terminal UI），提供動態互動式儀表板 | `--tui` |
| `--db` | String | None | 指定 SQLite 資料庫的連線字串或檔案路徑，啟用關聯式資料庫持久化儲存（取代單純的 CSV 寫入） | `--db sqlite:///prices.db` |
| `--alert`| Float | None | 桌面通知Threshold：當查詢的任一交易對價格**低於**此設定值時，觸發系統桌面通知（最多觸發 5 次） | `-b BTC --alert 65000.0` |
| `--sort` | String | `symbol`| 排序策略切換：可選 `symbol` (依幣種), `latency` (依延遲), `spread` (依價差大小) | `--sort latency` |

---

## 3. 資料模型（Data Model）

### `CryptoResult` (DataClass)
用於封裝單次 API 查詢的標準化結果，確保跨交易所的資料結構一致性。

| 欄位名稱 | 型別 | 說明 | 必填 | 預設值 |
|---|---|---|---|---|
| `exchange` | String | 交易所名稱（如 Binance） | 是 | 無 |
| `base_coin` | String | 基礎幣種（如 BTC） | 是 | 無 |
| `quote_coin`| String | 計價幣種（如 USDT） | 是 | 無 |
| `symbol` | String | 交易所專屬的交易對格式（如 BTC-USDT）| 是 | 無 |
| `price` | Float/String | 最新成交價（若失敗則為 `—`） | 否 | `—` |
| `status` | String | 狀態碼：`ok`, `not_listed`, `timeout`, `error` | 否 | `pending` |
| `latency_ms`| Integer | API 回應延遲（毫秒） | 否 | `0` |

### `SpreadAnalysis` (DataClass) - *[v2.0 新增]*
Used to encapsulate cross-exchange spread analysis results.

| 欄位名稱 | 型別 | 說明 |
|---|---|---|
| `pair` | String | 交易對名稱（如 BTC/USDT） |
| `max_exchange` | String | 最高價來源交易所 |
| `max_price` | Float | 最高價格 |
| `min_exchange` | String | 最低價來源交易所 |
| `min_price` | Float | 最低價格 |
| `abs_spread` | Float | 絕對價差 (max - min) |
| `rel_spread_pct`| Float | 相對價差百分比 ((abs / min) * 100) |

**JSON 輸出結構規範:**
當使用 `-o json` 時，根節點必須包含 `summary` 與 `results`。`summary` 需精確包含 `total`, `succeeded`, `warnings` (對應 not_listed), `failed` 以及 `spreads` 陣列。在 `--watch` 模式下，必須採用 **JSON Lines (JSONL)** 格式，單行輸出並強制 Flush stdout。

---

## 4. Module Design

嚴格遵守物件導向的**策略模式（Strategy Pattern）**與**單一職責原則（SRP）**。

### 4.1 程式主流程圖（Flowchart）
```mermaid
classDiagram
    class CryptoCheckCLI {
        +parse_args()
        +run()
        +format_output(results: List[CryptoResult])
    }
    
    class SpreadAnalyzer {
        +analyze_spreads(results: List[CryptoResult]) List[SpreadAnalysis]
        +format_summary() str
    }

    class CLIController {
        +run_tui()
        +run_cli()
    }
    
    class TextualUI {
        +render_dashboard(results)
    }

    class AlertManager {
        +check_and_notify(spreads: List[SpreadAnalysis], threshold: float)
    }

    class BaseLogger {
        <<Interface>>
        +open()
        +append_results()
        +close()
    }

    class CSVLogger {
        +open(path: str)
        +append_results(results: List[CryptoResult], timestamp: datetime)
        +close()
    }

    class SQLiteLogger {
        +append_results(results) %% 將資料寫入關聯式資料庫
    }

    class CryptoFetcher {
        -exchanges: List[BaseExchange]
        +fetch_all(bases, quotes) List[CryptoResult]
    }
    
    class BaseExchange {
        <<Abstract>>
        +name: str
        +base_urls: List[str]
        +normalize_symbol(base: str, quote: str) str*
        +fetch_price(base: str, quote: str) CryptoResult
        -request_with_fallback(endpoint: str) dict
    }
    
    class BinanceExchange {
        +normalize_symbol(base, quote) str
        +parse_response(data) float
    }
    
    class OKXExchange {
        +normalize_symbol(base, quote) str
        +parse_response(data) float
    }
    
    class MEXCExchange {
        +normalize_symbol(base, quote) str
        +parse_response(data) float
    }

    class BybitExchange {
        +normalize_symbol(base, quote) str
        +parse_response(data) float
    }

    BaseLogger <|-- CSVLogger
    BaseLogger <|-- SQLiteLogger

    CLIController --> TextualUI : Uses (if --tui)
    CLIController --> BaseLogger : Uses
    CLIController --> AlertManager : Uses

    CryptoCheckCLI --> SpreadAnalyzer : Uses
    CryptoCheckCLI --> CSVLogger : Uses
    CryptoCheckCLI --> CryptoFetcher : Orchestrates
    CryptoFetcher --> BaseExchange : Uses ThreadPoolExecutor
    BaseExchange <|-- BinanceExchange : Inherits
    BaseExchange <|-- OKXExchange : Inherits
    BaseExchange <|-- MEXCExchange : Inherits
    BaseExchange <|-- BybitExchange : Inherits
```
*(註：PionexExchange 亦繼承自 BaseExchange，圖中省略以保持簡潔)*

> **`CryptoFetcher` 模組規格：**
> 負責調度所有交易所的 API 請求。內部必須實例化 `ThreadPoolExecutor`，並將 `max_workers` 參數預設為 `5`（可依據實際測試調整）。此設計旨在限制瞬間發出的 TCP 連線數，作為應用層級的基礎速率限制（Rate Limiting）手段。

> **Lifecycle & Refresh Strategy of CLI(command line)：**
> 當啟用 `--watch` 模式時，`CryptoCheckCLI.run()` 將從 Single-shot 轉變為 Event Loop。
> 1. **Graceful Shutdown:** main loop 必須由 `try...except KeyboardInterrupt` 包覆。當捕捉到 `Ctrl+C`(`SIGINT`) 時，系統應攔截 Traceback，安全釋放 `ThreadPoolExecutor` 資源，並於 stdout 印出 `[Info] Monitoring stopped by user.` 後以退出碼 `0` 結束。
> 2. **Display Refresh Strategy:** 
>    - **Table 格式:** 每次輪詢前，應利用跨平台清空指令（如 `os.system('cls' if os.name == 'nt' else 'clear')`）或 ANSI Escape Codes 重置終端機游標，以減輕（mitigate）畫面閃爍（Flickering）並避免輸出過度冗長。
>    - **JSON 格式:** 若在監控模式下持續輸出 JSON，應採用 **JSON Lines (JSONL)** 格式（即每行一個獨立的 JSON 物件），而非破壞標準 JSON 的陣列結構，以利後續資料流（Data Stream）的解析與追加（Append）。
>    - **CSV 格式:** 採追加模式（Append Mode），且僅在檔案初始化或首次輸出時寫入標頭列（Header Row）。
> 3. **Idempotent I/O Operations & Fail-fast:** 針對 `--log-file` 與 `--db` 的寫入，需具備冪等性（Idempotence）的標頭寫入邏輯，僅在檔案不存在或大小為 0 時寫入 Header，後續皆採 Append 模式。**此外，系統必須在啟動階段（CLI 參數解析後）立即執行 Directory Pre-check。若目標路徑的父目錄不存在，應遵循 Fail-fast 原則，於終端機輸出錯誤提示並以退出碼 `2` 拒絕啟動。**

> **系統延伸擴充 (System Extensions):**
> 1. **資料庫抽離 (DB Upgrade):** 引入 `BaseLogger` 介面，實作 `SQLiteLogger`。使用者可透過 `--db` 參數無縫切換儲存媒介，而不影響主迴圈邏輯。
> 2. **UI 雙軌制 (UI Extension):** 系統支援標準 stdout 與 `textual` TUI 雙模式。當啟用 TUI 時，資料流將導向非同步的畫面更新渲染器，提供類似 `htop` 的動態監控儀表板。
> 3. **通知模組 (Notification):** 獨立的 `AlertManager` 負責監聽 `SpreadAnalyzer` 的輸出，若超過閥值，則呼叫作業系統底層 API（如 `plyer` 套件）發送系統級 Desktop Notification。
> 4. **快取演算法 (Algorithm Change):** 於 `request_with_fallback` 中實作 2 秒 TTL Cache 演算法，避免 Watch 模式下的高頻無效網路 I/O。

> **防禦性依賴管理 (Defensive Dependency Management):**
> 針對 `--tui`, `--db`, `--alert` 等依賴外部第三方套件的延伸功能，系統採用**動態載入（Dynamic Import）**與**延遲載入（Lazy Loading）**機制。若使用者啟用該功能但未安裝對應套件，系統將捕捉 `ImportError`，並於終端機輸出友善提示（例如：`"Error: Missing optional dependency. Please run 'pip install textual' to use --tui"`），隨後以退出碼 `2` 安全結束，防止拋出 Python 原始的 Traceback 堆疊。

### 4.2 模組互動時序圖（Sequence Diagram）
```mermaid
sequenceDiagram
    autonumber
    actor User
    participant TUI as TextualUI
    participant Analyzer as SpreadAnalyzer
    participant Alert as AlertManager
    participant Logger as Baselogger
    participant CLI as CryptoCheckCLI
    participant Fetcher as CryptoFetcher
    participant Pool as ThreadPoolExecutor
    participant Exchange as BaseExchange (Subclass)

    User->>CLI: run() / 輸入 CLI 指令
    CLI->>CLI: 解析參數與驗證 (Fail-fast 檢查)
    
    alt 如果啟用 TUI 模式(--tui mode)
        CLI->>Fetcher: __init__(exchanges)
        CLI->>TUI: run_dashboard(fetcher, bases, quotes)
        Note right of TUI: TUI 內部自行管理資料獲取與畫面渲染迴圈
    else 標準 CLI
        opt 如果啟用日誌寫入 (--log-file or --db)
            CLI->>Logger: open(path)
            Note right of Logger: 依據 --db 或 --log-file 實例化 SQLiteLogger 或 CSVLogger
        end
        
        opt 如果啟用通知 (--alert)
            CLI->>Alert: __init__(max_alerts=5)
        end
        
        CLI->>Fetcher: __init__(exchanges, max_workers=5)
    
        loop Polling Daemon(Watch Mode)
            CLI->>Fetcher: fetch_all(bases, quotes)
            Fetcher-->>CLI: 回傳 List[CryptoResult]
            
            CLI->>CLI: _sort_results(results, sort_by)
            CLI->>Analyzer: analyze_spreads(results)
            Analyzer-->>CLI: 回傳 List[SpreadAnalysis]
            
            CLI->>CLI: format_output(results, spreads, format)
            CLI-->>User: 刷新終端機輸出 (Table / JSONL)

            opt 如果啟用日誌
                CLI->>Logger: append_results(results, timestamp)
            end

            opt 如果啟用通知 `--alert`
                CLI->>Alert: check_and_notify(results, threshold)
            end
            opt 若為 Watch Mode
                CLI->>CLI: time.sleep(interval)
            end

            break 當使用者按下 Ctrl+C (SIGINT)
                User->>CLI: KeyboardInterrupt
                CLI-->>User: 印出 "Monitoring stopped by user."
            end
        end

        CLI->>Logger: close() (於 finally 區塊執行)
        CLI->>CLI: sys.exit(exit_code) 
        
    end
```
### 4.3 Adapter Pattern & Data Normalization

由於各家加密貨幣交易所缺乏統一的 API 標準，本系統在 `BaseExchange` 的子類別中實作了 Adapter Pattern，以隔離外部 API 的變動性。

1. **Field Normalization:**
   各交易所對於「最新成交價」的 JSON 鍵值命名不一（例如：Binance 使用 `price`，OKX 使用 `last`，Pionex 使用 `close`）。子類別的 `parse_price()` 方法必須負責將這些異質資料萃取並轉型為標準的 `String` 格式。
2. **Business Logic Error Mapping:**
   系統定義了標準狀態碼 `not_listed` 來表示交易對未上架。然而，各交易所的表現形式不同：
   * **HTTP 狀態碼層級:** Binance 與 MEXC 在找不到幣種時會回傳 HTTP 404/400，此類錯誤由 `BaseExchange.request_with_fallback()` 統一攔截並映射為 `not_listed`。
   * **Application Payload:** Bybit 與 Pionex 即使找不到幣種，仍會回傳 HTTP 200 OK。此時必須由子類別的 `parse_price()` 檢查 JSON 內容（如 Bybit 的 `retCode != 0` 或 Pionex 的 `result == false`），並主動拋出 `ValueError("not_listed")`。父類別的 `fetch_price()` 會捕捉此特定例外，並正確標記狀態，避免誤判為一般的 `parse_error`。
---
## 5. Error Handling

| 情境 (Scenario) | 觸發條件 | 預期行為 (Expected Behavior) | 狀態標記 (Status) | 退出碼 (Exit Code) |
|---|---|---|---|---|
| **API 節點超時** | 主 Base URL 請求超過 3 秒無回應 | 觸發 Fallback 機制，自動切換至陣列中的下一個 Base URL 進行重試。 | 若最終成功則為 `ok` | 0 |
| **網路徹底斷線** | 所有 Fallback URLs 皆 Timeout | 捕捉 `requests.exceptions.RequestException`，記錄錯誤。 | `timeout` | 1 (部分失敗) |
| **幣種未上架** | API 回傳 404 或特定錯誤碼（如 TRUMP 在某交易所無交易對） | 捕捉並辨識 API 錯誤訊息，視為正常業務邏輯的一部分。 | `not_listed` | 0 (視為成功執行) |
| **API 格式變更** | JSON 解析失敗 (`KeyError`) | 捕捉 `Exception`，避免程式崩潰，於 verbose 模式輸出 traceback。 | `parse_error` | 1 (部分失敗) |
| **參數輸入錯誤** | 使用者輸入不支援的交易所名稱 | CLI 解析階段即攔截，提示可用選項。 | N/A | 2 (CLI 錯誤) |
| **觸發速率限制 (Rate Limited)** | API 回傳 HTTP 429 (Too Many Requests) 或 418 (I'm a teapot) | 捕捉特定 HTTP 狀態碼。若實作進階功能，可讀取 `Retry-After` Header 進行指數退避（Exponential Backoff）重試；若無，則記錄警告並標記該次查詢失敗。 | `rate_limited` | 1 (部分失敗) |
| **監控模式頻率過高** | 使用者設定 `--interval < 1` | 於 CLI 參數解析階段即刻攔截（Fail-fast），提示 `Interval must be at least 1 second.`。 | N/A | 2 (CLI 錯誤) |
| **使用者主動中斷** | 在 `--watch` 模式下按下 `Ctrl+C` (`SIGINT`) | 捕捉 `KeyboardInterrupt`，orchestrate a safe shutdown of the thread pool，avoid to print Python Traceback，並輸出友善提示。 | N/A | 0 (正常結束) |
| **監控中觸發速率限制** | `--watch` 模式下因長時間輪詢導致 HTTP 429 | 嚴格遵守 `max_workers` 限制。單次任務標記為 `rate_limited`，主迴圈不崩潰，並於下一個 interval 繼續嘗試。 | `rate_limited` | 0 (迴圈持續運行) |
| **延伸套件缺失** | 使用者加上 `--tui` 或 `--alert` 參數，但環境中未安裝 `textual` 或 `plyer` | 捕捉 `ImportError` 或 `ModuleNotFoundError`，攔截 Traceback，提示使用者安裝對應套件。 | N/A | 2 (CLI 錯誤) |

> **[補充] Exit Code & Failure Definition:**
> *   **Success (`ok`)**: 成功取得報價。
> *   **Warning (`not_listed`)**: 幣種未上架，屬於預期內的業務邏輯，**不計入系統失敗 (Failed)**。
> *   **Failed (`timeout`, `error`, `parse_error`)**: 網路或解析異常，計入系統失敗。
> *   **Exit Code 邏輯**: 
>     *   `0`: 全部 `Success` 或 `Warning`（無任何 `Failed`）。
>     *   `1`: 發生 Partial Failure（部分 `Failed`）或全部 `Failed`。
>     *   `2`: CLI 參數錯誤或目錄不存在（Fail-fast 攔截）。

---

## 6. Test Cases

| # | 測試情境 | 輸入指令 | 預期輸出 | 通過條件 |
|---|---|---|---|---|
| 1 | **預設執行** | `python main.py` | 輸出包含 BTC, ETH, BNB, TRUMP 對 USDT/USDC 在四個交易所的價格表格。 | 退出碼 `0`，表格格式正確，無 Python Exception。 |
| 2 | **特定幣種查詢** | `python main.py -b SOL -q USDC -e Binance` | 僅顯示 Binance 的 SOL/USDC 價格。 | 輸出列數僅有 1 列資料，且 Symbol 顯示為 `SOLUSDC`。 |
| 3 | **迷因幣未上架測試** | `python main.py -b TRUMP -e Binance` | 表格中 Binance 的 TRUMP 交易對狀態顯示為 `not_listed` 或 `✗`。 | 程式不崩潰，退出碼 `0`，狀態正確標示。 |
| 4 | **JSON 輸出整合** | `python main.py -b BTC -o json` | 輸出標準 JSON 格式字串，包含 `results` 與 `summary`。 | 可被 `jq` 工具成功解析，退出碼 `0`。 |
| 5 | **無效交易所防呆** | `python main.py -e FakeDEX` | 終端機顯示錯誤提示：`invalid choice: 'FakeDEX'`。 | 退出碼 `2`，程式在發送任何網路請求前終止。 |
| 6 | **監控模式非法間隔** | `python main.py -w --interval 0.5` | 終端機顯示錯誤提示：`error: argument -i/--interval: minimum value is 1`。 | 退出碼 `2`，程式在發送任何網路請求前終止。 |
| 7 | **監控模式優雅中斷** | `python main.py -w -i 5` (執行後按 `Ctrl+C`) | 畫面刷新至少一次後，捕捉到中斷訊號，印出 `Monitoring stopped by user.` 並返回命令提示字元。 | 退出碼 `0`，無 `KeyboardInterrupt` 錯誤堆疊印出。 |
| 8 | **TUI 套件缺失防呆** | 在未安裝 textual 的環境執行 `python main.py --tui` | 終端機顯示錯誤提示：`Missing dependency. Please install textual to use TUI mode.` | 退出碼 `2`，程式安全終止，無 Traceback。 |
| 9 | **API 解析錯誤測試 (Parse Error)** | *(模擬測試)* 暫時將 `BinanceExchange.parse_price` 中的 `data["price"]` 改為 `data["wrong_key"]` 後執行 `python main.py -e Binance` | 表格中狀態顯示為 `✗ parse_error`，且底部統計顯示 `Failed: 4`。 | 捕捉到 `KeyError`，最終退出碼為 `1`。 |
| 10 | Directory Pre-Check Failed | `python main.py --watch --log-file /fake_dir/prices.csv` | 終端機顯示錯誤提示：Error: The directory '/fake_dir' for log file does not exist. | 立即終止，退出碼 `2`，不產生 Python Traceback。

## 7. Backward Compatibility

### 保留的 v1.0 介面

| v1.0 指令 | v2.0 行為 | 是否相容 |
|---|---|---|
| `python main.py` | 行為不變,Bybit 不出現在預設查詢清單中 | ✅ 完全相容 |
| `python main.py -o json \| jq '.results[0].price'` | v2.0會在'summary'欄位新增'spreads'屬性，但指令只存取'results'欄位 | ✅ 完全相容 |
| `python main.py -o csv` | 輸出格式不變 | ✅ 完全相容 |
|`python main.py -e FakeDEX` | exit code=2(same as v1.0) |✅ 完全相容 |


### 破壞性變更（Breaking Changes）— Optional
> 本版本無 Breaking Changes。

### 遷移策略（Migration Strategy）— Optional
- **相依套件遷移：** v2.0 引入了新的延伸功能（TUI, Click, DB），請使用者執行 `pip install -r requirements_v2.txt` 以獲取 `textual`, `click`, `plyer` 等新套件。
- **日誌儲存遷移：** 若使用者希望從 v1.0 的單次 CSV 輸出遷移至長期儲存，只需在既有指令後方加上 `--watch --db sqlite:///crypto.db`，系統將自動初始化關聯式資料庫結構，無需額外執行 Schema 建立腳本。



### [Technical Tips]
在實作 `CryptoFetcher` 時，你可以參考以下 Python 語法來整合 `ThreadPoolExecutor` 與速率控制，並處理 429 錯誤：

```python
import concurrent.futures
import requests
import time

class CryptoFetcher:
    def __init__(self, max_workers: int = 5):
        # 限制最大併發數，作為基礎的 Rate Limiting
        self.max_workers = max_workers

    def fetch_all(self, tasks):
        results =[]
        # 使用 context manager 確保執行緒池正確關閉
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # 將任務提交給執行緒池
            future_to_task = {executor.submit(self._safe_fetch, task): task for task in tasks}
            
            for future in concurrent.futures.as_completed(future_to_task):
                try:
                    result = future.result()
                    results.append(result)
                except Exception as exc:
                    # 處理非預期的嚴重崩潰
                    print(f"Task generated an exception: {exc}")
        return results

    def _safe_fetch(self, task):
        '''encapsulate single request to process error like HTTP 429'''
        # 這裡假設 task 是一個包含 url 等資訊的物件或字典
        try:
            response = requests.get(task['url'], timeout=5)
            
            # 針對 HTTP 429 進行特化處理
            if response.status