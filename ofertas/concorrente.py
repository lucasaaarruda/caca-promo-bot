"""Acompanha um grupo de ofertas de outra pessoa (concorrente) pelo número do bot no WhatsApp e compara com o nosso.

O número do bot entra no grupo (pelo link de convite); a Evolution API guarda as mensagens que chegam e este módulo
lê os POSTS DE OFERTA de lá (frase, nome, preço, cupom, loja). Não guarda número de ninguém: quem postou vira só um
código curto, para contar quantos remetentes (bots) o grupo usa.

Os grupos acompanhados ficam em data/concorrentes.json:
    [{"nome": "Achado De Carro #53", "grupo": "120363...@g.us", "canal": "automotivo"}]
"canal" é o nosso canal que serve de comparação. Em grupo que posta de tudo, "so_do_nicho": true faz a comparação
contar só as ofertas do nicho desse canal.
"""
import datetime as dt
import hashlib
import json
import logging
import re
from collections import Counter
from contextlib import closing

from . import chamadas, db, whatsapp
from .caminhos import DATA_DIR
from .config import config
from .nichos import categorias_confiaveis, relevante

log = logging.getLogger("ofertas.concorrente")

ARQ = DATA_DIR / "concorrentes.json"
POR_PAGINA = 100
MAX_PAGINAS = 20


def ler() -> list[dict]:
    if not ARQ.exists():
        return []
    try:
        return [c for c in json.loads(ARQ.read_text(encoding="utf-8")) if c.get("grupo")]
    except (ValueError, TypeError):
        return []


def _tabela(c) -> None:
    c.execute("CREATE TABLE IF NOT EXISTS concorrente_posts (id TEXT PRIMARY KEY, grupo TEXT, ts TEXT, remetente TEXT,"
              " texto TEXT)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_conc_grupo_ts ON concorrente_posts (grupo, ts)")


# ── leitura ─────────────────────────────────────────────────────────

def _texto(msg: dict) -> str:
    m = msg.get("message") or {}
    return (m.get("conversation") or (m.get("extendedTextMessage") or {}).get("text")
            or (m.get("imageMessage") or {}).get("caption") or (m.get("videoMessage") or {}).get("caption") or "")


def _registros(resp: dict) -> tuple[list[dict], int]:
    bloco = resp.get("messages", resp) if isinstance(resp, dict) else {}
    if isinstance(bloco, list):
        return bloco, 1
    return bloco.get("records") or [], int(bloco.get("pages") or 1)


def coletar() -> int:
    """Lê as mensagens novas dos grupos acompanhados e guarda as que são post (têm link ou cupom). Devolve quantas."""
    grupos = ler()
    if not grupos or not whatsapp.configurado():
        return 0
    inst = whatsapp.ler()["instance"]
    novas = 0
    with closing(db._conn()) as c:
        _tabela(c)
        for g in grupos:
            for pagina in range(1, MAX_PAGINAS + 1):
                try:
                    resp = whatsapp._chamar("POST", f"/chat/findMessages/{inst}",
                                            where={"key": {"remoteJid": g["grupo"]}}, page=pagina, offset=POR_PAGINA)
                except RuntimeError as e:
                    log.warning("Concorrente %s: não consegui ler as mensagens (%s)", g.get("nome"), e)
                    break
                registros, paginas = _registros(resp)
                ja_tinha = 0
                for r in registros:
                    texto = _texto(r).strip()
                    chave = r.get("key") or {}
                    if not texto or chave.get("fromMe") or not re.search(r"https?://|cupom", texto, re.I):
                        continue
                    ts = dt.datetime.fromtimestamp(int(r.get("messageTimestamp") or 0)).isoformat(timespec="seconds")
                    quem = chave.get("participant") or chave.get("participantAlt") or ""
                    codigo = hashlib.sha1(quem.encode()).hexdigest()[:6] if quem else ""
                    cur = c.execute("INSERT OR IGNORE INTO concorrente_posts VALUES (?,?,?,?,?)",
                                    (chave.get("id") or f"{g['grupo']}|{ts}", g["grupo"], ts, codigo, texto))
                    if cur.rowcount:
                        novas += 1
                    else:
                        ja_tinha += 1
                c.commit()
                # páginas vêm da mais nova para a mais antiga: achou o que já tinha, o resto também já está guardado
                if ja_tinha or pagina >= paginas or not registros:
                    break
    if novas:
        log.info("Concorrente: %d posts novos guardados", novas)
    return novas


# ── leitura do post ─────────────────────────────────────────────────

