"""Mercado Livre: scraping da página de ofertas + link de afiliado via Linkbuilder.

O ML não tem API pública para afiliados, mas o Linkbuilder do painel usa uma API
interna simples (createLink), autenticada só pelos cookies da sessão. O bot chama
essa API de dentro de uma página logada (perfil persistente do Chrome em
data/ml_profile). Faça login uma única vez com:

    uv run python -m ofertas ml-login
"""
import logging
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from bs4 import BeautifulSoup

from .. import navegador, rodizio
from ..config import DATA_DIR, config
from ..models import Oferta
from ..utils import parse_nota, parse_preco_br, parse_vendas, sessao

log = logging.getLogger("ofertas.ml")

URL_OFERTAS = "https://www.mercadolivre.com.br/ofertas"
URL_LINKBUILDER = "https://www.mercadolivre.com.br/afiliados/linkbuilder"
API_CREATELINK = "https://www.mercadolivre.com.br/affiliate-program/api/v2/affiliates/createLink"
PERFIL_DIR = DATA_DIR / "ml_profile"

# MLB123... (anúncio/catálogo) ou MLBU123... (produto de usuário, endereço /up/). Procurar SÓ no caminho do link:
# a query traz o id da campanha de ofertas (?pdp_filters=deal:MLB1599405), igual em todos os cards da página
_RE_ID = re.compile(r"(MLBU?-?\d{6,})")


class BloqueioML(RuntimeError):
    """O ML mandou a página de verificação de tráfego suspeito em vez das ofertas."""


def e_link(url: str) -> bool:
    return any(d in url for d in ("mercadolivre.com", "mercadolibre.com", "meli.la/"))


def tem_sessao() -> bool:
    return PERFIL_DIR.exists() and any(PERFIL_DIR.iterdir())


# ── Busca de ofertas (scraping, sem login) ───────────────────────────

def _categorias() -> dict[str, str]:
    """{id: nome} das categorias do config (aceita dict ou lista de ids); vazio = todas."""
    cats = config.fonte_ml.get("categorias") or {}
    return dict(cats) if isinstance(cats, dict) else {str(c): str(c) for c in cats}


_rodizio = 0


def _categorias_da_rodada() -> dict[str, str]:
    """Rodízio: só N categorias por rodada (fonte ml.requisicoes_por_ciclo; 0 = todas), para cobrir muitas
    categorias sem martelar o site. Com 30 categorias e 10 por rodada, todas passam a cada 3 rodadas."""
    global _rodizio
    todas = list(_categorias().items()) or [("", "todas")]
    por_rodada = int(config.fonte_ml.get("requisicoes_por_ciclo", 0))
    if por_rodada <= 0 or por_rodada >= len(todas):
        return dict(todas)
    grupos = [[c for c in g.get("categorias", []) if c in dict(todas)] for g in config.fonte_ml.get("grupos") or []]
    grupos = [g for g in grupos if g]
    if len(grupos) > 1:  # vários canais: cada um tem a sua cota (canal pequeno é consultado toda rodada)
        nomes = dict(todas)
        return {c: nomes[c] for c in rodizio.escolher(grupos, por_rodada, "ml")}
    inicio = _rodizio % len(todas)
    _rodizio += por_rodada
    return dict((todas + todas)[inicio:inicio + por_rodada])


def _pedidos(categorias: dict[str, str]):
    """(id, nome, params) de cada página de ofertas a ler."""
    paginas = max(1, int(config.fonte_ml.get("paginas", 1)))
    for cat_id, nome in categorias.items():
        for pagina in range(1, paginas + 1):
            params = {}
            if cat_id:
                params["category"] = cat_id
            if pagina > 1:
                params["page"] = pagina
            yield cat_id, nome, params


def _juntar(ofertas: dict[str, Oferta], achadas: list[Oferta], cat_id: str, nome: str) -> None:
    for o in achadas:
        o.categoria = cat_id or None
        ofertas.setdefault(o.id_produto, o)
    log.info("Mercado Livre %s: %d ofertas", nome, len(achadas))


