import random
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

import requests
from colorama import Fore, Style, init

init(autoreset=True)

API_URL = "https://ngl.link/api/submit"
BASE_URL = "https://ngl.link"

USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:132.0) Gecko/20100101 Firefox/132.0",
]

BANNER = f"""{Fore.RED}
  _   _  ____ _     _____           _
 | \\ | |/ ___| |   |  ___|   _  ___| | _____ _ __
 |  \\| | |  _| |   | |_ | | | |/ __| |/ / _ \\ '__|
 | |\\  | |_| | |___|  _|| |_| | (__|   <  __/ |
 |_| \\_|\\____|_____|_|   \\__,_|\\___|_|\\_\\___|_|
{Style.RESET_ALL}{Fore.WHITE}  ── CLI HTTP Dispatcher ──{Style.RESET_ALL}
"""


class NGLClient:
    def __init__(self, username: str, timeout: float = 10.0) -> None:
        self.username = username.strip()
        self.timeout = timeout
        self._local = threading.local()

    def _get_session(self) -> requests.Session:
        if not hasattr(self._local, "session"):
            self._local.session = requests.Session()
        return self._local.session

    def _build_headers(self) -> dict[str, str]:
        return {
            "Accept": "*/*",
            "Accept-Language": "en-US,en;q=0.9",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Origin": BASE_URL,
            "Referer": f"{BASE_URL}/{self.username}",
            "User-Agent": random.choice(USER_AGENTS),
            "X-Requested-With": "XMLHttpRequest",
        }

    def send_once(self, message: str) -> tuple[str, int | str]:
        """Returns ('ok', status_code), ('not_found', 404), or ('err', status_or_exc)."""
        payload = {
            "username": self.username,
            "question": message,
            "deviceId": str(uuid.uuid4()),
            "gameSlug": "",
            "referrer": "",
        }
        session = self._get_session()
        try:
            response = session.post(
                API_URL,
                headers=self._build_headers(),
                data=payload,
                timeout=self.timeout,
            )
            if response.status_code == 200:
                return "ok", response.status_code
            if response.status_code == 404:
                return "not_found", 404
            return "err", response.status_code
        except requests.RequestException as exc:
            return "err", exc.__class__.__name__


class DispatchRunner:
    def __init__(
        self,
        client: NGLClient,
        message: str,
        target_count: int,
        workers: int,
        delay: float,
    ) -> None:
        self.client = client
        self.message = message
        self.target_count = target_count
        self.workers = min(workers, target_count)
        self.delay = delay

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._succeeded = 0
        self._failed = 0
        self._in_flight = 0
        self._stopped_on_404 = False
        self._start_time = 0.0

    def _render_counter(self, last_status: str = "") -> None:
        elapsed = time.perf_counter() - self._start_time if self._start_time else 0.0
        status_tag = f" | last: {last_status}" if last_status else ""
        line = (
            f"\r\033[2K"
            f"{Fore.GREEN}Sent: {self._succeeded}/{self.target_count}{Style.RESET_ALL} "
            f"{Fore.YELLOW}Err: {self._failed}{Style.RESET_ALL} "
            f"{Fore.CYAN}| {elapsed:.1f}s{status_tag}{Style.RESET_ALL}"
        )
        print(line, end="", flush=True)

    def _acquire_slot(self) -> bool:
        with self._lock:
            if self._stop_event.is_set():
                return False
            if self._succeeded + self._in_flight >= self.target_count:
                return False
            self._in_flight += 1
            return True

    def _release_slot(self, outcome: str, detail: int | str) -> None:
        with self._lock:
            self._in_flight -= 1
            if self._stop_event.is_set():
                self._render_counter(str(detail))
                return

            if outcome == "ok":
                self._succeeded += 1
                self._render_counter(f"OK {detail}")
                if self._succeeded >= self.target_count:
                    self._stop_event.set()
            elif outcome == "not_found":
                self._failed += 1
                self._stopped_on_404 = True
                self._stop_event.set()
                self._render_counter("404 STOP")
            else:
                self._failed += 1
                self._render_counter(f"ERR {detail}")

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            if not self._acquire_slot():
                time.sleep(0.05)
                continue

            outcome, detail = self.client.send_once(self.message)
            self._release_slot(outcome, detail)

            if self.delay > 0 and not self._stop_event.is_set():
                self._stop_event.wait(self.delay)

    def run(self) -> None:
        self._start_time = time.perf_counter()
        self._render_counter("starting")

        interrupted = False
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            futures = [pool.submit(self._worker_loop) for _ in range(self.workers)]
            try:
                for future in as_completed(futures):
                    future.result()
            except KeyboardInterrupt:
                interrupted = True
                self._stop_event.set()

        elapsed = time.perf_counter() - self._start_time
        self._render_counter(
            "404" if self._stopped_on_404 else ("interrupted" if interrupted else "done")
        )
        print()

        if self._stopped_on_404:
            reason = "Stopped on HTTP 404"
        elif interrupted:
            reason = "Stopped by user (Ctrl+C)"
        else:
            reason = "Completed"

        print(
            f"{Fore.RED if self._stopped_on_404 else Fore.CYAN}"
            f"[{reason}] Sent: {self._succeeded}/{self.target_count} | "
            f"Errors: {self._failed} | Time: {elapsed:.2f}s{Style.RESET_ALL}"
        )


def prompt_non_empty(label: str) -> str:
    while True:
        value = input(label).strip()
        if value:
            return value
        print(f"{Fore.RED}[!] Required.{Style.RESET_ALL}")


def prompt_positive_int(label: str, default: Optional[int] = None) -> int:
    while True:
        raw = input(label).strip()
        if not raw and default is not None:
            return default
        try:
            num = int(raw)
            if num > 0:
                return num
        except ValueError:
            pass
        print(f"{Fore.RED}[!] Enter a positive integer.{Style.RESET_ALL}")


def prompt_non_negative_float(label: str, default: float = 0.0) -> float:
    while True:
        raw = input(label).strip()
        if not raw:
            return default
        try:
            num = float(raw)
            if num >= 0:
                return num
        except ValueError:
            pass
        print(f"{Fore.RED}[!] Enter a number >= 0.{Style.RESET_ALL}")


def main() -> None:
    print(BANNER)
    username = prompt_non_empty(f"{Fore.RED}▸ Target Username: {Style.RESET_ALL}")
    message = prompt_non_empty(f"{Fore.RED}▸ Message:         {Style.RESET_ALL}")
    count = prompt_positive_int(f"{Fore.RED}▸ Count:           {Style.RESET_ALL}")
    workers = prompt_positive_int(f"{Fore.RED}▸ Threads [10]:    {Style.RESET_ALL}", default=10)
    delay = prompt_non_negative_float(f"{Fore.RED}▸ Delay sec [0]:   {Style.RESET_ALL}", default=0.0)

    print(f"\n{Fore.WHITE}Target: @{username}  ·  Threads: {min(workers, count)}  ·  Delay: {delay}s{Style.RESET_ALL}")

    client = NGLClient(username=username)
    runner = DispatchRunner(
        client=client,
        message=message,
        target_count=count,
        workers=workers,
        delay=delay,
    )
    runner.run()


if __name__ == "__main__":
    main()
