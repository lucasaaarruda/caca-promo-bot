"""Leitura de páginas por um Google Chrome sem janela (Playwright), para lojas que barram requisições simples.

Amazon e Mercado Livre respondem com página de bloqueio (HTTP 503 / "tráfego suspeito") a requisições feitas pelo
`requests`, mas abrem normalmente no Chrome de verdade, do mesmo PC e IP (verificado em 2026-12-03).

O Playwright síncrono só funciona na thread que o abriu, e o bot chama as fontes de threads variadas
(asyncio.to_thread). Por isso cada `Navegador` tem uma thread própria, dona do Chrome, e as leituras entram numa fila
dela. O Chrome fica aberto entre uma leitura e outra (cookies e cache valem de uma página pra outra, o que também
parece mais com uma pessoa) e fecha sozinho depois de um tempo parado.
"""
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

from .utils import USER_AGENT

log = logging.getLogger("ofertas.navegador")


class NavegadorIndisponivel(RuntimeError):
    """Não deu pra abrir o Chrome (Playwright ou Google Chrome não instalados)."""


@dataclass
class Resposta:
    """Mesmos campos que o código já lia de um `requests.Response`."""
    status_code: int
    text: str
    url: str


def abrir_contexto(pw, perfil: Path, headless: bool):
    """Google Chrome instalado (build de produção) + perfil persistente.

    O ML recusa login no "Chrome for Testing" do Playwright, então usamos o
    Chrome real via channel="chrome" e removemos as marcas de automação.
    """
    kwargs = dict(
        channel="chrome",
        headless=headless,
        locale="pt-BR",
        args=["--disable-blink-features=AutomationControlled"],
        ignore_default_args=["--enable-automation"],
    )
    if headless:
        kwargs["user_agent"] = USER_AGENT  # o headless real se anuncia como HeadlessChrome
    else:
        kwargs["no_viewport"] = True
    perfil.mkdir(parents=True, exist_ok=True)
    try:
        return pw.chromium.launch_persistent_context(str(perfil), **kwargs)
    except Exception as e:
        if "chrome" not in str(e).lower():
            raise
        log.warning("Google Chrome não encontrado (%s); usando Chromium do projeto — "
                    "o login no ML pode ser recusado", type(e).__name__)
        kwargs.pop("channel")
        return pw.chromium.launch_persistent_context(str(perfil), **kwargs)


def ir(page, url: str, timeout_s: float = 45, esperar: str | None = None):
    """Abre a URL e espera o conteúdo aparecer. Devolve a resposta do Playwright (pode ser None).

    - esperar: seletor CSS que indica que a página carregou o que interessa (ex.: os cards de produto). Sem ele,
      espera um tempo fixo. Se o seletor não aparecer em 10s, segue com o que veio (página vazia, bloqueio...),
      e quem chamou decide o que fazer.
    - ERR_ABORTED: a navegação anterior ainda estava terminando (a página faz redirecionamentos/recargas por
      JavaScript) e atropelou esta. Respira e tenta de novo uma vez.
    """
    for tentativa in (1, 2):
        try:
            resp = page.goto(url, wait_until="domcontentloaded", timeout=timeout_s * 1000)
            break
        except Exception as e:
            if tentativa == 2 or "ERR_ABORTED" not in str(e):
                raise
            page.wait_for_timeout(2000)
    if esperar:
        try:
            page.wait_for_selector(esperar, timeout=10000)
        except Exception:
            pass
        page.wait_for_timeout(500)  # os cards seguintes terminam de renderizar
    else:
        page.wait_for_timeout(1500)
    return resp


class Navegador:
    """Chrome sem janela com perfil próprio, usado como um `requests.Session` (método get)."""

    def __init__(self, perfil: Path, ocioso_s: float = 600):
        self.perfil = perfil
        self.ocioso_s = ocioso_s
        self._exec = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"chrome-{perfil.name}")
        self._pw = self._ctx = self._page = None
        self._ultimo_uso = 0.0
        self._timer: threading.Timer | None = None

    def get(self, url: str, params: dict | None = None, timeout: float = 30, esperar: str | None = None) -> Resposta:
        if params:
            url += ("&" if "?" in url else "?") + urlencode(params)
        return self._exec.submit(self._ler, url, timeout, esperar).result()

    def fechar(self) -> None:
        self._exec.submit(self._fechar).result()

    # ── daqui pra baixo, só roda na thread do navegador ──

    def _abrir(self) -> None:
        try:
            from playwright.sync_api import sync_playwright
            self._pw = sync_playwright().start()
        except Exception as e:
            raise NavegadorIndisponivel(f"Playwright indisponível: {e}") from e
        try:
            self._ctx = abrir_contexto(self._pw, self.perfil, headless=True)
        except Exception as e:
            self._pw.stop()
            self._pw = None
            raise NavegadorIndisponivel(f"não consegui abrir o Chrome: {str(e).splitlines()[0][:200]}") from e
        self._page = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()

    def _ler(self, url: str, timeout: float, esperar: str | None) -> Resposta:
        if self._ctx is None:
            self._abrir()
        try:
            resp = ir(self._page, url, timeout, esperar)
            return Resposta(resp.status if resp else 200, self._page.content(), self._page.url)
        except Exception:
            self._fechar()  # Chrome pode ter ficado num estado estranho: abre do zero na próxima leitura
            raise
        finally:
            self._ultimo_uso = time.time()
            self._agendar_fechamento()

    def _agendar_fechamento(self) -> None:
        if self._timer:
            self._timer.cancel()
        self._timer = threading.Timer(self.ocioso_s, lambda: self._exec.submit(self._fechar_se_ocioso))
        self._timer.daemon = True
        self._timer.start()

    def _fechar_se_ocioso(self) -> None:
        if self._ctx is not None and time.time() - self._ultimo_uso >= self.ocioso_s - 1:
            self._fechar()

    def _fechar(self) -> None:
        for passo in (lambda: self._ctx and self._ctx.close(), lambda: self._pw and self._pw.stop()):
            try:
                passo()
            except Exception:
                pass
        self._pw = self._ctx = self._page = None
