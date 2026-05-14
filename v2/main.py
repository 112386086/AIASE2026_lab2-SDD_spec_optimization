#!/usr/bin/env python3
"""
CryptoCheck CLI - v2.0
A lightweight, concurrent CLI tool to fetch real-time crypto prices across multiple exchanges.
Features: Watch mode, Spread Analysis, CSV/SQLite Logging, Desktop Alerts, TUI, and Bybit support.
"""

import argparse
import concurrent.futures
import csv
import json
import os
import sys
import time
from datetime import datetime
from dataclasses import dataclass, asdict
from typing import List, Dict, Optional

import requests
from colorama import init, Fore, Style

# Initialize colorama for cross-platform colored terminal output
init(autoreset=True)

# ==========================================
# 1. Data Models
# ==========================================
@dataclass
class CryptoResult:
    exchange: str
    base_coin: str
    quote_coin: str
    symbol: str
    price: str = "—"
    status: str = "pending"
    latency_ms: int = 0

@dataclass
class SpreadAnalysis:
    """v2.0: Data model for cross-exchange spread analysis."""
    pair: str
    max_exchange: str
    max_price: float
    min_exchange: str
    min_price: float
    abs_spread: float
    rel_spread_pct: float

# ==========================================
# 2. SRP Modules (Analyzer, Loggers, Alerts, UI)
# ==========================================
class SpreadAnalyzer:
    """v2.0: Encapsulates spread calculation logic."""
    def analyze_spreads(self, results: List[CryptoResult]) -> List[SpreadAnalysis]:
        grouped = {}
        for r in results:
            if r.status == "ok":
                pair = f"{r.base_coin}/{r.quote_coin}"
                grouped.setdefault(pair, []).append(r)
        
        spreads = []
        for pair, items in grouped.items():
            if len(items) >= 2:
                max_item = max(items, key=lambda x: float(x.price))
                min_item = min(items, key=lambda x: float(x.price))
                
                max_p = float(max_item.price)
                min_p = float(min_item.price)
                abs_spread = max_p - min_p
                rel_spread = (abs_spread / min_p) * 100 if min_p > 0 else 0
                
                spreads.append(SpreadAnalysis(
                    pair=pair,
                    max_exchange=max_item.exchange, max_price=max_p,
                    min_exchange=min_item.exchange, min_price=min_p,
                    abs_spread=abs_spread, rel_spread_pct=rel_spread
                ))
        return spreads

    def format_summary(self, spreads: List[SpreadAnalysis]) -> str:
        if not spreads:
            return ""
        lines = [f"\n{Style.BRIGHT}Spread Analysis Summary{Style.RESET_ALL}", "─" * 75]
        for s in spreads:
            lines.append(f"[{s.pair}] Spread: {Fore.MAGENTA}{s.abs_spread:.4f} ({s.rel_spread_pct:.2f}%){Style.RESET_ALL} | "
                         f"High: {s.max_exchange} ({s.max_price}) | Low: {s.min_exchange} ({s.min_price})")
        return "\n".join(lines)

class BaseLogger:
    """v2.0: Interface for Data Persistence."""
    def open(self, path: str): pass
    def append_results(self, results: List[CryptoResult], timestamp: str): pass
    def close(self): pass

class CSVLogger(BaseLogger):
    def __init__(self):
        self.file = None
        self.writer = None

    def open(self, path: str):
        file_exists = os.path.isfile(path) and os.path.getsize(path) > 0
        self.file = open(path, mode='a', newline='', encoding='utf-8')
        self.writer = csv.writer(self.file)
        if not file_exists:
            self.writer.writerow(["timestamp", "exchange", "base_coin", "quote_coin", "symbol", "price", "status", "latency_ms"])

    def append_results(self, results: List[CryptoResult], timestamp: str):
        if not self.writer: return
        for r in results:
            self.writer.writerow([timestamp, r.exchange, r.base_coin, r.quote_coin, r.symbol, r.price, r.status, r.latency_ms])
        self.file.flush()

    def close(self):
        if self.file: self.file.close()

