"""Análise semanal automática dos concorrentes, feita pelo Claude Code sem ninguém por perto.

Uma tarefa do Windows roda `python -m ofertas analise-semanal` (domingo à noite). Este módulo:
1. confere que o código está limpo (nada editado à mão e não salvo no git);
2. chama o Claude Code em modo não interativo (`claude -p`) com as instruções abaixo: ele lê a semana dos grupos
   concorrentes, compara com os nossos canais e corrige o código (buscas, filtros, frases);
3. roda TODOS os testes. Falhou um: desfaz tudo o que o Claude mudou e só avisa;
4. passou: faz commit e push, reinicia o bot e manda o resumo no Telegram.

As garantias (testes, desfazer, commit) ficam aqui no código, não dependem do Claude obedecer.
A correção diária mais simples (buscas e frases) continua em ofertas/aprendizado.py, sem Claude.
"""
import datetime as dt
import logging
import shutil
import subprocess
import sys

import requests

from .caminhos import BASE_DIR, DATA_DIR
from .config import config

log = logging.getLogger("ofertas.analise_semanal")

NOME_TAREFA = "BotOfertasAnaliseSemanal"
TIMEOUT_CLAUDE = 75 * 60
TIMEOUT_TESTES = 15 * 60
PASTA = DATA_DIR / "relatorios"
# o Claude só pode ler, editar arquivos e rodar Python/testes e git de leitura; nada de commit, push ou apagar
FERRAMENTAS = ["Read", "Grep", "Glob", "Edit", "Write", "Bash(uv run python:*)", "Bash(git diff:*)",
               "Bash(git status:*)", "Bash(git log:*)", "Bash(git show:*)"]

INSTRUCOES = """Você está rodando SOZINHO (análise semanal automática, sem o dono por perto), no projeto do bot de
ofertas. Não faça perguntas: decida e aja. Responda e escreva comentários em português.

Tarefa: "analisa os concorrentes" da última semana e corrige os nossos canais.

1. Leia data/concorrentes.json (grupos concorrentes e o nosso canal de cada um) e data/canais.json (nossos canais e
   nichos). Os posts deles estão na tabela concorrente_posts de data/ofertas.db (colunas grupo, ts, texto); os nossos,
   na tabela postadas (uid começa com "<id do canal>|"). Use ofertas.concorrente.analisar(texto) para ler cada post e
   ofertas.nichos.relevante(nome, nichos) para ver o que o nosso filtro aceita. Rode scripts com
   `uv run python -` (PYTHONPATH já é a pasta do projeto; use PYTHONIOENCODING=utf-8 se precisar).
2. Varra TODOS os posts dos últimos 7 dias, canal por canal, sem superficialidade. Compare: tipos de produto que eles
   postam e nós não; o que o nosso filtro barra e eles postam; faixa de preço; volume e horários; frases de chamada;
   cupons. Veja também data/aprendido.json (o que a correção diária automática já aprendeu) para não repetir.
3. Corrija no código: ofertas/nichos.py (ml_buscas, amazon_buscas, shopee, termos, excluir, tipos, diversidade) e
   ofertas/chamadas.py (grupos e frases). Para mudança de comportamento, ajuste ou crie teste em tests/test_basico.py.
4. Rode os testes: `uv run python -m unittest discover -s tests`. Se falhar, conserte ou desfaça a sua mudança.

Regras do dono (não negociáveis):
- NUNCA repostar produto de concorrente; os grupos deles servem só para aprender.
- Ferramenta (parafusadeira, soquete, chave de impacto...) só no canal Ferramentas, nunca no Automotivo.
- Nada de peça ou acessório de um modelo/marca de veículo só, nem item que não tem a ver com carro no Automotivo.
- Country: jeans importado (Wrangler, Ariat, Cinch) é a prioridade; também entra a lida com cavalo e Ralph Lauren.
- O aviso de associado da Amazon fica fora dos posts.
- Não mexa em data/, config.yaml, .env, nem no fluxo de postagem/WhatsApp/Telegram. Não faça commit nem push (o
  script que te chamou faz isso depois dos testes). Em string Python que não é raw, nunca escreva \\b.
- Em dúvida se uma mudança abre o filtro demais, não faça: cite no resumo como sugestão para o dono.

Sua ÚLTIMA mensagem vai direto para o Telegram do dono: texto simples (sem tabelas nem markdown), curto, em
português, com o que você mudou por canal e o que ficou como sugestão para ele decidir. Comece com
"📊 Análise semanal dos concorrentes"."""


def _git(*args, check=False) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=str(BASE_DIR), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", check=check)


def _avisar(texto: str) -> None:
    if not (config.bot_token and config.owner_id):
        return
    blocos, atual = [], ""
    for linha in texto.split("\n"):
        if len(atual) + len(linha) + 1 > 3900:
            blocos.append(atual)
            atual = ""
        atual += linha + "\n"
    for b in blocos + ([atual] if atual.strip() else []):
        try:
            requests.post(f"https://api.telegram.org/bot{config.bot_token}/sendMessage",
                          json={"chat_id": config.owner_id, "text": b}, timeout=20)
        except Exception as e:
            log.warning("Não consegui mandar o resumo no Telegram: %s", e)


