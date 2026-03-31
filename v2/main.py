#!/usr/bin/env python3
"""
CryptoCheck CLI - v2.0
A lightweight, concurrent CLI tool to fetch real-time crypto prices across multiple exchanges.
Features: Polling (Watch mode), Spread Analysis, CSV Logging, and Bybit support.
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

@dataclass
class CryptoResult:
    """Data model for a single API query result."""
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


class SpreadAnalyzer:
    """v2.0: Encapsulates spread calculation logic (SRP)."""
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


class CSVLogger:
    """v2.0: Encapsulates CSV logging logic with idempotence (SRP)."""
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
        if not self.writer:
            return
        for r in results:
            self.writer.writerow([timestamp, r.exchange, r.base_coin, r.quote_coin, r.symbol, r.price, r.status, r.latency_ms])
        self.file.flush()  # Ensure data is written to disk immediately

    def close(self):
        if self.file:
            self.file.close()


class BaseExchange:
    """Abstract base class for cryptocurrency exchanges."""
    name: str = "Base"
    base_urls: List[str] = []

    def normalize_symbol(self, base: str, quote: str) -> str:
        raise NotImplementedError("Subclasses must implement normalize_symbol()")

    def get_endpoint(self, symbol: str) -> str:
        raise NotImplementedError("Subclasses must implement get_endpoint()")

    def parse_price(self, data: dict) -> str:
        raise NotImplementedError("Subclasses must implement parse_price()")

    def request_with_fallback(self, endpoint: str, verbose: bool = False) -> Dict:
        last_exception = None
        for base_url in self.base_urls:
            url = f"{base_url}{endpoint}"
            start_time = time.perf_counter()
            try:
                if verbose:
                    print(f"[INFO] {self.name} requesting: {url}", file=sys.stderr)
                
                response = requests.get(url, timeout=3)
                latency = int((time.perf_counter() - start_time) * 1000)
                
                if response.status_code in (429, 418):
                    return {"error": "rate_limited", "latency": latency}
                if response.status_code in (404, 400):
                    return {"error": "not_listed", "latency": latency}
                
                response.raise_for_status()
                return {"data": response.json(), "latency": latency, "error": None}
                
            except requests.exceptions.RequestException as e:
                last_exception = e
                if verbose:
                    print(f"[WARN] {self.name} {base_url} failed: {e}. Trying next...", file=sys.stderr)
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
            # v2.0: Handle specific business logic errors mapped from Adapter
            if str(ve) == "not_listed":
                result.status = "not_listed"
            else:
                result.status = "parse_error"
                if verbose: print(f"[ERROR] {self.name} parse error for {symbol}: {ve}", file=sys.stderr)
        except Exception as e:
            result.status = "parse_error"
            if verbose: print(f"[ERROR] {self.name} parse error for {symbol}: {e}", file=sys.stderr)
                
        return result


class BinanceExchange(BaseExchange):
    name = "Binance"
    base_urls = ["https://api.binance.com", "https://api1.binance.com", "https://api2.binance.com"]

    def normalize_symbol(self, base: str, quote: str) -> str:
        return f"{base}{quote}"

    def get_endpoint(self, symbol: str) -> str:
        return f"/api/v3/ticker/price?symbol={symbol}"

    def parse_price(self, data: dict) -> str:
        return str(float(data["price"]))


class OKXExchange(BaseExchange):
    name = "OKX"
    base_urls = ["https://www.okx.com", "https://aws.okx.com"]

    def normalize_symbol(self, base: str, quote: str) -> str:
        return f"{base}-{quote}"

    def get_endpoint(self, symbol: str) -> str:
        return f"/api/v5/market/ticker?instId={symbol}"

    def parse_price(self, data: dict) -> str:
        if data.get("code") != "0" or not data.get("data"):
            raise ValueError("Invalid OKX response")
        return str(float(data["data"][0]["last"]))


class MEXCExchange(BaseExchange):
    name = "MEXC"
    base_urls = ["https://api.mexc.com"]

    def normalize_symbol(self, base: str, quote: str) -> str:
        return f"{base}{quote}"

    def get_endpoint(self, symbol: str) -> str:
        return f"/api/v3/ticker/price?symbol={symbol}"

    def parse_price(self, data: dict) -> str:
        return str(float(data["price"]))


class PionexExchange(BaseExchange):
    """v2.0: Fixed endpoint and parse logic based on Adapter Pattern."""
    name = "Pionex"
    base_urls = ["https://api.pionex.com"]

    def normalize_symbol(self, base: str, quote: str) -> str:
        return f"{base}_{quote}"

    def get_endpoint(self, symbol: str) -> str:
        return f"/api/v1/market/tickers?symbol={symbol}"

    def parse_price(self, data: dict) -> str:
        if not data.get("result", False):
            raise ValueError("not_listed")
        tickers = data.get("data", {}).get("tickers", [])
        if not tickers:
            raise ValueError("not_listed")
        try:
            return str(float(tickers[0]["close"]))
        except KeyError:
            raise ValueError("API structure changed: missing 'close' key")


class BybitExchange(BaseExchange):
    """v2.0: Added Bybit Exchange Support."""
    name = "Bybit"
    base_urls = ["https://api.bybit.com"]

    def normalize_symbol(self, base: str, quote: str) -> str:
        return f"{base}{quote}"

    def get_endpoint(self, symbol: str) -> str:
        return f"/v5/market/tickers?category=spot&symbol={symbol}"

    def parse_price(self, data: dict) -> str:
        ret_code = data.get("retCode")
        if ret_code in (10001, 10002):
            raise ValueError("not_listed")
        if ret_code != 0:
            raise ValueError(f"Bybit API Error: {data.get('retMsg')}")
        
        list_data = data.get("result", {}).get("list", [])
        if not list_data:
            raise ValueError("not_listed")
            
        return str(float(list_data[0]["lastPrice"]))


class CryptoFetcher:
    """Orchestrates API requests across multiple exchanges using ThreadPoolExecutor."""
    
    EXCHANGE_MAP = {
        "Binance": BinanceExchange,
        "OKX": OKXExchange,
        "MEXC": MEXCExchange,
        "Pionex": PionexExchange,
        "Bybit": BybitExchange
    }

    def __init__(self, exchange_names: List[str], max_workers: int = 5):
        self.exchanges = []
        for name in exchange_names:
            if name in self.EXCHANGE_MAP:
                self.exchanges.append(self.EXCHANGE_MAP[name]())
            else:
                print(f"Warning: Exchange '{name}' is not supported. Skipping.", file=sys.stderr)
        self.max_workers = max_workers

    def fetch_all(self, bases: List[str], quotes: List[str], verbose: bool) -> List[CryptoResult]:
        results = []
        tasks = [(ex, b, q) for ex in self.exchanges for b in bases for q in quotes]

        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_task = {
                executor.submit(ex.fetch_price, b, q, verbose): (ex.name, b, q) 
                for ex, b, q in tasks
            }
            
            for future in concurrent.futures.as_completed(future_to_task):
                try:
                    results.append(future.result())
                except Exception as exc:
                    name, b, q = future_to_task[future]
                    if verbose:
                        print(f"[ERROR] Unhandled exception for {name} {b}/{q}: {exc}", file=sys.stderr)
                    results.append(CryptoResult(exchange=name, base_coin=b, quote_coin=q, symbol=f"{b}/{q}", status="error"))
                    
        results.sort(key=lambda x: (x.base_coin, x.quote_coin, x.exchange))
        return results


class CryptoCheckCLI:
    def __init__(self):
        self.parser = self._build_parser()
        self.spread_analyzer = SpreadAnalyzer()
        self.csv_logger = CSVLogger()

    def _build_parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(description="Fetch real-time crypto prices concurrently.")
        parser.add_argument("-b", "--base", type=str, default="BTC,ETH,BNB,TRUMP", help="Base coins (comma-separated)")
        parser.add_argument("-q", "--quote", type=str, default="USDT,USDC", help="Quote coins (comma-separated)")
        # Bybit is intentionally excluded from the default list per PRD
        parser.add_argument("-e", "--exchange", type=str, default="Binance,OKX,MEXC,Pionex", help="Exchanges (comma-separated)")
        parser.add_argument("-o", "--output", choices=["table", "json", "csv"], default="table", help="Output format")
        parser.add_argument("-v", "--verbose", action="store_true", help="Enable verbose logging")
        
        # v2.0 New Arguments
        parser.add_argument("-w", "--watch", action="store_true", help="Enable continuous monitoring mode")
        parser.add_argument("-i", "--interval", type=int, default=10, help="Polling interval in seconds (min: 1)")
        parser.add_argument("--log-file", type=str, help="Path to CSV log file (only active in watch mode)")
        return parser

    def format_output(self, results: List[CryptoResult], fmt: str, is_watch: bool):
        total = len(results)
        succeeded = sum(1 for r in results if r.status == "ok")
        failed = total - succeeded
        spreads = self.spread_analyzer.analyze_spreads(results)

        if fmt == "json":
            output = {
                "summary": {
                    "total": total, "succeeded": succeeded, "failed": failed,
                    "spreads": [asdict(s) for s in spreads]
                },
                "results": [asdict(r) for r in results]
            }
            # JSONL format for watch mode
            if is_watch:
                print(json.dumps(output, ensure_ascii=False))
            else:
                print(json.dumps(output, indent=2, ensure_ascii=False))

        elif fmt == "csv":
            writer = csv.writer(sys.stdout)
            # Only print header once if not in watch mode
            if not is_watch:
                writer.writerow(["exchange", "base_coin", "quote_coin", "symbol", "price", "status", "latency_ms"])
            for r in results:
                writer.writerow([r.exchange, r.base_coin, r.quote_coin, r.symbol, r.price, r.status, r.latency_ms])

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
                    status_str = f"{Fore.GREEN}✓ ok{Style.RESET_ALL}"
                    price_str = f"{Fore.CYAN}{r.price}{Style.RESET_ALL}"
                elif r.status == "not_listed":
                    status_str = f"{Fore.YELLOW}⚠ not_listed{Style.RESET_ALL}"
                    price_str = r.price
                else:
                    status_str = f"{Fore.RED}✗ {r.status}{Style.RESET_ALL}"
                    price_str = r.price

                latency_str = f"{r.latency_ms}ms" if r.latency_ms > 0 else "—"
                print(f"{r.exchange:<12}{pair:<12}{r.symbol:<14}{price_str:<23}{latency_str:<10}{status_str}")
            
            print(f"\nTotal: {total} pairs checked | {Fore.GREEN}Success: {succeeded}{Style.RESET_ALL} | {Fore.RED}Failed/Not Listed: {failed}{Style.RESET_ALL}")
            
            # Print Spread Summary
            print(self.spread_analyzer.format_summary(spreads))

        return failed, succeeded

    def run(self):
        args = self.parser.parse_args()
        
        # Validation: Interval
        if args.watch and args.interval < 1:
            print("error: argument -i/--interval: minimum value is 1", file=sys.stderr)
            sys.exit(2)

        # Validation: Log file directory (Fail-fast)
        if args.watch and args.log_file:
            log_dir = os.path.dirname(args.log_file)
            if log_dir and not os.path.exists(log_dir):
                print(f"error: Log directory '{log_dir}' does not exist.", file=sys.stderr)
                sys.exit(2)

        bases = [b.strip().upper() for b in args.base.split(",") if b.strip()]
        quotes = [q.strip().upper() for q in args.quote.split(",") if q.strip()]
        exchanges = [e.strip() for e in args.exchange.split(",") if e.strip()]

        valid_exchanges = CryptoFetcher.EXCHANGE_MAP.keys()
        invalid_exchanges = [e for e in exchanges if e not in valid_exchanges]
        if invalid_exchanges:
            print(f"Error: invalid choice: {', '.join(invalid_exchanges)}. Available: {', '.join(valid_exchanges)}", file=sys.stderr)
            sys.exit(2)

        fetcher = CryptoFetcher(exchange_names=exchanges, max_workers=5)

        # Initialize CSV Logger if needed
        if args.watch and args.log_file:
            self.csv_logger.open(args.log_file)

        try:
            while True:
                results = fetcher.fetch_all(bases, quotes, args.verbose)
                failed, succeeded = self.format_output(results, args.output, args.watch)
                
                if args.watch and args.log_file:
                    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    self.csv_logger.append_results(results, timestamp)

                if not args.watch:
                    break
                
                time.sleep(args.interval)

        except KeyboardInterrupt:
            print(f"\n{Fore.YELLOW}[Info] Monitoring stopped by user.{Style.RESET_ALL}")
        finally:
            self.csv_logger.close()

        # Exit code logic
        if failed > 0 and succeeded == 0:
            sys.exit(1)
        elif failed > 0:
            sys.exit(1)
        sys.exit(0)

if __name__ == "__main__":
    cli = CryptoCheckCLI()
    cli.run()