class SQLiteLogger(BaseLogger):
    """v2.0: SQLite Database Logger."""
    def __init__(self):
        self.conn = None

    def open(self, path: str):
        import sqlite3 # Built-in library
        db_path = path.replace("sqlite:///", "")
        self.conn = sqlite3.connect(db_path)
        cursor = self.conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS crypto_prices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT, exchange TEXT, base_coin TEXT, quote_coin TEXT,
                symbol TEXT, price TEXT, status TEXT, latency_ms INTEGER
            )
        ''')
        self.conn.commit()

    def append_results(self, results: List[CryptoResult], timestamp: str):
        if not self.conn: return
        cursor = self.conn.cursor()
        for r in results:
            cursor.execute('''
                INSERT INTO crypto_prices (timestamp, exchange, base_coin, quote_coin, symbol, price, status, latency_ms)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (timestamp, r.exchange, r.base_coin, r.quote_coin, r.symbol, r.price, r.status, r.latency_ms))
        self.conn.commit()

    def close(self):
        if self.conn: self.conn.close()

class AlertManager:
    """v2.0: Desktop Notification Manager with Defensive Import."""
    def __init__(self, max_alerts: int = 5):
        self.alert_count = 0
        self.max_alerts = max_alerts
        self.notified_pairs = set()

    def check_and_notify(self, results: List[CryptoResult], threshold: float):
        if self.alert_count >= self.max_alerts:
            return

        try:
            from plyer import notification
        except ImportError:
            print(f"{Fore.RED}Error: Missing optional dependency. Please run 'pip install plyer' to use --alert{Style.RESET_ALL}", file=sys.stderr)
            sys.exit(2)

        for r in results:
            if r.status == "ok" and float(r.price) < threshold:
                alert_key = f"{r.exchange}-{r.symbol}"
                if alert_key not in self.notified_pairs:
                    notification.notify(
                        title="CryptoCheck Alert",
                        message=f"{r.symbol} on {r.exchange} dropped to {r.price}!",
                        app_name="CryptoCheck CLI",
                        timeout=5
                    )
                    self.notified_pairs.add(alert_key)
                    self.alert_count += 1
                    if self.alert_count >= self.max_alerts:
                        break

class TextualUI:
    """v2.0: TUI Wrapper with Defensive Import."""
    @staticmethod
    def run_dashboard(fetcher, bases, quotes, interval):
        try:
            from textual.app import App, ComposeResult
            from textual.widgets import DataTable, Header, Footer
        except ImportError:
            print(f"{Fore.RED}Error: Missing optional dependency. Please run 'pip install textual' to use --tui{Style.RESET_ALL}", file=sys.stderr)
            sys.exit(2)

        class CryptoApp(App):
            BINDINGS = [("q", "quit", "Quit")]
            
            def compose(self) -> ComposeResult:
                yield Header()
                yield DataTable()
                yield Footer()
                
            def on_mount(self) -> None:
                self.table = self.query_one(DataTable)
                self.table.add_columns("Exchange", "Pair", "Price", "Status", "Latency")
                self.update_data()
                self.set_interval(interval, self.update_data)

            def update_data(self) -> None:
                self.table.clear()
                results = fetcher.fetch_all(bases, quotes, False)
                for r in results:
                    self.table.add_row(r.exchange, f"{r.base_coin}/{r.quote_coin}", r.price, r.status, f"{r.latency_ms}ms")
        
        CryptoApp().run()

