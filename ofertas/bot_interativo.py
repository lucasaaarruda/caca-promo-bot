"""Bot do Telegram: posta os ciclos automáticos e, no privado, converte
qualquer link colado (ML/Shopee/Amazon) em post com o seu link de afiliado.
"""
import asyncio
import datetime as dt
import logging
import secrets
import time

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import NetworkError, TimedOut
from telegram.ext import (Application, CallbackQueryHandler, ChatMemberHandler, CommandHandler,
                          ContextTypes, MessageHandler, filters)

from . import aprendizado, concorrente, db, pipeline, relatorio, relatorio_completo
from .config import config
from .models import Oferta
from .sources import detectar_fonte
from .telegram_poster import postar_oferta
from .utils import extrair_cupom, extrair_urls

log = logging.getLogger("ofertas.bot")

PREVIA_VALIDADE = 3600  # segundos
_pendentes: dict[str, tuple[float, Oferta]] = {}


def _limpar_pendentes() -> None:
    agora = time.time()
    for t in [t for t, (criada, _) in _pendentes.items() if agora - criada > PREVIA_VALIDADE]:
        del _pendentes[t]


async def _cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 Bot de ofertas no ar!\n\n"
        "• Cole aqui um link do Mercado Livre, Shopee ou Amazon e eu preparo o post "
        "com o seu link de afiliado. Para incluir um cupom no post, escreva depois do link: cupom CODIGO\n"
        "• /id — mostra o ID deste chat (ou do canal, se você encaminhar um post dele)\n"
        "• /ciclo — roda uma busca de ofertas agora\n"
        "• /status — situação do bot\n"
        "• /relatorio — resumo do dia\n"
        "• /concorrente — o que o grupo concorrente postou hoje x o nosso\n"
        "• /aprender — corrige agora buscas e frases com o que os concorrentes postaram (roda sozinho todo dia)\n"
        "• /cupons — cupons que os grupos acompanhados divulgaram hoje (cupom novo eu aviso na hora)"
    )


async def _cmd_id(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        f"Este chat: `{update.effective_chat.id}`\n"
        f"Seu ID de usuário: `{update.effective_user.id}`\n\n"
        "Para descobrir o ID do canal, encaminhe aqui qualquer post dele.",
        parse_mode="Markdown",
    )


async def _cmd_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    fontes = [nome for nome, f in (("Mercado Livre", config.fonte_ml),
                                   ("Shopee", config.fonte_shopee),
                                   ("Amazon", config.fonte_amazon)) if f.get("ativa")]
    por_canal = "".join(f"   {c.rotulo}: {db.total_postadas(c.id)}\n" for c in config.canais)
    teto = f"máx. {config.max_posts_por_ciclo} posts por rodada" if config.max_posts_por_ciclo else "sem limite de posts"
    await update.message.reply_text(
        f"📊 {db.total_postadas()} ofertas postadas até agora\n{por_canal}"
        f"🔎 Fontes automáticas: {', '.join(fontes) or 'nenhuma'}\n"
        f"⏱ Rodada a cada {config.intervalo_minutos} min, {teto}\n"
        f"🎯 Desconto mínimo: {config.desconto_minimo}%"
    )


