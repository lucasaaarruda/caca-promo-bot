"""Correção automática dos nossos canais com base no que os grupos concorrentes postaram (uma vez por dia).

O que é corrigido sozinho (e fica em data/aprendido.json, que dá para editar ou apagar à mão):
- BUSCAS: produto do nicho que eles postaram e que nenhuma busca nossa cobre vira uma busca nova na loja onde
  eles acharam ("Processador De Áudio Com Bluetooth Taramps" -> "processador audio bluetooth taramps"). A busca só
  traz candidatos: cada oferta encontrada continua passando por TODOS os nossos filtros (nicho, exclusões, peça de
  um modelo só, preço, loja confiável). Nada do post deles é repostado.
- FRASES: a frase de chamada deles entra no nosso banco, no MESMO tipo de produto do post deles (frase de pneu só
  sai em pneu). Frase com número, preço, cupom ou link fica de fora (é do produto deles, não serve para outro).

O que NÃO é automático (vai no relatório para o dono decidir): afrouxar exclusões. Abrir o filtro sozinho traria
de volta o que o dono mandou tirar (peça de um modelo só, ferramenta no grupo de carro).

Busca e frase que os concorrentes param de usar expiram (DIAS_BUSCA / DIAS_FRASE sem aparecer de novo).
"""
import datetime as dt
import json
import logging
import re
from contextlib import closing

from . import chamadas, db
from .caminhos import DATA_DIR
from .nichos import NICHOS, _norm, relevante

log = logging.getLogger("ofertas.aprendizado")

ARQ = DATA_DIR / "aprendido.json"
JANELA_DIAS = 7          # quantos dias de posts deles entram na conta
DIAS_BUSCA = 21          # busca aprendida que eles não usam há tanto tempo sai
DIAS_FRASE = 30
MAX_BUSCAS_NICHO = 40    # teto por nicho e loja: muita busca deixa a rodada lenta
MAX_FRASES_GRUPO = 12    # por tipo de produto
PALAVRAS_BUSCA = 4

_LOJA = {"mercadolivre": "ml_buscas", "amazon": "amazon_buscas", "shopee": "shopee"}
# palavras que não ajudam a busca (medida, cor, quantidade, conectivo)
_VAZIAS = set("""
de da do das dos com sem para pra por e em a o as os ao na no nas nos um uma kit jogo par conjunto combo c p
original originais novo nova profissional premium completo completa promocao oferta preto preta branco branca
azul vermelho vermelha cinza cor cores unidade unidades un und pcs pecas peca litro litros ml l kg g cm mm
masculino masculina feminino feminina loja oficial envio imediato psi escolha seu sua seus suas ideal todos todas
opcoes tamanho tamanhos atacado
""".split())
# palavras que não dizem de QUAL produto a frase fala (as outras palavras do nome deles, como a marca, prendem a frase
# ao produto deles: "NÃO EXISTE UM MUNDO ONDE PIONEER NÃO SEJA REFERÊNCIA" não pode sair num tweeter JBL)
_GERAIS = {"carro", "carros", "automotivo", "automotiva", "veicular", "moto", "motos", "perfume", "perfumes",
           "ferramenta", "ferramentas", "country", "lavagem", "limpeza", "bateria", "baterias", "portatil", "eletrico",
           "eletrica", "sem", "fio", "alta", "pressao", "bluetooth", "intense", "parfum"}
# frase que fala do preço deles ("ANTES TAVA POR QUASE MILÃO") só vale para aquele preço
_FALA_DO_PRECO = re.compile(r"\b(ANTES|TAVA|CONTO|CONTOS|REAIS|PILA|MIL|MILÃO|MILAO|CENTAVOS?|METADE|DESCONTO|OFF|"
                            r"MENOR PREÇO|MENOR PRECO|BAIXOU|CAIU)\b")


# ── arquivo ─────────────────────────────────────────────────────────

def ler() -> dict:
    try:
        d = json.loads(ARQ.read_text(encoding="utf-8"))
        return {"buscas": d.get("buscas") or {}, "frases": d.get("frases") or {}}
    except (OSError, ValueError, AttributeError):
        return {"buscas": {}, "frases": {}}


def _salvar(d: dict) -> None:
    ARQ.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def buscas(nicho: str, campo: str) -> list[str]:
    """Buscas aprendidas de um nicho para uma loja (campo = "ml_buscas", "amazon_buscas" ou "shopee")."""
    return [b["q"] for b in ler()["buscas"].get(nicho, {}).get(campo, [])]


