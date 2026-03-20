


你好。看到你採用了 **SDD（Spec-Driven Development，規格驅動開發）** 的方法論來規劃這個專案，我感到非常欣慰。在我們實驗室，無論是開發 5G/6G 系統模擬器還是輕量級的資料收集工具，我都嚴格要求學生在撰寫任何一行程式碼之前，必須先產出結構嚴謹的 SDD。這不僅能大幅降低語意模糊（Semantic Ambiguity），更是確保軟體架構具備高擴充性（Extensibility）與強健性（Robustness）的基石。

針對你的需求，我已將你提供的草稿進行了學術與工程級別的潤飾（Polishing）與邏輯最佳化。這份 SDD 充分融入了**物件導向設計（OOP）**、**併發處理（Concurrency）**以及**容錯機制（Fault Tolerance）**的考量。

以下為為你量身打造的 SDD 文件：

---

### [Revised Text]

# Software Design Document (SDD) - CryptoCheck CLI

## 1. 專案概覽（Project Overview）

*   **程式名稱：** CryptoCheck CLI (`cryptocheck.py`)
*   **版本：** v1.0
*   **一句話描述（Elevator Pitch）：** 一款基於 Python 的輕量級命令列工具，透過併發請求（Concurrent Requests）與智慧容錯機制，即時從 Binance、MEXC、OKX、Pionex 獲取 BTC, ETH, BNB, TRUMP 等加密貨幣對 USDT/USDC 的最新報價。
*   **目標使用者：**
    *   **加密貨幣投資者：** 需快速、跨交易所比對特定交易對（包含迷因幣）最新價格與流動性狀態的使用者。
    *   **學生/初學者：** 作為學習 Python 物件導向設計（OOP）、REST API 串接、併發處理（`ThreadPoolExecutor`）與 CLI 架構設計的優良入門專案。
*   **核心價值：** 打造一支單檔 Python 腳本，具備高內聚、低耦合的模組化設計。支援自訂幣種與交易所，並在終端機以視覺化表格輸出即時價格與狀態。
*   **技術堆疊與規模：**
    *   **CLI 框架：** `argparse`（內建，維持單檔輕量化）
    *   **程式碼規模：** 約 200–500 行
    *   **相依套件 (requirements.txt)：**
        ```text
        requests==2.31.0
        colorama==0.4.6  # 用於終端機表格的顏色輸出（成功：綠色 / 失敗：紅色 / 警告：黃色）
        ```
*   **架構與擴充性設計（Architectural & Extensibility Design）：**
    1.  **多型與標準化 (Polymorphism & Normalization)：** 實作抽象基礎類別 `BaseExchange`，強制子類別實作 `normalize_symbol(base, quote)` 方法。例如將 `BTC` 與 `USDT` 轉換為 Binance 的 `BTCUSDT`、OKX 的 `BTC-USDT` 或 MEXC 的 `BTC_USDT`。
    2.  **高可用性與容錯 (High Availability & Fallback)：** 針對公開 REST API 實作 Base URL 切換機制（例如 Binance 的 `api.binance.com`, `api1.binance.com`）。當主節點 Timeout 時，自動重試備用節點。
    3.  **迷因幣邊界處理 (Meme Coin Edge Cases)：** 針對 TRUMP 等可能未在所有交易所上架的幣種，具備優雅的錯誤處理（Error Handling），將狀態標記為 `Not Listed` 而非拋出系統例外。
    4.  **併發請求與速率控制 (Concurrency & Rate Limiting)：** 採用 `concurrent.futures.ThreadPoolExecutor` 平行發送 HTTP 請求以極大化 I/O 吞吐量。同時，為避免觸發交易所的 API 速率限制（Rate Limits），系統將實作**併發上限控制（Concurrency Capping）**，將執行緒池的 `max_workers` 限制在安全範圍（如 5-10），確保在大量查詢時既能保持高效，又不會被伺服器封鎖。

---

## 2. CLI 介面規格（Interface Specification）

採用標準 POSIX 風格的命令列設計。