# ==========================================
# 3. Exchange Adapters & Fetcher (v1.0 Core)
# ==========================================
class BaseExchange:
    name: str = "Base"
    base_urls: List[str] = []

    def normalize_symbol(self, base: str, quote: str) -> str: raise NotImplementedError()
    def get_endpoint(self, symbol: str) -> str: raise NotImplementedError()
    def parse_price(self, data: dict) -> str: raise NotImplementedError()

    def request_with_fallback(self, endpoint: str, verbose: bool = False) -> Dict:
        last_exception = None
        for base_url in self.base_urls:
            url = f"{base_url}{endpoint}"
            start_time = time.perf_counter()
            try:
                if verbose: print(f"[INFO] {self.name} requesting: {url}", file=sys.stderr)
                response = requests.get(url, timeout=3)
                latency = int((time.perf_counter() - start_time) * 1000)
                
                if response.status_code in (429, 418): return {"error": "rate_limited", "latency": latency}
                if response.status_code in (404, 400): return {"error": "not_listed", "latency": latency}
                
                response.raise_for_status()
                return {"data": response.json(), "latency": latency, "error": None}
            except requests.exceptions.RequestException as e:
                last_exception = e
                if verbose: print(f"[WARN] {self.name} {base_url} failed: {e}. Trying next...", file=sys.stderr)
                continue
        return {"error": "timeout", "latency": 0, "details": str(last_exception)}

    def fetch_price(self, base: str, quote: str, verbose: bool = False) -> CryptoResult:
        symbol = self.normalize_symbol(base, quote)
        endpoint = self.get_endpoint(symbol)
        result = CryptoResult(exchange=self.name, base_coin=base, quote_coin=quote, symbol=symbol)
        try:
            res = self.request_with_fallback(endpoint, verbose)
            result.latency_ms = res.get("latency", 0)
            if res.get("error"):
                result.status = res["error"]
            else:
                result.price = self.parse_price(res["data"])
                result.status = "ok"
        except ValueError as ve:
            if str(ve) == "not_listed": result.status = "not_listed"
            else: result.status = "parse_error"
        except Exception:
            result.status = "parse_error"
        return result

class BinanceExchange(BaseExchange):
    name = "Binance"
    base_urls = ["https://api.binance.com", "https://api1.binance.com"]
    def normalize_symbol(self, base: str, quote: str) -> str: return f"{base}{quote}"
    def get_endpoint(self, symbol: str) -> str: return f"/api/v3/ticker/price?symbol={symbol}"
    def parse_price(self, data: dict) -> str: return str(float(data["price"]))

class OKXExchange(BaseExchange):
    name = "OKX"
    base_urls = ["https://www.okx.com", "https://aws.okx.com"]
    def normalize_symbol(self, base: str, quote: str) -> str: return f"{base}-{quote}"
    def get_endpoint(self, symbol: str) -> str: return f"/api/v5/market/ticker?instId={symbol}"
    def parse_price(self, data: dict) -> str:
        if data.get("code") != "0" or not data.get("data"): raise ValueError("Invalid OKX response")
        return str(float(data["data"][0]["last"]))

class MEXCExchange(BaseExchange):
    name = "MEXC"
    base_urls = ["https://api.mexc.com"]
    def normalize_symbol(self, base: str, quote: str) -> str: return f"{base}{quote}"
    def get_endpoint(self, symbol: str) -> str: return f"/api/v3/ticker/price?symbol={symbol}"
    def parse_price(self, data: dict) -> str: return str(float(data["price"]))

class PionexExchange(BaseExchange):
    name = "Pionex"
    base_urls = ["https://api.pionex.com"]
    def normalize_symbol(self, base: str, quote: str) -> str: return f"{base}_{quote}"
    def get_endpoint(self, symbol: str) -> str: return f"/api/v1/market/tickers?symbol={symbol}"
    def parse_price(self, data: dict) -> str:
        if not data.get("result", False): raise ValueError("not_listed")
        tickers = data.get("data", {}).get("tickers", [])
        if not tickers: raise ValueError("not_listed")
        try: return str(float(tickers[0]["close"]))
        except KeyError: raise ValueError("parse_error")

class BybitExchange(BaseExchange):
    name = "Bybit"
    base_urls = ["https://api.bybit.com"]
    def normalize_symbol(self, base: str, quote: str) -> str: return f"{base}{quote}"
    def get_endpoint(self, symbol: str) -> str: return f"/v5/market/tickers?category=spot&symbol={symbol}"
    def parse_price(self, data: dict) -> str:
        ret_code = data.get("retCode")
        if ret_code in (10001, 10002): raise ValueError("not_listed")
        if ret_code != 0: raise ValueError("parse_error")
        list_data = data.get("result", {}).get("list", [])
        if not list_data: raise ValueError("not_listed")
        return str(float(list_data[0]["lastPrice"]))