def frases(chave_grupo: str) -> list[str]:
    """Frases aprendidas para o tipo de produto (a 1ª palavra-chave do grupo no banco de chamadas)."""
    return [f["frase"] for f in ler()["frases"].get(chave_grupo, [])]


# ── busca a partir do nome do produto ───────────────────────────────

def _palavras(texto: str) -> list[str]:
    """Palavras do nome sem medida/código ("195/65R15", "A609", "5W-40"), cor, quantidade nem conectivo."""
    return [w for w in re.findall(r"[a-z0-9][a-z0-9-]*", _norm(texto))
            if w not in _VAZIAS and len(w) > 1 and not re.search(r"\d", w)]


def busca_do_nome(nome: str) -> str:
    """As primeiras palavras que dizem o que o produto é (sem medida, cor nem quantidade)."""
    return " ".join(_palavras(nome)[:PALAVRAS_BUSCA])


def _raiz(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def _coberto(nome: str, existentes: list[str]) -> bool:
    """Alguma busca nossa já traz esse produto? (todas as palavras da busca aparecem no nome dele; "pneu" = "pneus")"""
    p = {_raiz(w) for w in _palavras(nome)}
    for b in existentes:
        pb = {_raiz(w) for w in _palavras(b)}
        if pb and pb <= p:
            return True
    return False


# ── frase ───────────────────────────────────────────────────────────

def frase_aproveitavel(frase: str) -> str | None:
    """A frase em caixa alta, ou None se ela só serve ao produto deles (número, preço, cupom, link) ou é curta/longa."""
    f = re.sub(r"\s+", " ", frase).strip(" *_~-").upper()
    if not 8 <= len(f) <= 80 or re.search(r"\d|R\$|%|HTTP|CUPOM|LINK|GRUPO|FRETE", f):
        return None
    if len(re.findall(r"[A-ZÀ-Ú]", f)) < 6 or _FALA_DO_PRECO.search(f):
        return None
    return f


def _presa_ao_produto(frase: str, nome: str, chaves: tuple) -> bool:
    """A frase cita algo do nome deles (marca, modelo) que não é o TIPO do produto? Então só serve para o deles."""
    tipo = {w for k in chaves for w in _norm(k).split()}
    proprias = set(re.findall(r"[a-z]{4,}", _norm(nome))) - _VAZIAS - _GERAIS - tipo
    return bool(proprias & set(re.findall(r"[a-z]{4,}", _norm(frase))))


def _chaves_grupo(nome: str, nichos: list[str]) -> tuple | None:
    """O tipo do produto no banco de chamadas; None se o nome cai em mais de um tipo ("Filtro de Cabine + Spray
    Higienizador": a frase deles pode ser sobre o spray e iria parar nas frases de óleo/filtro)."""
    t = chamadas._normalizar(nome)
    grupos = chamadas._grupos_do_canal(nichos)
    batem = [g for g in grupos if g[0] not in chamadas.FRACOS and any(chamadas._posicao(t, k) is not None for k in g[0])]
    if len(batem) > 1:
        return None
    par = chamadas.grupo_do_titulo(t, grupos)
    return par[0] if par else None


# ── o aprendizado do dia ────────────────────────────────────────────

def aprender(hoje: dt.date | None = None) -> dict:
    """Lê os posts dos concorrentes dos últimos JANELA_DIAS dias, atualiza data/aprendido.json e devolve o que mudou:
    {"buscas": [(nicho, loja, busca)], "frases": [(tipo, frase)], "expiradas": n}."""
    from . import concorrente
    from .config import config

    hoje = hoje or dt.date.today()
    desde = (hoje - dt.timedelta(days=JANELA_DIAS)).isoformat()
    canais = {c.id: c for c in config.canais}
    # canal pausado não está em config.canais: usa o nicho de mesmo nome
    d = ler()
    novas_buscas, novas_frases = [], []
    with closing(db._conn()) as c:
        concorrente._tabela(c)
        for g in concorrente.ler():
            canal = canais.get(g.get("canal", ""))
            nichos = (canal.nichos if canal else []) or ([g["canal"]] if g.get("canal") in NICHOS else [])
            if not nichos:
                continue
            for ts, texto in c.execute("SELECT ts, texto FROM concorrente_posts WHERE grupo=? AND ts>=? ORDER BY ts",
                                       (g["grupo"], desde)):
                p = concorrente.analisar(texto)
                if not p["nome"] or p["preco"] is None or p["so_cupom"]:
                    continue
                # só produto que o NOSSO filtro aceita (sem a ajuda da categoria do ML): o resto não vira nada
                nicho = next((n for n in nichos if relevante(p["nome"], [n])), None)
                if not nicho:
                    continue
                dia = ts[:10]
                campo = _LOJA.get(p["loja"], "ml_buscas")
                _busca(d, nicho, campo, p["nome"], dia, novas_buscas)
                if p["chamada"]:
                    _frase(d, nichos, p["nome"], p["chamada"], dia, novas_frases)
    expiradas = _expirar(d, hoje)
    _salvar(d)
    return {"buscas": novas_buscas, "frases": novas_frases, "expiradas": expiradas}


def _busca(d, nicho, campo, nome, dia, novas) -> None:
    q = busca_do_nome(nome)
    if len(q.split()) < 2:
        return
    lista = d["buscas"].setdefault(nicho, {}).setdefault(campo, [])
    for b in lista:
        if b["q"] == q:
            b["visto"] = max(b["visto"], dia)
            return
    fixas = NICHOS[nicho].get(campo, [])
    if _coberto(nome, fixas + [b["q"] for b in lista]):
        return
    lista.append({"q": q, "visto": dia, "desde": dia})
    novas.append((nicho, campo, q))
    if len(lista) > MAX_BUSCAS_NICHO:  # sai a que eles usaram há mais tempo
        lista.sort(key=lambda b: b["visto"], reverse=True)
        del lista[MAX_BUSCAS_NICHO:]


def _frase(d, nichos, nome, chamada, dia, novas) -> None:
    f = frase_aproveitavel(chamada)
    chaves = _chaves_grupo(nome, nichos) if f else None
    if not chaves or _presa_ao_produto(f, nome, chaves):
        return
    chave = chaves[0]
    banco = {x.upper() for g in chamadas._grupos_do_canal(nichos) for x in g[1]}
    lista = d["frases"].setdefault(chave, [])
    for x in lista:
        if x["frase"] == f:
            x["visto"] = max(x["visto"], dia)
            return
    if f in banco:
        return
    lista.append({"frase": f, "visto": dia, "desde": dia})
    novas.append((chave, f))
    if len(lista) > MAX_FRASES_GRUPO:
        lista.sort(key=lambda x: x["visto"], reverse=True)
        del lista[MAX_FRASES_GRUPO:]


def _expirar(d, hoje) -> int:
    n = 0
    lim_b = (hoje - dt.timedelta(days=DIAS_BUSCA)).isoformat()
    lim_f = (hoje - dt.timedelta(days=DIAS_FRASE)).isoformat()
    for por_loja in d["buscas"].values():
        for campo, lista in por_loja.items():
            fica = [b for b in lista if b["visto"] >= lim_b]
            n += len(lista) - len(fica)
            por_loja[campo] = fica
    for chave, lista in d["frases"].items():
        fica = [x for x in lista if x["visto"] >= lim_f]
        n += len(lista) - len(fica)
        d["frases"][chave] = fica
    return n


def resumo(mudou: dict) -> str:
    """Texto para o relatório do dia."""
    b, f = mudou["buscas"], mudou["frases"]
    if not b and not f and not mudou["expiradas"]:
        return "🤖 Correção automática: nada novo hoje (o que eles postaram já está coberto)."
    lojas = {"ml_buscas": "ML", "amazon_buscas": "Amazon", "shopee": "Shopee"}
    out = [f"🤖 Correção automática com base nos concorrentes: +{len(b)} buscas, +{len(f)} frases"
           + (f", {mudou['expiradas']} antigas saíram" if mudou["expiradas"] else "")]
    if b:
        out += ["Buscas novas:"] + [f"• [{n}/{lojas.get(c, c)}] {q}" for n, c, q in b[:12]]
        if len(b) > 12:
            out.append(f"• … e mais {len(b) - 12}")
    if f:
        out += ["Frases novas:"] + [f"• ({k}) {x}" for k, x in f[:10]]
        if len(f) > 10:
            out.append(f"• … e mais {len(f) - 10}")
    out.append("(tudo em data/aprendido.json: apague uma linha de lá para desfazer)")
    return "\n".join(out)