### `python cryptocheck.py [options]`

| 參數 (短/長) | 型別 | 預設值 | 說明 | 範例 |
|---|---|---|---|---|
| `-b`, `--base` | String | `BTC,ETH,BNB,TRUMP` | 欲查詢的基礎幣種（Base Coin），以逗號分隔 | `-b BTC,SOL,TRUMP` |
| `-q`, `--quote` | String | `USDT,USDC` | 欲查詢的計價幣種（Quote Coin），以逗號分隔 | `-q USDT,FDUSD` |
| `-e`, `--exchange`| String | `Binance,OKX,MEXC,Pionex` | 欲查詢的交易所，以逗號分隔 | `-e Binance,OKX` |
| `-o`, `--output` | String | `table` | 輸出格式：`table`, `json`, `csv` | `-o json` |
| `-v`, `--verbose` | Flag | `False` | 啟用詳細日誌（輸出 API 切換與錯誤細節至 stderr） | `-v` |
| `-h`, `--help` | Flag | N/A | 顯示說明文件與可用參數 | `-h` |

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

---

## 4. 模組架構（Module Design）

本專案雖為單檔腳本 (`cryptocheck.py`)，但內部嚴格遵守物件導向的**策略模式（Strategy Pattern）**與**單一職責原則（SRP）**。

### 4.1 程式主流程圖（Flowchart）
```mermaid
classDiagram
    class CryptoCheckCLI {
        +parse_args()
        +run()
        +format_output(results: List[CryptoResult])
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

    CryptoCheckCLI --> CryptoFetcher : Orchestrates
    CryptoFetcher --> BaseExchange : Uses ThreadPoolExecutor
    BaseExchange <|-- BinanceExchange : Inherits
    BaseExchange <|-- OKXExchange : Inherits
    BaseExchange <|-- MEXCExchange : Inherits
```
*(註：PionexExchange 亦繼承自 BaseExchange，圖中省略以保持簡潔)*

> **`CryptoFetcher` 模組規格：**
> 負責調度所有交易所的 API 請求。內部必須實例化 `ThreadPoolExecutor`，並將 `max_workers` 參數預設為 `5`（可依據實際測試調整）。此設計旨在限制瞬間發出的 TCP 連線數，作為應用層級的基礎速率限制（Rate Limiting）手段。

### 4.2 模組互動時序圖（Sequence Diagram）
```mermaid
sequenceDiagram
    autonumber
    actor User
    participant CLI as CryptoCheckCLI
    participant Fetcher as CryptoFetcher
    participant Pool as ThreadPoolExecutor
    participant Exchange as BaseExchange (Subclass)
    participant HTTP as requests
    participant API as Exchange REST API

    User->>CLI: run() / 輸入 CLI 指令
    CLI->>CLI: 解析參數與驗證交易所名稱
    CLI->>Fetcher: __init__(exchanges, max_workers=5)
    CLI->>Fetcher: fetch_all(bases, quotes)
    
    Note over Fetcher, Pool: 產生所有 (交易所, 基礎幣, 計價幣) 任務組合
    
    loop 提交併發任務
        Fetcher->>Pool: submit(fetch_price, base, quote)
    end

    par 執行緒池併發執行 (Max Workers = 5)
        Pool->>Exchange: fetch_price(base, quote)
        Exchange->>Exchange: normalize_symbol() & get_endpoint()
        Exchange->>Exchange: request_with_fallback(endpoint)
        
        loop 遍歷 base_urls (Fallback 機制)
            Exchange->>HTTP: GET url (timeout=3)
            HTTP->>API: HTTP Request
            API-->>HTTP: HTTP Response
            
            alt HTTP 200 OK
                HTTP-->>Exchange: Response JSON
                Exchange->>Exchange: parse_price(data)
                Note right of Exchange: 成功解析價格
            else HTTP 429 / 418 (Rate Limited)
                HTTP-->>Exchange: 觸發速率限制
                Note right of Exchange: 標記狀態為 rate_limited，中斷重試
            else HTTP 404 / 400 (Not Listed)
                HTTP-->>Exchange: 找不到交易對
                Note right of Exchange: 標記狀態為 not_listed，中斷重試
            else Timeout / RequestException
                HTTP-->>Exchange: 網路異常
                Note right of Exchange: 記錄錯誤，繼續嘗試下一個 base_url
            end
        end
        
        Exchange-->>Pool: 回傳 CryptoResult 物件
    end

    Pool-->>Fetcher: as_completed() 收集所有結果
    Fetcher->>Fetcher: 依據 Base/Quote/Exchange 排序結果
    Fetcher-->>CLI: 回傳 List[CryptoResult]
    CLI->>CLI: format_output(results, format)
    CLI-->>User: 終端機輸出 (Table / JSON / CSV)
    
```
---
## 5. 錯誤處理規格（Error Handling）