def _buscar_por_requisicao(categorias: dict[str, str]) -> list[Oferta]:
    s = sessao()
    ofertas: dict[str, Oferta] = {}
    for cat_id, nome, params in _pedidos(categorias):
        r = s.get(URL_OFERTAS, params=params or None, timeout=30)
        r.raise_for_status()
        if "account-verification" in r.url:
            # insistir só piora o bloqueio: para a rodada
            raise BloqueioML("Mercado Livre bloqueou o acesso às ofertas (verificação de tráfego suspeito)")
        _juntar(ofertas, _parse_pagina(r.text), cat_id, nome)
        time.sleep(1)
    return list(ofertas.values())


def _buscar_pelo_navegador(categorias: dict[str, str]) -> list[Oferta]:
    """Mesmas páginas, lidas pelo Chrome com a sua sessão do ML (o que o linkbuilder já usa): o ML aceita
    esse acesso mesmo quando barra as requisições simples. Abre e fecha o Chrome a cada rodada (não deixa
    aberto como na Amazon) porque o linkbuilder usa o mesmo perfil logo depois, e o perfil só abre uma vez."""
    from urllib.parse import urlencode
    from playwright.sync_api import sync_playwright

    ofertas: dict[str, Oferta] = {}
    with sync_playwright() as pw:
        ctx = _abrir_contexto(pw, headless=True)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            for cat_id, nome, params in _pedidos(categorias):
                url = URL_OFERTAS + ("?" + urlencode(params) if params else "")
                try:
                    navegador.ir(page, url, esperar="div.poly-card")
                except Exception as e:
                    log.error("Mercado Livre %s: %s", nome, str(e).splitlines()[0][:150])
                    continue  # uma categoria com problema não derruba as outras
                if "account-verification" in page.url:
                    raise BloqueioML("Mercado Livre bloqueou as ofertas até pelo navegador (verificação de tráfego suspeito)")
                _juntar(ofertas, _parse_pagina(page.content()), cat_id, nome)
                time.sleep(1)
        finally:
            ctx.close()
    return list(ofertas.values())


def buscar_ofertas() -> list[Oferta]:
    """Página de ofertas do ML, filtrada pelas categorias do config (ofertas?category=MLB...).

    Com a sessão do ML salva, lê sempre pelo navegador: o ML passou a barrar as requisições simples com a
    "verificação de tráfego suspeito" (2026-12), e insistir nelas só reforça o bloqueio do IP."""
    categorias = _categorias_da_rodada()
    if tem_sessao():
        ofertas = _buscar_pelo_navegador(categorias)
    else:
        ofertas = _buscar_por_requisicao(categorias)
    log.info("Mercado Livre: %d ofertas coletadas", len(ofertas))
    return ofertas


def _preco_de(card, seletor_base: str) -> float | None:
    fracao = card.select_one(f"{seletor_base} .andes-money-amount__fraction")
    if not fracao:
        return None
    centavos = card.select_one(f"{seletor_base} .andes-money-amount__cents")
    texto = fracao.get_text(strip=True) + ("," + centavos.get_text(strip=True) if centavos else "")
    return parse_preco_br(texto)


AVISO_CUPOM = "🎟 Preço com cupom do ML: ative o cupom na página do produto"


def _valor(inteiro: str, centavos: str | None) -> float:
    return float(inteiro.replace(".", "") + "." + (centavos or "00"))


def _preco_com_cupom(texto: str, preco: float | None) -> tuple[float | None, str | None]:
    """Selo de cupom do card do ML -> (preço do post, linha para o post). Três formatos:
    "R$ 1.455 com Cupom" (o ML já calculou o preço final, com o teto do cupom), "R$ 8 OFF com Cupom" e
    "5% OFF com Cupom". O % não entra no preço: o card não diz o teto do cupom (ex.: 20% limitado a R$ 80),
    e um preço mais baixo que o real queima o grupo; ele só é avisado."""
    if not preco:
        return preco, None
    aviso = AVISO_CUPOM
    m = re.search(r"R\$\s*([\d.]+)(?:\s*,\s*(\d{2}))?\s*com\s+cupom", texto, re.I)
    if m:
        final = _valor(m.group(1), m.group(2))
        return (final, aviso) if 0 < final < preco else (preco, None)
    m = re.search(r"R\$\s*([\d.]+)(?:\s*,\s*(\d{2}))?\s*OFF", texto, re.I)
    if m:
        off = _valor(m.group(1), m.group(2))
        return (round(preco - off, 2), aviso) if 0 < off < preco else (preco, None)
    m = re.search(r"(\d+)\s*%\s*OFF", texto, re.I)
    if m:
        return preco, f"🎟 Cupom extra de {m.group(1)}% OFF: ative na página do produto"
    return preco, None