_PRECO = r"R\$\s*([\d.]+(?:,\d{2})?)"
_NAO_CODIGO = {"AQUI", "MERCADO", "LIVRE", "SHOPEE", "AMAZON", "CUPOM", "CUPONS", "NOVO", "NOVOS", "EXTRA", "MELI",
               "ANTES", "ATIVO", "ATIVE", "ATIVAR", "VALIDO", "LIBERADO", "LIBERADOS", "DISPONIVEL", "EXCLUSIVO", "PARA",
               "NESSE", "NESTE", "DESSE", "DESCONTO", "ESPECIAL"}


def _valor(s: str) -> float:
    return float(s.replace(".", "").replace(",", "."))


def _linha_de_texto(linha: str) -> str:
    """Sem a marcação do WhatsApp (*negrito*, _itálico_, ~riscado~) nem os emojis do começo ("🚚 *FAHAD 80ML*")."""
    return re.sub(r"^[^\w(\"'¿¡]+", "", linha.strip(" *_~")).strip(" *_~")


def _e_linha_de_preco(linha: str) -> bool:
    return bool(re.match(r"(de|por)\b", linha, re.I) or "R$" in linha or re.search(r"\bcupom\b", linha, re.I))


def analisar(texto: str) -> dict:
    """Post no formato dos grupos de achadinhos -> {chamada, nome, preco, de, pix, cupons, loja, so_cupom}.
    Formatos vistos: "CHAMADA / Nome / de R$ X por R$ Y / link" (Achado de Carro), "Nome / de R$ X por R$ Y" (Radar),
    "🚚 *Nome* / _Oferta no Mercado Livre_ / 💰 De ~R$ X~ por *R$ Y*" (Versátil Perfumes)."""
    linhas = [_linha_de_texto(l) for l in texto.splitlines()]
    linhas = [l for l in linhas if l and not l.lower().startswith("http") and not re.match(r"oferta n[ao]s? ", l, re.I)]
    # as linhas de texto antes do preço: [chamada, nome] ou só [nome]
    textuais = []
    for l in linhas:
        if _e_linha_de_preco(l):
            break
        textuais.append(l)
    por = re.search(r"\bpor:?\s*[*~_]*\s*" + _PRECO, texto, re.I)
    de = re.search(r"\bde:?\s*[*~_]*\s*" + _PRECO, texto, re.I)
    dominio = (re.search(r"https?://([^/\s]+)", texto) or [None, ""])[1].lower()
    loja = ("mercadolivre" if "meli" in dominio or "mercadolivre" in dominio else
            "shopee" if "shopee" in dominio else "amazon" if "amzn" in dominio or "amazon" in dominio else dominio or "?")
    # o código vem em caixa alta ("Use o Cupom: *M4MELI*"); "cupom aqui" e "cupom Mercado Livre" não são código
    cupons = [x for x in re.findall(r"(?i:cupom):?\s*\*?([A-Z0-9]{4,})(?![A-Za-z0-9])", texto) if x not in _NAO_CODIGO]
    chamada, nome = (textuais[0], textuais[1]) if len(textuais) >= 2 else ("", textuais[0] if textuais else "")
    return {
        "chamada": chamada,
        "nome": nome,
        "preco": _valor(por.group(1)) if por else None,
        "de": _valor(de.group(1)) if de else None,
        "pix": bool(re.search(r"no pix", texto, re.I)),
        "cupons": [x.upper() for x in cupons],
        "loja": loja,
        "so_cupom": not por and bool(cupons),
    }


# ── cupons ──────────────────────────────────────────────────────────

# linha que é só o código ("🎟️ OFFPRATECHCASA") ou "cupom: *CODIGO*"
_LINHA_CODIGO = re.compile(r"^[^\w]*(?:(?:use o |use )?cupom(?::\s*|\s+))?\*?([A-Z0-9]{4,})\s*\*?[^\w]*$", re.I)
# "CUPOM ATIVO E PREÇO LÁ EMBAIXO" é frase em caixa alta, não código: código não vem seguido de outra palavra maiúscula
_CUPOM_INLINE = re.compile(r"(?i:cupom):?\s*\*?([A-Z0-9]{4,})(?![A-Za-z0-9])(?!\*?\s+[A-ZÀ-Ú]{1,}\b(?!\*))")