| 情境 (Scenario) | 觸發條件 | 預期行為 (Expected Behavior) | 狀態標記 (Status) | 退出碼 (Exit Code) |
|---|---|---|---|---|
| **API 節點超時** | 主 Base URL 請求超過 3 秒無回應 | 觸發 Fallback 機制，自動切換至陣列中的下一個 Base URL 進行重試。 | 若最終成功則為 `ok` | 0 |
| **網路徹底斷線** | 所有 Fallback URLs 皆 Timeout | 捕捉 `requests.exceptions.RequestException`，記錄錯誤。 | `timeout` | 1 (部分失敗) |
| **幣種未上架** | API 回傳 404 或特定錯誤碼（如 TRUMP 在某交易所無交易對） | 捕捉並辨識 API 錯誤訊息，視為正常業務邏輯的一部分。 | `not_listed` | 0 (視為成功執行) |
| **API 格式變更** | JSON 解析失敗 (`KeyError`) | 捕捉 `Exception`，避免程式崩潰，於 verbose 模式輸出 traceback。 | `parse_error` | 1 (部分失敗) |
| **參數輸入錯誤** | 使用者輸入不支援的交易所名稱 | CLI 解析階段即攔截，提示可用選項。 | N/A | 2 (CLI 錯誤) |
| **觸發速率限制 (Rate Limited)** | API 回傳 HTTP 429 (Too Many Requests) 或 418 (I'm a teapot) | 捕捉特定 HTTP 狀態碼。若實作進階功能，可讀取 `Retry-After` Header 進行指數退避（Exponential Backoff）重試；若無，則記錄警告並標記該次查詢失敗。 | `rate_limited` | 1 (部分失敗) |

---

## 6. 測試案例（Test Cases）

| # | 測試情境 | 輸入指令 | 預期輸出 | 通過條件 |
|---|---|---|---|---|
| 1 | **預設執行** | `python cryptocheck.py` | 輸出包含 BTC, ETH, BNB, TRUMP 對 USDT/USDC 在四個交易所的價格表格。 | 退出碼 `0`，表格格式正確，無 Python Exception。 |
| 2 | **特定幣種查詢** | `python cryptocheck.py -b SOL -q USDC -e Binance` | 僅顯示 Binance 的 SOL/USDC 價格。 | 輸出列數僅有 1 列資料，且 Symbol 顯示為 `SOLUSDC`。 |
| 3 | **迷因幣未上架測試** | `python cryptocheck.py -b TRUMP -e Binance` | 表格中 Binance 的 TRUMP 交易對狀態顯示為 `not_listed` 或 `✗`。 | 程式不崩潰，退出碼 `0`，狀態正確標示。 |
| 4 | **JSON 輸出整合** | `python cryptocheck.py -b BTC -o json` | 輸出標準 JSON 格式字串，包含 `results` 與 `summary`。 | 可被 `jq` 工具成功解析，退出碼 `0`。 |
| 5 | **無效交易所防呆** | `python cryptocheck.py -e FakeDEX` | 終端機顯示錯誤提示：`invalid choice: 'FakeDEX'`。 | 退出碼 `2`，程式在發送任何網路請求前終止。 |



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