def _parse_card(card) -> Oferta | None:
    a = card.select_one("a.poly-component__title")
    if not (a and a.get("href")):
        return None
    if "/mclics/" in a["href"]:
        return None  # patrocinado: href é link de rastreamento de clique, não o produto — createLink recusa
    titulo = a.get_text(strip=True)
    url = a["href"].split("#")[0].split("?")[0]

    m = _RE_ID.search(url)  # url já sem query/fragmento
    id_produto = m.group(1).replace("-", "") if m else url.rstrip("/").rsplit("/", 1)[-1][:40]

    preco = _preco_de(card, ".poly-price__current")
    preco_original = _preco_de(card, "s.andes-money-amount--previous")

    desconto = None
    selo = card.select_one(".poly-price__discount-polylabel, .andes-money-amount__discount")
    if selo:
        m = re.search(r"(\d+)\s*%", selo.get_text())
        desconto = int(m.group(1)) if m else None

    img = card.select_one("img.poly-component__picture")
    imagem = (img.get("data-src") or img.get("src")) if img else None
    if imagem and imagem.startswith("data:"):
        imagem = None  # placeholder de lazy-load

    partes = []
    nota = vendas = None
    review = card.select_one(".poly-component__review-compacted")
    if review:
        nota, vendas = parse_nota(review.get_text(" ", strip=True)), parse_vendas(review.get_text(" ", strip=True))
        partes.append("⭐ " + re.sub(r"\s*\|\s*", " · ", review.get_text(" ", strip=True)))
    if "Frete grátis" in card.get_text():
        partes.append("🚚 Frete grátis")
    pix = card.select_one(".poly-price__unit-description")
    if pix and "pix" in pix.get_text().lower():
        partes.append("💠 preço no Pix")
    m = re.search(r"(\d{1,2})x\s*R\$\s*([\d.]+)\s*,?\s*(\d{2})?\s*sem juros", card.get_text(" ", strip=True), re.I)
    if m and int(m.group(1)) >= 2:
        valor = m.group(2) + ("," + m.group(3) if m.group(3) else "")
        partes.append(f"💳 {m.group(1)}x de R$ {valor} sem juros")
    bloco_preco = card.select_one(".poly-component__price")
    if bloco_preco and re.search(r"OFF\s+com\s+cupom", bloco_preco.get_text(" ", strip=True), re.I):
        partes.append(AVISO_CUPOM)
    bloco_cupom = card.select_one(".poly-component__coupons")
    if bloco_cupom:
        preco, cupom_txt = _preco_com_cupom(bloco_cupom.get_text(" ", strip=True), preco)
        if cupom_txt and cupom_txt not in partes:
            partes.append(cupom_txt)
        if preco_original and preco and preco < preco_original:
            desconto = round(100 * (1 - preco / preco_original))

    # vendedor: lojas oficiais trazem o selo (svg aria-label="Loja oficial") ao lado do nome
    bloco_vendedor = card.select_one(".poly-component__seller")
    oficial = bool(bloco_vendedor and bloco_vendedor.select_one('[aria-label="Loja oficial"]'))
    if oficial:
        partes.append("🏪 Loja oficial")

    return Oferta(
        plataforma="mercadolivre",
        id_produto=id_produto,
        titulo=titulo,
        url_afiliado="",  # preenchido depois pelo Linkbuilder
        url_produto=url,
        preco=preco,
        preco_original=preco_original,
        desconto_pct=desconto,
        imagem=imagem,
        extra=" · ".join(partes) or None,
        nota=nota,
        vendas=vendas,
        # sem bloco de vendedor no card = não sabemos (None); com bloco e sem selo = vendedor comum
        loja_confiavel=True if oficial else (False if bloco_vendedor else None),
    )


def _parse_pagina(html: str) -> list[Oferta]:
    soup = BeautifulSoup(html, "lxml")
    cards = soup.select("div.poly-card")
    ofertas = [o for o in (_parse_card(c) for c in cards) if o]
    if cards and not ofertas:
        log.warning("Página de ofertas do ML mudou de layout? %d cards, 0 parseados", len(cards))
    return ofertas


# ── Link de afiliado via Linkbuilder (Playwright + sessão logada) ────