def _condicoes(linha: str) -> dict | None:
    """"10% OFF acima de R$199, máx R$150" / "R$ 15 OFF em R$ 89" / "8% OFF em R$ 199, Limite de R$ 100 OFF"."""
    if not re.search(r"\boff\b", linha, re.I):
        return None
    pct = re.search(r"(\d{1,2})\s*%\s*off", linha, re.I)
    valor = re.search(r"R\$\s*([\d.]+(?:,\d{2})?)\s*off", linha, re.I)
    minimo = re.search(r"(?:\bem|acima de|a partir de|compras? (?:a partir )?de)\s*(?:compras )?(?:de\s*)?R\$\s*([\d.]+(?:,\d{2})?)",
                       linha, re.I)
    maximo = re.search(r"(?:limit\w*|m[áa]x\w*)\.?\s*(?:(?:de|a|até)\s*)?R\$\s*([\d.]+(?:,\d{2})?)", linha, re.I)
    if not pct and not valor:
        return None
    return {"pct": int(pct.group(1)) if pct else None,
            "valor": _valor(valor.group(1)) if valor and not pct else None,
            "minimo": _valor(minimo.group(1)) if minimo else None,
            "maximo": _valor(maximo.group(1)) if maximo else None}


def cupons_do_post(texto: str) -> list[dict]:
    """Os cupons de um post, com as condições quando o post diz: [{codigo, loja, pct, valor, minimo, maximo,
    selecionados}]. Os códigos e as condições são pareados na ordem em que aparecem (vale para "código e depois a
    condição" e para "condição e depois o código")."""
    linhas = [l.strip() for l in texto.splitlines() if l.strip()]
    codigos, conds = [], []
    for l in linhas:
        m = _LINHA_CODIGO.match(l) if not re.search(r"https?://", l) else None
        cods = ([m.group(1)] if m and re.search(r"cupom|🎟|🎁", l, re.I) else []) \
            or _CUPOM_INLINE.findall(l)
        codigos += [c.upper() for c in cods if c.upper() not in _NAO_CODIGO and not c.isdigit()
                    and re.search(r"[A-Z]", c.upper()) and c.upper() == c.upper().strip()]
        cond = _condicoes(l)
        if cond:
            conds.append(cond)
    codigos = list(dict.fromkeys(codigos))
    if not codigos:
        return []
    base = texto.lower()
    loja = ("shopee" if "shopee" in base else "amazon" if "amazon" in base or "amzn" in base else
            "mercadolivre" if re.search(r"\bml\b|mercado ?livre|meli", base) else "?")
    selecionados = bool(re.search(r"selecionad|na lista|lista:", base))
    vazio = {"pct": None, "valor": None, "minimo": None, "maximo": None}
    pares = zip(codigos, conds) if len(conds) == len(codigos) else ((c, conds[0] if len(conds) == 1 else vazio)
                                                                    for c in codigos)
    # cupom dentro de um post de oferta ("de R$ 55 por R$ 35 / Use o Cupom: SEUCUPOM") vale só para aquele produto
    produto = bool(re.search(r"\bpor:?\s*[*~_]*\s*" + _PRECO, texto, re.I))
    return [{"codigo": c, "loja": loja, "selecionados": selecionados, "produto": produto, **cond} for c, cond in pares]


def descrever_cupom(c: dict) -> str:
    lojas = {"mercadolivre": "ML", "shopee": "Shopee", "amazon": "Amazon"}
    partes = [f"{lojas.get(c['loja'], c['loja'])} • {c['codigo']}"]
    if c.get("pct"):
        partes.append(f"{c['pct']}% OFF")
    elif c.get("valor"):
        partes.append(f"R$ {c['valor']:.0f} OFF")
    if c.get("minimo"):
        partes.append(f"acima de R$ {c['minimo']:.0f}")
    if c.get("maximo"):
        partes.append(f"(máx R$ {c['maximo']:.0f})")
    if c.get("selecionados"):
        partes.append("— produtos selecionados")
    return " ".join(partes)


def cupons_do_dia(dia: dt.date | None = None) -> list[dict]:
    """Todos os cupons que os grupos acompanhados divulgaram no dia (um por código, com quantas vezes apareceu e em
    quais grupos). Os de anúncio de cupom vêm com as condições; os que só aparecem dentro de uma oferta, sem."""
    dia = dia or dt.date.today()
    ini, fim = dt.datetime.combine(dia, dt.time()), dt.datetime.combine(dia + dt.timedelta(days=1), dt.time())
    nomes = {g["grupo"]: g.get("nome") or g["grupo"] for g in ler()}
    achados: dict[str, dict] = {}
    with closing(db._conn()) as c:
        _tabela(c)
        for grupo, ts, texto in c.execute("SELECT grupo, ts, texto FROM concorrente_posts WHERE ts>=? AND ts<? ORDER BY ts",
                                          (ini.isoformat(), fim.isoformat())):
            for cp in cupons_do_post(texto):
                atual = achados.get(cp["codigo"])
                if not atual:
                    achados[cp["codigo"]] = {**cp, "vezes": 1, "grupos": [nomes.get(grupo, grupo)], "primeiro": ts}
                    continue
                atual["vezes"] += 1
                atual["produto"] = atual["produto"] and cp["produto"]  # anunciado sozinho uma vez = cupom da loja
                if nomes.get(grupo, grupo) not in atual["grupos"]:
                    atual["grupos"].append(nomes.get(grupo, grupo))
                for k in ("pct", "valor", "minimo", "maximo"):  # completa com o post que trouxe as condições
                    if atual.get(k) is None and cp.get(k) is not None:
                        atual[k] = cp[k]
    return sorted(achados.values(), key=lambda x: (-x["vezes"], x["primeiro"]))


