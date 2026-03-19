#!/usr/bin/env python3
"""
CryptoCheck CLI - v1.0
A lightweight, concurrent CLI tool to fetch real-time crypto prices across multiple exchanges.
"""

import argparse
import concurrent.futures
import csv
import json
import sys
import time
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


class BaseExchange:
    """Abstract base class for cryptocurrency exchanges."""
    name: str = "Base"
    base_urls: List[str] =[]

    def normalize_symbol(self, base: str, quote: str) -> str:
        raise NotImplementedError("Subclasses must implement normalize_symbol()")

    def get_endpoint(self, symbol: str) -> str:
        raise NotImplementedError("Subclasses must implement get_endpoint()")

    def parse_price(self, data: dict) -> str:
        raise NotImplementedError("Subclasses must implement parse_price()")

    def request_with_fallback(self, endpoint: str, verbose: bool = False) -> Dict:
        """Executes HTTP GET with fallback URLs and handles specific HTTP errors."""
        last_exception = None
        
        for base_url in self.base_urls:
            url = f"{base_url}{endpoint}"
            start_time = time.perf_counter()
            try:
                if verbose:
                    print(f"[INFO] {self.name} requesting: {url}", file=sys.stderr)
                
                response = requests.get(url, timeout=3)
                latency = int((time.perf_counter() - start_time) * 1000)
                
                # Handle Rate Limiting
                if response.status_code in (429, 418):
                    return {"error": "rate_limited", "latency": latency}
                
                # Handle Not Listed / Not Found
                if response.status_code in (404, 400):
                    return {"error": "not_listed", "latency": latency}
                
                response.raise_for_status()
                return {"data": response.json(), "latency": latency, "error": None}
                
            except requests.exceptions.RequestException as e:
                last_exception = e
                if verbose:
                    print(f"[WARN] {self.name} {base_url} failed: {e}. Trying next...", file=sys.stderr)
                continue # Try next fallback URL
                
        # All fallbacks failed
        return {"error": "timeout", "latency": 0, "details": str(last_exception)}

    def fetch_price(self, base: str, quote: str, verbose: bool = False) -> CryptoResult:
        """Template method to fetch and parse the price."""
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
                
        except Exception as e:
            result.status = "parse_error"
            if verbose:
                print(f"[ERROR] {self.name} parse error for {symbol}: {e}", file=sys.stderr)
                
        return result


class BinanceExchange(BaseExchange):
    name = "Binance"
    base_urls =["https://api.binance.com", "https://api1.binance.com", "https://api2.binance.com"]

    def normalize_symbol(self, base: str, quote: str) -> str:
        return f"{base}{quote}"

    def get_endpoint(self, symbol: str) -> str:
        return f"/api/v3/ticker/price?symbol={symbol}"

    def parse_price(self, data: dict) -> str:
        # Binance returns: {"symbol": "BTCUSDT", "price": "60000.00"}
        # Remove trailing zeros for cleaner display
        return str(float(data["price"]))


class OKXExchange(BaseExchange):
    name = "OKX"
    base_urls =["https://www.okx.com", "https://aws.okx.com"]

    def normalize_symbol(self, base: str, quote: str) -> str:
        return f"{base}-{quote}"

    def get_endpoint(self, symbol: str) -> str:
        return f"/api/v5/market/ticker?instId={symbol}"

    def parse_price(self, data: dict) -> str:
        # OKX returns: {"code": "0", "data":[{"last": "60000.00", ...}]}
        if data.get("code") != "0" or not data.get("data"):
            raise ValueError("Invalid OKX response")
        return str(float(data["data"][0]["last"]))


class MEXCExchange(BaseExchange):
    name = "MEXC"
    base_urls =["https://api.mexc.com"]

    def normalize_symbol(self, base: str, quote: str) -> str:
        return f"{base}{quote}"

    def get_endpoint(self, symbol: str) -> str:
        return f"/api/v3/ticker/price?symbol={symbol}"

    def parse_price(self, data: dict) -> str:
        return str(float(data["price"]))


class PionexExchange(BaseExchange):
    name = "Pionex"
    base_urls = ["https://api.pionex.com"]

    def normalize_symbol(self, base: str, quote: str) -> str:
        return f"{base}_{quote}"

    def get_endpoint(self, symbol: str) -> str:
        return f"/api/v1/market/ticker?symbol={symbol}"

    def parse_price(self, data: dict) -> str:
        # Pionex returns: {"data": {"tickers": [{"last": "60000", ...}]}}
        tickers = data.get("data", {}).get("tickers",[])
        if not tickers:
            raise ValueError("Invalid Pionex response")
        return str(float(tickers[0]["last"]))