def _abrir_contexto(pw, headless: bool):
    """Google Chrome instalado + o perfil do bot (com a sessão logada no ML)."""
    return navegador.abrir_contexto(pw, PERFIL_DIR, headless)


def _achar_chrome() -> str:
    """Caminho do Google Chrome instalado (Windows, macOS ou Linux)."""
    import shutil
    candidatos: list[str] = []

    if sys.platform == "win32":
        try:
            import winreg
            for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                try:
                    chave = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe"
                    with winreg.OpenKey(hive, chave) as k:
                        candidatos.append(winreg.QueryValueEx(k, None)[0])
                except OSError:
                    continue
        except ImportError:
            pass
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                     os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                     os.environ.get("LOCALAPPDATA", "")):
            if base:
                candidatos.append(str(Path(base) / "Google/Chrome/Application/chrome.exe"))
    elif sys.platform == "darwin":
        candidatos += [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            str(Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        ]
    else:  # Linux e afins
        for nome in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                     "brave-browser", "microsoft-edge"):
            achado = shutil.which(nome)
            if achado:
                candidatos.append(achado)
        candidatos += ["/usr/bin/google-chrome", "/usr/bin/chromium",
                       "/snap/bin/chromium", "/usr/bin/chromium-browser"]

    for c in candidatos:
        if c and Path(c).exists():
            return c
    raise RuntimeError("Google Chrome não encontrado — instale o Google Chrome e tente de novo.")


def ml_login() -> None:
    """Abre um Chrome comum (SEM automação — indetectável porque não há o que
    detectar) no perfil do bot, para você logar no ML uma única vez."""
    chrome = _achar_chrome()
    PERFIL_DIR.mkdir(parents=True, exist_ok=True)
    print("\n➡️  Vai abrir um Chrome normal com o perfil do bot (separado do seu).")
    print("    1. Faça login no Mercado Livre (senha, 2FA etc.)")
    print("    2. Confira que o Linkbuilder carrega logado")
    print("    3. FECHE o navegador para terminar\n")
    proc = subprocess.Popen([chrome, f"--user-data-dir={PERFIL_DIR}", "--no-first-run",
                             "--no-default-browser-check", URL_LINKBUILDER])
    proc.wait()
    print(f"✅ Perfil salvo em {PERFIL_DIR} — o bot usa essa sessão sozinho daqui para a frente.")
    print('   Teste com: uv run python -m ofertas converter "<link de produto do ML>"')


def _criar_links_api(page, urls: list[str], etiqueta: str) -> list[str]:
    """Chama a API interna do Linkbuilder de dentro da página logada; retorna os short links.

    Payload/resposta observados em 2026-08-21:
    POST createLink {"urls": [...], "tag": "<etiqueta>"} ->
    {"status": 200, "urls": [{"id", "created", "short_url": "https://meli.la/...", ...}]}
    """
    r = page.evaluate(
        """async ({api, urls, tag}) => {
            const resp = await fetch(api, {
                method: 'POST',
                headers: {'content-type': 'application/json'},
                body: JSON.stringify({urls, tag}),
            });
            const corpo = await resp.text();
            try { return {http: resp.status, dados: JSON.parse(corpo)}; }
            catch (e) { return {http: resp.status, texto: corpo.slice(0, 300)}; }
        }""",
        {"api": API_CREATELINK, "urls": urls, "tag": etiqueta},
    )
    if r.get("http") != 200 or not r.get("dados"):
        raise RuntimeError(f"createLink respondeu HTTP {r.get('http')}: {r.get('texto', '')}")
    itens = (r["dados"].get("urls")) or []
    links = [i.get("short_url") or "" for i in itens]
    if len(links) != len(urls) or not all(links):
        raise RuntimeError(f"createLink devolveu {sum(1 for l in links if l)} links "
                           f"para {len(urls)} URLs: {r['dados']}")
    return links


def gerar_links_afiliado(ofertas: list[Oferta]) -> None:
    """Preenche oferta.url_afiliado via API do Linkbuilder (lotes de 10 URLs), com a etiqueta padrão."""
    pendentes = [o for o in ofertas if not o.url_afiliado and o.url_produto]
    if pendentes:
        gerar_links_por_etiqueta({config.ml_etiqueta: pendentes})