def _da_loja(c: dict) -> bool:
    """Cupom que vale para vários produtos: anunciado sozinho, ou usado em 3+ ofertas (campanha como GARAGEMPRO)."""
    return not c.get("produto") or c.get("vezes", 1) >= 3


def texto_cupons(lista: list[dict], titulo: str = "🎟 Cupons divulgados hoje nos grupos acompanhados") -> str:
    if not lista:
        return "🎟 Nenhum cupom divulgado hoje nos grupos acompanhados."
    def linha(c):
        return f"• {descrever_cupom(c)}" + (f" — {c['vezes']}x" if c["vezes"] > 1 else "")
    gerais = [c for c in lista if _da_loja(c)]
    de_produto = [c for c in lista if not _da_loja(c)]
    out = [titulo + f" ({len(lista)}):"]
    if gerais:
        out += ["Cupons da loja (valem para vários produtos):"] + [linha(c) for c in gerais[:20]]
    if de_produto:
        out += ["Cupons de um produto só (vieram dentro de uma oferta):"] + [linha(c) for c in de_produto[:12]]
    return "\n".join(out)


def cupons_novos(vistos: set[str]) -> list[dict]:
    """Cupons de loja divulgados hoje que ainda não estão em `vistos` (e os acrescenta lá): o aviso na hora."""
    novos = [c for c in cupons_do_dia() if _da_loja(c) and c["codigo"] not in vistos]
    vistos.update(c["codigo"] for c in novos)
    return novos


# ── comparação ──────────────────────────────────────────────────────

def _rotulo(titulo: str, nichos: list[str]) -> str:
    """O tipo do produto pelos grupos do banco de chamadas ("shampoo", "pneu", "capacete"...)."""
    grupos = chamadas._grupos_do_canal(nichos)
    frases = chamadas._grupo(chamadas._normalizar(titulo), grupos)
    for chaves, f in grupos:
        if f is frases:
            return chaves[0]
    return "outros"


def _palavras(t: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]{3,}", chamadas._normalizar(t))
            if w not in {"para", "com", "kit", "automotivo", "automotiva", "carro", "moto", "preto", "universal"}}


def _mesmo_produto(a: str, b: str) -> bool:
    pa, pb = _palavras(a), _palavras(b)
    comum = len(pa & pb)
    return bool(pa and pb) and comum >= 4 and comum / min(len(pa), len(pb)) >= 0.75


def relatorio(dia: dt.date | None = None) -> str:
    dia = dia or dt.date.today()
    ini, fim = dt.datetime.combine(dia, dt.time()), dt.datetime.combine(dia + dt.timedelta(days=1), dt.time())
    canais = {c.id: c for c in config.canais}
    partes = []
    with closing(db._conn()) as c:
        _tabela(c)
        for g in ler():
            linhas_db = c.execute("SELECT ts, remetente, texto FROM concorrente_posts WHERE grupo=? AND ts>=? AND ts<?",
                                  (g["grupo"], ini.isoformat(), fim.isoformat())).fetchall()
            canal = canais.get(g.get("canal", ""))
            nichos = canal.nichos if canal else []
            nossos = c.execute("SELECT titulo, preco FROM postadas WHERE uid LIKE ? AND postada_em>=? AND postada_em<?",
                               (f"{g.get('canal', '')}|%", ini.isoformat(), fim.isoformat())).fetchall()
            nossos_7d = c.execute("SELECT titulo, preco FROM postadas WHERE uid LIKE ? AND postada_em>=?",
                                  (f"{g.get('canal', '')}|%", (ini - dt.timedelta(days=6)).isoformat())).fetchall()
            partes.append(_secao(g, dia, linhas_db, nichos, nossos, nossos_7d))
    return "\n\n".join(partes) if partes else "Nenhum grupo concorrente configurado (data/concorrentes.json)."