class CryptoFetcher:
    EXCHANGE_MAP = {
        "Binance": BinanceExchange, "OKX": OKXExchange,
        "MEXC": MEXCExchange, "Pionex": PionexExchange, "Bybit": BybitExchange
    }

    def __init__(self, exchange_names: List[str], max_workers: int = 5):
        self.exchanges = [self.EXCHANGE_MAP[name]() for name in exchange_names if name in self.EXCHANGE_MAP]
        self.max_workers = max_workers

    def fetch_all(self, bases: List[str], quotes: List[str], verbose: bool) -> List[CryptoResult]:
        results = []
        tasks = [(ex, b, q) for ex in self.exchanges for b in bases for q in quotes]

        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_task = {executor.submit(ex.fetch_price, b, q, verbose): (ex.name, b, q) for ex, b, q in tasks}
            for future in concurrent.futures.as_completed(future_to_task):
                try: results.append(future.result())
                except Exception: pass
        return results

# ==========================================
# 4. CLI Controller
# ==========================================
class CryptoCheckCLI:
    def __init__(self):
        self.parser = self._build_parser()
        self.spread_analyzer = SpreadAnalyzer()
        self.logger: Optional[BaseLogger] = None
        self.alert_manager = None

    def _build_parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(description="Fetch real-time crypto prices concurrently.")
        parser.add_argument("-b", "--base", type=str, default="BTC,ETH,BNB,TRUMP")
        parser.add_argument("-q", "--quote", type=str, default="USDT,USDC")
        parser.add_argument("-e", "--exchange", type=str, default="Binance,OKX,MEXC,Pionex")
        parser.add_argument("-o", "--output", choices=["table", "json", "csv"], default="table")
        parser.add_argument("-v", "--verbose", action="store_true")
        
        parser.add_argument("-w", "--watch", action="store_true")
        parser.add_argument("-i", "--interval", type=int, default=10)
        parser.add_argument("--tui", action="store_true")
        parser.add_argument("--db", type=str, help="SQLite connection string (e.g., sqlite:///prices.db)")
        parser.add_argument("--log-file", type=str, help="Path to CSV log file")
        parser.add_argument("--alert", type=float, help="Price threshold for desktop notifications")
        parser.add_argument("--sort", choices=["symbol", "latency", "spread"], default="symbol")
        return parser

    def _sort_results(self, results: List[CryptoResult], sort_by: str):
        if sort_by == "latency":
            results.sort(key=lambda x: x.latency_ms)
        elif sort_by == "spread":
            results.sort(key=lambda x: (x.base_coin, x.quote_coin, x.exchange))
        else: # symbol
            results.sort(key=lambda x: (x.base_coin, x.quote_coin, x.exchange))

    def format_output(self, results: List[CryptoResult], fmt: str, is_watch: bool):
        total = len(results)
        
        # [修正 1] 精確定義狀態：ok 是成功，not_listed 是警告，其他才是真正的失敗
        succeeded = sum(1 for r in results if r.status == "ok")
        warnings = sum(1 for r in results if r.status == "not_listed")
        failed = total - succeeded - warnings
        
        spreads = self.spread_analyzer.analyze_spreads(results)

        if fmt == "json":
            output = {
                "summary": {
                    "total": total, 
                    "succeeded": succeeded, 
                    "warnings": warnings, 
                    "failed": failed, 
                    "spreads": [asdict(s) for s in spreads]
                },
                "results": [asdict(r) for r in results]
            }
            # [修正 2] JSONL 實作：確保單行輸出並強制 Flush 緩衝區
            if is_watch:
                print(json.dumps(output, ensure_ascii=False), flush=True)
            else:
                print(json.dumps(output, indent=2, ensure_ascii=False))

        elif fmt == "csv":
            writer = csv.writer(sys.stdout)
            if not is_watch: writer.writerow(["exchange", "base_coin", "quote_coin", "symbol", "price", "status", "latency_ms"])
            for r in results: writer.writerow([r.exchange, r.base_coin, r.quote_coin, r.symbol, r.price, r.status, r.latency_ms])

        else:  # table
            if is_watch:
                os.system('cls' if os.name == 'nt' else 'clear')
                print(f"{Style.DIM}Last updated: {datetime.now().strftime('%H:%M:%S')}{Style.RESET_ALL}")

            print(f"\n{Style.BRIGHT}Crypto Price Check{Style.RESET_ALL}")
            print(f"{'EXCHANGE':<12}{'PAIR':<12}{'SYMBOL':<14}{'PRICE':<14}{'LATENCY':<10}{'STATUS'}")
            print("─" * 75)
            for r in results:
                pair = f"{r.base_coin}/{r.quote_coin}"
                if r.status == "ok":
                    status_str, price_str = f"{Fore.GREEN}✓ ok{Style.RESET_ALL}", f"{Fore.CYAN}{r.price}{Style.RESET_ALL}"
                elif r.status == "not_listed":
                    status_str, price_str = f"{Fore.YELLOW}⚠ not_listed{Style.RESET_ALL}", r.price
                else:
                    status_str, price_str = f"{Fore.RED}✗ {r.status}{Style.RESET_ALL}", r.price

                latency_str = f"{r.latency_ms}ms" if r.latency_ms > 0 else "—"
                print(f"{r.exchange:<12}{pair:<12}{r.symbol:<14}{price_str:<23}{latency_str:<10}{status_str}")
            
            # [修正 3] Table 模式底部的統計輸出，區分 Not Listed 與 Failed
            print(f"\nTotal: {total} pairs checked | {Fore.GREEN}Success: {succeeded}{Style.RESET_ALL} | {Fore.YELLOW}Not Listed: {warnings}{Style.RESET_ALL} | {Fore.RED}Failed: {failed}{Style.RESET_ALL}")
            print(self.spread_analyzer.format_summary(spreads))

        return failed, succeeded

    def run(self):
        args = self.parser.parse_args()
        
        if args.watch and args.interval < 1:
            print("error: argument -i/--interval: minimum value is 1", file=sys.stderr)
            sys.exit(2)

        # [修正 4] Fail-fast validations: Directory Check
        if args.log_file:
            log_dir = os.path.dirname(args.log_file)
            if log_dir and not os.path.exists(log_dir):
                print(f"Error: The directory '{log_dir}' for log file does not exist.", file=sys.stderr)
                sys.exit(2)
                
        if args.db and args.db.startswith("sqlite:///"):
            db_path = args.db.replace("sqlite:///", "")
            db_dir = os.path.dirname(db_path)
            if db_dir and not os.path.exists(db_dir):
                print(f"Error: The directory '{db_dir}' for SQLite DB does not exist.", file=sys.stderr)
                sys.exit(2)

        bases = [b.strip().upper() for b in args.base.split(",") if b.strip()]
        quotes = [q.strip().upper() for q in args.quote.split(",") if q.strip()]
        exchanges = [e.strip() for e in args.exchange.split(",") if e.strip()]

        invalid_exchanges = [e for e in exchanges if e not in CryptoFetcher.EXCHANGE_MAP]
        if invalid_exchanges:
            print(f"Error: invalid choice: {', '.join(invalid_exchanges)}", file=sys.stderr)
            sys.exit(2)

        fetcher = CryptoFetcher(exchange_names=exchanges, max_workers=5)

        if args.tui:
            TextualUI.run_dashboard(fetcher, bases, quotes, args.interval)
            sys.exit(0)

        if args.alert is not None:
            self.alert_manager = AlertManager()

        if args.db:
            self.logger = SQLiteLogger()
            self.logger.open(args.db)
        elif args.log_file:
            self.logger = CSVLogger()
            self.logger.open(args.log_file)

        try:
            while True:
                results = fetcher.fetch_all(bases, quotes, args.verbose)
                self._sort_results(results, args.sort)
                
                failed, succeeded = self.format_output(results, args.output, args.watch)
                
                if self.logger:
                    self.logger.append_results(results, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
                
                if self.alert_manager:
                    self.alert_manager.check_and_notify(results, args.alert)

                if not args.watch:
                    break
                
                time.sleep(args.interval)

        except KeyboardInterrupt:
            print(f"\n{Fore.YELLOW}[Info] Monitoring stopped by user.{Style.RESET_ALL}")
        finally:
            if self.logger:
                self.logger.close()

        if failed > 0 and succeeded == 0: sys.exit(1)
        elif failed > 0: sys.exit(1)
        sys.exit(0)

if __name__ == "__main__":
    cli = CryptoCheckCLI()
    cli.run()