def _nao_rastreados() -> set[str]:
    return {l for l in _git("ls-files", "--others", "--exclude-standard").stdout.splitlines() if l}


def _desfazer(novos: set[str]) -> None:
    """Volta o código para o último commit e apaga os arquivos que o Claude criou."""
    _git("checkout", "--", ".")
    for arq in novos:
        alvo = BASE_DIR / arq
        if alvo.is_file():
            alvo.unlink()


def _testes() -> tuple[bool, str]:
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=str(BASE_DIR),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_TESTES)
    return r.returncode == 0, (r.stdout + r.stderr)[-1500:]


def _reiniciar_bot() -> None:
    from . import autostart, instancia
    pid = instancia.rodando()
    if pid:
        instancia.encerrar(pid)
    if autostart.ativo():
        autostart.iniciar_agora()


def executar(hoje: dt.date | None = None) -> int:
    hoje = hoje or dt.date.today()
    PASTA.mkdir(parents=True, exist_ok=True)
    arq_resumo = PASTA / f"analise-semanal-{hoje:%Y-%m-%d}.txt"
    # a tarefa agendada nem sempre herda o PATH do terminal: tenta também onde o instalador do Claude Code põe o .exe
    from pathlib import Path
    padrao = Path.home() / ".local" / "bin" / ("claude.exe" if sys.platform == "win32" else "claude")
    claude = shutil.which("claude") or (str(padrao) if padrao.exists() else None)
    if not claude:
        _avisar("⚠️ Análise semanal: não achei o Claude Code neste PC (comando `claude`). Nada foi feito.")
        return 1
    if _git("status", "--porcelain", "--untracked-files=no").stdout.strip():
        _avisar("⚠️ Análise semanal não rodou: tem mudança no código ainda não salva no git (commit). "
                "Salve ou descarte e eu rodo na próxima semana (ou rode `python -m ofertas analise-semanal`).")
        return 1
    antes = _nao_rastreados()
    log.info("Análise semanal: chamando o Claude Code...")
    try:
        r = subprocess.run([claude, "-p", INSTRUCOES, "--output-format", "text", "--permission-mode", "acceptEdits",
                            "--allowedTools", *FERRAMENTAS],
                           cwd=str(BASE_DIR), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=TIMEOUT_CLAUDE, stdin=subprocess.DEVNULL)
        resumo = (r.stdout or "").strip() or (r.stderr or "").strip()[-800:]
    except subprocess.TimeoutExpired:
        r, resumo = None, "(o Claude passou do tempo limite)"
    arq_resumo.write_text(resumo, encoding="utf-8")
    novos = _nao_rastreados() - antes
    mudou = bool(_git("status", "--porcelain", "--untracked-files=no").stdout.strip() or novos)

    if r is None or r.returncode != 0:
        _desfazer(novos)
        _avisar(f"⚠️ Análise semanal falhou e nada foi alterado.\n\n{resumo[-1500:]}")
        return 1
    if not mudou:
        _avisar(resumo + "\n\n(nenhuma mudança no código esta semana)")
        return 0
    ok, saida = _testes()
    if not ok:
        _desfazer(novos)
        _avisar("⚠️ Análise semanal: as correções quebraram os testes, então desfiz tudo e o bot segue como "
                f"estava.\n\nO que o Claude tinha proposto:\n{resumo}\n\nFim da saída dos testes:\n{saida[-700:]}")
        return 1

    _git("add", "-u")
    for arq in novos:
        if arq.startswith(("ofertas/", "tests/")):
            _git("add", arq)
    msg = (f"Analise semanal dos concorrentes ({hoje:%d/%m/%Y})\n\n{resumo[:3000]}\n\n"
           "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>")
    c = _git("commit", "-q", "-m", msg)
    if c.returncode != 0:
        _desfazer(novos)
        _avisar(f"⚠️ Análise semanal: não consegui fazer o commit, desfiz as mudanças.\n{c.stderr[-500:]}")
        return 1
    p = _git("push", "-q")
    _reiniciar_bot()
    _avisar(resumo + "\n\n✅ Testes passaram, mudanças salvas"
            + (" e enviadas pro GitHub" if p.returncode == 0 else " (o push pro GitHub falhou; fica só no PC)")
            + ". Bot reiniciado.")
    return 0


# ── tarefa agendada do Windows ──────────────────────────────────────

def instalar(dia: str = "Sunday", hora: str = "23:55") -> tuple[bool, str]:
    from .autostart import _powershell, _pythonw
    script = f"""
$ErrorActionPreference = 'Stop'
$acao = New-ScheduledTaskAction -Execute '{_pythonw()}' -Argument '-m ofertas analise-semanal' -WorkingDirectory '{BASE_DIR}'
$gatilho = New-ScheduledTaskTrigger -Weekly -DaysOfWeek {dia} -At {hora}
$cfg = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2) -MultipleInstances IgnoreNew -WakeToRun
Register-ScheduledTask -TaskName '{NOME_TAREFA}' -Action $acao -Trigger $gatilho -Settings $cfg `
    -Description 'Bot de ofertas: análise semanal dos concorrentes pelo Claude Code' -Force | Out-Null
"""
    r = _powershell(script)
    return r.returncode == 0, (r.stderr or r.stdout).strip()[-400:]
