"""Acesso às lojas com intervalo entre requisições e tentativas limitadas."""
import os
import time
from collections.abc import Callable

import httpx

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9",
}


class FetchError(Exception):
    """A página não pôde ser lida."""


class PageBlocked(FetchError):
    """A loja bloqueou o robô ou mostrou uma página sem produtos reconhecíveis."""


class PoliteClient:
    def __init__(self, min_interval_s: float = 3.0, timeout_s: float = 20.0, retries: int = 2,
                 transport: httpx.BaseTransport | None = None,
                 sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic):
        self.min_interval_s = min_interval_s
        self.retries = retries
        self._sleep, self._clock = sleep, clock
        self._last: float | None = None
        self._http = httpx.Client(headers=HEADERS, timeout=timeout_s, follow_redirects=True,
                                  transport=transport)

    def _wait_turn(self) -> None:
        if self._last is not None:
            gap = self.min_interval_s - (self._clock() - self._last)
            if gap > 0:
                self._sleep(gap)
        self._last = self._clock()

    def get(self, url: str) -> str:
        last_error = ""
        for _ in range(self.retries + 1):
            self._wait_turn()
            try:
                r = self._http.get(url)
            except httpx.HTTPError as e:
                last_error = f"falha de conexão ({type(e).__name__})"
                continue
            if r.status_code in (403, 429):
                raise PageBlocked(f"a loja bloqueou o acesso (HTTP {r.status_code})")
            if r.status_code >= 500:
                last_error = f"erro na loja (HTTP {r.status_code})"
                continue
            if r.status_code >= 400:
                raise FetchError(f"página não encontrada (HTTP {r.status_code})")
            return r.text
        raise FetchError(f"{last_error} depois de {self.retries + 1} tentativas")

    def close(self) -> None:
        self._http.close()


_CHALLENGE_MARKERS = ("just a moment", "um momento", "attention required", "verifique se você é humano",
                      "checking your browser", "cf-chl")


class BrowserClient:
    """Lê a página com um Chromium de verdade (Playwright), para lojas que montam
    a página por JavaScript ou recusam clientes HTTP simples.

    Mesmo contrato do PoliteClient: get(url) -> html, intervalo mínimo entre
    páginas, PageBlocked em 403/429 que não se resolvem sozinhos.
    """

    def __init__(self, min_interval_s: float = 3.0, timeout_s: float = 40.0,
                 settle_s: float = 4.0, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic):
        from playwright.sync_api import sync_playwright  # import tardio: só quem usa precisa instalar

        self.min_interval_s, self.timeout_ms, self.settle_ms = min_interval_s, timeout_s * 1000, settle_s * 1000
        self._sleep, self._clock = sleep, clock
        self._last: float | None = None
        self.json_responses: list[tuple[str, int]] = []  # (url, tamanho), útil para descobrir APIs internas
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(
            headless=True, executable_path=os.environ.get("CHROMIUM_PATH") or None,
            args=["--disable-blink-features=AutomationControlled"])
        self._ctx = self._browser.new_context(
            user_agent=HEADERS["User-Agent"], locale="pt-BR", timezone_id="America/Sao_Paulo",
            viewport={"width": 1366, "height": 900}, extra_http_headers={"Accept-Language": HEADERS["Accept-Language"]})
        self._ctx.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        self._page = self._ctx.new_page()
        self._page.on("response", self._on_response)

    def _on_response(self, resp) -> None:
        try:
            if "json" in (resp.headers.get("content-type") or ""):
                self.json_responses.append((resp.url, int(resp.headers.get("content-length") or 0)))
        except Exception:  # noqa: BLE001 — só diagnóstico
            pass

    def _wait_turn(self) -> None:
        if self._last is not None:
            gap = self.min_interval_s - (self._clock() - self._last)
            if gap > 0:
                self._sleep(gap)
        self._last = self._clock()

    def _looks_like_challenge(self) -> bool:
        try:
            head = (self._page.title() + " " + self._page.content()[:3000]).lower()
        except Exception:  # noqa: BLE001
            return False
        return any(m in head for m in _CHALLENGE_MARKERS)

    def get(self, url: str) -> str:
        from playwright.sync_api import Error as PwError

        self._wait_turn()
        try:
            resp = self._page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
        except PwError as e:
            raise FetchError(f"falha ao abrir a página no navegador ({str(e).splitlines()[0][:120]})") from e
        status = resp.status if resp else 0
        # Desafios anti-robô (Cloudflare etc.) costumam se resolver sozinhos em alguns segundos.
        if status in (403, 429, 503) or self._looks_like_challenge():
            for _ in range(8):
                self._page.wait_for_timeout(2500)
                if not self._looks_like_challenge():
                    status = 200
                    break
        if status in (403, 429) or self._looks_like_challenge():
            raise PageBlocked(f"a loja bloqueou o acesso (HTTP {status or 'desafio anti-robô'})")
        if status >= 400:
            raise FetchError(f"página não encontrada (HTTP {status})")
        try:
            self._page.wait_for_load_state("networkidle", timeout=self.settle_ms)
        except PwError:
            pass  # página que nunca fica "quieta" (anúncios, chat): segue com o que carregou
        return self._page.content()

    def close(self) -> None:
        for step in (self._ctx.close, self._browser.close, self._pw.stop):
            try:
                step()
            except Exception:  # noqa: BLE001
                pass
