"""Integração com o WhatsApp via Evolution API (gateway não oficial, self-hosted: roda num Docker
seu, e automatiza uma sessão comum de WhatsApp Web por baixo — não é a API oficial da Meta).

Config fica em data/whatsapp.json, editada pelo painel. Use um número novo e dedicado (chip/eSim
separado do seu pessoal): o WhatsApp pode banir o número por automação, principalmente em volume
alto — ver aviso no card "WhatsApp" do painel.
"""
import base64
import json
import logging
import re
import time
from html import unescape

import requests

from .caminhos import DATA_DIR
from .formatter import montar_caption
from .models import Oferta

log = logging.getLogger("ofertas.whatsapp")

ARQ = DATA_DIR / "whatsapp.json"
TENTATIVAS = 3  # queda de rede momentânea: tenta de novo em vez de perder o post
TIMEOUT = 60  # grupo novo: o Baileys (por trás da Evolution API) pode levar ~25-30s só pra configurar a
              # sessão de criptografia com os participantes antes de mandar a primeira mensagem a eles
_CAMPOS = ("base_url", "instance", "apikey")


def ler() -> dict:
    padrao = {k: "" for k in _CAMPOS}
    if not ARQ.exists():
        return padrao
    try:
        d = json.loads(ARQ.read_text(encoding="utf-8"))
    except (ValueError, TypeError):
        return padrao
    return {**padrao, **{k: str(d.get(k, "")).strip() for k in _CAMPOS}}


def salvar(dados: dict) -> None:
    atuais = ler()
    for k in _CAMPOS:
        if k not in dados:
            continue
        v = str(dados[k]).strip()
        if k == "apikey" and not v:  # não sobrescreve a chave com vazio (campo em branco = manter a atual)
            continue
        atuais[k] = v
    atuais["base_url"] = atuais["base_url"].rstrip("/")
    ARQ.write_text(json.dumps(atuais, ensure_ascii=False, indent=2), encoding="utf-8")


def configurado() -> bool:
    c = ler()
    return bool(c["base_url"] and c["instance"] and c["apikey"])


def _chamar(metodo: str, caminho: str, **json_corpo) -> dict:
    c = ler()
    if not configurado():
        raise RuntimeError("Configure a Evolution API (URL, instância e chave) no painel primeiro.")
    try:
        r = requests.request(metodo, f"{c['base_url']}{caminho}",
                             headers={"apikey": c["apikey"], "Content-Type": "application/json"},
                             json=json_corpo or None, timeout=TIMEOUT)
    except (requests.ConnectionError, requests.Timeout) as e:
        raise RuntimeError(f"Não consegui falar com a Evolution API em {c['base_url']} "
                           "— confira se ela está rodando e se a URL está certa.") from e
    try:
        dados = r.json() if r.content else {}
    except ValueError:
        dados = {}
    if r.status_code >= 400:
        raise RuntimeError(dados.get("message") or dados.get("error") or f"HTTP {r.status_code}")
    return dados


def criar_instancia() -> dict:
    c = ler()
    return _chamar("POST", "/instance/create",
                   instanceName=c["instance"], qrcode=True, integration="WHATSAPP-BAILEYS")


def conectar() -> dict:
    """Pede o QR code para parear o número — escaneie no WhatsApp do celular (Aparelhos conectados)."""
    c = ler()
    dados = _chamar("GET", f"/instance/connect/{c['instance']}")
    qr = dados.get("base64") or (dados.get("qrcode") or {}).get("base64", "")
    return {"qr": qr}


def status_conexao() -> str:
    c = ler()
    try:
        dados = _chamar("GET", f"/instance/connectionState/{c['instance']}")
    except RuntimeError:
        return "erro"
    return (dados.get("instance") or {}).get("state", "desconhecido")


def desconectar() -> None:
    c = ler()
    _chamar("DELETE", f"/instance/logout/{c['instance']}")


# ── Envio de ofertas ──────────────────────────────────────────────────

def _html_para_whatsapp(texto: str) -> str:
    """O formatter monta a legenda em HTML (padrão do Telegram); o WhatsApp usa marcação própria."""
    t = texto
    t = re.sub(r"<b>(.*?)</b>", r"*\1*", t, flags=re.S)
    t = re.sub(r"<i>(.*?)</i>", r"_\1_", t, flags=re.S)
    t = re.sub(r"<s>(.*?)</s>", r"~\1~", t, flags=re.S)
    t = re.sub(r"<code>(.*?)</code>", r"```\1```", t, flags=re.S)
    t = re.sub(r"<[^>]+>", "", t)  # qualquer outra tag HTML que tenha sobrado
    return unescape(t)


IMAGEM_MAX_BYTES = 5 * 1024 * 1024


def _imagem_base64(url: str) -> tuple[str, str] | None:
    """Baixa a foto aqui e entrega pronta (base64) à Evolution API, em vez de mandar só o link para ela baixar.

    A Evolution roda no Docker, e lá dentro o DNS devolveu só endereços IPv6 para o CDN de imagens da Amazon
    (m.media-amazon.com); sem IPv6 na rede, o download falhava (ENETUNREACH) e o post inteiro dava erro 500
    (visto em 2026-12-03). Baixando pelo bot, vale a rede normal do PC. Devolve (base64, mimetype) ou None."""
    try:
        r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
        tipo = r.headers.get("Content-Type", "").split(";")[0].strip()
        if r.status_code != 200 or not tipo.startswith("image/") or not r.content or len(r.content) > IMAGEM_MAX_BYTES:
            return None
        return base64.b64encode(r.content).decode("ascii"), tipo
    except requests.RequestException as e:
        log.info("Não consegui baixar a foto (%s); a Evolution vai tentar pelo link", e)
        return None


def postar_oferta(oferta: Oferta, grupo: str, estilo: str | None = None, nichos: list[str] | None = None) -> None:
    """Envia a oferta para um grupo/contato do WhatsApp (JID, ex.: "120363...@g.us").
    Repete em caso de queda de rede ou instância reconectando, até TENTATIVAS vezes."""
    c = ler()
    texto = _html_para_whatsapp(montar_caption(oferta, estilo, nichos))
    if oferta.imagem:
        corpo = {"number": grupo, "mediatype": "image", "media": oferta.imagem, "caption": texto}
        baixada = _imagem_base64(oferta.imagem)
        if baixada:
            dados, tipo = baixada
            corpo.update(media=dados, mimetype=tipo, fileName="oferta." + (tipo.split("/")[-1] or "jpg"))
        rota = f"/message/sendMedia/{c['instance']}"
    else:
        rota, corpo = f"/message/sendText/{c['instance']}", {"number": grupo, "text": texto}

    for tentativa in range(1, TENTATIVAS + 1):
        try:
            _chamar("POST", rota, **corpo)
            return
        except RuntimeError as e:
            if tentativa == TENTATIVAS:
                raise
            espera = 5 * tentativa
            log.warning("Rede instável ao enviar pro WhatsApp (%s); nova tentativa %d/%d em %ds",
                       e, tentativa + 1, TENTATIVAS, espera)
            time.sleep(espera)