async def _cmd_relatorio(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _e_dono(update):
        return
    await update.message.reply_text(relatorio.relatorio_do_dia())


async def _enviar_relatorio_completo(bot, chat_id, dias: int = 1) -> None:
    """Gera o relatório completo (2 PDFs) e manda os dois arquivos no privado do dono."""
    try:
        arquivos = await asyncio.to_thread(relatorio_completo.gerar, dias)
        for arq in arquivos:
            with open(arq, "rb") as f:
                await bot.send_document(chat_id, f, filename=arq.name)
    except Exception as e:
        log.warning("Não consegui enviar o relatório completo: %s", e)


async def _cmd_relatorio_completo(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """/relatoriocompleto [dias]: relatório detalhado de hoje (ou dos últimos N dias)."""
    if not _e_dono(update):
        return
    try:
        dias = max(1, min(60, int(ctx.args[0]))) if ctx.args else 1
    except ValueError:
        dias = 1
    await update.message.reply_text(f"📑 Gerando o relatório completo ({'hoje' if dias == 1 else f'últimos {dias} dias'})...")
    await _enviar_relatorio_completo(ctx.bot, update.effective_chat.id, dias)


async def _relatorio_concorrente() -> str:
    await asyncio.to_thread(concorrente.coletar)
    texto = await asyncio.to_thread(concorrente.relatorio)
    return texto


async def _cmd_concorrente(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """/concorrente: o que o grupo concorrente postou hoje e o que ele tem que a gente não tem."""
    if not _e_dono(update):
        return
    if not concorrente.ler():
        await update.message.reply_text("Nenhum grupo concorrente configurado (data/concorrentes.json).")
        return
    for parte in _partes(await _relatorio_concorrente()):
        await update.message.reply_text(parte)


def _partes(texto: str, limite: int = 3900) -> list[str]:
    """O Telegram aceita até 4096 caracteres por mensagem."""
    blocos, atual = [], ""
    for linha in texto.split("\n"):
        if len(atual) + len(linha) + 1 > limite:
            blocos.append(atual)
            atual = ""
        atual += linha + "\n"
    return blocos + ([atual] if atual.strip() else [])


async def _corrigir_com_concorrentes() -> str:
    """Aprende buscas e frases com o que os concorrentes postaram e já aplica nas fontes (sem reiniciar)."""
    await asyncio.to_thread(concorrente.coletar)
    mudou = await asyncio.to_thread(aprendizado.aprender)
    if mudou["buscas"] or mudou["expiradas"]:
        config.__init__()  # as fontes releem as buscas (nichos.expandir junta as aprendidas)
    return aprendizado.resumo(mudou)


async def _cmd_aprender(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """/aprender: roda agora a correção automática com base nos concorrentes (normalmente roda sozinha todo dia)."""
    if not _e_dono(update):
        return
    for parte in _partes(await _corrigir_com_concorrentes()):
        await update.message.reply_text(parte)


async def _cmd_cupons(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """/cupons: os cupons que os grupos acompanhados divulgaram hoje, com as condições."""
    if not _e_dono(update):
        return
    await asyncio.to_thread(concorrente.coletar)
    lista = await asyncio.to_thread(concorrente.cupons_do_dia)
    for parte in _partes(concorrente.texto_cupons(lista)):
        await update.message.reply_text(parte)


# cupons de loja já avisados hoje (o 1º passe depois de ligar só anota, para não repetir os que já saíram)
_cupons_avisados: dict = {"dia": None, "vistos": set()}


async def _avisar_cupons_novos(bot) -> None:
    hoje = dt.date.today()
    primeira = _cupons_avisados["dia"] != hoje
    if primeira:
        _cupons_avisados.update(dia=hoje, vistos=set())
    novos = await asyncio.to_thread(concorrente.cupons_novos, _cupons_avisados["vistos"])
    if novos and not primeira:
        await pipeline.avisar_dono(bot, concorrente.texto_cupons(novos, "🎟 Cupom novo nos grupos acompanhados"),
                                   repetir_apos_h=0)


async def _job_concorrente_coleta(ctx: ContextTypes.DEFAULT_TYPE):
    """A cada minuto guarda tudo o que os grupos acompanhados postaram. NÃO reposta nada: o acumulado dos dias é a
    base para corrigir os nossos grupos (buscas, filtros, frases), via relatório e /concorrente. Cupom de loja novo
    é avisado ao dono na hora."""
    try:
        novas = await asyncio.to_thread(concorrente.coletar)
        if novas or _cupons_avisados["dia"] != dt.date.today():
            await _avisar_cupons_novos(ctx.bot)
    except Exception as e:  # nunca derruba o bot por causa disso
        log.warning("Leitura do grupo concorrente falhou: %s", e)


async def _job_relatorio(ctx: ContextTypes.DEFAULT_TYPE):
    await pipeline.avisar_dono(ctx.bot, relatorio.relatorio_do_dia(), repetir_apos_h=0)
    if concorrente.ler():
        try:  # todo dia: corrige os nossos canais com o que os concorrentes postaram
            for parte in _partes(await _corrigir_com_concorrentes()):
                await pipeline.avisar_dono(ctx.bot, parte, repetir_apos_h=0)
        except Exception as e:
            log.warning("Correção automática com os concorrentes falhou: %s", e)
        try:
            for parte in _partes(await _relatorio_concorrente()):
                await pipeline.avisar_dono(ctx.bot, parte, repetir_apos_h=0)
            lista = await asyncio.to_thread(concorrente.cupons_do_dia)
            for parte in _partes(concorrente.texto_cupons(lista)):
                await pipeline.avisar_dono(ctx.bot, parte, repetir_apos_h=0)
        except Exception as e:
            log.warning("Relatório do concorrente falhou: %s", e)
    if config.owner_id:
        await _enviar_relatorio_completo(ctx.bot, config.owner_id, 1)  # os arquivos também ficam em data/relatorios/


def _e_dono(update: Update) -> bool:
    return bool(config.owner_id) and update.effective_user.id == config.owner_id


async def _cmd_ciclo(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _e_dono(update):
        return
    await update.message.reply_text("🔄 Rodando um ciclo de busca...")
    postadas = await pipeline.executar_ciclo(ctx.bot)
    await update.message.reply_text(f"✅ Ciclo terminou: {postadas} oferta(s) postada(s).")


async def _receber_link(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not config.owner_id:
        await update.message.reply_text(
            "⚠️ Defina TELEGRAM_OWNER_ID no .env para usar o conversor.\n"
            f"Seu ID de usuário é `{update.effective_user.id}`.", parse_mode="Markdown")
        return
    if not _e_dono(update):
        return

    msg = update.effective_message
    urls = extrair_urls(msg.text or msg.caption or "")
    fonte = url = None
    for u in urls:
        fonte = detectar_fonte(u)
        if fonte:
            url = u
            break
    if not fonte:
        await update.message.reply_text("Não reconheci nenhum link de ML, Shopee ou Amazon aí. 🤔")
        return

    aviso = await update.message.reply_text("🔎 Convertendo, um instante...")
    try:
        oferta = await asyncio.to_thread(fonte.converter, url)
    except Exception as e:
        await aviso.edit_text(f"❌ Não consegui converter: {e}")
        return
    await aviso.delete()
    oferta.cupom = extrair_cupom(msg.text or msg.caption)

    token = secrets.token_hex(4)
    _limpar_pendentes()
    _pendentes[token] = (time.time(), oferta)
    if not config.canais:
        await update.message.reply_text("⚠️ Nenhum canal ativo. Crie um no painel (seção Canais).")
        return
    teclado = InlineKeyboardMarkup(
        [[InlineKeyboardButton("🛒 Pegar oferta", url=oferta.url_afiliado)]]
        + [[InlineKeyboardButton(f"✅ Postar em {c.rotulo}", callback_data=f"post:{token}:{c.id}")]
           for c in config.canais]
        + [[InlineKeyboardButton("🗑 Descartar", callback_data=f"drop:{token}")]])
    await postar_oferta(ctx.bot, oferta, update.effective_chat.id, teclado=teclado)


async def _receber_forward(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    texto = msg.text or msg.caption or ""
    if any(detectar_fonte(u) for u in extrair_urls(texto)):
        await _receber_link(update, ctx)  # encaminhou uma oferta -> converte normalmente
        return
    origem = getattr(msg, "forward_origin", None)
    chat_origem = getattr(origem, "chat", None)
    if chat_origem:
        await msg.reply_text(
            f"📢 ID desse canal/grupo: `{chat_origem.id}`\n"
            "Use esse valor no campo “ID do canal” ao criar o canal no painel.",
            parse_mode="Markdown",
        )
    else:
        await msg.reply_text(
            "Não consegui ver de onde veio — encaminhe direto do canal, sem intermediários."
        )


async def _entrou_em_chat(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Quando o bot é adicionado a um canal/grupo, manda o ID no privado do dono (para cadastrar o canal)."""
    ev = update.my_chat_member
    if not ev or ev.chat.type == "private" or not config.owner_id:
        return
    status = ev.new_chat_member.status
    if status not in ("administrator", "member"):
        return
    pode_postar = getattr(ev.new_chat_member, "can_post_messages", None)
    if ev.chat.type == "channel" and status == "administrator" and pode_postar is False:
        aviso = "\n⚠️ Falta a permissão de *Publicar mensagens* para o bot neste canal."
    elif ev.chat.type == "channel" and status != "administrator":
        aviso = "\n⚠️ O bot precisa ser *administrador* do canal para postar."
    else:
        aviso = "\n✅ Permissões ok."
    await ctx.bot.send_message(
        config.owner_id,
        f"📢 Fui adicionado em *{ev.chat.title}*\nID: `{ev.chat.id}`{aviso}\n"
        "Cadastre no painel (Canais) usando esse ID, ou mande o ID para o Claude.",
        parse_mode="Markdown")


async def _callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not _e_dono(update):
        await q.answer()
        return
    await q.answer()
    acao, _, resto = q.data.partition(":")
    token, _, canal_id = resto.partition(":")
    _limpar_pendentes()
    # "post" mantém a prévia (dá para postar em vários canais); "drop" descarta
    item = _pendentes.get(token) if acao == "post" else _pendentes.pop(token, None)
    oferta = item[1] if item else None

    async def _status(texto: str):
        markup = q.message.reply_markup if acao == "post" and oferta else None
        if q.message.photo:
            await q.edit_message_caption((q.message.caption or "") + f"\n\n{texto}", reply_markup=markup)
        else:
            await q.edit_message_text((q.message.text or "") + f"\n\n{texto}", reply_markup=markup)

    if not oferta:
        await _status("⚠️ Essa prévia expirou — mande o link de novo.")
        return
    if acao == "post":
        canal = next((c for c in config.canais if c.id == canal_id), None)
        if not canal:
            await _status("⚠️ Esse canal não existe mais (reinicie o bot depois de editar canais).")
            return
        await postar_oferta(ctx.bot, oferta, canal.chat_id, estilo=canal.estilo_post, nichos=canal.nichos)
        db.registrar(oferta, canal.id)
        await _status(f"✅ Postada em {canal.rotulo}")
    else:
        await _status("🗑 Descartada.")


async def _job_ciclo(ctx: ContextTypes.DEFAULT_TYPE):
    try:
        await pipeline.executar_ciclo(ctx.bot)
    except Exception as e:
        log.exception("Ciclo automático falhou")
        await pipeline.avisar_dono(ctx.bot, f"⚠️ O ciclo automático falhou: {type(e).__name__}: {e}")


async def _avisar_online(app: Application) -> None:
    nomes = "\n".join(c.rotulo for c in config.canais) or "nenhum canal ativo"
    await pipeline.avisar_dono(app.bot, f"🟢 Bot online. Canais:\n{nomes}", repetir_apos_h=0)


async def _erro(update, ctx: ContextTypes.DEFAULT_TYPE):
    """Queda de rede com o Telegram é passageira (o bot tenta de novo sozinho): uma linha basta.
    Qualquer outro erro continua com o detalhe completo."""
    if isinstance(ctx.error, (NetworkError, TimedOut)):
        log.warning("Rede instável com o Telegram (%s); o bot tenta de novo sozinho", ctx.error)
    else:
        log.error("Erro inesperado no bot", exc_info=ctx.error)


def rodar():
    if not config.bot_token:
        raise SystemExit("TELEGRAM_BOT_TOKEN não configurado: preencha o token no painel ou no .env (veja o README, passo 3).")

    app = (Application.builder().token(config.bot_token).post_init(_avisar_online)
           .connect_timeout(15).read_timeout(20).write_timeout(20).pool_timeout(15).build())
    app.add_error_handler(_erro)
    app.add_handler(CommandHandler("start", _cmd_start))
    app.add_handler(CommandHandler("id", _cmd_id))
    app.add_handler(CommandHandler("status", _cmd_status))
    app.add_handler(CommandHandler("ciclo", _cmd_ciclo))
    app.add_handler(CommandHandler("relatorio", _cmd_relatorio))
    app.add_handler(CommandHandler("aprender", _cmd_aprender))
    app.add_handler(CommandHandler("cupons", _cmd_cupons))
    app.add_handler(CommandHandler("relatoriocompleto", _cmd_relatorio_completo))
    app.add_handler(CommandHandler("concorrente", _cmd_concorrente))
    app.add_handler(CallbackQueryHandler(_callback))
    app.add_handler(ChatMemberHandler(_entrou_em_chat, ChatMemberHandler.MY_CHAT_MEMBER))
    app.add_handler(MessageHandler(filters.FORWARDED & filters.ChatType.PRIVATE, _receber_forward))
    app.add_handler(MessageHandler(
        (filters.TEXT | filters.CAPTION) & filters.ChatType.PRIVATE & ~filters.COMMAND,
        _receber_link))

    tem_fonte = any(f.get("ativa") for f in
                    (config.fonte_ml, config.fonte_shopee, config.fonte_amazon))
    if tem_fonte and config.intervalo_minutos > 0 and config.canais:
        app.job_queue.run_repeating(_job_ciclo, interval=config.intervalo_minutos * 60, first=30)
        log.info("Ciclo automático a cada %d min", config.intervalo_minutos)
    else:
        log.info("Ciclo automático desligado (sem fonte ativa ou sem canal ativo)")

    if concorrente.ler():
        app.job_queue.run_repeating(_job_concorrente_coleta, interval=60, first=90)  # a cada minuto: não perde nada
        log.info("Acompanhando %d grupo(s) concorrente(s)", len(concorrente.ler()))

    if config.relatorio_hora and config.owner_id:
        try:
            import datetime as dt
            from tzlocal import get_localzone
            h, m = (int(x) for x in config.relatorio_hora.split(":"))
            app.job_queue.run_daily(_job_relatorio, time=dt.time(h, m, tzinfo=get_localzone()))
            log.info("Relatório diário às %s", config.relatorio_hora)
        except ValueError:
            log.warning("relatorio_hora inválida no config.yaml (%r): use HH:MM", config.relatorio_hora)

    log.info("Bot rodando — fale com ele no privado do Telegram")
    # bootstrap_retries=-1: se a rede ainda não subiu (ex.: PC acabou de ligar), tenta de novo em vez de encerrar
    app.run_polling(allowed_updates=Update.ALL_TYPES, bootstrap_retries=-1)