def gerar_links_por_etiqueta(grupos: dict[str, list[Oferta]]) -> None:
    """Como acima, mas com uma etiqueta por grupo, numa única sessão do navegador.

    Cada etiqueta aparece separada no painel de afiliados do ML: dá para medir cada canal.
    A etiqueta precisa existir na sua conta (Linkbuilder > "Etiqueta em uso"). Se o ML recusar
    a do grupo, usa a padrão do .env e avisa no log."""
    from playwright.sync_api import sync_playwright

    if not tem_sessao():
        raise RuntimeError("Sessão do ML não encontrada — rode: uv run python -m ofertas ml-login")
    if not config.ml_etiqueta:
        raise RuntimeError("ML_ETIQUETA não configurada no .env "
                           "(é a 'Etiqueta em uso' do Linkbuilder no painel de afiliados)")
    if not any(o for lista in grupos.values() for o in lista if not o.url_afiliado and o.url_produto):
        return

    with sync_playwright() as pw:
        ctx = _abrir_contexto(pw, headless=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            page.goto(URL_LINKBUILDER, wait_until="domcontentloaded")
            if "login" in page.url or "registration" in page.url:
                raise RuntimeError("Sessão do ML expirou — rode de novo: "
                                   "uv run python -m ofertas ml-login")
            page.wait_for_timeout(1500)  # deixa os scripts de sessão da página rodarem
            total = 0
            for etiqueta, ofertas in grupos.items():
                etiqueta = etiqueta or config.ml_etiqueta
                pendentes = [o for o in ofertas if not o.url_afiliado and o.url_produto]
                for i in range(0, len(pendentes), 10):
                    lote = pendentes[i:i + 10]
                    urls = [o.url_produto for o in lote]
                    try:
                        links = _criar_links_api(page, urls, etiqueta)
                    except RuntimeError as e:
                        if etiqueta == config.ml_etiqueta:
                            raise
                        log.warning("ML recusou a etiqueta '%s' (%s); usando a padrão", etiqueta, e)
                        links = _criar_links_api(page, urls, config.ml_etiqueta)
                    for o, link in zip(lote, links):
                        o.url_afiliado = link
                    total += len(lote)
            log.info("Mercado Livre: %d links de afiliado gerados", total)
        finally:
            ctx.close()


def converter(url: str) -> Oferta:
    """Link de produto -> Oferta com dados da página + link de afiliado."""
    url = url.split("#")[0]
    if "meli.la/" in url:  # link de afiliado encurtado: expande até o produto
        try:
            url = sessao().get(url, allow_redirects=True, timeout=20).url.split("#")[0]
        except Exception as e:
            log.warning("Não consegui expandir o link meli.la: %s", e)
    titulo = preco = preco_original = imagem = None
    try:
        r = sessao().get(url, timeout=25)
        soup = BeautifulSoup(r.text, "lxml")
        el = soup.select_one("h1.ui-pdp-title")
        titulo = el.get_text(strip=True) if el else None
        el = soup.select_one('meta[property="og:image"]')
        imagem = el.get("content") if el else None
        el = soup.select_one('meta[itemprop="price"]')
        if el and el.get("content"):
            preco = float(el["content"])
        else:
            el = soup.select_one(".ui-pdp-price__second-line .andes-money-amount__fraction")
            preco = parse_preco_br(el.get_text()) if el else None
        el = soup.select_one("s.andes-money-amount--previous .andes-money-amount__fraction")
        preco_original = parse_preco_br(el.get_text()) if el else None
    except Exception as e:
        log.warning("Não consegui ler a página do produto: %s", e)

    if not titulo:  # a página do produto pede captcha; a API oficial (se configurada) resolve
        from . import mercadolivre_api
        via_api = mercadolivre_api.oferta_de_url(url)
        if via_api:
            titulo, preco, preco_original, imagem = via_api.titulo, via_api.preco, via_api.preco_original, via_api.imagem

    m = _RE_ID.search(url.split("#")[0].split("?")[0])
    oferta = Oferta(
        plataforma="mercadolivre",
        id_produto=m.group(1).replace("-", "") if m else url.rstrip("/").rsplit("/", 1)[-1][:40],
        titulo=titulo or "Oferta Mercado Livre",
        url_afiliado="",
        url_produto=url.split("?")[0],
        preco=preco,
        preco_original=preco_original,
        imagem=imagem,
    )
    gerar_links_afiliado([oferta])
    if not oferta.url_afiliado:
        raise RuntimeError("Linkbuilder não devolveu o link de afiliado")
    return oferta
