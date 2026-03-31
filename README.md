[![Review Assignment Due Date](https://classroom.github.com/assets/deadline-readme-button-22041afd0340ce965d47ae6ef1cefeee28c7c493a6346c4f15d667ab976d596c.svg)](https://classroom.github.com/a/5PhkpLhw)
# HW2-Implementation-of-SDD-Specification-Optimization

### v1.0 設計決策（Design Decisions）
雖然主流幣在跨交易所不太可能有價差，但因為每個交易所的延伸功能有各自的優點，因此想要用來查看相同加密貨幣在哪個交易所比較便宜，順應迷因幣的風潮也買了TRUMP, 所以在設計上考慮到不一定每個交易所都有開放迷因幣的交易管道，因此在v1.0有因應的fallback function

    
### v2.0 實作說明

- 如何閱讀並理解 Agent 產生的 v2.0 需求
    - 嘗試只靠自己的閱讀需求後加入修改到SDD, 每次針對一個需求修改後，才請gemini批改
    - 整份 SDD 修改後再請 gemini 檢查盲點
    - 後續產生 main.py 之後，發現一些盲點，回頭新增到 SDD
- 非顯而易見的實作選擇
    - 不同交易所對'最新價格'的命名不同（price, last, close）」時，必須在 SDD 中明確定義交易所輸出最新價格所對應的欄位名稱
    - 每個交易所針對未支援的交易對或是計價幣種的處理方式不同，例如Bybit 與 Pionex 即使找不到幣種，仍會回傳 HTTP 200 OK，必須額外檢查json 內容來捕捉特定例外，避免誤判錯誤訊息
- 向下相容性實作細節
    - 這部分的做法比較基礎，擷取了作業要求作為prompt的部分內容外，也在SDD聲明避免。

### 架構演化比較


| Aspect | v1.0  | v2.0 |
| :--- | :--- | :--- |
| **核心功能** | 單次、跨交易所的即時價格查詢 | **新增：** 持續監控、價差分析、價格警報、多策略排序 |
| **架構模式** | 簡單的策略模式（Strategy Pattern） | **複合式架構：** 策略模式 + 轉接器模式 (Adapter) + 介面隔離 (ISP) |
| **儲存層** | 將結果輸出至標準串流 (stdout)，可手動重導向至 JSON/CSV | 引入 `BaseLogger` 介面，支援 SQLite 資料庫寫入與冪等 CSV 追加 |
| **使用者介面 (UI)** | 純文字表格  |  標準 CLI / 可選的動態 TUI 儀表板 (`textual`) |
| **相依性管理** | 僅依賴 `requests` 與 `colorama` | 輕量核心功能，延伸功能 (`--tui`, `--alert`) 採動態載入，避免強制安裝大型套件 |


### 6. 環境需求與執行方式

```bash
# v1.0
cd v1/
pip install -r requirements.txt
python main.py --help

# v2.0
cd v2/
pip install -r requirements.txt
python main.py --help
```

### 7. 已知限制與未來改進方向

- 已知限制
    - 在學術網路下執行會發生部分交易對無法取得資訊
    - TUI 介面僅提供檢視，沒有延伸功能
- 改進方向
    - 利用網路爬蟲獲得消息面的訊息
    - 改善 TUI 介面, 觸發價格時可以變更欄位底色作為標示
    - 提供客製化交易策略通知(例如: 交易量、大幅度跌/漲幅)