def _secao(g: dict, dia: dt.date, linhas_db, nichos, nossos, nossos_7d) -> str:
    nome = g.get("nome") or g["grupo"]
    cab = f"🔎 {nome} x nosso {g.get('canal', '?')} — {dia:%d/%m}"
    if not linhas_db:
        return cab + "\nNenhum post lido hoje (o bot está no grupo? a Evolution API está ligada?)."
    posts = [(ts, rem, analisar(t)) for ts, rem, t in linhas_db]
    ofertas = [(ts, p) for ts, _, p in posts if p["preco"] is not None and p["nome"]]
    cat = next(iter(sorted(categorias_confiaveis(nichos))), None)
    misto = bool(g.get("so_do_nicho") and nichos)
    if misto:  # grupo que posta de tudo: compara só o que é do nicho do nosso canal
        total = len(ofertas)
        ofertas = [(ts, p) for ts, p in ofertas if relevante(p["nome"], nichos)]
        cab += f"\n(grupo misto: {len(ofertas)} de {total} ofertas são do nicho)"
    so_cupom = sum(1 for _, _, p in posts if p["so_cupom"])
    remetentes = len({r for _, r, _ in posts if r})
    lojas = Counter(p["loja"] for _, p in ofertas)
    horas = Counter(int(ts[11:13]) for ts, _ in ofertas)
    pico = ", ".join(f"{h}h" for h, _ in horas.most_common(3))
    precos = sorted(p["preco"] for _, p in ofertas)
    mediana = precos[len(precos) // 2] if precos else 0
    nossos_precos = sorted(p for _, p in nossos if p)
    nossa_mediana = nossos_precos[len(nossos_precos) // 2] if nossos_precos else 0

    out = [cab,
           f"Posts: eles {len(ofertas)} ofertas + {so_cupom} de cupons | nós {len(nossos)}"
           + (f" | {remetentes} números postando lá" if remetentes > 1 else ""),
           "Lojas deles: " + ", ".join(f"{k} {v}" for k, v in lojas.most_common()),
           f"Preço mediano: eles R$ {mediana:.0f} | nós R$ {nossa_mediana:.0f}" + (f" | horário forte: {pico}" if pico else ""),
           f"Com cupom: {sum(1 for _, p in ofertas if p['cupons'])} | no Pix: {sum(1 for _, p in ofertas if p['pix'])}"]

    # tipos de produto que eles postam bem mais que a gente
    deles = Counter(_rotulo(p["nome"], nichos) for _, p in ofertas)
    nos = Counter(_rotulo(t, nichos) for t, _ in nossos)
    falta = [(k, v, nos[k]) for k, v in deles.most_common() if k != "outros" and v >= 3 and v >= 2 * (nos[k] + 1)]
    if falta:
        out += ["", "📈 Eles postam bem mais que nós:"] + [f"• {k}: eles {v}, nós {n}" for k, v, n in falta[:8]]

    # o que eles postaram que as NOSSAS EXCLUSÕES barrariam (mesmo vindo de uma categoria do ML do nicho)
    barrados = [] if misto else list(dict.fromkeys(p["nome"] for _, p in ofertas
                                                   if nichos and not relevante(p["nome"], nichos, categoria=cat)))
    if barrados:
        out += ["", f"🚫 {len(barrados)} itens deles que o nosso filtro barraria (ex.):"] + [f"• {t[:70]}" for t in barrados[:6]]

    # mesmo produto, mais barato lá
    caros = []
    for _, p in ofertas:
        for t, preco in nossos_7d:
            if preco and _mesmo_produto(p["nome"], t) and p["preco"] < preco * 0.97:
                caros.append((p["nome"], p["preco"], preco, ", ".join(p["cupons"])))
                break
    if caros:
        out += ["", "💸 Mesmo produto mais barato lá:"] + [
            f"• {n[:55]}: R$ {a:.0f} x nosso R$ {b:.0f}" + (f" (cupom {c})" if c else "") for n, a, b, c in caros[:6]]

    frases = list(dict.fromkeys(p["chamada"].upper() for _, p in ofertas if p["chamada"]))
    if frases:
        out += ["", f"✍️ Frases que eles usaram ({len(frases)}), ex.:"] + [f"• {f[:70]}" for f in frases[:6]]
    elif ofertas:
        out += ["", "✍️ Eles postam sem frase de chamada (só o nome do produto)."]

    cupons = Counter(x for _, _, p in posts for x in p["cupons"])
    if cupons:
        out += ["", "🎟 Cupons que eles usaram: " + ", ".join(f"{k} ({v})" for k, v in cupons.most_common(10))]
    return "\n".join(out)