class CryptoFetcher:
    """Orchestrates API requests across multiple exchanges using ThreadPoolExecutor."""
    
    EXCHANGE_MAP = {
        "Binance": BinanceExchange,
        "OKX": OKXExchange,
        "MEXC": MEXCExchange,
        "Pionex": PionexExchange
    }

    def __init__(self, exchange_names: List[str], max_workers: int = 5):
        self.exchanges =[]
        for name in exchange_names:
            if name in self.EXCHANGE_MAP:
                self.exchanges.append(self.EXCHANGE_MAP[name]())
            else:
                print(f"Warning: Exchange '{name}' is not supported. Skipping.", file=sys.stderr)
        self.max_workers = max_workers

    def fetch_all(self, bases: List[str], quotes: List[str], verbose: bool) -> List[CryptoResult]:
        results =[]
        tasks =[]

        # Generate all combinations
        for exchange in self.exchanges:
            for base in bases:
                for quote in quotes:
                    tasks.append((exchange, base, quote))

        # Execute concurrently with Rate Limiting (max_workers)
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
                    
        # Sort results for consistent output (by Base -> Quote -> Exchange)
        results.sort(key=lambda x: (x.base_coin, x.quote_coin, x.exchange))
        return results


class CryptoCheckCLI:
    def __init__(self):
        self.parser = self._build_parser()

    def _build_parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(description="Fetch real-time crypto prices concurrently.")
        parser.add_argument("-b", "--base", type=str, default="BTC,ETH,BNB,TRUMP", help="Base coins (comma-separated)")
        parser.add_argument("-q", "--quote", type=str, default="USDT,USDC", help="Quote coins (comma-separated)")
        parser.add_argument("-e", "--exchange", type=str, default="Binance,OKX,MEXC,Pionex", help="Exchanges (comma-separated)")
        parser.add_argument("-o", "--output", choices=["table", "json", "csv"], default="table", help="Output format")
        parser.add_argument("-v", "--verbose", action="store_true", help="Enable verbose logging")
        return parser

    def format_output(self, results: List[CryptoResult], fmt: str):
        total = len(results)
        succeeded = sum(1 for r in results if r.status == "ok")
        failed = total - succeeded

        if fmt == "json":
            output = {
                "summary": {"total": total, "succeeded": succeeded, "failed": failed},
                "results":[asdict(r) for r in results]
            }
            print(json.dumps(output, indent=2, ensure_ascii=False))

        elif fmt == "csv":
            writer = csv.writer(sys.stdout)
            writer.writerow(["exchange", "base_coin", "quote_coin", "symbol", "price", "status", "latency_ms"])
            for r in results:
                writer.writerow([r.exchange, r.base_coin, r.quote_coin, r.symbol, r.price, r.status, r.latency_ms])

        else:  # table
            print(f"\n{Style.BRIGHT}Crypto Price Check{Style.RESET_ALL}")
            print(f"{'EXCHANGE':<12}{'PAIR':<12}{'SYMBOL':<14}{'PRICE':<14}{'LATENCY':<10}{'STATUS'}")
            print("─" * 75)
            for r in results:
                pair = f"{r.base_coin}/{r.quote_coin}"
                
                # Color coding based on status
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

        # Exit code logic based on SDD
        if failed > 0 and succeeded == 0:
            sys.exit(1) # All failed
        elif failed > 0:
            sys.exit(1) # Partial failure
        sys.exit(0) # All success

    def run(self):
        args = self.parser.parse_args()
        
        bases = [b.strip().upper() for b in args.base.split(",") if b.strip()]
        quotes = [q.strip().upper() for q in args.quote.split(",") if q.strip()]
        exchanges = [e.strip() for e in args.exchange.split(",") if e.strip()]

        # SDD Test Case 5: Invalid exchange check
        valid_exchanges = CryptoFetcher.EXCHANGE_MAP.keys()
        invalid_exchanges =[e for e in exchanges if e not in valid_exchanges]
        if invalid_exchanges:
            print(f"Error: invalid choice: {', '.join(invalid_exchanges)}. Available: {', '.join(valid_exchanges)}", file=sys.stderr)
            sys.exit(2)

        fetcher = CryptoFetcher(exchange_names=exchanges, max_workers=5)
        results = fetcher.fetch_all(bases, quotes, args.verbose)
        
        self.format_output(results, args.output)

if __name__ == "__main__":
    cli = CryptoCheckCLI()
    cli.run()