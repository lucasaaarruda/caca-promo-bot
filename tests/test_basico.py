import os
import pathlib
import tempfile

# Os testes NUNCA tocam nos dados reais: apontam para uma pasta temporária antes de importar o bot.
os.environ["OFERTAS_DATA_DIR"] = tempfile.mkdtemp(prefix="ofertas-teste-")
os.environ["TELEGRAM_CHAT_ID"] = ""

import unittest
from dataclasses import replace
from datetime import datetime
from unittest import mock

from ofertas import pipeline
from ofertas.config import config, dentro_do_horario
config.exigir_loja_oficial = False  # os testes de fluxo usam ofertas sem dado de vendedor; os de loja ligam de volta
from ofertas.models import Oferta
from ofertas.utils import parse_preco_br


def oferta(plat="amazon", id_="1", titulo="Produto teste", preco=50.0, original=100.0):
    return Oferta(plataforma=plat, id_produto=id_, titulo=titulo, url_afiliado="x",
                  preco=preco, preco_original=original)


class PrecoBR(unittest.TestCase):
    def test_formatos(self):
        self.assertEqual(parse_preco_br("R$ 1.234,56"), 1234.56)
        self.assertEqual(parse_preco_br("56,43"), 56.43)
        self.assertEqual(parse_preco_br("1.234"), 1234.0)
        self.assertIsNone(parse_preco_br("grátis"))


class Horario(unittest.TestCase):
    def test_janela(self):
        with mock.patch.object(config, "horario_ativo", "08:00-23:00"):
            self.assertTrue(dentro_do_horario(datetime(2026, 1, 1, 12, 0)))
            self.assertFalse(dentro_do_horario(datetime(2026, 1, 1, 3, 0)))

    def test_janela_virando_a_noite(self):
        with mock.patch.object(config, "horario_ativo", "22:00-06:00"):
            self.assertTrue(dentro_do_horario(datetime(2026, 1, 1, 23, 0)))
            self.assertFalse(dentro_do_horario(datetime(2026, 1, 1, 12, 0)))


class Desconto(unittest.TestCase):
    def test_calculado(self):
        self.assertEqual(oferta().desconto, 50)


class Filtro(unittest.TestCase):
    def test_desconto_minimo_e_palavras(self):
        ofs = [oferta(id_="a", preco=90, original=100),
               oferta(id_="b", titulo="Capinha bonita"),
               oferta(id_="c")]
        with mock.patch.object(config, "desconto_minimo", 25), \
             mock.patch.object(config, "palavras_bloqueadas", ["capinha"]), \
             mock.patch.object(config, "preco_minimo", 0), \
             mock.patch.object(config, "preco_maximo", 0), \
             mock.patch.object(pipeline.db, "ja_postada", return_value=False):
            self.assertEqual([o.id_produto for o in pipeline.filtrar(ofs)], ["c"])


class Escolha(unittest.TestCase):
    def test_alterna_plataformas_e_pula_variacoes(self):
        ofs = [oferta("amazon", "1", "Fone Bluetooth Pro Preto X", 40),
               oferta("amazon", "2", "Fone Bluetooth Pro Preto X", 45),
               oferta("mercadolivre", "3", "Cinta reboque 4x4", 60)]
        esc = pipeline.escolher(ofs, 2)
        self.assertEqual({o.plataforma for o in esc}, {"amazon", "mercadolivre"})
        self.assertEqual(len(esc), 2)


class Relevancia(unittest.TestCase):
    def test_automotivo(self):
        from ofertas.nichos import relevante
        ok = ["Central Multimídia MP5 Tela 7 Polegadas Roadstar", "TNT Pulverizador Snow Foam 2L Manual Detailing",
              "Kit Lavagem Completa Shampoo Cera Tok Final", "Carregador De Bateria Automotivo Bivolt",
              "Assento De Carro Infantil Elevação Fit Up",
              "Rastreador GPS Veicular 4G", "Cinta Fita 70 Ton Reboque Guincho 4x4"]
        fora = ["Bíblia NVT Filament Letra Grande", "Cute & Comfy Coloring Book Livro de Colorir",
                "Hot Wheels City Pista de Brinquedo Reboque de Dragão", "Móbile Centopeia Espiral com Chocalho", "Fone De Ouvido Para Capacete Bluetooth",
                "Meditações de Marco Aurélio", "Esponja Prateada Unitária Bettanin"]
        for t in ok:
            self.assertTrue(relevante(t, ["automotivo"]), t)
        for t in fora:
            self.assertFalse(relevante(t, ["automotivo"]), t)

    def test_sem_nicho_aceita_tudo(self):
        from ofertas.nichos import relevante
        self.assertTrue(relevante("Qualquer coisa", []))


class Canais(unittest.TestCase):
    def test_validar_ids_unicos_e_obrigatorios(self):
        from ofertas import canais
        lista = canais.validar([{"nome": "Perfumes", "chat_id": "-1"}, {"nome": "Perfumes", "chat_id": "-2"}])
        self.assertEqual([c.id for c in lista], ["perfumes", "perfumes-2"])
        with self.assertRaises(ValueError):
            canais.validar([{"nome": "", "chat_id": "-1"}])
        with self.assertRaises(ValueError):
            canais.validar([{"nome": "X", "chat_id": ""}])

    def test_palavras_aceitam_texto_com_virgula(self):
        from ofertas import canais
        c = canais.validar([{"nome": "Bikes", "chat_id": "-1", "palavras": "bicicleta, capacete ciclista\nbike"}])[0]
        self.assertEqual(c.palavras, ["bicicleta", "capacete ciclista", "bike"])

    def test_filtro_por_canal(self):
        from ofertas.canais import Canal
        perfumes = Canal(id="perfumes", nome="P", chat_id="-1", nichos=["perfumes"])
        country = Canal(id="country", nome="C", chat_id="-2", nichos=["country"])
        ofs = [replace(oferta(id_="1", titulo="Perfume Asad Lattafa 100ml Eau de Parfum"), loja_confiavel=True),
               oferta(id_="2", titulo="Bota Country Masculina Couro Texana"),
               oferta(id_="3", titulo="Central Multimídia Universal")]
        with mock.patch.object(config, "desconto_minimo", 0), \
             mock.patch.object(pipeline.db, "ja_postada", return_value=False):
            self.assertEqual([o.id_produto for o in pipeline.filtrar(ofs, perfumes)], ["1"])
            self.assertEqual([o.id_produto for o in pipeline.filtrar(ofs, country)], ["2"])

    def test_ar_condicionado_usa_preco_de_referencia_por_btu(self):
        from ofertas.canais import Canal
        from ofertas.nichos import preco_referencia
        self.assertEqual(preco_referencia("Ar Condicionado Split Hi Wall Vix 9000 Btu/h Frio", ["arcondicionado"]), 1700)
        self.assertEqual(preco_referencia("Ar Condicionado Split Philco Hw In 24k Frio Br Pac24fb", ["arcondicionado"]), 3300)
        self.assertEqual(preco_referencia("Ar Condicionado Split 18.000 Btus Samsung", ["arcondicionado"]), 2700)
        self.assertAlmostEqual(preco_referencia("Ar Split Ii 24000 Elgin Ecohw Q/f", ["arcondicionado"]), 3630)
        self.assertIsNone(preco_referencia("Climatizador Ventisol 60 Litros", ["arcondicionado"]))
        self.assertIsNone(preco_referencia("Ar Condicionado Janela 10000 Btus", ["arcondicionado"]))
        self.assertIsNone(preco_referencia("Ar Condicionado Split 9000 Btu", ["automotivo"]))
        ar = Canal(id="ar", nome="Ar", chat_id="-1", nichos=["arcondicionado"], desconto_minimo=10)
        ofs = [replace(oferta(id_="barato", titulo="Ar Condicionado Split Hi Wall Vix 9000 Btu/h Frio"),
                       preco=1578.0, preco_original=1718.0, desconto_pct=8),   # 8%, mas preço bom: posta
               replace(oferta(id_="inflado", titulo="Ar Condicionado Split Inverter 9000 Btus Frio"),
                       preco=2600.0, preco_original=4500.0, desconto_pct=42),  # 42% de um "de" inflado: não posta
               replace(oferta(id_="caro", titulo="Ar Condicionado Split Inverter 12000 Btus Frio"),
                       preco=2300.0, preco_original=2450.0, desconto_pct=6)]   # nem bom preço nem desconto
        with mock.patch.object(pipeline.db, "ja_postada", return_value=False),              mock.patch.object(pipeline.db, "produtos_recentes", return_value=[]):
            self.assertEqual([o.id_produto for o in pipeline.filtrar(ofs, ar)], ["barato"])

    def test_palavras_proprias_e_excluir(self):
        from ofertas.nichos import relevante
        self.assertTrue(relevante("Bicicleta Aro 29 Mountain Bike", [], ["bicicleta"]))
        self.assertFalse(relevante("Brinquedo bicicleta infantil", [], ["bicicleta"], ["brinquedo"]))

    def test_historico_por_canal(self):
        from ofertas import db
        o = oferta(id_="h1")
        db.registrar(o, "a")
        self.assertTrue(db.ja_postada("a|" + o.uid, 7))
        self.assertFalse(db.ja_postada("b|" + o.uid, 7))


class Migracao(unittest.TestCase):
    def test_migra_canal_e_historico_em_processo_novo(self):
        import json, sqlite3, subprocess, sys
        pasta = tempfile.mkdtemp(prefix="ofertas-migra-")
        con = sqlite3.connect(os.path.join(pasta, "ofertas.db"))
        con.execute("CREATE TABLE postadas (uid TEXT PRIMARY KEY, plataforma TEXT, titulo TEXT, preco REAL, postada_em TEXT)")
        con.execute("INSERT INTO postadas VALUES ('amazon:X1','amazon','t',1.0,'2026-01-01T00:00:00')")
        con.commit(); con.close()
        with open(os.path.join(pasta, "nichos.json"), "w") as f:
            json.dump(["automotivo"], f)
        env = {**os.environ, "OFERTAS_DATA_DIR": pasta, "TELEGRAM_CHAT_ID": "-100123"}
        # importa db ANTES de config, como o bot faz de verdade (já quebrou por import circular)
        codigo = ("from ofertas import db; from ofertas.config import config; "
                  "print(len(config.canais), db.total_postadas('automotivo'))")
        r = subprocess.run([sys.executable, "-c", codigo], env=env, capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "1 1", r.stderr[-400:])


class FakeBot:
    def __init__(self):
        self.enviados = []  # (chat_id, texto)
        self.links = []     # (chat_id, url do botão)

    def _anota(self, chat_id, texto, kw):
        self.enviados.append((chat_id, texto))
        botoes = kw["reply_markup"].inline_keyboard[0] if kw.get("reply_markup") else []
        self.links.append((chat_id, botoes[0].url if botoes else None))

    async def send_message(self, chat_id, texto, **kw):
        self._anota(chat_id, texto, kw)

    async def send_photo(self, chat_id, foto, caption="", **kw):
        self._anota(chat_id, caption, kw)


class CicloMultiCanal(unittest.TestCase):
    def _rodar(self, ml_falha=False):
        import asyncio
        from ofertas.canais import Canal
        canais = [Canal(id="auto", nome="Auto", chat_id="-1", nichos=["automotivo"],
                        ml_etiqueta="etq-auto", amazon_tag="tag-auto-20"),
                  Canal(id="perf", nome="Perf", chat_id="-2", nichos=["perfumes"]),
                  Canal(id="country", nome="Country", chat_id="-3", nichos=["country"])]
        brutas = [
            Oferta("amazon", "a1", "Kit Lavagem Automotiva Shampoo Cera", "https://www.amazon.com.br/dp/a1?tag=geral-20", preco=50, preco_original=100),
            Oferta("mercadolivre", "m1", "Central Multimídia 7 polegadas carro", "", url_produto="https://ml/m1", preco=50, preco_original=100),
            Oferta("amazon", "a2", "Perfume Masculino Eau de Parfum 100ml", "https://x/a2", preco=50, preco_original=100),
            Oferta("mercadolivre", "m2", "Perfume Árabe Feminino 100ml", "", url_produto="https://ml/m2", preco=50, preco_original=100, loja_confiavel=True),
            Oferta("amazon", "a3", "Bota Country Texana Masculina", "https://x/a3", preco=50, preco_original=100),
            Oferta("amazon", "a4", "Bíblia Sagrada Letra Grande", "https://x/a4", preco=20, preco_original=100),
        ]

        self.etiquetas_usadas = []

        def gerar(grupos):
            if ml_falha:
                raise RuntimeError("Sessão do ML expirou")
            for etiqueta, ofs in grupos.items():
                self.etiquetas_usadas.append(etiqueta)
                for o in ofs:
                    o.url_afiliado = f"https://meli.la/{etiqueta}/{o.id_produto}"

        bot = FakeBot()
        with mock.patch.object(config, "canais", canais), mock.patch.object(config, "ml_etiqueta", "padrao"), mock.patch.object(pipeline.db, "_DB", pathlib.Path(tempfile.mkdtemp()) / "t.db"),             mock.patch.object(config, "horario_ativo", ""),              mock.patch.object(config, "desconto_minimo", 25),              mock.patch.object(config, "max_posts_por_ciclo", 3),              mock.patch.object(config, "espacamento_segundos", 0),              mock.patch.object(pipeline, "coletar", return_value=brutas),              mock.patch.object(pipeline.mercadolivre, "gerar_links_por_etiqueta", side_effect=gerar),              mock.patch.object(pipeline.asyncio, "sleep", new=mock.AsyncMock()),              mock.patch.object(pipeline.amazon, "vendedor_confiavel", return_value=True),              mock.patch.object(pipeline, "avisar_dono", new=mock.AsyncMock()):
            n = asyncio.run(pipeline.executar_ciclo(bot))
        self.bot = bot
        return n, bot.enviados

    def test_cada_oferta_vai_para_o_canal_certo(self):
        n, env = self._rodar()
        por_canal = {}
        for chat, txt in env:
            por_canal.setdefault(chat, []).append(txt)
        self.assertEqual(n, 5)
        self.assertEqual(len(por_canal["-1"]), 2)   # lavagem + multimídia
        self.assertEqual(len(por_canal["-2"]), 2)   # 2 perfumes
        self.assertEqual(len(por_canal["-3"]), 1)   # bota country
        self.assertFalse(any("Bíblia" in t for _, t in env))
        self.assertEqual([c for c, _ in env[:3]], ["-1", "-2", "-3"])  # intercalado

    def test_link_por_canal_etiqueta_ml_e_tag_amazon(self):
        self._rodar()
        self.assertEqual(set(self.etiquetas_usadas), {"etq-auto", "padrao"})  # 1 grupo por etiqueta
        auto = [u for chat, u in self.bot.links if chat == "-1"]
        perf = [u for chat, u in self.bot.links if chat == "-2"]
        self.assertTrue(any("etq-auto" in u for u in auto))      # ML do canal Auto: etiqueta própria
        self.assertTrue(any("tag=tag-auto-20" in u for u in auto))  # Amazon do canal Auto: tag própria
        self.assertTrue(all("etq-auto" not in u and "tag-auto" not in u for u in perf))  # outros: padrão

    def test_tag_amazon_por_canal(self):
        from ofertas.pipeline import _tag_amazon
        self.assertEqual(_tag_amazon("https://www.amazon.com.br/dp/B0?tag=geral-20&x=1", "auto-20"),
                         "https://www.amazon.com.br/dp/B0?tag=auto-20&x=1")
        self.assertEqual(_tag_amazon("https://x/dp/B0?tag=geral-20", ""), "https://x/dp/B0?tag=geral-20")

    def test_ml_fora_do_ar_nao_desperdica_vagas(self):
        n, env = self._rodar(ml_falha=True)
        self.assertEqual(n, 3)  # sobra só o que veio da Amazon: 1 por canal
        self.assertTrue(all("meli.la" not in t for _, t in env))


class Qualidade(unittest.TestCase):
    def test_parse_vendas_e_nota(self):
        from ofertas.utils import parse_nota, parse_vendas
        self.assertEqual(parse_vendas("4.8 · +5mil vendidos"), 5000)
        self.assertEqual(parse_vendas("+10mil vendidos"), 10000)
        self.assertEqual(parse_vendas("+500 vendidos"), 500)
        self.assertEqual(parse_vendas("1,2 mil vendidos"), 1200)
        self.assertIsNone(parse_vendas("4.8"))
        self.assertEqual(parse_nota("4,7 (120)"), 4.7)
        self.assertIsNone(parse_nota("sem nota"))

    def test_filtros_de_qualidade(self):
        def of(i, nota=4.8, vendas=500, preco=50, original=100):
            o = oferta(id_=i, preco=preco, original=original)
            o.nota, o.vendas = nota, vendas
            return o
        ofs = [of("bom"), of("nota-baixa", nota=3.9), of("poucas-vendas", vendas=5),
               of("desconto-irreal", preco=5, original=100), of("sem-dados", nota=None, vendas=None)]
        with mock.patch.object(config, "desconto_minimo", 25),              mock.patch.object(config, "desconto_maximo", 85),              mock.patch.object(config, "nota_minima", 4.3),              mock.patch.object(config, "vendas_minimas", 30),              mock.patch.object(pipeline.db, "ja_postada", return_value=False):
            ids = [o.id_produto for o in pipeline.filtrar(ofs)]
        self.assertEqual(ids, ["bom", "sem-dados"])  # dado desconhecido não reprova

    def test_termos_automotivo_achados_nos_dados_reais(self):
        from ofertas.nichos import relevante
        for t in ["Alto Falante Jbl Triaxial 6trfx55 Flex4 110w", "Bebê Conforto Para Bebê Comfort de 0 à 13kgs",
                  "Kit 2 Tweeter Jbl Auto St400 Preto Profissional", "Compressor de Ar Portátil Digital para Carro, Moto e Bike"]:
            self.assertTrue(relevante(t, ["automotivo"]), t)
        for t in ["Aspirador De Pó Vertical e Sem Fio Redroad W15 Seco Úmido", "Kit 4 Rádios Comunicadores Walkie Talkie"]:
            self.assertFalse(relevante(t, ["automotivo"]), t)                       # sem termo do nicho
        for t in ["Aspirador De Pó Vertical e Sem Fio Redroad W15 Seco Úmido", "Óculos De Sol Masculino Uv400 Polarizado vintage Preto"]:
            self.assertFalse(relevante(t, ["automotivo"], categoria="MLB1747"), t)  # palavra excluída vence a categoria confiável


class Legenda(unittest.TestCase):
    def test_legenda_completa(self):
        from ofertas.formatter import montar_caption
        o = Oferta("mercadolivre", "m", "Auxiliar de Partida", "u", preco=148.45, preco_original=300.0,
                   desconto_pct=50, extra="⭐ 4.8 · +5mil vendidos · 🚚 Frete grátis · 💠 preço no Pix", nota=4.8, vendas=5000)
        with mock.patch.object(config, "estilo_post", "completo"):
            c = montar_caption(o)
        for trecho in ["SUPER OFERTA", "R$ 300,00", "R$ 148,45", "-50%", "Você economiza R$ 151,55",
                       "⭐ 4,8", "+5 mil vendidos", "Frete grátis", "preço no Pix", "Mercado Livre"]:
            self.assertIn(trecho, c)
        self.assertEqual(c.count("vendidos"), 1)  # não duplica o que veio no "extra"

    def test_sem_preco_nao_quebra_e_escapa_html(self):
        from ofertas.formatter import montar_caption
        c = montar_caption(Oferta("mercadolivre", "x", "Kit <b>& cia", "u"))
        self.assertIn("&lt;b&gt;&amp; cia", c)
        self.assertNotIn("De:", c)

    def test_titulo_curto_corta_em_palavra_inteira(self):
        from ofertas.formatter import titulo_curto
        t = titulo_curto("Auxiliar de Partida " + "palavra " * 30)
        self.assertLessEqual(len(t), 96)
        self.assertTrue(t.endswith("…") and not t.endswith("pala…"))
        self.assertEqual(titulo_curto("Curto"), "Curto")

    def test_botao_fixo_por_produto(self):
        from ofertas.formatter import texto_botao
        o = oferta(id_="z9")
        self.assertEqual(texto_botao(o), texto_botao(o))


class Servico(unittest.TestCase):
    def test_espera_cresce_e_tem_teto(self):
        from ofertas.servico import espera_apos_falha
        self.assertEqual([espera_apos_falha(n) for n in (1, 2, 3, 4)], [10, 20, 40, 80])
        self.assertEqual(espera_apos_falha(50), 300)

    def test_trava_de_instancia_unica(self):
        from ofertas import instancia
        arq = pathlib.Path(tempfile.mkdtemp()) / "bot.pid"
        with mock.patch.object(instancia, "ARQ", arq):
            self.assertIsNone(instancia.rodando())
            arq.write_text(str(os.getppid()))          # outro processo vivo (o pai deste teste)
            self.assertEqual(instancia.rodando(), os.getppid())
            self.assertFalse(instancia.adquirir())      # recusa: já tem dono
            arq.write_text("999999")                    # PID morto: trava velha não vale
            self.assertIsNone(instancia.rodando())
            self.assertTrue(instancia.adquirir())
            self.assertEqual(arq.read_text(), str(os.getpid()))
            instancia.liberar()
            self.assertFalse(arq.exists())

    def test_script_da_tarefa_do_windows(self):
        from ofertas import autostart
        s = autostart.script_instalar("X")
        for trecho in ["-m ofertas servico", "AtLogOn", "-RestartCount 999", "MultipleInstances IgnoreNew",
                       "TaskName 'X'", "ExecutionTimeLimit ([TimeSpan]::Zero)"]:
            self.assertIn(trecho, s)


class Relatorio(unittest.TestCase):
    def test_resumo_e_texto(self):
        import datetime as dt
        from ofertas import db, relatorio
        from ofertas.canais import Canal
        canais = [Canal(id="auto", nome="Auto", chat_id="-1", emoji="🚗"),
                  Canal(id="perf", nome="Perf", chat_id="-2", emoji="🧴", ml_etiqueta="perf")]
        with mock.patch.object(db, "_DB", pathlib.Path(tempfile.mkdtemp()) / "r.db"),              mock.patch.object(config, "canais", canais):
            o1 = Oferta("mercadolivre", "1", "Auxiliar de Partida", "u", preco=50, preco_original=100, desconto_pct=58)
            o2 = Oferta("amazon", "2", "Kit Lavagem", "u", preco=50, preco_original=100)
            db.registrar(o1, "auto")
            db.registrar(o2, "auto")
            db.registrar_ciclo(40, 2, {"auto": {"boas": 12, "postadas": 2}, "perf": {"boas": 0, "postadas": 0}})
            db.registrar_evento("ml_sessao", "expirou")
            db.registrar_evento("fonte_vazia:amazon")
            db.registrar_evento("falha_post", "auto: chat not found")
            txt = relatorio.montar(dt.datetime.now() - dt.timedelta(hours=1), "TITULO")
        for trecho in ["TITULO", "2 posts", "🚗 Auto: 2", "ML 1", "Amazon 1", "🧴 Perf: 0 ⚠️", "Maior desconto: -58%",
                       "1 rodada · média de 40 ofertas coletadas por rodada", "sem sessão", "Amazon não trouxe ofertas", "Falha ao postar", "medidos em separado: 🧴 Perf"]:
            self.assertIn(trecho, txt)

    def test_banco_antigo_ganha_colunas_novas(self):
        import sqlite3
        from ofertas import db
        arq = pathlib.Path(tempfile.mkdtemp()) / "velho.db"
        c = sqlite3.connect(arq)
        c.execute("CREATE TABLE postadas (uid TEXT PRIMARY KEY, plataforma TEXT, titulo TEXT, preco REAL, postada_em TEXT)")
        c.execute("INSERT INTO postadas VALUES ('automotivo|amazon:X','amazon','t',1.0,'2026-01-01T00:00:00')")
        c.commit(); c.close()
        with mock.patch.object(db, "_DB", arq):
            self.assertEqual(db.total_postadas("automotivo"), 1)   # histórico preservado
            db.registrar(oferta(id_="novo"), "automotivo")          # coluna 'desconto' criada na hora
            self.assertEqual(db.total_postadas("automotivo"), 2)


class AuditoriaCorrecoes(unittest.TestCase):
    def test_falsos_positivos_achados_no_ensaio(self):
        from ofertas.nichos import relevante
        for t in ["Kit 6 Cuecas Lupo Boxer Box Sem Costura Basic Microfibra", "Smartphone Motorola Moto G54 128GB",
                  "Lavadora de Roupas 12kg Turbo", "Cera Depilatória Roll-on 100ml", "Óleo Capilar de Argan 60ml",
                  "Cinta Modeladora Feminina Pós Parto"]:
            self.assertFalse(relevante(t, ["automotivo"]), t)
        for t in ["Lavadora de Alta Pressão Karcher 1800 PSI", "Cera Automotiva Líquida Carnaúba 500ml",
                  "Óleo de Motor 5W30 Sintético 1L", "Pano de Microfibra Automotivo Kit 6", "Módulo Amplificador Som Automotivo"]:
            self.assertTrue(relevante(t, ["automotivo"]), t)

    def test_automotivo_posta_o_que_todo_dono_de_carro_compra_e_nao_peca_de_um_modelo(self):
        from ofertas.nichos import relevante, campeao
        fora = ["Caixa Direção Hidráulica Palio Siena Strada Idea 16900162s",
                "Par Bandeja Suspensão S/ Pivô Gol Voyage Saveiro 2009 A 2020",
                "Kit Apara Barro Traseiro Fiat Toro 2017 2018",
                "Tapete Bandeja Porta Malas Gwm Haval H6 2023-2026 Sob Medida Preto",
                "Par Acabamento Teto C/ Farol Vollvo Fh 2016/17/18/19 À 2025. Translúcido",
                "Carro de Corrida de F1 LEGO, Oracle Red Bull Racing RB20"]
        for t in fora:
            self.assertFalse(relevante(t, ["automotivo"], categoria="MLB1747"), t)
        dentro = ["Kit Shampoo Automotivo Vonixx V-Mol + V-Floc 1,5L", "Alto Falante Triton Mg 508X 8 Polegadas Branco",
                  "Suporte Celular Para-brisa Super Fixador Para Painel", "Kit Restaurax Vonixx + Aplicador Luva Nitrílica",
                  "Politriz Polidora Automotiva Lixadeira 5 Polegadas", "Cintas Catraca Amarração 3 Metros 800kg Sólar",
                  "Kit 2 Pneus 185/60 R15 Crosswind HP010 84H Aro 15", "Lavadora de Alta Pressão Kärcher Compacta 1.500 PSI"]
        for t in dentro:
            self.assertTrue(relevante(t, ["automotivo"], categoria="MLB1747"), t)
        self.assertFalse(relevante("Smartphone Samsung Galaxy A08 128GB", ["automotivo"], categoria="MLB1747"))
        self.assertTrue(campeao("Kit Shampoo Automotivo Vonixx V-Mol + V-Floc 1,5L", ["automotivo"]))
        self.assertTrue(campeao("Lavadora de Alta Pressão Kärcher Compacta", ["automotivo"]))
        self.assertFalse(campeao("Aromatizante Automotivo Lavanda", ["automotivo"]))

    def test_categoria_confiavel_dispensa_termos_mas_nao_as_exclusoes(self):
        from ofertas.nichos import relevante
        self.assertTrue(relevante("Tampa Do Tanque Cromada Universal", ["automotivo"], categoria="MLB1747"))
        self.assertFalse(relevante("Tampa Do Tanque Cromada Universal", ["automotivo"], categoria="MLB1430"))
        # peça de um carro só fica de fora mesmo com a categoria do ML
        self.assertFalse(relevante("Carburador Fusca 1500 Kuerl Original", ["automotivo"], categoria="MLB1747"))
        self.assertFalse(relevante("Smartphone Motorola Moto G54", ["automotivo"], categoria="MLB22693"))
        self.assertTrue(relevante("Lattafa Fakhar Platin 100ml", ["perfumes"], categoria="MLB6284"))

    def test_country_estrito(self):
        from ofertas.nichos import relevante
        self.assertTrue(relevante("Boné Country Trucker Masculino", ["country"]))
        self.assertTrue(relevante("Calça Country Feminina Rodeio Bordada", ["country"]))
        self.assertFalse(relevante("Chapéu Praia Dobrável Feminino Aba Larga", ["country"]))
        self.assertFalse(relevante("Bota Caterpillar Adventure Leve", ["country"]))

    def test_nao_reposta_variacao_do_mesmo_produto_entre_rodadas(self):
        from ofertas import db
        from ofertas.canais import Canal
        canal = Canal(id="auto", nome="A", chat_id="-1", nichos=[])
        with mock.patch.object(db, "_DB", pathlib.Path(tempfile.mkdtemp()) / "s.db"),              mock.patch.object(config, "desconto_minimo", 0):
            db.registrar(oferta(id_="cor-azul", titulo="Cute Comfy Coloring Book Adults Bold Easy Azul"), "auto")
            variacao = oferta(id_="cor-rosa", titulo="Cute Comfy Coloring Book Adults Bold Easy Rosa")
            outro = oferta(id_="outro", titulo="Shampoo Automotivo Vonixx Concentrado")
            ids = [o.id_produto for o in pipeline.filtrar([variacao, outro], canal)]
        self.assertEqual(ids, ["outro"])

    def test_declaracao_da_amazon_so_nos_posts_da_amazon(self):
        from ofertas.formatter import montar_caption
        frase = "Como participante do Programa de Associados da Amazon, sou remunerado pelas compras qualificadas efetuadas."
        with mock.patch.object(config, "aviso_amazon", frase):
            self.assertIn(frase, montar_caption(oferta(plat="amazon")))
            self.assertNotIn(frase, montar_caption(oferta(plat="mercadolivre")))
        with mock.patch.object(config, "aviso_amazon", ""):
            self.assertNotIn("Programa de Associados", montar_caption(oferta(plat="amazon")))

    def test_historico_de_precos(self):
        from ofertas import db
        with mock.patch.object(db, "_DB", pathlib.Path(tempfile.mkdtemp()) / "p.db"):
            o = oferta(id_="p1", preco=100.0)
            db.registrar_precos([o]); db.registrar_precos([o])           # mesma leitura em <3h: 1 linha só
            db.registrar_precos([oferta(id_="p1", preco=90.0)])          # preço mudou: nova linha
            self.assertEqual([p for _, p in db.historico_preco(o.uid)], [100.0, 90.0])


PRODUTOS_DIFERENTES = ["Furadeira de Impacto Vonder", "Liquidificador Turbo Mondial", "Fone Bluetooth Esportivo JBL",
                       "Cadeira Gamer Ergonômica", "Mochila Escolar Impermeável", "Relógio Smartwatch Fitness",
                       "Ventilador de Mesa Silencioso", "Panela de Pressão Elétrica", "Teclado Mecânico Retroiluminado",
                       "Garrafa Térmica Inox Stanley", "Câmera de Segurança Wifi Intelbras", "Tênis de Corrida Leve Nike"]


class PostaEnquantoHouverOferta(unittest.TestCase):
    def _rodar(self, ofertas, limite=0, prazo_estourado=False):
        import asyncio
        from ofertas.canais import Canal
        canal = Canal(id="c", nome="C", chat_id="-1")  # sem filtro de nicho
        bot = FakeBot()
        prazo = (lambda: pipeline.time.monotonic() - 1) if prazo_estourado else (lambda: float("inf"))
        with mock.patch.object(config, "canais", [canal]),              mock.patch.object(pipeline.db, "_DB", pathlib.Path(tempfile.mkdtemp()) / "l.db"),              mock.patch.object(config, "horario_ativo", ""), mock.patch.object(config, "desconto_minimo", 25),              mock.patch.object(config, "max_posts_por_ciclo", limite), mock.patch.object(config, "espacamento_segundos", 0),              mock.patch.object(pipeline, "coletar", return_value=ofertas),              mock.patch.object(pipeline, "_prazo_ciclo", side_effect=prazo),              mock.patch.object(pipeline.asyncio, "sleep", new=mock.AsyncMock()),              mock.patch.object(pipeline, "avisar_dono", new=mock.AsyncMock()):
            n = asyncio.run(pipeline.executar_ciclo(bot))
        return n, bot.enviados

    def _ofertas(self, n):
        return [Oferta("amazon", f"id{i}", PRODUTOS_DIFERENTES[i], "https://x/" + str(i),
                       preco=50, preco_original=100) for i in range(n)]

    def test_sem_limite_posta_tudo_que_for_valido(self):
        n, env = self._rodar(self._ofertas(11))
        self.assertEqual(n, 11)                        # 11 = mais que qualquer "lote": vários lotes seguidos
        self.assertEqual(len({t for _, t in env}), 11)  # nenhum repetido

    def test_teto_opcional_ainda_funciona(self):
        n, _ = self._rodar(self._ofertas(11), limite=4)
        self.assertEqual(n, 4)

    def test_rodada_sem_tempo_deixa_o_resto_para_a_proxima(self):
        n, _ = self._rodar(self._ofertas(5), prazo_estourado=True)
        self.assertEqual(n, 0)

    def test_variacoes_do_mesmo_produto_nao_saem_na_mesma_rodada(self):
        variacoes = [Oferta("amazon", f"v{i}", f"Mesmo Produto Kit Completo Especial Cor {cor}", "https://x/v", preco=50, preco_original=100)
                     for i, cor in enumerate(["Azul", "Rosa", "Verde"])]
        n, _ = self._rodar(variacoes + self._ofertas(2))
        self.assertEqual(n, 3)   # 1 das 3 cores + 2 produtos diferentes


class Concordancia(unittest.TestCase):
    def test_singular_e_plural_no_relatorio(self):
        from ofertas.relatorio import _pl
        self.assertEqual(_pl(1, "post", "posts"), "post")
        self.assertEqual(_pl(0, "post", "posts"), "posts")
        self.assertEqual(_pl(2, "rodada", "rodadas"), "rodadas")


class CupomFixoDoCanalAplicadoAoPreco(unittest.TestCase):
    def test_cupom_sem_desconto_so_mostra_o_codigo(self):
        from ofertas.canais import Canal
        from ofertas.pipeline import _aplicar_cupom_canal
        canal = Canal(id="c", nome="C", chat_id="-1", cupom="MENOSPRATECH")
        o = Oferta("mercadolivre", "m1", "Ar Condicionado X", "u", preco=3399.0, preco_original=5959.0)
        r = _aplicar_cupom_canal(o, canal)
        self.assertEqual((r.cupom, r.preco, r.preco_original), ("MENOSPRATECH", 3399.0, 5959.0))

    def test_cupom_com_desconto_recalcula_o_preco(self):
        from ofertas.canais import Canal
        from ofertas.pipeline import _aplicar_cupom_canal
        canal = Canal(id="c", nome="C", chat_id="-1", cupom="MENOSPRATECH", cupom_desconto=10)
        o = Oferta("mercadolivre", "m1", "Ar Condicionado X", "u", preco=3399.0, preco_original=5959.0)
        r = _aplicar_cupom_canal(o, canal)
        self.assertEqual((r.cupom, r.preco, r.preco_original), ("MENOSPRATECH", 3059.1, 5959.0))

    def test_cupom_com_desconto_sem_preco_de_usa_o_preco_antes_do_cupom_como_de(self):
        from ofertas.canais import Canal
        from ofertas.pipeline import _aplicar_cupom_canal
        canal = Canal(id="c", nome="C", chat_id="-1", cupom="OFERTAS", cupom_desconto=20)
        o = Oferta("mercadolivre", "m2", "Produto Y", "u", preco=100.0)
        r = _aplicar_cupom_canal(o, canal)
        self.assertEqual((r.preco, r.preco_original), (80.0, 100.0))

    def test_nao_sobrescreve_cupom_proprio_da_oferta(self):
        from ofertas.canais import Canal
        from ofertas.pipeline import _aplicar_cupom_canal
        canal = Canal(id="c", nome="C", chat_id="-1", cupom="DOCANAL", cupom_desconto=50)
        o = Oferta("mercadolivre", "m3", "Produto Z", "u", preco=100.0, cupom="DOPRODUTO")
        r = _aplicar_cupom_canal(o, canal)
        self.assertEqual((r.cupom, r.preco), ("DOPRODUTO", 100.0))

    def test_so_vale_para_mercadolivre(self):
        from ofertas.canais import Canal
        from ofertas.pipeline import _aplicar_cupom_canal
        canal = Canal(id="c", nome="C", chat_id="-1", cupom="OFERTAS", cupom_desconto=10)
        o = Oferta("amazon", "a1", "Produto W", "u", preco=100.0)
        r = _aplicar_cupom_canal(o, canal)
        self.assertEqual((r.cupom, r.preco), (None, 100.0))


class CupomLinkEArCondicionado(unittest.TestCase):
    def test_extrai_cupom_digitado(self):
        from ofertas.utils import extrair_cupom
        self.assertEqual(extrair_cupom("https://x.com/p cupom DIADACRIANCA"), "DIADACRIANCA")
        self.assertEqual(extrair_cupom("https://x.com/p cupom: dia10"), "DIA10")
        self.assertEqual(extrair_cupom("código BLACK50 https://x.com/p"), "BLACK50")
        self.assertIsNone(extrair_cupom("https://x.com/p cupom de 10% na página"))   # "de" não é código
        self.assertIsNone(extrair_cupom("https://x.com/cupom/ABC123"))               # 'cupom' dentro da URL não vale
        self.assertIsNone(extrair_cupom("só o link https://x.com/p"))

    def test_post_no_estilo_cupom_e_link(self):
        from ofertas.formatter import montar_caption
        o = Oferta("shopee", "s1", "Assento Redutor Infantil", "https://s.shopee.com.br/abc123", preco=55.16, cupom="DIADACRIANCA")
        with mock.patch.object(config, "link_visivel", True):
            c = montar_caption(o)
        self.assertIn("Use o cupom: <code>DIADACRIANCA</code>", c)
        self.assertIn("🛍 Compre aqui: https://s.shopee.com.br/abc123", c)
        self.assertLess(c.index("Use o cupom"), c.index("Compre aqui"))

    def test_link_longo_vira_texto_clicavel_e_da_para_desligar(self):
        from ofertas.formatter import montar_caption
        longo = "https://www.amazon.com.br/dp/B0ABCDEFGH?tag=arrudalucas-20&linkCode=ogi&th=1"
        o = Oferta("amazon", "B0", "Kit Lavagem", longo, preco=10)
        with mock.patch.object(config, "link_visivel", True):
            self.assertIn("Compre aqui: " + longo.replace("&", "&amp;"), montar_caption(o))
        with mock.patch.object(config, "link_visivel", False):
            self.assertNotIn("Compre aqui", montar_caption(o))

    def test_ml_avisa_quando_o_preco_depende_de_cupom(self):
        from bs4 import BeautifulSoup
        from ofertas.sources.mercadolivre import _parse_card
        html = ('<div class="poly-card"><a class="poly-component__title" href="https://www.mercadolivre.com.br/p/MLB123">Ar Condicionado Split 12000 Btu</a>'
                '<div class="poly-component__price"><s class="andes-money-amount andes-money-amount--previous"><span class="andes-money-amount__fraction">4.300</span></s>'
                '<div class="poly-price__current"><span class="andes-money-amount__fraction">1.188</span></div>'
                '<span class="poly-price__discount-polylabel">72% OFF com Cupom</span> ou R$ 1.288 em 10x</div>'
                '<div class="poly-component__coupons"><div class="poly-coupons__wrapper">5% OFF com Cupom</div></div></div>')
        o = _parse_card(BeautifulSoup(html, "lxml").select_one("div.poly-card"))
        self.assertEqual((o.preco, o.preco_original, o.desconto), (1188.0, 4300.0, 72))
        self.assertIn("Preço com cupom do ML", o.extra)
        self.assertIn("Cupom extra de 5% OFF", o.extra)  # %: só avisa (o card não diz o teto do cupom)
        self.assertEqual(o.preco, 1188.0)

    def test_ml_cupom_em_reais_entra_no_preco_do_post(self):
        from ofertas.sources.mercadolivre import _preco_com_cupom
        # "R$ 1.455 com Cupom": o ML já calculou o preço final
        self.assertEqual(_preco_com_cupom("R$ 1.455 com Cupom", 1475.0)[0], 1455.0)
        self.assertEqual(_preco_com_cupom("R$ 641 , 61 com Cupom", 731.61)[0], 641.61)
        self.assertEqual(_preco_com_cupom("R$ 8 OFF com Cupom", 119.99)[0], 111.99)
        self.assertEqual(_preco_com_cupom("5% OFF com Cupom", 239.99)[0], 239.99)
        self.assertEqual(_preco_com_cupom("R$ 2.000 com Cupom", 1475.0)[0], 1475.0)  # "com cupom" mais caro: ignora

    def test_ml_ignora_card_patrocinado_com_link_de_rastreamento(self):
        from bs4 import BeautifulSoup
        from ofertas.sources.mercadolivre import _parse_card
        html = ('<div class="poly-card"><a class="poly-component__title" '
                'href="https://click1.mercadolivre.com.br/mclics/clicks/external/MLB/count?x=1">Produto Patrocinado</a></div>')
        self.assertIsNone(_parse_card(BeautifulSoup(html, "lxml").select_one("div.poly-card")))

    def test_nicho_ar_condicionado(self):
        from ofertas.nichos import catalogo, relevante
        for t in ["Ar Condicionado Split Elgin Eco Inverter 12000 Btu", "Ar-Condicionado Portátil Philco 10000 BTUs",
                  "Suporte para Ar Condicionado 400mm Reforçado"]:
            self.assertTrue(relevante(t, ["arcondicionado"]), t)
        for t in ["Geladeira Frost Free Inverter 400L", "Lavadora Inverter 12kg", "Ar Condicionado Automotivo 12V para Carro"]:
            self.assertFalse(relevante(t, ["arcondicionado"]), t)
        self.assertTrue(relevante("qualquer", ["arcondicionado"], categoria="MLB1646"))      # categoria do ML já prova
        self.assertEqual({n["chave"]: n["desconto_sugerido"] for n in catalogo()}["arcondicionado"], 10)


class PS5EGTA6(unittest.TestCase):
    def test_nicho_so_aceita_console_e_gta_vi(self):
        from ofertas.nichos import relevante
        ok = ["Console PlayStation 5 Edição Slim Digital 825GB Novo Lacrado",
              "Console PlayStation 5 Slim Digital 825GB com controle Dualsense - Sony",
              "Console Sony PlayStation 5, SSD 825GB, Controle Sem Fio DualSense 2 Jogos Digitais, Edição Digital",
              "Console PlayStation®5 Slim Digital 825GB – Pacote ASTRO BOT e Gran Turismo 7",
              "Console PlayStation5 Slim Disk - Pacote ASTRO BOT e Gran Turismo 7",
              "GTA VI Edição Padrão PS5", "Grand Theft Auto VI - PlayStation 5!",
              "Jogo Grand Theft Auto VI Edição Standard - PS5", "Jogo GTA VI (GTA 6) PS5 - Code in Box Pré-venda"]
        fora = ["Jogo Spider-Man 2 PS5", "Capa Case Rígida Console Ps5 Slim Protetora",
                "Controle PS5 Dualsense Midnight Black Preto Sem Fio Sony Original Lacrado",
                "Base de Carregamento do Dualsense - PlayStation 5", "Headset Gamer para PS5",
                "Assinatura PS Plus 12 Meses", "Camiseta Estampada GTA Vice City",
                "Sony Playstation 4 Ps4 Slim 500gb +2 Controles + Jogo",
                "Reprodutor remoto PlayStation Portal Midnight Black"]
        for t in ok:
            self.assertTrue(relevante(t, ["ps5_gta6"]), t)
        for t in fora:
            self.assertFalse(relevante(t, ["ps5_gta6"]), t)

    def test_tipo_de_distingue_console_e_jogo(self):
        from ofertas.nichos import tipo_de
        self.assertEqual(tipo_de("Console PlayStation 5 Slim Digital 825GB", ["ps5_gta6"])[0], "ps5")
        self.assertEqual(tipo_de("GTA VI Edição Padrão PS5", ["ps5_gta6"])[0], "gta6")

    def test_ps5_so_passa_abaixo_de_4000_e_com_12x(self):
        from ofertas.canais import Canal
        canal = Canal(id="consoles", nome="Consoles", chat_id="-1", nichos=["ps5_gta6"])
        caro = Oferta("mercadolivre", "p1", "Console PlayStation 5 Slim Digital 825GB", "u", preco=4500,
                      extra="💳 12x de R$ 375,00 sem juros")
        sem_parcelamento = Oferta("mercadolivre", "p2", "Console PlayStation 5 Slim Digital 825GB", "u", preco=3700,
                                  extra="💳 6x de R$ 616,66 sem juros")
        bom = Oferta("mercadolivre", "p3", "Console PlayStation 5 Slim Digital 825GB", "u", preco=3648,
                     extra="💳 12x de R$ 304,00 sem juros", loja_confiavel=True)
        with mock.patch.object(config, "desconto_minimo", 0), mock.patch.object(pipeline.db, "ja_postada", return_value=False):
            ids = [o.id_produto for o in pipeline.filtrar([caro, sem_parcelamento, bom], canal)]
        self.assertEqual(ids, ["p3"])

    def test_gta6_so_passa_abaixo_do_teto_de_referencia(self):
        from ofertas.canais import Canal
        canal = Canal(id="consoles", nome="Consoles", chat_id="-1", nichos=["ps5_gta6"])
        caro = Oferta("amazon", "g1", "GTA VI Edição Padrão PS5", "u", preco=450)
        bom = Oferta("amazon", "g2", "GTA VI Edição Padrão PS5", "u", preco=299, loja_confiavel=True)
        with mock.patch.object(config, "desconto_minimo", 0), mock.patch.object(pipeline.db, "ja_postada", return_value=False):
            ids = [o.id_produto for o in pipeline.filtrar([caro, bom], canal)]
        self.assertEqual(ids, ["g2"])


class CoberturaEEnvio(unittest.TestCase):
    def test_rodizio_de_categorias_do_ml_cobre_todas_e_da_a_volta(self):
        from ofertas.sources import mercadolivre as ml
        cats = {f"MLB{i}": f"c{i}" for i in range(1, 6)}
        ml._rodizio = 0
        with mock.patch.object(config, "fonte_ml", {"ativa": True, "categorias": cats, "requisicoes_por_ciclo": 2}):
            rodadas = [list(ml._categorias_da_rodada()) for _ in range(3)]
        self.assertEqual(rodadas, [["MLB1", "MLB2"], ["MLB3", "MLB4"], ["MLB5", "MLB1"]])
        with mock.patch.object(config, "fonte_ml", {"ativa": True, "categorias": cats, "requisicoes_por_ciclo": 0}):
            self.assertEqual(len(ml._categorias_da_rodada()), 5)   # 0 = todas de uma vez

    def test_automotivo_cobre_iluminacao_escapamento_e_detailing(self):
        from ofertas.nichos import categorias_confiaveis
        conf = categorias_confiaveis(["automotivo"])
        for cid in ("MLB2228", "MLB433258", "MLB263726"):  # iluminação, boinas, ceras
            self.assertIn(cid, conf)
        for cid in ("MLB22693", "MLB63532", "MLB6789", "MLB22648"):  # peças de um modelo só: fora (12/2026)
            self.assertNotIn(cid, conf)
        for cid in ("MLB2227", "MLB455304", "MLB440135"):  # ferramentas/infladores: ferramenta é do canal Ferramentas
            self.assertNotIn(cid, conf)

    def test_parcelas_sem_juros_do_card_do_ml(self):
        from bs4 import BeautifulSoup
        from ofertas.sources.mercadolivre import _parse_card
        base = ('<div class="poly-card"><a class="poly-component__title" href="https://www.mercadolivre.com.br/p/MLB9">Produto</a>'
                '<div class="poly-component__price"><div class="poly-price__current"><span class="andes-money-amount__fraction">1.188</span></div>{}</div></div>')
        com = _parse_card(BeautifulSoup(base.format("ou R$ 1.288 em 10x R$ 128 , 80 sem juros"), "lxml").select_one("div.poly-card"))
        self.assertIn("💳 10x de R$ 128,80 sem juros", com.extra)
        sem = _parse_card(BeautifulSoup(base.format("em 1x R$ 1.188 sem juros"), "lxml").select_one("div.poly-card"))
        self.assertFalse(sem.extra and "sem juros" in sem.extra)   # 1x não é parcelamento

    def _envio(self, falhas, erro):
        import asyncio
        from ofertas import telegram_poster as tp
        o = Oferta("mercadolivre", "e1", "Produto", "https://meli.la/x", preco=10, imagem="https://img/x.jpg")

        class Bot:
            def __init__(self):
                self.fotos, self.textos = 0, 0

            async def send_photo(self, *a, **k):
                self.fotos += 1
                if self.fotos <= falhas:
                    raise erro
                return "ok-foto"

            async def send_message(self, *a, **k):
                self.textos += 1
                return "ok-texto"

        bot = Bot()
        with mock.patch.object(tp.asyncio, "sleep", new=mock.AsyncMock()):
            try:
                r = asyncio.run(tp.postar_oferta(bot, o, "-1"))
            except Exception as e:
                r = e
        return r, bot

    def test_queda_de_rede_repete_e_depois_envia(self):
        from telegram.error import NetworkError
        r, bot = self._envio(2, NetworkError("httpx.ConnectError: "))
        self.assertEqual((r, bot.fotos, bot.textos), ("ok-foto", 3, 0))

    def test_rede_fora_do_ar_desiste_sem_cair_para_texto(self):
        from telegram.error import NetworkError
        r, bot = self._envio(99, NetworkError("httpx.ConnectError: "))
        self.assertIsInstance(r, NetworkError)
        self.assertEqual((bot.fotos, bot.textos), (3, 0))   # 3 tentativas; a oferta volta na próxima rodada

    def test_imagem_recusada_ainda_cai_para_texto(self):
        from telegram.error import BadRequest
        r, bot = self._envio(1, BadRequest("Wrong file identifier/HTTP URL specified"))
        self.assertEqual((r, bot.fotos, bot.textos), ("ok-texto", 1, 1))


class RitmoDosPosts(unittest.TestCase):
    def test_pausa_varia_dentro_da_faixa_e_nao_e_constante(self):
        with mock.patch.object(config, "variacao_espacamento", 25):
            valores = [pipeline._pausa(300) for _ in range(200)]
        self.assertTrue(all(225 <= v <= 375 for v in valores))
        self.assertGreater(len(set(round(v) for v in valores)), 50)   # irregular, como um humano
        with mock.patch.object(config, "variacao_espacamento", 0):
            self.assertEqual(pipeline._pausa(300), 300)                # 0 = exato

    def test_com_varios_canais_o_ritmo_de_cada_canal_se_mantem(self):
        import asyncio
        from ofertas.canais import Canal
        esperas = []

        async def dorme(t):
            esperas.append(t)

        canais = [Canal(id="a", nome="A", chat_id="-1"), Canal(id="b", nome="B", chat_id="-2"), Canal(id="c", nome="C", chat_id="-3")]
        ofs = [Oferta("amazon", f"x{i}", PRODUTOS_DIFERENTES[i], "https://x/" + str(i), preco=50, preco_original=100) for i in range(6)]
        bot = FakeBot()
        with mock.patch.object(config, "canais", canais), mock.patch.object(config, "horario_ativo", ""),              mock.patch.object(config, "espacamento_segundos", 300), mock.patch.object(config, "variacao_espacamento", 0),              mock.patch.object(config, "max_posts_por_ciclo", 0), mock.patch.object(config, "desconto_minimo", 25),              mock.patch.object(pipeline.db, "_DB", pathlib.Path(tempfile.mkdtemp()) / "r.db"),              mock.patch.object(pipeline, "coletar", return_value=ofs), mock.patch.object(pipeline.asyncio, "sleep", new=dorme),              mock.patch.object(pipeline, "avisar_dono", new=mock.AsyncMock()):
            n = asyncio.run(pipeline.executar_ciclo(bot))
        self.assertEqual(n, 18)                                        # 3 canais sem filtro x 6 ofertas
        self.assertEqual(len(esperas), 17)                             # espera entre todos os posts, menos antes do 1º
        self.assertTrue(all(e == 100 for e in esperas))   # 300s / 3 canais: cada canal posta a cada 5 min


class ApiOficialDoML(unittest.TestCase):
    RESULTADO = {"id": "MLB4012345678", "title": "Lâmpada H4 Led Super Projetor Alto/baixo - Par", "price": 145.55,
                 "original_price": 279.9, "permalink": "https://produto.mercadolivre.com.br/MLB-4012345678-lampada-h4?x=1#frag",
                 "thumbnail": "http://http2.mlstatic.com/D_NQ_NP_123-I.jpg", "category_id": "MLB2228", "sold_quantity": 1200,
                 "shipping": {"free_shipping": True}, "installments": {"quantity": 4, "amount": 36.39, "rate": 0}}

    def test_resultado_de_busca_vira_oferta(self):
        from ofertas.sources.mercadolivre_api import oferta_de_item
        o = oferta_de_item(self.RESULTADO)
        self.assertEqual((o.id_produto, o.preco, o.preco_original, o.vendas, o.categoria), ("MLB4012345678", 145.55, 279.9, 1200, "MLB2228"))
        self.assertEqual(o.url_produto, "https://produto.mercadolivre.com.br/MLB-4012345678-lampada-h4")
        self.assertEqual(o.imagem, "https://http2.mlstatic.com/D_NQ_NP_123-O.jpg")   # miniatura -> imagem grande
        self.assertIn("🚚 Frete grátis", o.extra)
        self.assertIn("💳 4x de R$ 36,39 sem juros", o.extra)
        self.assertEqual(o.desconto, 48)

    def test_sem_preco_ou_com_juros_nao_quebra(self):
        from ofertas.sources.mercadolivre_api import oferta_de_item
        self.assertIsNone(oferta_de_item({"id": "MLB1", "title": "x"}))
        d = dict(self.RESULTADO, installments={"quantity": 12, "amount": 30.0, "rate": 1.99}, original_price=None)
        o = oferta_de_item(d)
        self.assertNotIn("sem juros", o.extra)
        self.assertIsNone(o.preco_original)

    def test_produto_de_catalogo_usa_a_oferta_de_menor_preco_entre_as_novas(self):
        from ofertas.sources import mercadolivre_api as api
        prod = {"id": "MLB75836344", "name": "Auxiliar de Partida 6 em 1", "status": "active", "pictures": [{"url": "https://img/a.jpg"}]}
        itens = {"results": [
            {"item_id": "A", "price": 161.36, "original_price": 300, "condition": "new", "tags": ["lightning_deal"],
             "shipping": {"free_shipping": True}, "category_id": "MLB63455"},
            {"item_id": "B", "price": 199.0, "condition": "new"},
            {"item_id": "C", "price": 90.0, "condition": "used"}]}       # usado não conta
        chamadas = []

        def falso(caminho, **k):
            chamadas.append(caminho)
            return prod if caminho.endswith("MLB75836344") else itens
        api._cache.clear()
        with mock.patch.object(api, "_get_ou_none", side_effect=falso), mock.patch.object(api.time, "sleep"):
            o = api.produto_para_oferta("MLB75836344")
            api.produto_para_oferta("MLB75836344")       # 2ª vez: vem do cache, sem chamar o ML de novo
        self.assertEqual((o.titulo, o.preco, o.preco_original, o.desconto, o.imagem),
                         ("Auxiliar de Partida 6 em 1", 161.36, 300.0, 46, "https://img/a.jpg"))
        self.assertEqual(o.url_produto, "https://www.mercadolivre.com.br/p/MLB75836344")
        self.assertIn("⚡ Oferta relâmpago", o.extra)
        self.assertIn("🚚 Frete grátis", o.extra)
        self.assertEqual(o.categoria, "MLB63455")
        self.assertEqual(len(chamadas), 2)

    def test_produto_sem_vendedor_vira_none_e_e_lembrado(self):
        from ofertas.sources import mercadolivre_api as api
        prod = {"id": "MLB44355993", "name": "Lâmpada LED 6w", "status": "active", "pictures": []}
        chamadas = []

        def falso(caminho, **k):
            chamadas.append(caminho)
            return prod if not caminho.endswith("/items") else None      # 404 "No winners found"
        api._cache.clear()
        with mock.patch.object(api, "_get_ou_none", side_effect=falso), mock.patch.object(api.time, "sleep"):
            self.assertIsNone(api.produto_para_oferta("MLB44355993"))
            self.assertIsNone(api.produto_para_oferta("MLB44355993"))
        self.assertEqual(len(chamadas), 2)   # não insiste no que já sabe que não tem vendedor

    def test_sem_credenciais_fica_desligada(self):
        from ofertas.sources import mercadolivre_api as api
        with mock.patch.object(config, "ml_app_id", ""), mock.patch.object(config, "ml_app_secret", ""):
            self.assertFalse(api.disponivel())
            self.assertIsNone(api.oferta_de_url("https://www.mercadolivre.com.br/p/MLB75836344"))
            self.assertIn("Preencha ML_APP_ID", api.diagnostico()[0])

    def test_rodada_junta_mais_vendidos_e_palavras_chave_e_para_no_403(self):
        from ofertas.models import Oferta as O
        from ofertas.sources import mercadolivre_api as api
        chamados = []

        def produto(pid, categoria=None, campeao=False):
            chamados.append((pid, categoria, campeao))
            return O("mercadolivre", pid, f"Produto {pid}", "", preco=10)
        api._rodizio = 0
        api._cache.clear()
        cfg = {"categorias": {"MLB188063": "Limpeza"}, "buscas_api": ["boina"], "buscas_api_por_ciclo": 5}
        with mock.patch.object(config, "fonte_ml", cfg), mock.patch.object(api, "destaques", return_value=["P1", "P2"]), \
             mock.patch.object(api, "buscar_produtos", side_effect=RuntimeError("API do ML /products/search respondeu HTTP 403")), \
             mock.patch.object(api, "produto_para_oferta", side_effect=produto), mock.patch.object(api.time, "sleep"):
            ofertas = api.buscar_rodada()
        self.assertEqual([o.id_produto for o in ofertas], ["P1", "P2"])
        self.assertEqual(chamados, [("P1", None, True), ("P2", None, True)])   # campeões da categoria; sem "categoria confiável"

    def test_conversor_usa_a_api_quando_a_pagina_pede_captcha(self):
        from ofertas.models import Oferta as O
        from ofertas.sources import mercadolivre as ml
        via_api = O("mercadolivre", "MLB75836344", "Auxiliar de Partida 6 em 1", "", preco=148.45, preco_original=300.0, imagem="https://img/a.jpg")

        def gerar(ofs):
            for o in ofs:
                o.url_afiliado = "https://meli.la/abc"
        with mock.patch.object(ml, "sessao", side_effect=RuntimeError("captcha")),              mock.patch("ofertas.sources.mercadolivre_api.oferta_de_url", return_value=via_api),              mock.patch.object(ml, "gerar_links_afiliado", side_effect=gerar):
            o = ml.converter("https://www.mercadolivre.com.br/p/MLB75836344")
        self.assertEqual((o.titulo, o.preco, o.preco_original, o.imagem), ("Auxiliar de Partida 6 em 1", 148.45, 300.0, "https://img/a.jpg"))
        self.assertEqual(o.url_afiliado, "https://meli.la/abc")

    def test_niches_trazem_buscas_para_a_api(self):
        from ofertas.nichos import expandir
        buscas = expandir(["automotivo", "perfumes"])["ml_buscas"]
        self.assertIn("boina de polimento", buscas)
        self.assertIn("perfume árabe", buscas)


class SemDescontoListado(unittest.TestCase):
    def test_so_entra_se_o_canal_aceita_e_o_produto_e_campeao(self):
        from ofertas.canais import Canal
        campeao = oferta(id_="campeao", preco=26, original=None)
        campeao.vendas, campeao.nota = 2000, 4.8
        fraco = oferta(id_="fraco", preco=26, original=None)
        fraco.vendas, fraco.nota = 20, 4.8
        com_desconto_baixo = oferta(id_="baixo", preco=90, original=100)   # 10%: tem desconto, mas baixo: não vale a regra
        com_desconto_baixo.vendas, com_desconto_baixo.nota = 2000, 4.8
        aceita = Canal(id="a", nome="A", chat_id="-1", aceitar_sem_desconto=True)
        padrao = Canal(id="p", nome="P", chat_id="-2")
        with mock.patch.object(config, "desconto_minimo", 25), mock.patch.object(config, "vendas_minimas", 30),              mock.patch.object(pipeline.db, "_DB", pathlib.Path(tempfile.mkdtemp()) / "sd.db"):
            ids = lambda canal: [o.id_produto for o in pipeline.filtrar([campeao, fraco, com_desconto_baixo], canal)]
            mais_vendido = oferta(id_="topo", preco=26, original=None)
            mais_vendido.mais_vendido = True                                  # sem dados de venda, mas é o nº 1 da categoria
            self.assertEqual([o.id_produto for o in pipeline.filtrar([mais_vendido], aceita)], ["topo"])
            self.assertEqual(ids(aceita), ["campeao"])
            self.assertEqual(ids(padrao), [])


class ApiNaoConfiaNaCategoriaDosMaisVendidos(unittest.TestCase):
    def test_produto_de_cabelo_entre_os_mais_vendidos_de_limpeza_automotiva_e_barrado(self):
        from ofertas.canais import Canal
        canal = Canal(id="auto-teste", nome="A", chat_id="-1", nichos=["automotivo"], aceitar_sem_desconto=True)
        fora = Oferta("mercadolivre", "MLB1", "Truss Uso Obrigatório Tratamento Reconstrutor 260ml", "", preco=61.9,
                      preco_original=98.0, categoria="MLB269712", mais_vendido=True)
        dentro = Oferta("mercadolivre", "MLB2", "Boina Lã Pirulito Corte Pesado Polimento Lincoln 5 Pol", "", preco=48.0,
                        preco_original=69.0, categoria="MLB433258", mais_vendido=True)
        with mock.patch.object(pipeline.db, "_DB", pathlib.Path(tempfile.mkdtemp()) / "c.db"), mock.patch.object(config, "desconto_minimo", 25):
            ids = [o.id_produto for o in pipeline.filtrar([fora, dentro], canal)]
        self.assertEqual(ids, ["MLB2"])


class ErrosDoTelegram(unittest.TestCase):
    def test_queda_de_rede_vira_uma_linha_e_erro_de_verdade_mantem_o_detalhe(self):
        import asyncio
        from telegram.error import NetworkError
        from ofertas import bot_interativo as bi

        class Ctx:
            def __init__(self, erro):
                self.error = erro
        with self.assertLogs("ofertas.bot", level="WARNING") as cap:
            asyncio.run(bi._erro(None, Ctx(NetworkError("httpx.ConnectError: "))))
        self.assertEqual(len(cap.records), 1)
        self.assertIsNone(cap.records[0].exc_info)              # sem tela de traceback
        with self.assertLogs("ofertas.bot", level="ERROR") as cap:
            asyncio.run(bi._erro(None, Ctx(ValueError("bug de verdade"))))
        self.assertIsNotNone(cap.records[0].exc_info)           # bug real continua com o detalhe


class PainelTelegram(unittest.TestCase):
    def test_queda_de_conexao_repete_e_depois_explica_em_portugues(self):
        import requests
        from ofertas import painel
        chamadas = []

        def cai(*a, **k):
            chamadas.append(1)
            raise requests.ConnectionError("('Connection aborted.', ConnectionResetError(10054))")
        with mock.patch.object(painel.requests, "get", side_effect=cai), mock.patch("time.sleep"):
            with self.assertRaises(RuntimeError) as ctx:
                painel._telegram("getUpdates", "token")
        self.assertEqual(len(chamadas), 3)
        self.assertIn("conexão com o Telegram foi interrompida", str(ctx.exception))
        self.assertNotIn("10054", str(ctx.exception))          # sem o texto cru da biblioteca

    def test_recupera_se_a_segunda_tentativa_funciona(self):
        import requests
        from ofertas import painel
        respostas = [requests.ConnectionError("cai"), mock.Mock(json=lambda: {"ok": True, "result": []})]

        def get(*a, **k):
            r = respostas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        with mock.patch.object(painel.requests, "get", side_effect=get), mock.patch("time.sleep"):
            self.assertEqual(painel._telegram("getUpdates", "token"), {"ok": True, "result": []})

    def test_detectar_com_o_bot_ligado_explica_o_caminho_alternativo(self):
        from ofertas import painel
        with mock.patch.object(painel, "ler_env", return_value={"TELEGRAM_BOT_TOKEN": "x"}),              mock.patch.object(painel.instancia, "rodando", return_value=1234),              mock.patch.object(painel.bot, "rodando", return_value=False),              mock.patch.object(painel, "_telegram", side_effect=AssertionError("não devia chamar o Telegram")):
            r = painel.detectar_ids()
        self.assertIn("encaminhe um post do canal para o bot", r["erro"])
        self.assertIn("Telegram Web", r["erro"])


class RodizioJustoEntreCanais(unittest.TestCase):
    def test_repartir_da_o_que_sobra_do_pequeno_ao_grande(self):
        from ofertas.rodizio import repartir
        self.assertEqual(repartir([30, 1], 12), [11, 1])
        self.assertEqual(repartir([30, 30], 12), [6, 6])
        self.assertEqual(repartir([3, 2], 12), [3, 2])          # cabe tudo: cada um consulta tudo
        self.assertEqual(repartir([30, 1, 1], 12), [10, 1, 1])

    def test_canal_pequeno_e_consultado_toda_rodada_e_o_grande_da_a_volta(self):
        from ofertas import rodizio
        rodizio._indices.clear()
        grande = [f"A{i}" for i in range(30)]
        pequeno = ["AC1"]
        rodadas = [rodizio.escolher([grande, pequeno], 12, "t") for _ in range(3)]
        self.assertTrue(all("AC1" in r for r in rodadas))                    # ar condicionado: toda rodada
        self.assertTrue(all(len(r) == 12 for r in rodadas))
        cobertas = {x for r in rodadas for x in r if x != "AC1"}
        self.assertEqual(len(cobertas), 30)                                  # em 3 rodadas o grande cobriu todas as 30

    def test_ml_usa_a_cota_por_canal(self):
        from ofertas import rodizio
        from ofertas.sources import mercadolivre as ml
        rodizio._indices.clear()
        cats = {f"MLB{i}": f"c{i}" for i in range(1, 32)}     # 30 do automotivo + a 31ª, do ar condicionado
        grupos = [{"categorias": [f"MLB{i}" for i in range(1, 31)]}, {"categorias": ["MLB31"]}]
        with mock.patch.object(config, "fonte_ml", {"categorias": cats, "grupos": grupos, "requisicoes_por_ciclo": 12}):
            primeira = ml._categorias_da_rodada()
        self.assertIn("MLB31", primeira)      # antes só entrava na 3ª rodada
        self.assertEqual(len(primeira), 12)


class ArCondicionadoSoDeCasa(unittest.TestCase):
    def test_pecas_de_ar_condicionado_de_carro_ficam_de_fora(self):
        from ofertas.nichos import relevante
        for t in ["Caixa Evaporadora Universal 25.000btu 5 Difusores 12v Ou 24v",
                  "Capa Proteção Água Caixa Filtro Ar Condicionado Gol G2 G3 G4",
                  "Compressor Ar Condicionado Fiat Palio Uno Siena Strada",
                  "Filtro de Cabine Ar Condicionado Honda Civic 2012"]:
            self.assertFalse(relevante(t, ["arcondicionado"]), t)
        for t in ["Ar Condicionado Split Elgin Eco Inverter II Wi-fi 12000 Btu", "Ar-Condicionado Portátil Philco 10000 BTUs 220V",
                  "Ar Condicionado Haier Janela Eletrônico 8500 Btus Frio", "Suporte para Ar Condicionado Split 400mm Reforçado",
                  "Ar Condicionado Hw Electrolux Maxcomfort Inverter 9k F Branco"]:
            self.assertTrue(relevante(t, ["arcondicionado"]), t)


class AlertaDeRedeNaoMandaProAdmin(unittest.TestCase):
    def test_queda_de_rede_nao_diz_para_conferir_o_admin(self):
        import asyncio
        from telegram.error import NetworkError
        from ofertas.canais import Canal
        avisos = []

        async def avisar(bot, texto, **k):
            avisos.append(texto)

        class Bot:
            async def send_photo(self, *a, **k):
                raise NetworkError("httpx.ConnectError: ")
            send_message = send_photo

        canal = Canal(id="x", nome="X", chat_id="-1")
        o = Oferta("amazon", "r1", "Produto de teste completo", "https://x/1", preco=50, preco_original=100)
        with mock.patch.object(config, "canais", [canal]), mock.patch.object(config, "horario_ativo", ""),              mock.patch.object(config, "desconto_minimo", 25), mock.patch.object(config, "espacamento_segundos", 0),              mock.patch.object(pipeline.db, "_DB", pathlib.Path(tempfile.mkdtemp()) / "n.db"),              mock.patch.object(pipeline, "coletar", return_value=[o]), mock.patch.object(pipeline, "avisar_dono", side_effect=avisar),              mock.patch("ofertas.telegram_poster.asyncio.sleep", new=mock.AsyncMock()),              mock.patch.object(pipeline.asyncio, "sleep", new=mock.AsyncMock()):
            n = asyncio.run(pipeline.executar_ciclo(Bot()))
            self.assertEqual(n, 0)
            self.assertTrue(pipeline.db.ja_postada("x|amazon:r1", 7) is False)   # não ficou registrado: volta na próxima rodada
        self.assertEqual(len(avisos), 1)
        self.assertIn("conexão com o Telegram caiu", avisos[0])
        self.assertNotIn("administrador", avisos[0])


class MotoSaiDoAutomotivo(unittest.TestCase):
    MOTO = ["Frente Completa Cg 150 160 Titan Fan 2025 Paralama", "Kit Carenagem Moto Pro Tork Biz 125 Ks Es", "Capacete Moto Fechado Masculino Preto",
            "Capa Chuva Motoqueiro Pvc Impermeável Motoboy", "Baú Moto Traseiro 65 Litros Aluminio", "Escapamento F1 Mini Tri Fortuna Titan/fan/start",
            "Intercomunicador Bluetooth Para Capacete De Moto V6", "Bateria Moura MA5-D 5 Ah 12V Selada para Honda, Yamaha e Mais"]

    def test_peca_e_acessorio_de_moto_nao_entra_no_automotivo_nem_pela_categoria_confiavel(self):
        from ofertas.nichos import relevante
        for t in self.MOTO:
            self.assertFalse(relevante(t, ["automotivo"]), t)
            self.assertFalse(relevante(t, ["automotivo"], categoria="MLB22693"), t)

    def test_item_para_carro_e_moto_continua_valendo(self):
        from ofertas.nichos import relevante
        self.assertTrue(relevante("Mini Compressor de Ar Digital Portátil para Carro, Moto e Bicicleta", ["automotivo"]))
        self.assertFalse(relevante("Kit Ferramentas Parafusadeira 20v Carro Moto", ["automotivo"]))  # ferramenta é do canal Ferramentas

    def test_moto_vira_nicho_proprio_para_quem_quiser_um_canal_de_moto(self):
        from ofertas.nichos import NICHOS, categorias_confiaveis, expandir, relevante
        self.assertIn("moto", NICHOS)
        # 08/12: o dono não quer peça de um modelo só ("Frente Completa Cg 160", "Carenagem Biz 125"): só acessório geral
        especificos = {"Frente Completa Cg 150 160 Titan Fan 2025 Paralama", "Kit Carenagem Moto Pro Tork Biz 125 Ks Es",
                       "Escapamento F1 Mini Tri Fortuna Titan/fan/start"}
        for t in self.MOTO:
            self.assertEqual(relevante(t, ["moto"]), t not in especificos, t)
        self.assertNotIn("MLB243551", expandir(["automotivo"])["ml"])      # "Peças de Motos" só trazia peça de modelo
        self.assertNotIn("MLB243551", expandir(["moto"])["ml"])

    def test_tweeter_e_busca_da_api_para_o_que_o_grupo_de_referencia_posta(self):
        from ofertas.nichos import expandir
        buscas = expandir(["automotivo"])["ml_buscas"]
        for termo in ("tweeter jbl selenium", "lavadora alta pressão wap", "pneu aro 14"):
            self.assertIn(termo, buscas)


class FerramentasEPlural(unittest.TestCase):
    def test_plural_em_qualquer_palavra_do_termo(self):
        from ofertas.nichos import _casa, _norm
        self.assertTrue(_casa("chave allen", _norm("Kit Jogo Chaves Allen 8 Peças Preto")))
        self.assertTrue(_casa("luva de trabalho", _norm("Par de Luvas de Trabalho Reforçadas")))
        self.assertTrue(_casa("fita isolante", _norm("3 Fitas Isolantes 19mm")))
        self.assertFalse(_casa("chave allen", _norm("Chavealleniforme")))      # continua exigindo palavra inteira
        self.assertFalse(_casa("luva de trabalho", _norm("Luva de Boxe Profissional")))

    def test_ferramentas_aceita_a_lista_do_dono_e_barra_o_que_nao_e(self):
        from ofertas.nichos import relevante
        bons = ["Jogo de Chaves de Fenda e Philips 6 Peças Isoladas", "Martelo de Unha 27mm Cabo Fibra", "Parafusadeira Furadeira de Impacto Vonder PFV120i",
                "Bolsa Maleta de Ferramentas 18 Polegadas Reforçada 16 Bolsos", "Jogo de Chave Torx + Jogo Allen Curta Kit com 18 Peças",
                "Kit Jogo Chaves Allen 8 Peças", "Multímetro Digital Profissional", "Ferro de Solda 60w 220v", "Óculos de Proteção Incolor Antiembaçante",
                "Protetor Auricular Tipo Concha", "Lanterna de Cabeça Recarregável", "Fita Veda Rosca 18mm x 50m", "Trena 5m Emborrachada",
                "Jogo de Soquetes com Catraca 40 Peças", "Serra Tico-Tico 650w", "Esmerilhadeira Angular 4 1/2 Bosch"]
        for t in bons:
            self.assertTrue(relevante(t, ["ferramentas"]), t)
        ruins = ["Kit Ferramentas de Brinquedo Infantil Bob Construtor", "Alicate de Cutícula Manicure Inox", "Luva de Boxe Profissional Couro",
                 "Máscara Facial de Argila Verde", "Lixa de Unha Profissional 100/180", "Extensão de Cabelo Humano Mega Hair",
                 "Ímã de Geladeira Decorativo", "Livro Ferramentas de Gestão"]
        for t in ruins:
            self.assertFalse(relevante(t, ["ferramentas"]), t)

    def test_categorias_de_ferramentas_sao_confiaveis_mas_as_exclusoes_valem(self):
        from ofertas.nichos import categorias_confiaveis, relevante
        conf = categorias_confiaveis(["ferramentas"])
        for cid in ("MLB2526", "MLB189008", "MLB454904", "MLB189215", "MLB455200"):
            self.assertIn(cid, conf)
        self.assertTrue(relevante("Item sem nome de ferramenta no título", ["ferramentas"], categoria="MLB189008"))
        self.assertFalse(relevante("Kit de Brinquedo Parafusadeira Infantil", ["ferramentas"], categoria="MLB189008"))

    def test_buscas_da_api_cobrem_a_lista_do_dono(self):
        from ofertas.nichos import expandir
        buscas = expandir(["ferramentas"])["ml_buscas"]
        for termo in ("martelo de unha", "jogo de bits", "ímã telescópico", "detector de canos e fios", "painel de ferramentas", "fita silver tape"):
            self.assertIn(termo, buscas)


class EstiloSimples(unittest.TestCase):
    def _cap(self, o, estilo="simples"):
        from ofertas.formatter import montar_caption
        with mock.patch.object(config, "estilo_post", estilo), mock.patch.object(config, "link_visivel", True),              mock.patch.object(config, "aviso_amazon", ""):
            return montar_caption(o)

    def test_exemplo_da_parafusadeira_com_cupom_e_pix(self):
        o = Oferta("mercadolivre", "1", "Parafusadeira Furadeira de Impacto Vonder PFV120i", "https://meli.la/2PUnVxM",
                   preco=115.0, preco_original=299.0, cupom="OFERTAS", extra="💠 preço no Pix")
        c = self._cap(o)
        self.assertEqual(c.splitlines(), [
            "<b>Parafusadeira Furadeira de Impacto Vonder PFV120i</b>", "",
            "De <s>R$ 299,00</s> por <b>R$ 115,00</b> no Pix",
            "🎟 Use o cupom: <code>OFERTAS</code>", "",
            "🛍 Compre aqui: https://meli.la/2PUnVxM"])

    def test_sem_preco_original_e_sem_cupom_fica_so_o_essencial(self):
        o = Oferta("shopee", "2", "Jogo de Chave Torx + Jogo Allen Curta Kit com 18 Peças", "https://s.shopee.com.br/8AVeJzfpzD", preco=29.0)
        c = self._cap(o)
        self.assertEqual(c.splitlines(), ["<b>Jogo de Chave Torx + Jogo Allen Curta Kit com 18 Peças</b>", "", "Por <b>R$ 29,00</b>",
                                          "", "🛍 Compre aqui: https://s.shopee.com.br/8AVeJzfpzD"])

    def test_nao_tem_selo_economia_nem_rodape_de_loja(self):
        o = Oferta("mercadolivre", "3", "Produto qualquer de teste", "https://meli.la/x", preco=50, preco_original=100)
        c = self._cap(o)
        for fora in ["OFERTA", "economiza", "Mercado Livre", "-50%"]:
            self.assertNotIn(fora, c)
        self.assertIn("De <s>R$ 100,00</s> por <b>R$ 50,00</b>", c)

    def test_mantem_o_que_importa_parcelas_cupom_do_ml_e_prova_social(self):
        o = Oferta("mercadolivre", "4", "Produto de teste", "https://meli.la/y", preco=1188.0, preco_original=4300.0, nota=4.8, vendas=5000,
                   extra="⭐ 4.8 · +5mil vendidos · 🚚 Frete grátis · 💳 10x de R$ 128,80 sem juros · 🎟 Preço com cupom do ML (ative o cupom na página do produto)")
        c = self._cap(o)
        self.assertIn("💳 10x de R$ 128,80 sem juros", c)
        self.assertIn("🎟 Preço com cupom do ML", c)             # honestidade sobre o cupom do ML continua
        self.assertIn("⭐ 4,8  ·  🔥 +5 mil vendidos  ·  🚚 Frete grátis", c)
        self.assertEqual(c.count("vendidos"), 1)

    def test_amazon_mantem_a_declaracao_exigida(self):
        from ofertas.formatter import montar_caption
        o = Oferta("amazon", "B0", "Kit de ferramentas", "https://www.amazon.com.br/dp/B0?tag=x-20", preco=100)
        frase = "Como participante do Programa de Associados da Amazon, sou remunerado pelas compras qualificadas efetuadas."
        with mock.patch.object(config, "estilo_post", "simples"), mock.patch.object(config, "aviso_amazon", frase):
            self.assertIn(frase, montar_caption(o))

    def test_estilo_completo_continua_disponivel(self):
        o = Oferta("mercadolivre", "5", "Produto de teste", "https://meli.la/z", preco=50, preco_original=100, desconto_pct=50)
        c = self._cap(o, "completo")
        self.assertIn("SUPER OFERTA", c)
        self.assertIn("Você economiza R$ 50,00", c)

class CupomFixoDoCanal(unittest.TestCase):
    def test_campo_do_canal_e_normalizado(self):
        from ofertas.canais import validar
        c = validar([{"nome": "A", "chat_id": "-1", "cupom": " ofertas "}])[0]
        self.assertEqual(c.cupom, "OFERTAS")
        self.assertEqual(validar([{"nome": "B", "chat_id": "-2"}])[0].cupom, "")



class NichosCountryEPerfumes(unittest.TestCase):
    def test_country_aceita_marcas_e_barra_falsos(self):
        from ofertas.nichos import relevante
        for t in ["Camisa Masculina Selff Western Manga Longa", "Calça Wrangler Cowboy Cut Masculina",
                  "Bota Texana Bico Fino Couro", "Chapéu Country Americano Rodeio Barretos"]:
            self.assertTrue(relevante(t, ["country"]), t)
        for t in ["Pneu Jeep Wrangler Aro 17", "Boneca Boiadeira Articulada", "Camiseta Preta Lisa Algodão",
                  "Bota de Segurança Trabalho Bico de Aço"]:
            self.assertFalse(relevante(t, ["country"]), t)

    def test_perfumes_aceita_marcas_e_barra_falsos(self):
        from ofertas.nichos import relevante
        for t in ["Perfume Lattafa His Confession Eau De Parfum 100ml", "Armaf Club De Nuit Intense Man 105ml",
                  "Body Splash Feminino 200ml", "Colônia Deo Masculina 100ml",
                  "Dior Sauvage Eau de Toilette 100ml", "Calvin Klein CK One Eau de Toilette 200ml",
                  "Natura Kaiak Desodorante Colônia Masculino", "Perfume Carolina Herrera Good Girl 80ml",
                  "Maison Alhambra Jean Lowe Immortel 100ml", "Creed Aventus Eau de Parfum 100ml",
                  "Fragrance World Hawas Elixir 100ml", "Tom Ford Oud Wood Eau de Parfum", "Contratipo 212 VIP Men 100ml",
                  "Gucci Guilty Pour Homme Eau de Toilette", "Perfume In The Box Masculino 100ml"]:
            self.assertTrue(relevante(t, ["perfumes"]), t)
        for t in ["Kit Colônia Infantil Cebolinha", "Perfume Capilar Anti Frizz", "Porta Perfume de Viagem",
                  "Perfume para Ambiente Difusor", "Hidratante Natura Ekos", "Camiseta Dior Preta",
                  "Batom Dior Rouge 999", "Camiseta Calvin Klein Slim", "Shampoo Natura Lumina", "Cueca Calvin Klein Kit 3",
                  "Óculos de Sol Tom Ford", "Bolsa Gucci Feminina Couro", "Tênis Prada Masculino", "Zara Camisa Linho"]:
            self.assertFalse(relevante(t, ["perfumes"]), t)

class AutomotivoGrupoDeReferencia(unittest.TestCase):
    def test_titulos_de_grupos_de_carro(self):
        from ofertas.nichos import relevante
        for t in ["Espuma Magica Limpador De Uso Geral 400ml Proauto", "Difusor de Escape Eletrônico Universal 2,5",
                  "Liqui Moly Super Diesel Additiv 250 ml", "Vintex Alumax 1,5L",
                  "Tacômetro Conta-giros Dragon 52mm", "Canhão de Espuma Snow Foam Gravity",
                  "Inversor de Energia Automotivo 400W 12V"]:
            self.assertTrue(relevante(t, ["automotivo"]), t)


class PerfumeSoDeLojaConfiavel(unittest.TestCase):
    def _canal(self):
        from ofertas.canais import Canal
        return Canal(id="perfumes", nome="P", chat_id="-1", nichos=["perfumes"])

    def _filtrar(self, ofs):
        with mock.patch.object(config, "desconto_minimo", 0), mock.patch.object(pipeline.db, "ja_postada", return_value=False):
            return [o.id_produto for o in pipeline.filtrar(ofs, self._canal())]

    def test_so_passa_vendedor_verificado(self):
        t = "Perfume Lattafa Asad Eau de Parfum 100ml"
        ofs = [Oferta("shopee", "ok", t + " a", "https://x", preco=90, preco_original=200, loja_confiavel=True),
               Oferta("shopee", "comum", t + " b", "https://x", preco=90, preco_original=200, loja_confiavel=False),
               Oferta("mercadolivre", "ml_ok", t + " c", "", preco=90, preco_original=200, loja_confiavel=True),
               Oferta("mercadolivre", "ml_sem_info", t + " d", "", preco=90, preco_original=200),
               Oferta("amazon", "amz", t + " e", "https://x", preco=90, preco_original=200)]
        self.assertEqual(self._filtrar(ofs), ["ok", "ml_ok", "amz"])  # Amazon é confirmada na página, antes de postar

    def test_todos_os_canais_exigem_quando_ligado(self):
        from ofertas.canais import Canal
        comum = Oferta("shopee", "x", "Bota Country Texana Couro", "https://x", preco=90, preco_original=200, loja_confiavel=False)
        oficial = replace(comum, id_produto="y", loja_confiavel=True)
        country = Canal(id="c", nome="C", chat_id="-2", nichos=["country"])
        livre = Canal(id="l", nome="L", chat_id="-3", nichos=["country"], aceitar_loja_comum=True)
        with mock.patch.object(config, "desconto_minimo", 0), mock.patch.object(pipeline.db, "ja_postada", return_value=False):
            with mock.patch.object(config, "exigir_loja_oficial", True):
                self.assertEqual([o.id_produto for o in pipeline.filtrar([comum, oficial], country)], ["y"])
                self.assertEqual(len(pipeline.filtrar([comum, oficial], livre)), 2)   # canal que optou por aceitar
            with mock.patch.object(config, "exigir_loja_oficial", False):
                self.assertEqual(len(pipeline.filtrar([comum, oficial], country)), 2)  # regra global desligada

    def test_perfumes_exige_mesmo_com_regra_global_desligada(self):
        from ofertas.canais import Canal
        comum = Oferta("shopee", "x", "Perfume Lattafa Asad Eau de Parfum 100ml", "https://x", preco=90, preco_original=200, loja_confiavel=False)
        perf = Canal(id="p", nome="P", chat_id="-4", nichos=["perfumes"], aceitar_loja_comum=True)
        with mock.patch.object(config, "exigir_loja_oficial", False), mock.patch.object(config, "desconto_minimo", 0),                 mock.patch.object(pipeline.db, "ja_postada", return_value=False):
            self.assertEqual(pipeline.filtrar([comum], perf), [])

    def test_ml_card_com_selo_loja_oficial(self):
        from bs4 import BeautifulSoup
        from ofertas.sources import mercadolivre
        def card(vendedor):
            return BeautifulSoup(f'''<div class="poly-card"><a class="poly-component__title" href="https://www.mercadolivre.com.br/p/MLB111">Perfume X</a>
              <div class="poly-price__current"><span class="andes-money-amount__fraction">99</span></div>{vendedor}</div>''', "lxml").select_one("div.poly-card")
        oficial = mercadolivre._parse_card(card('<span class="poly-component__seller">LATTAFA <svg aria-label="Loja oficial"></svg></span>'))
        comum = mercadolivre._parse_card(card('<span class="poly-component__seller"><span>AL WATANIAH</span></span>'))
        sem = mercadolivre._parse_card(card(''))
        self.assertIs(oficial.loja_confiavel, True)
        self.assertIn("Loja oficial", oficial.extra)
        self.assertIs(comum.loja_confiavel, False)
        self.assertIsNone(sem.loja_confiavel)

    def test_shopee_so_loja_oficial_mall(self):
        from ofertas.sources import shopee
        base = {"itemId": 1, "productName": "Perfume X", "priceMin": "100", "ratingStar": "4.9", "sales": 500, "offerLink": "l"}
        self.assertTrue(shopee._node_para_oferta({**base, "shopType": [1]}).loja_confiavel)
        self.assertFalse(shopee._node_para_oferta({**base, "shopType": [2]}).loja_confiavel)
        self.assertFalse(shopee._node_para_oferta({**base, "shopType": []}).loja_confiavel)
        with mock.patch.object(config, "lojas_confiaveis", "oficial+lider"):
            self.assertTrue(shopee._node_para_oferta({**base, "shopType": [2]}).loja_confiavel)
            self.assertFalse(shopee._node_para_oferta({**base, "shopType": [2], "sales": 20}).loja_confiavel)

    def test_ml_escolhe_loja_oficial_em_perfume_mesmo_mais_cara(self):
        from ofertas.sources import mercadolivre_api as api
        itens = {"results": [
            {"price": 40, "condition": "new", "category_id": "MLB6284", "seller_id": 1},
            {"price": 120, "condition": "new", "category_id": "MLB6284", "seller_id": 2, "official_store_id": 99},
            {"price": 90, "condition": "new", "category_id": "MLB6284", "seller_id": 3}]}
        self.assertEqual(api._melhor_oferta(itens)["price"], 120)
        outra = {"results": [{**i, "category_id": "MLB1648"} for i in itens["results"]]}
        self.assertEqual(api._melhor_oferta(outra)["price"], 40)  # fora de perfumes continua o mais barato

    def test_sinais_de_falsificacao_no_titulo(self):
        from ofertas.nichos import relevante
        for t in ["Perfume Replica Importado Eau de Parfum 100ml", "Perfume Importado AAA Primeira Linha 100ml"]:
            self.assertFalse(relevante(t, ["perfumes"]), t)


class AutomotivoSemFerramentasGerais(unittest.TestCase):
    def test_ferramenta_geral_e_do_canal_de_ferramentas(self):
        from ofertas.nichos import relevante
        for t in ["40 Peças Jogo De Chave Catraca Caixa De Ferramentas", "Parafusadeira Furadeira a Bateria 12V",
                  "Kit de Ferramentas Elétricas 128V"]:
            self.assertFalse(relevante(t, ["automotivo"]), t)
            self.assertTrue(relevante(t, ["ferramentas"]), t)
        for t in ["Macaco Hidraulico Jacare 2 Toneladas", "Chave de Roda Cruz Automotivo", "Kit Ferramentas Automotivas Reparo"]:
            self.assertTrue(relevante(t, ["automotivo"]), t)

    def test_amazon_vendido_pela_propria_amazon(self):
        from ofertas.sources.amazon import _RE_VENDIDO_AMAZON as R
        for t in ["Enviado / Vendido Amazon.com.br Amazon.com.br", "Vendido por Amazon"]:
            self.assertTrue(R.search(t), t)
        for t in ["Enviado / Vendido WebContinental", "Enviado por Amazon Vendido por LojaX", "Vendido por Amazon Export"]:
            self.assertFalse(R.search(t), t)


class NaoRepetirOMesmoProduto(unittest.TestCase):
    KIT = ["40 Peças / 46 Peças Jogo De Chave Catraca Caixa De Ferramentas Completa Reversível Soquetes Allen Torx",
           "Kit Jogo 46 Peças Chaves Soquetes Catraca Bits 1/4 Ferramenta Profissional Multiuso Com Maleta",
           "Kit De Ferramentas 46 Peças Jogo De Soquetes Chave Catraca Reversível Com Maleta Jogo De Chaves",
           "Kit 46 Peças Chave Catraca Jogo Soquetes Allen Torx Ferramentas Profissional Completo"]

    def test_mesmo_kit_de_vendedores_diferentes_e_repeticao(self):
        from ofertas.pipeline import _nucleo, _parecidos
        for a in self.KIT:
            for b in self.KIT:
                self.assertTrue(_parecidos(_nucleo(a), _nucleo(b)), (a[:30], b[:30]))

    def test_produtos_diferentes_nao_sao_repeticao(self):
        from ofertas.pipeline import _nucleo, _parecidos
        for a, b in [(self.KIT[0], "Alicate Universal 8 Polegadas Isolado"),
                     ("Jogo de Chaves Allen 9 Peças", "Jogo de Chaves Torx 9 Peças"),
                     ("Chave Inglesa Ajustável 10 Polegadas", "Chave de Fenda Philips Imantada"),
                     ("Shampoo Automotivo V-floc Vonixx 1,5L", "Cera Automotiva Vonixx Blend 200g"),
                     ("Furadeira de Impacto 650W Vonder", "Parafusadeira Furadeira a Bateria 12V")]:
            self.assertFalse(_parecidos(_nucleo(a), _nucleo(b)), (a, b))

    def test_filtro_barra_o_que_ja_saiu_no_canal_ate_com_outro_titulo(self):
        from ofertas.canais import Canal
        canal = Canal(id="f", nome="F", chat_id="-1", nichos=["ferramentas"])
        novos = [Oferta("shopee", f"n{i}", t, "https://x", preco=20, preco_original=80, loja_confiavel=True)
                 for i, t in enumerate(self.KIT[1:])]
        outra = Oferta("shopee", "o", "Alicate Universal 8 Polegadas Isolado Ferramenta", "https://x", preco=20, preco_original=80, loja_confiavel=True)
        with mock.patch.object(config, "desconto_minimo", 0), mock.patch.object(pipeline.db, "ja_postada", return_value=False),                 mock.patch.object(pipeline.db, "produtos_recentes", return_value=[(self.KIT[0], 22.0)]):
            self.assertEqual([o.id_produto for o in pipeline.filtrar(novos + [outra], canal)], ["o"])

    def test_produto_diferente_aparece_mesmo_parecido(self):
        from ofertas.pipeline import _mesmo_produto, _nucleo
        def igual(a, pa, b, pb):
            return _mesmo_produto(_nucleo(a), pa, _nucleo(b), pb)
        # outra versão do mesmo perfume (preço bem diferente): são produtos distintos
        self.assertFalse(igual("Perfume Lattafa Asad Bourbon EDP 100ml", 93.99, "Perfume Lattafa Asad Elixir EDP 100ml", 129.99))
        # outra marca do mesmo tipo de produto, bem mais cara/barata
        self.assertFalse(igual("Auxiliar Partida Bateria Portátil Tivui 1000a Compressor", 99.0, "Vigomot Auxiliar Partida Bateria Portátil Carro Moto", 179.0))
        # o mesmo kit de outro vendedor, preço praticamente igual: repetição
        self.assertTrue(igual(self.KIT[0], 29.90, self.KIT[3], 24.89))
        # título praticamente idêntico: repetição mesmo sem preço
        self.assertTrue(igual("Kit 46 Peças Chave Catraca Jogo Soquetes Allen", None, "Kit 46 Peças Chave Catraca Jogo Soquetes Allen Torx", None))

    def test_escolher_nao_traz_dois_do_mesmo_produto_no_mesmo_lote(self):
        ofs = [Oferta("shopee", f"k{i}", t, "https://x", preco=20, preco_original=80 + i) for i, t in enumerate(self.KIT)]
        ofs.append(Oferta("shopee", "alicate", "Alicate Universal 8 Polegadas Isolado Ferramenta", "https://x", preco=20, preco_original=80))
        escolhidas = pipeline.escolher(ofs, 3)
        kits = [o for o in escolhidas if o.id_produto.startswith("k")]
        self.assertEqual(len(kits), 1)
        self.assertEqual(len(escolhidas), 2)


class FerramentasNaoPegaManicure(unittest.TestCase):
    def test_alicate_de_unha_nao_e_ferramenta(self):
        from ofertas.nichos import relevante
        self.assertFalse(relevante("ANA1108 KIT Grande Alicate cortador de unhas Aço", ["ferramentas"]))
        self.assertFalse(relevante("Alicate de Cutícula Inox Manicure", ["ferramentas"]))
        self.assertTrue(relevante("Alicate Universal 8 Polegadas Isolado", ["ferramentas"]))


class RelatorioCompleto(unittest.TestCase):
    def test_gera_markdown_e_csv_com_motivos_de_descarte(self):
        import datetime as dt
        from collections import Counter
        from ofertas import relatorio_completo
        from ofertas.canais import Canal
        canal = Canal(id="ferr", nome="Ferr", chat_id="-1", nichos=["ferramentas"])
        ofs = [Oferta("shopee", "a", "Alicate Universal 8 Polegadas Isolado", "https://x", preco=20, preco_original=80, loja_confiavel=True),
               Oferta("shopee", "b", "Martelo de Unha 27mm Cabo Fibra", "https://x", preco=20, preco_original=80, loja_confiavel=False),
               Oferta("shopee", "c", "Camiseta Preta Lisa", "https://x", preco=20, preco_original=80, loja_confiavel=True)]
        motivos = Counter()
        with mock.patch.object(pipeline.db, "_DB", pathlib.Path(tempfile.mkdtemp()) / "rel.db"),                 mock.patch.object(config, "canais", [canal]), mock.patch.object(config, "exigir_loja_oficial", True),                 mock.patch.object(config, "desconto_minimo", 0):
            aprovadas = pipeline.filtrar(ofs, canal, motivos)
            self.assertEqual([o.id_produto for o in aprovadas], ["a"])
            self.assertEqual(motivos["vendedor_nao_verificado"], 1)
            self.assertEqual(motivos["fora_do_nicho"], 1)
            pipeline.db.registrar(aprovadas[0], "ferr")
            pipeline.db.registrar_ciclo(3, 1, {"ferr": {"boas": 1, "postadas": 1, "descartes": dict(motivos)},
                                               "_geral": {"por_plataforma": {"shopee": 3}, "ml_so_pela_api": False}})
            texto, linhas = relatorio_completo.montar(dt.datetime.now() - dt.timedelta(hours=1), dt.datetime.now())
        self.assertIn("vendedor não verificado", texto)
        self.assertIn("Alicate Universal", texto)
        self.assertEqual(len(linhas), 1)
        self.assertEqual(linhas[0][-1], "sim")   # post com vendedor verificado


class NichoAutomotivo(unittest.TestCase):
    def test_protetor_solar_facial_nao_e_fluido_de_freio(self):
        from ofertas import nichos
        self.assertFalse(nichos.relevante("EUCERIN Protetor Solar Facial Ultra Fluido FPS 60 50ml", ["automotivo"]))
        self.assertTrue(nichos.relevante("Fluido de Freio DOT 4 500ml", ["automotivo"]))


class JeansCountryNaAmazon(unittest.TestCase):
    def _canal(self):
        from ofertas.canais import Canal
        return Canal(id="country", nome="Country", chat_id="-1", nichos=["country"], aceitar_sem_desconto=True)

    def test_jeans_sem_desconto_vendido_pela_amazon_global_passa_no_country(self):
        titulo = "Ariat Calça jeans feminina R.e.a.l. cintura média Bootcut, Tamanho 40 BR"
        o = Oferta("amazon", "B0JEANS1", titulo, "x", preco=613.08, nota=4.3)
        outra = Oferta("amazon", "B0JEANS2", "Ariat Calça jeans masculina M4 Low Rise Boot Cut Tamanho 44 BR",
                       "x", preco=666.01, nota=4.4)
        with mock.patch.object(pipeline.db, "_DB", pathlib.Path(tempfile.mkdtemp()) / "j.db"),                 mock.patch.object(config, "desconto_minimo", 25), mock.patch.object(config, "exigir_loja_oficial", True):
            ids = [x.id_produto for x in pipeline.filtrar([o, outra], self._canal())]
        self.assertEqual(ids, ["B0JEANS1", "B0JEANS2"])

    def test_amazon_global_so_vale_quando_o_nicho_aceita(self):
        from ofertas.sources import amazon
        html = "<div id='merchant-info'>Enviado / Vendido Amazon Global</div>"
        resp = mock.Mock(status_code=200, text=html)
        sess = mock.Mock()
        sess.get.return_value = resp
        o = Oferta("amazon", "B0X", "Calça jeans Ariat", "x", preco=600)
        with mock.patch.object(amazon, "_sessao", return_value=sess):
            self.assertFalse(amazon.vendedor_confiavel(o))
            self.assertTrue(amazon.vendedor_confiavel(o, aceitar_global=True))

    def test_titulo_curto_da_busca_vira_o_titulo_da_pagina(self):
        from ofertas.sources import amazon
        o = Oferta("amazon", "B0CURTO", "ARIAT", "x", preco=600)
        completo = "Ariat Calça jeans feminina R.e.a.l. cintura média Bootcut"
        with mock.patch.object(amazon, "_detalhes", return_value=(completo, None, 700.0, None)),                 mock.patch.object(amazon.time, "sleep"):
            amazon._titulos_completos.pop("B0CURTO", None)
            amazon.completar_titulos([o])
        self.assertEqual(o.titulo, completo)
        self.assertEqual(o.preco_original, 700.0)


class JeansUmPostPorTamanho(unittest.TestCase):
    def test_tamanhos_diferentes_do_mesmo_jeans_sao_posts_diferentes(self):
        from ofertas.pipeline import _mesmo_produto, _nucleo
        base = "Cinch Calça Green Label, Medium Stonewash, Tamanho {} BR ({}W x 34L)"
        n46, n44, n46b = _nucleo(base.format(46, 36)), _nucleo(base.format(44, 34)), _nucleo(base.format(46, 36))
        self.assertFalse(_mesmo_produto(n46, 347.99, n44, 347.99))
        self.assertTrue(_mesmo_produto(n46, 347.99, n46b, 347.99))   # mesmo tamanho: continua repetido
        reg = _nucleo("Ariat Calça jeans R.e.a.l. Bootcut, Tamanho 40 BR, barra regular")
        longa = _nucleo("Ariat Calça jeans R.e.a.l. Bootcut, Tamanho 40 BR, barra longa")
        self.assertFalse(_mesmo_produto(reg, 613.08, longa, 613.08))

    def test_so_calca_conta_tamanho(self):
        from ofertas.pipeline import _mesmo_produto, _nucleo
        a, b = _nucleo("Camisa Country Xadrez Manga Longa Tamanho 42"), _nucleo("Camisa Country Xadrez Manga Longa Tamanho 44")
        self.assertTrue(_mesmo_produto(a, 100, b, 100))

    def test_tamanho_da_pagina_entra_no_titulo(self):
        from bs4 import BeautifulSoup
        from ofertas.sources import amazon
        html = ("<span id='productTitle'>Ariat Calça jeans feminina Bootcut</span>"
                "<div id='variation_size_name'><span class='selection'>Tamanho: 40 BR</span></div>")
        resp = mock.Mock(status_code=200, text=html)
        sess = mock.Mock()
        sess.get.return_value = resp
        with mock.patch.object(amazon, "_sessao", return_value=sess):
            titulo, *_ = amazon._detalhes("https://www.amazon.com.br/dp/B0X")
        self.assertEqual(titulo, "Ariat Calça jeans feminina Bootcut, Tamanho 40 BR")


class JeansImportadoTemPrioridade(unittest.TestCase):
    def test_jeans_das_marcas_de_rodeio_sai_antes_de_oferta_com_mais_desconto(self):
        from ofertas.canais import Canal
        canal = Canal(id="country", nome="Country", chat_id="-1", nichos=["country"])
        boné = oferta("mercadolivre", "b", "Boné Country Aba Curva", preco=49, original=100)
        jeans = oferta("amazon", "j", "Ariat Calça jeans feminina Bootcut Tamanho 40 BR", preco=613, original=None)
        escolhidas = pipeline.escolher([boné, jeans], 2, canal)
        self.assertEqual([o.id_produto for o in escolhidas][0], "j")

    def test_buscas_fixas_rodam_toda_rodada(self):
        from ofertas.sources import amazon
        fonte = {"buscas": ["a", "b", "c", "calça jeans ariat"], "buscas_fixas": ["calça jeans ariat"], "requisicoes_por_ciclo": 1}
        with mock.patch.object(config, "fonte_amazon", fonte), mock.patch.object(amazon, "_rodizio", 0):
            r1 = [t["params"]["k"] for t in amazon._tarefas_do_ciclo()]
            r2 = [t["params"]["k"] for t in amazon._tarefas_do_ciclo()]
        self.assertEqual(r1[0], "calça jeans ariat")
        self.assertEqual(r2[0], "calça jeans ariat")
        self.assertEqual(len(r1), 2)
        self.assertNotEqual(r1[1], r2[1])


class ForaDoNichoNoCarro(unittest.TestCase):
    def test_itens_que_vazaram_para_o_canal_de_carro(self):
        from ofertas import nichos
        fora = ["Boina Clássica Italiana Preta Ajustável Primavera Verão 100% Algodão",
                "Chapéu Boina Europeia Retrô Masculino Feminino Cap Poliéster Cinza Un Lisa",
                "Detergente para Lava Louça Jimo Pastilhas Multicamadas com 25 Unidades",
                "EUCERIN Protetor Solar Facial Ultra Fluido FPS 60 50ml",
                "Compressor De Ar Direto Tufão 370w Bivolt + Pistola E Mangueira Erb Maquinas",
                "Kit 2 Adaptador Conector M22 14mm Rosca X Engate Rápido 1/4",
                "Poste De Ferro Barra Limitador Vaga Garagem Segurança Amarelo",
                "Redutor De Engrenagem Corrox Fresa Química Kit 2x1l"]
        for t in fora:
            self.assertFalse(nichos.relevante(t, ["automotivo"]), t)
        dentro = ["Kit 3 Boinas Espuma 150mm Polimento Automotivo",
                  "WD-40 Limpador Multiuso Desencravante Automotivo 300 Ml"]
        for t in dentro:
            self.assertTrue(nichos.relevante(t, ["automotivo"]), t)


class MarcasDeFerramentas(unittest.TestCase):
    def test_chiaperini_e_tafort_entram_no_canal_de_ferramentas(self):
        from ofertas import nichos
        for t in ["Tafort Jogo de Chaves Combinadas 12 Peças", "Chiaperini Marreta Cabo de Madeira 1kg", "Tafort Lanterna LED"]:
            self.assertTrue(nichos.relevante(t, ["ferramentas"]), t)
        self.assertIn("chiaperini", nichos.expandir(["ferramentas"])["amazon_buscas"])
        self.assertIn("tafort", nichos.expandir(["ferramentas"])["ml_buscas"])


class AnaliseDosRelatorios1013(unittest.TestCase):
    def test_sem_desconto_so_vale_para_o_que_o_nicho_prioriza(self):
        from ofertas.canais import Canal
        perfumes = Canal(id="perfumes", nome="P", chat_id="-1", nichos=["perfumes"], aceitar_sem_desconto=True)
        country = Canal(id="country", nome="C", chat_id="-2", nichos=["country"], aceitar_sem_desconto=True)
        perfume = Oferta("amazon", "P1", "Armaf Oros Oumo Eau de Parfum 100ml", "x", preco=799.9, nota=4.5)
        jeans = Oferta("amazon", "J1", "Ariat Calça jeans masculina M4 Boot Cut, Tamanho 32W x 34L", "x", preco=700, nota=None)
        bolsa = Oferta("amazon", "B1", "Wrangler Bolsa de ombro feminina retrô western", "x", preco=300, nota=4.5)
        with mock.patch.object(pipeline.db, "_DB", pathlib.Path(tempfile.mkdtemp()) / "a.db"),                 mock.patch.object(config, "desconto_minimo", 25), mock.patch.object(config, "exigir_loja_oficial", True):
            self.assertEqual(pipeline.filtrar([perfume], perfumes), [])
            self.assertEqual([o.id_produto for o in pipeline.filtrar([jeans, bolsa], country)], ["J1"])

    def test_itens_que_vazaram_nos_relatorios_de_10_a_12(self):
        from ofertas import nichos
        fora_carro = ["SIAGE LEAVE IN CAPILAR SELANTE FINALIZADOR LISO INTENSO 100ml RPCK, Eudora Siàge",
                      "Pneu Traseiro Levorin 90x90 Aro 18 Pra Moto Street Reforçado Sem câmara",
                      "Pneu Dianteiro Pirelli 120/70-17 Diablo",
                      "Óleo Stihl Castrol 8017H Motor 2 Tempos 500ml Lubrificante Para Roçadeira Motoserra",
                      "Adaptador Impacto Soquete 3/4 Para 1/2 Aço Cromo-Molibdênio Profissional.",
                      "Kit 2 Espatula Borracheiro Chata 450mm P/ Desmontar Pneus Teb450 - The Black Tools"]
        for t in fora_carro:
            self.assertFalse(nichos.relevante(t, ["automotivo"]), t)
        self.assertFalse(nichos.relevante("Filtro de Ar Condicionado Bosch CB554-0986BF0554", ["arcondicionado"]))
        self.assertTrue(nichos.relevante("Ar Condicionado Split Inverter 12000 Btus", ["arcondicionado"]))
        self.assertFalse(nichos.relevante("Maleta AVB C30 Preta para Armas Curtas 30x20x8cm", ["ferramentas"]))
        self.assertFalse(nichos.relevante("Composto Polidor 3 Em 1 Risco Zero 500g Cadillac", ["ferramentas"]))
        for t in ["Ariat Calça jeans reta slim B5 para meninos, Tamanho 7",
                  "Western Chief Bota de chuva feminina alta impermeável para jardim ao ar livre",
                  "Wrangler Bolsa organizadora de maquiagem transparente de camada dupla para viagem"]:
            self.assertFalse(nichos.relevante(t, ["country"]), t)
        self.assertTrue(nichos.relevante("Ariat Calça jeans masculina M4 Boot Cut", ["country"]))


class CamisasAgroLimitadas(unittest.TestCase):
    def test_no_maximo_duas_camisas_agro_por_dia_no_country(self):
        import time
        from ofertas.nichos import parametros_diversidade, tipo_de
        titulos = ["Kit 2 Camisas Agro Proteção Solar Uv Fazenda Roça Trator", "Camisa Agro Pecuaria Trator Agricultura Blusa Uv 50"]
        self.assertEqual({tipo_de(t, ["country"])[0] for t in titulos}, {"camisa-agro"})
        p = parametros_diversidade(["country"])
        agora = time.time()
        um = [("camisa-agro", "roupa", agora - 4 * 3600)]
        dois = um + [("camisa-agro", "roupa", agora - 3 * 3600)]
        self.assertFalse(pipeline._bloqueado_por_variedade("camisa-agro", "roupa", um, p, agora))
        self.assertTrue(pipeline._bloqueado_por_variedade("camisa-agro", "roupa", dois, p, agora))
        # camisa comum (jeans, camisa western) não entra nesse limite
        self.assertFalse(pipeline._bloqueado_por_variedade("camisa", "roupa", dois, p, agora))


class DescontoMinimoDoJeansImportado(unittest.TestCase):
    def _filtrar(self, ofertas, historico=None):
        from ofertas.canais import Canal
        country = Canal(id="country", nome="C", chat_id="-1", nichos=["country"], aceitar_sem_desconto=True, desconto_minimo=20)
        hist = historico or {}
        with mock.patch.object(pipeline.db, "_DB", pathlib.Path(tempfile.mkdtemp()) / "d.db"),                 mock.patch.object(pipeline.db, "historico_preco", side_effect=lambda uid, dias=60: [("t", p) for p in hist.get(uid, [])]),                 mock.patch.object(config, "desconto_minimo", 20), mock.patch.object(config, "exigir_loja_oficial", True):
            return [o.id_produto for o in pipeline.filtrar(ofertas, country)]

    def test_sem_preco_de_nao_posta_jeans_no_pico_de_preco(self):
        caro = Oferta("amazon", "CARO", "Ariat Calça jeans feminina R.e.a.l. Tamanho 40 BR", "x", preco=718.0, nota=4.4)
        no_minimo = Oferta("amazon", "MIN", "Cinch Calça jeans masculina Silver Label Tamanho 42 BR", "x", preco=520.0, nota=4.4)
        novo = Oferta("amazon", "NOVO", "Wrangler Calça jeans masculina Tamanho 44 BR", "x", preco=300.0, nota=4.4)
        hist = {"amazon:CARO": [518.0, 600.0, 718.0], "amazon:MIN": [520.0, 540.0, 520.0], "amazon:NOVO": [300.0]}
        self.assertEqual(self._filtrar([caro, no_minimo, novo], hist), ["MIN", "NOVO"])

    def test_jeans_importado_com_preco_de_precisa_de_10_por_cento(self):
        com_12 = Oferta("amazon", "J12", "Wrangler Calça jeans masculina George Strait Tamanho 40 BR", "x",
                        preco=352.0, preco_original=400.0, nota=4.5)          # 12% de desconto
        com_8 = Oferta("amazon", "J8", "Cinch Calça jeans masculina Tamanho 42 BR", "x",
                       preco=368.0, preco_original=400.0, nota=4.5)           # 8%
        camisa_12 = Oferta("amazon", "C12", "Wrangler Camisa western manga longa Tamanho G", "x",
                           preco=352.0, preco_original=400.0, nota=4.5)       # 12%, mas não é o jeans prioritário
        self.assertEqual(self._filtrar([com_12, com_8, camisa_12]), ["J12"])


class AnaliseDosRelatorios1418(unittest.TestCase):
    def test_itens_fora_do_nicho(self):
        from ofertas import nichos
        fora = {
            "automotivo": ["Espátula Rejunte Raspador Calafetagem Silicone 3 Em 1 Rezzet Removedor E Aplicador De Selante",
                           "Compressor Ar Direto 1,5hp P/ Poço Artesiano Csp60p Tekna",
                           "Máquina Ventosa Vibrador P/ Porcelanato, Pisos + 2 Baterias",
                           "Michelin City Extra 80/100-18 + 90/90-18",
                           "Pneu Moto Traseiro 140/70-17 Twister Fazer Cb300 Pro Tork",
                           "Pneu moto Pirelli Aro 19 MT60 90/90-19 52P TT Dianteiro montagem com câmara",
                           "Kit Removedor De Odor De Xixi De Cão E Gato No Estofado",
                           "Cera Líquida Auto Brilho Poliflor, Incolor, 750ml"],
            "perfumes": ["Comfort Boom Perfume em Cristais Explosão de Frescor 275G"],
            "ferramentas": ["Cinto catraca Couro Sintético Com Fivela De Ferro Automático Premium Cor Preto 125 cm",
                            "Maçarico Portátil Com Regulagem Gourmet Com 12 Refil Marca - Liderança",
                            "Colete Bicicleta Faixa Refletiva Corrida Segurança Refletivo",
                            "Kit 10 Latas Cartucho Refil Gás 227g Para Fogareiro Maçarico Liderança"],
        }
        for nicho, titulos in fora.items():
            cat = next(iter(nichos.NICHOS[nicho]["ml"]))  # vieram por categoria do ML: só as exclusões valem
            for t in titulos:
                self.assertFalse(nichos.relevante(t, [nicho], categoria=cat), t)
        for t in ["Kit 2 Pneus 175/70R13 Goodyear Kelly Edge Touring 2 82T Aro 13", "Pneu 205/55r16 Goodyear Eagle Sport 2 91v Aro 16",
                  "Suporte Veicular Com Ventosa Para-brisa Carro", "Limpa Estofado Automotivo Vonixx 500ml",
                  "Lavadora de Alta Pressão Electrolux 1650PSI 1400W com Engate Rápido EasyWash Lava Jato"]:
            self.assertTrue(nichos.relevante(t, ["automotivo"]), t)
        self.assertTrue(nichos.relevante("Cinto Cinturão Ferramentas Eletricista Carpinteiro Pedreiro", ["ferramentas"]))

    def test_bicicleta_fora_do_automotivo_mas_compressor_carro_moto_bike_fica(self):
        from ofertas import nichos
        cat = "MLB2238"  # Pneus e Acessórios: a categoria de onde vieram
        for t in ["Câmara De Ar Bicicleta Pirelli Aro 26 Bico 33mm Grosso Balão Tipo da válvula Schrader",
                  "Par Pneu Bike Pirelli Touring 700x35 Serve Aro 29 Mtb Urbano Cor Preto",
                  "Pneu Bike Mtb Tubeless Kenda Booster Xc 29x2.20 60tpi K-series",
                  "Pneu Kenda E-bike/scooter 16 K1039 Preto Tt Com Arame"]:
            self.assertFalse(nichos.relevante(t, ["automotivo"], categoria=cat), t)
        for t in ["Compressor de Ar Portátil Blackone 4000mAh Digital 150PSI Carro Moto Bike",
                  "Mini Compressor de Ar Digital Portátil Recarregável USB-C Lumi para Pneus de Carro, Moto e Bicicleta",
                  "Auxiliar de Partida Bateria e Compressor de Ar Portátil 6 em 1 Inteligente para Carro, Moto e Bicicleta",
                  "Auxiliar Partida Bateria Portátil Compressor Pneu Moto Bike"]:
            self.assertTrue(nichos.relevante(t, ["automotivo"], categoria=cat), t)

    def test_mesmo_jeans_no_maximo_3_tamanhos_por_dia_e_nunca_seguidos(self):
        base = "Jeans Rock & Roll Denim Double Barrel Liso Grande V Médio Vintage Wash Jeans, Medium Wash, {}"
        ofertas = [Oferta("amazon", f"RR{i}", base.format(t), "x", preco=712.05)
                   for i, t in enumerate(["31W x 36L", "33W x 32L", "36W x 36L", "30W x 36L", "36W x 34L"])]
        outro = Oferta("amazon", "CI", "Cinch Calça jeans masculina Blue Label Carpenter folgada, Tamanho 42W / 34L", "x", preco=417.0)
        from ofertas.canais import Canal
        country = Canal(id="country", nome="C", chat_id="-1", nichos=["country"])
        escolhidas = pipeline.escolher(ofertas + [outro], 6, country, [])
        self.assertEqual([o.id_produto[:2] for o in escolhidas], ["RR", "CI"])  # os outros tamanhos ficam para depois
        modelos = [pipeline._modelo(base.format(t)) for t in ["1W x 1L", "2W x 2L"]] + [pipeline._modelo(outro.titulo)]
        self.assertFalse(pipeline._excesso_de_tamanhos(base.format("40W x 40L"), modelos))
        modelos.append(pipeline._modelo(base.format("3W x 3L")))
        modelos.append(pipeline._modelo(outro.titulo))
        self.assertTrue(pipeline._excesso_de_tamanhos(base.format("40W x 40L"), modelos))  # 3 no dia: chega

    def test_sem_preco_nao_posta(self):
        from ofertas.canais import Canal
        country = Canal(id="country", nome="C", chat_id="-1", nichos=["country"], aceitar_sem_desconto=True)
        o = Oferta("amazon", "B00K13B47E", "Jeans Cinch, Tamanho 28W / 32L", "x", preco=None, nota=4.6)
        with mock.patch.object(pipeline.db, "_DB", pathlib.Path(tempfile.mkdtemp()) / "p.db"):
            self.assertEqual(pipeline.filtrar([o], country), [])

    def test_titulo_limpo(self):
        self.assertEqual(pipeline.limpar_titulo("Ar condicionado Hisense AW#8209;10CWBRVGU02 branco"),
                         "Ar condicionado Hisense AW-10CWBRVGU02 branco")
        self.assertEqual(pipeline.limpar_titulo("Jeans de modelagem reta Wrangler AuthenticsMasculino"),
                         "Jeans de modelagem reta Wrangler Authentics Masculino")
        self.assertEqual(pipeline.limpar_titulo("Perfume Masculino 100ml"), "Perfume Masculino 100ml")

    def test_ferramentas_sem_cozinha_jardim_e_lavagem(self):
        from ofertas import nichos
        for t in ["Kit Completo Maçarico Multiuso Culinário Profissional Acendedor Churrasqueira Carvão",
                  "Medidor Prime Digital De Ph Umidade Do Solo Temperatura Terra Luz Solar Plantas",
                  "Luva De Açougueiro Anti Corte Malha De Aço Inox Fios Premium",
                  "Adaptador Engate Rápido Conector Snow Foam 1/4 X Rosca Macho"]:
            self.assertFalse(nichos.relevante(t, ["ferramentas"], categoria="MLB2527"), t)

    def test_jeans_boot_cut_e_jaqueta_jeans_tem_o_tipo_certo(self):
        from ofertas.nichos import tipo_de
        self.assertEqual(tipo_de("ARIAT Jeans feminino R.e.a.l. Perfect Rise Leila Boot Cut, Tamanho 26", ["country"])[0], "calca")
        self.assertEqual(tipo_de("Wrangler Jaqueta jeans masculina forrada com corte caubói", ["country"])[0], "jaqueta")
        self.assertEqual(tipo_de("Cinto Country Masculino de Couro, Fivela Longhorn, 95 cm para Calça 38", ["country"])[0], "cinto-fivela")
        self.assertEqual(tipo_de("Bota Texana Feminina Cano Curto Bordada", ["country"])[0], "bota")

    def test_jeans_importado_nao_espera_a_vez(self):
        import time
        from ofertas.nichos import parametros_diversidade
        p = parametros_diversidade(["country"])
        agora = time.time()
        hist = [("calca", "roupa", agora - 600 * i) for i in range(5, 0, -1)]
        self.assertFalse(pipeline._bloqueado_por_variedade("calca", "roupa", hist, p, agora, prioritario=True))
        self.assertTrue(pipeline._bloqueado_por_variedade("calca", "roupa", hist, p, agora))  # calça comum continua esperando
        cheio = [("calca", "roupa", agora - 60 * i) for i in range(30)]
        self.assertTrue(pipeline._bloqueado_por_variedade("calca", "roupa", cheio, p, agora, prioritario=True))  # teto do dia
        modelos = ["M4 Boot Cut", "M7 Slim Wessley", "M5 Adkins Slim", "M2 Relaxed Crawford"]
        ofertas = [Oferta("amazon", f"J{i}", f"Ariat Calça jeans masculina {m}, Tamanho 32W x 34L", "x", preco=700)
                   for i, m in enumerate(modelos)]
        from ofertas.canais import Canal
        country = Canal(id="country", nome="C", chat_id="-1", nichos=["country"])
        self.assertEqual(len(pipeline.escolher(ofertas, 3, country, hist)), 3)

    def test_mesmo_modelo_com_titulo_diferente(self):
        a = pipeline._nucleo("2Serra Mármore 110mm 1300W Com 2 Discos 4100NH3ZX2 Makita Profissional")
        b = pipeline._nucleo("Serra Makita 4100nh3zx Mármore com 2 Discos Diámetro 110mm 1300W")
        self.assertTrue(pipeline._mesmo_produto(a, 348.56, b, 348.56))
        self.assertFalse(pipeline._mesmo_produto(a, 348.56, b, 599.0))  # preço muito diferente: outro kit
        p1 = pipeline._nucleo("Kit 2 Pneus 175/70r14 Goodyear Kelly Edge 84T")
        p2 = pipeline._nucleo("Kit 2 Pneus 175/70r14 Pirelli Cinturato P1 84T")
        self.assertFalse(pipeline._mesmo_modelo(p1, p2))  # mesma medida não é o mesmo pneu

    def test_ar_condicionado_repete_depois_de_3_dias(self):
        from ofertas.nichos import dias_sem_repetir
        self.assertEqual(dias_sem_repetir(["arcondicionado"]), 3)
        self.assertIsNone(dias_sem_repetir(["country"]))

    def test_titulo_da_amazon_sem_partes_grudadas(self):
        from bs4 import BeautifulSoup
        from ofertas.sources import amazon
        html = '<span id="productTitle"><span>Jeans Ariat M7 Slim Wessley Straight Jean</span><span>ARIAT</span><span>Masculino</span></span>'
        self.assertEqual(amazon._titulo_da_pagina(BeautifulSoup(html, "lxml")),
                         "Jeans Ariat M7 Slim Wessley Straight Jean ARIAT Masculino")
        html = '<span id="productTitle">Jeans Ariat M7 Slim Wessley Straight Jean ARIATMasculino</span>'
        self.assertTrue(amazon._titulo_da_pagina(BeautifulSoup(html, "lxml")).endswith("ARIAT Masculino"))

    def test_vendedor_recusado_nao_e_conferido_toda_rodada(self):
        from ofertas.sources import amazon
        o = Oferta("amazon", "B0TESTE01", "Calça jeans Ariat", "x")
        pagina = mock.Mock(status_code=200, text='<html><title>x</title><span id="productTitle">ARIAT Calça jeans M7 Julian, '
                           'Tamanho 31</span><div id="merchant-info">Vendido por Loja XYZ</div></html>')
        with mock.patch.object(amazon, "_sessao") as s:
            s.return_value.get.return_value = pagina
            self.assertFalse(amazon.vendedor_confiavel(o, aceitar_global=True))
            self.assertFalse(amazon.vendedor_confiavel(o, aceitar_global=True))
            self.assertEqual(s.return_value.get.call_count, 1)
        self.assertEqual(o.titulo, "ARIAT Calça jeans M7 Julian, Tamanho 31")
        amazon._vendedor_recusado.pop(("B0TESTE01", True), None)


class BloqueioDoML(unittest.TestCase):
    def test_pagina_de_verificacao_para_a_rodada(self):
        from ofertas.sources import mercadolivre
        resp = mock.Mock(url="https://www.mercadolivre.com.br/gz/account-verification?go=x", text="")
        sess = mock.Mock()
        sess.get.return_value = resp
        with mock.patch.object(mercadolivre, "sessao", return_value=sess),                 mock.patch.object(mercadolivre, "tem_sessao", return_value=False),                 mock.patch.object(mercadolivre, "_categorias_da_rodada", return_value={"A": "a", "B": "b"}):
            with self.assertRaises(mercadolivre.BloqueioML):
                mercadolivre.buscar_ofertas()
        self.assertEqual(sess.get.call_count, 1)  # não insiste nas outras categorias

    def test_com_sessao_le_sempre_pelo_navegador_sem_tentar_requisicao(self):
        from ofertas.sources import mercadolivre
        sess = mock.Mock()
        achada = Oferta("mercadolivre", "m1", "Perfume X", "", preco=10)
        with mock.patch.object(mercadolivre, "sessao", return_value=sess), \
                mock.patch.object(mercadolivre, "tem_sessao", return_value=True), \
                mock.patch.object(mercadolivre, "_categorias_da_rodada", return_value={"A": "a"}), \
                mock.patch.object(mercadolivre, "_buscar_pelo_navegador", return_value=[achada]) as nav:
            self.assertEqual(mercadolivre.buscar_ofertas(), [achada])
            self.assertEqual(mercadolivre.buscar_ofertas(), [achada])
        sess.get.assert_not_called()  # requisição simples cai na verificação de tráfego suspeito e piora o bloqueio
        self.assertEqual(nav.call_count, 2)


class LeituraPeloNavegador(unittest.TestCase):
    """Amazon (503) e ML (tráfego suspeito) barram requisições simples, mas abrem no Chrome (2026-12-03)."""

    def test_navegacao_atropelada_tenta_de_novo(self):
        from ofertas import navegador
        page = mock.Mock()
        page.goto.side_effect = [Exception("Page.goto: net::ERR_ABORTED at https://x"), mock.Mock(status=200)]
        self.assertEqual(navegador.ir(page, "https://x", esperar="div.poly-card").status, 200)
        self.assertEqual(page.goto.call_count, 2)
        page.wait_for_selector.assert_called_once()

    def test_outro_erro_de_navegacao_nao_repete(self):
        from ofertas import navegador
        page = mock.Mock()
        page.goto.side_effect = Exception("Timeout 45000ms exceeded")
        with self.assertRaises(Exception):
            navegador.ir(page, "https://x")
        self.assertEqual(page.goto.call_count, 1)

    def test_seletor_que_nao_aparece_nao_derruba_a_leitura(self):
        from ofertas import navegador
        page = mock.Mock()
        page.goto.return_value = mock.Mock(status=200)
        page.wait_for_selector.side_effect = Exception("Timeout 10000ms")
        self.assertEqual(navegador.ir(page, "https://x", esperar="#productTitle").status, 200)

    def test_amazon_sem_chrome_volta_para_requisicao_simples(self):
        from ofertas import navegador
        from ofertas.sources import amazon
        leitor = amazon._Leitor()
        leitor._sem_navegador = False
        req = mock.Mock()
        req.get.return_value = mock.Mock(status_code=200, text="ok")
        nav = mock.Mock()
        nav.get.side_effect = navegador.NavegadorIndisponivel("sem Chrome")
        with mock.patch.object(navegador, "Navegador", return_value=nav), \
                mock.patch.object(amazon, "sessao", return_value=req):
            self.assertEqual(leitor.get("https://www.amazon.com.br/s", params={"k": "x"}).text, "ok")
            leitor.get("https://www.amazon.com.br/s", params={"k": "y"})
        self.assertEqual(nav.get.call_count, 1)  # não tenta o Chrome de novo a cada página
        self.assertEqual(req.get.call_count, 2)

    def test_amazon_usa_o_chrome_e_espera_os_resultados(self):
        from ofertas import navegador
        from ofertas.sources import amazon
        leitor = amazon._Leitor()
        leitor._sem_navegador = False
        nav = mock.Mock()
        nav.get.return_value = navegador.Resposta(200, "<html/>", "https://www.amazon.com.br/s?k=x")
        with mock.patch.object(navegador, "Navegador", return_value=nav):
            leitor.get(amazon.URL_BUSCA, params={"k": "x"}, esperar=amazon.SELETOR_BUSCA)
        nav.get.assert_called_once_with(amazon.URL_BUSCA, params={"k": "x"}, timeout=30, esperar=amazon.SELETOR_BUSCA)


class NichoCadaUmNoSeuCanal(unittest.TestCase):
    """Erros reais de 07/10/2026: ferramenta e EPI no Automotivo, lampião/encadernadora no Country, detergente em Perfumes."""

    def test_automotivo_nao_aceita_ferramenta_nem_epi_nem_pela_categoria_do_ml(self):
        from ofertas.nichos import relevante
        fora = ["Chave De Impacto 4.0ah Parafusadera Dobevi Cor Azul 850n.m", "Parafusadeira e Chave De Impacto 1/2'' Gdx 18v-285 Bosch",
                "Esmerilhadeira Angular Profissional 780w 115mm Com Politriz E Lixadeira", "Moto Esmeril 6 Pol 350w 9727 Bremen",
                "Kit Mascara Respirador 6200 Premium + 4 Filtros 2091 Uso Em Pintura Automotiva", "Abafador Eletrônico Earmor M30 Tiro Esportivo Proteção Auditiva",
                "Colete Refletivo Segurança Faixa Sinalizador Tipo Blusao Epi", "Vonder, Jogo De Soquetes E Ponteiras Com Encaixe De 1/4",
                "Máquina De Solda Inversora 200a Tig Mma", "Serra Circular Elétrica 185mm"]
        for t in fora:
            self.assertFalse(relevante(t, ["automotivo"]), t)
            for cat in ("MLB2239", "MLB2238", "MLB1747", "MLB3381"):  # categorias confiáveis do automotivo
                self.assertFalse(relevante(t, ["automotivo"], categoria=cat), (t, cat))
        for t in ["Compressor De Ar 7,3 Pés 50 Litros 2 Hp Mcv50 - Vonder", "Compressor De Ar Elétrico Portátil 220v 550w - Pró Euro",
                  "BLACK+DECKER Aspirador de Pó Portátil à Bateria 12V APB12000"]:
            self.assertFalse(relevante(t, ["automotivo"]), t)   # compressor de oficina é ferramenta; o de pneu (carro) continua
        for t in ["Lavadora de Alta Pressão Karcher 1800 PSI", "Mini Compressor de Ar Digital Portátil para Carro, Moto e Bicicleta",
                  "Macaco Hidraulico Jacare 2 Toneladas", "Cadeira para Auto 0 a 36kg 4 Road Burigotto", "Kit Ferramentas Automotivas Reparo",
                  "Alto Falante Triaxial Jbl 6 Polegadas", "Pneu Aro 18 Bridgestone 235/55r18"]:
            self.assertTrue(relevante(t, ["automotivo"]), t)

    def test_ferramentas_fica_com_ferramenta_e_epi_e_deixa_carro_e_lavadora(self):
        from ofertas.nichos import relevante
        for t in ["Kit Mascara Respirador 6200 Premium + 4 Filtros 2091 Uso Em Pintura Automotiva Obras", "Chave De Impacto Dobevi Sem Fio 2300 Nm",
                  "Furadeira Parafusadeira C/ 2 Baterias Kit Completo Eixo Flexível", "Moto Esmeril 6 Pol 350w 9727 Bremen",
                  "Colete Refletivo Segurança Faixa Sinalizador Tipo Blusao Epi"]:
            self.assertTrue(relevante(t, ["ferramentas"]), t)
        self.assertTrue(relevante("Abafador Eletrônico Earmor M30 Tiro Esportivo Proteção Auditiva", ["ferramentas"], categoria="MLB454904"))
        for t in ["Lavadora de Alta Pressão Kärcher K5 2100 PSI", "Lava Jato Portátil Lavadora 2 Baterias Lavar Carro",
                  "Compressor De Ar Digital Calibrador De Pneu Para Moto E Carro", "Par De Bucha Aço Do Eixo Traseiro Peugeot 206",
                  "Termômetro Infravermelho Digital Para Culinária E Industrial", "Bota Galocha Pvc Limpeza Faxina"]:
            self.assertFalse(relevante(t, ["ferramentas"]), t)
            self.assertFalse(relevante(t, ["ferramentas"], categoria="MLB454904"), t)
            self.assertFalse(relevante(t, ["ferramentas"], categoria="MLB269518"), t)

    def test_country_exige_estilo_e_produto_de_moda(self):
        from ofertas.nichos import relevante
        for t in ["Botina Masculina Chelsea Elegante Couro Legitimo Bico Fino", "Camisa Lampião Western Amarra 500/600 Velas Kit 12pçs",
                  "Berloque Chapéu Cowboy Banhado A Prata 925 Premium", "Encadernadora The Cinch We R - Furo Quadrado American Craft",
                  "Bota Botina Masculina Couro Trabalho Segurança Epi Bico Pvc", "Sapato Social Masculino Bico Fino Couro",
                  "Quadro Decorativo Country Fazenda", "Caneca Country Rodeio Porcelana"]:
            self.assertFalse(relevante(t, ["country"]), t)
        for t in ["Botas Femininas Texana Rodeio Country Cano Alto Bico Fino", "Boné Aba Curva Simprão Farm Preto Country",
                  "Camisa Western Masculina Xadrez Manga Longa", "Calça Jeans Wrangler Masculina Country", "Cinto Country Couro Fivela Rodeio",
                  "Chapéu Cowboy Aba Larga Masculino Palha"]:
            self.assertTrue(relevante(t, ["country"]), t)

    def test_perfumes_nao_aceita_produto_de_limpeza_com_fragrancia(self):
        from ofertas.nichos import relevante
        for t in ["Detergente Limpador para Extratoras Concentrado WAP Limpa e Extrai, com Fragrância e sem Espuma, 1 Litro",
                  "Amaciante Concentrado Com Fragrância Floral 2L", "Desinfetante Perfumado Lavanda 2L",
                  "Aromatizante de Ambiente Spray Fragrância Baunilha", "Desodorante Colônia Cebolinha Turma da Mônica Jequiti 25ml"]:
            self.assertFalse(relevante(t, ["perfumes"]), t)
            self.assertFalse(relevante(t, ["perfumes"], categoria="MLB6284"), t)
        for t in ["Perfume Árabe Qaed Al Fursan Lattafa Edp 90 Ml", "Natura Essencial Elixir Deo Parfum 100ml", "Granado Colônia Terrapeutics 230ml",
                  "Armani Beauty, Acqua di Giò Eau de Toilette, Perfume Masculino", "Body Splash Arabe C/4un 200ml Perfume Feminino"]:
            self.assertTrue(relevante(t, ["perfumes"]), t)

    def test_canal_com_dois_nichos_avalia_cada_nicho_por_si(self):
        from ofertas.nichos import relevante
        self.assertTrue(relevante("Perfume Árabe Lattafa 100ml", ["country", "perfumes"]))      # não precisa de "produto de moda"
        self.assertTrue(relevante("Camisa Country Masculina", ["country", "perfumes"]))
        self.assertFalse(relevante("Camisa Lampião Western Kit 12pçs", ["country", "perfumes"]))


class VariedadeEmSequencia(unittest.TestCase):
    CHAVES = ["Chave De Impacto 4.0ah Parafusadera Dobevi Cor Azul 850n.m", "Chave de Impacto Dobevi Sem Fio 2300 Nm, com 2 Baterias",
              "Parafusadeira Chave De Impacto A Bateria Lítio 21v Motor Brushless The Black Tools",
              "Chave De Impacto Parafusadeira Furadeira Bateria Recarregável Azul 2000mah", "Chave De Impacto 1/2 Pol Makita Dtw300z",
              "Parafusadeira e Chave De Impacto 1/2'' Gdx 18v-285 + 2 Baterias GBA 2ah Bosch"]

    def test_tipo_agrupa_variantes_e_separa_o_que_e_diferente(self):
        from ofertas.nichos import tipo_de
        tipos = {tipo_de(t, ["ferramentas"])[0] for t in self.CHAVES}
        self.assertEqual(tipos, {"furadeira"})                      # chave de impacto e parafusadeira são a mesma família de produto
        self.assertNotEqual(tipo_de("Alicate Universal 8 Polegadas", ["ferramentas"])[0], "furadeira")
        self.assertEqual(tipo_de("Kit Mascara Respirador 6200 Premium Filtros", ["ferramentas"])[0], "respirador")
        self.assertEqual(tipo_de("Nível Laser Verde 16 Linhas 2 Baterias Recarregável", ["ferramentas"])[0], "nivel")
        self.assertEqual(tipo_de("Perfume Árabe Lattafa Fakhar Platin 100ml", ["perfumes"]), ("lattafa", "arabe"))
        self.assertEqual(tipo_de("Perfume Qualquer Marca Nova Eau de Parfum 100ml", ["perfumes"])[1], "grife")   # família padrão

    def test_seis_chaves_de_impacto_nao_saem_em_sequencia(self):
        from ofertas.canais import Canal
        canal = Canal(id="f", nome="F", chat_id="-1", nichos=["ferramentas"])
        ofs = [oferta("mercadolivre", f"c{i}", t, 100 + i * 10, 400 + i * 10) for i, t in enumerate(self.CHAVES)]
        outros = [oferta("mercadolivre", "a", "Alicate Universal 8 Polegadas Isolado 1000v", 40, 90),
                  oferta("mercadolivre", "b", "Trena Laser Digital 40m Medidor de Distância", 90, 200),
                  oferta("mercadolivre", "c", "Maleta de Ferramentas Reforçada 16 Bolsos", 60, 130)]
        lote = pipeline.escolher(ofs + outros, 3, canal, [])
        titulos = [o.titulo for o in lote]
        self.assertEqual(sum(t in self.CHAVES for t in titulos), 1)   # no máximo UMA chave de impacto no lote
        self.assertEqual(len(lote), 3)

    def test_historico_do_canal_tambem_bloqueia(self):
        import time
        from ofertas.canais import Canal
        canal = Canal(id="f", nome="F", chat_id="-1", nichos=["ferramentas"])
        agora = time.time()
        hist = [("furadeira", "eletricas", agora - 600)]        # acabou de sair uma chave de impacto
        ofs = [oferta("mercadolivre", "c0", self.CHAVES[0], 100, 400), oferta("mercadolivre", "a", "Alicate Universal 8 Polegadas", 40, 90)]
        self.assertEqual([o.titulo for o in pipeline.escolher(ofs, 2, canal, hist)], ["Alicate Universal 8 Polegadas"])
        antigo = [("furadeira", "eletricas", agora - 5 * 3600)]  # saiu há 5h (> janela de 3h) e não bate o limite do dia: pode de novo
        self.assertEqual(len(pipeline.escolher(ofs, 2, canal, antigo)), 2)

    def test_limite_por_tipo_no_dia_e_familia(self):
        import time
        from ofertas.canais import Canal
        canal = Canal(id="f", nome="F", chat_id="-1", nichos=["ferramentas"])
        agora = time.time()
        # parafusadeira/impacto é o carro-chefe: até 12 no dia (os outros tipos seguem com 4)
        doze_hoje = [("furadeira", "eletricas", agora - 20 * 3600 + i) for i in range(12)]
        self.assertEqual(pipeline.escolher([oferta("mercadolivre", "c0", self.CHAVES[0], 100, 400)], 1, canal, doze_hoje), [])
        quatro_serras = [("serra", "eletricas", agora - 20 * 3600 + i) for i in range(4)]
        serra = oferta("mercadolivre", "s", "Serra Circular 7 1/4 1400w Bosch", 300, 600)
        self.assertEqual(pipeline.escolher([serra], 1, canal, quatro_serras), [])
        duas_eletricas = [("serra", "eletricas", agora - 1200), ("solda", "eletricas", agora - 900),
                          ("plaina", "eletricas", agora - 600)]
        esmeril = oferta("mercadolivre", "e", "Esmerilhadeira Angular 115mm 850w Makita", 200, 400)
        manual = oferta("mercadolivre", "m", "Jogo de Chaves Allen Torx 9 Peças Aço", 20, 50)
        self.assertEqual([o.id_produto for o in pipeline.escolher([esmeril, manual], 2, canal, duas_eletricas)], ["m"])  # 4ª elétrica seguida espera

    def test_ar_condicionado_nao_trava_por_variedade(self):
        import time
        from ofertas.canais import Canal
        from ofertas.nichos import parametros_diversidade
        self.assertIsNone(parametros_diversidade(["arcondicionado"]))
        canal = Canal(id="ar", nome="Ar", chat_id="-1", nichos=["arcondicionado"])
        ofs = [oferta("mercadolivre", "ar0", "Ar Condicionado Split Inverter 9000 Btus Gree Eco Garden", 1500, 2500),
               oferta("mercadolivre", "ar1", "Ar Condicionado Portátil 12000 Btus Springer Midea Quente Frio", 2900, 4200),
               oferta("mercadolivre", "ar2", "Ar Condicionado Janela Mecânico 7500 Btus Consul", 4400, 6000)]
        self.assertEqual(len(pipeline.escolher(ofs, 3, canal, [("ar condicionado", "x", time.time())] * 6)), 3)

    def test_ciclo_completo_intercala_os_tipos_e_guarda_o_resto(self):
        import asyncio
        import json
        import sqlite3
        canal = Canal_ = None
        from ofertas.canais import Canal
        canal = Canal(id="ferr", nome="Ferr", chat_id="-1", nichos=["ferramentas"])
        outros = ["Alicate Universal 8 Polegadas Isolado 1000v", "Trena Laser Digital 40m Medidor de Distância", "Maleta de Ferramentas Reforçada 16 Bolsos",
                  "Jogo de Chaves Allen Torx 9 Peças Aço", "Nível de Bolha Alumínio 40cm Profissional"]
        brutas = [Oferta("mercadolivre", f"c{i}", t, "", url_produto="https://ml/x", preco=100 + i * 10, preco_original=400 + i * 10, loja_confiavel=True)
                  for i, t in enumerate(self.CHAVES)]
        brutas += [Oferta("mercadolivre", f"o{i}", t, "", url_produto="https://ml/y", preco=30 + i * 7, preco_original=70 + i * 15, loja_confiavel=True)
                   for i, t in enumerate(outros)]

        def gerar(grupos):
            for etiqueta, ofs in grupos.items():
                for o in ofs:
                    o.url_afiliado = f"https://meli.la/{o.id_produto}"

        bot = FakeBot()
        banco = pathlib.Path(tempfile.mkdtemp()) / "v.db"
        with mock.patch.object(config, "canais", [canal]), mock.patch.object(config, "ml_etiqueta", "padrao"), \
             mock.patch.object(pipeline.db, "_DB", banco), mock.patch.object(config, "horario_ativo", ""), \
             mock.patch.object(config, "desconto_minimo", 25), mock.patch.object(config, "max_posts_por_ciclo", 0), \
             mock.patch.object(config, "espacamento_segundos", 0), mock.patch.object(pipeline, "coletar", return_value=brutas), \
             mock.patch.object(pipeline.mercadolivre, "gerar_links_por_etiqueta", side_effect=gerar), \
             mock.patch.object(pipeline.asyncio, "sleep", new=mock.AsyncMock()), mock.patch.object(pipeline, "avisar_dono", new=mock.AsyncMock()):
            n = asyncio.run(pipeline.executar_ciclo(bot))
        textos = " ".join(txt for _, txt in bot.enviados)
        self.assertEqual(n, len(bot.enviados))
        # espaço de 4 posts entre dois do mesmo tipo: com 5 outros tipos para intercalar, saem 2 das 6 chaves de impacto
        self.assertEqual(sum(1 for t in self.CHAVES if t[:30] in textos), 2)
        self.assertEqual(sum(1 for t in outros if t[:30] in textos), 5)           # os 5 outros tipos saíram todos
        detalhe = json.loads(sqlite3.connect(banco).execute("select detalhe from ciclos").fetchone()[0])
        self.assertEqual(detalhe["ferr"]["descartes"].get("muito_parecido_em_sequencia"), 4)   # as outras 4 esperam a vez


class LiderNaoPassaPelaChecagemDaAmazon(unittest.TestCase):
    def test_oferta_lider_da_shopee_e_do_ml_e_postada_no_canal_que_aceita_lider(self):
        """Erro real de 2026-12-03: a oferta MercadoLíder/Loja Indicada passava no filtro do canal com
        aceitar_lider, mas antes de postar caía na checagem de vendedor da Amazon (que abria a página da
        Shopee como se fosse da Amazon) e era sempre recusada."""
        import asyncio
        from ofertas.canais import Canal
        canal = Canal(id="auto", nome="Auto", chat_id="-1", nichos=["automotivo"], aceitar_lider=True)
        brutas = [Oferta("shopee", "s1", "Aspirador Automotivo Portátil 120W Carro", "https://s.shopee.com.br/x",
                         preco=50, preco_original=100, loja_confiavel=False, vendedor_lider=True),
                  Oferta("mercadolivre", "m1", "Central Multimídia 7 polegadas carro", "", url_produto="https://ml/m1",
                         preco=50, preco_original=100, loja_confiavel=False, vendedor_lider=True)]

        def gerar(grupos):
            for ofs in grupos.values():
                for o in ofs:
                    o.url_afiliado = f"https://meli.la/{o.id_produto}"

        bot = FakeBot()
        with mock.patch.object(config, "canais", [canal]), mock.patch.object(config, "ml_etiqueta", "padrao"),              mock.patch.object(pipeline.db, "_DB", pathlib.Path(tempfile.mkdtemp()) / "l.db"),              mock.patch.object(config, "horario_ativo", ""), mock.patch.object(config, "desconto_minimo", 25),              mock.patch.object(config, "exigir_loja_oficial", True), mock.patch.object(config, "lojas_confiaveis", "oficial"),              mock.patch.object(config, "max_posts_por_ciclo", 3), mock.patch.object(config, "espacamento_segundos", 0),              mock.patch.object(pipeline, "coletar", return_value=brutas),              mock.patch.object(pipeline.mercadolivre, "gerar_links_por_etiqueta", side_effect=gerar),              mock.patch.object(pipeline.asyncio, "sleep", new=mock.AsyncMock()),              mock.patch.object(pipeline.amazon, "vendedor_confiavel", return_value=False) as checagem,              mock.patch.object(pipeline, "avisar_dono", new=mock.AsyncMock()):
            asyncio.run(pipeline.executar_ciclo(bot))
        textos = " ".join(t for _, t in bot.enviados)
        self.assertIn("Aspirador Automotivo", textos)
        self.assertIn("Central Multimídia", textos)
        checagem.assert_not_called()


class FotoDoWhatsApp(unittest.TestCase):
    """Erro real de 2026-12-03: a Evolution (no Docker) não conseguia baixar a foto da Amazon (DNS só IPv6) e o post
    inteiro dava erro 500. Agora o bot baixa a foto e entrega em base64; se não conseguir, manda o link como antes."""

    def _enviar(self, resposta_foto):
        from ofertas import whatsapp
        o = Oferta("amazon", "B0X", "Shampoo Automotivo 5L", "https://amzn.to/x", preco=30, preco_original=50,
                   imagem="https://m.media-amazon.com/images/I/x.jpg")
        chamadas = []
        with mock.patch.object(whatsapp, "ler", return_value={"base_url": "http://evo", "instance": "i", "apikey": "k"}),              mock.patch.object(whatsapp.requests, "get", **resposta_foto),              mock.patch.object(whatsapp, "_chamar", side_effect=lambda m, rota, **corpo: chamadas.append(corpo)):
            whatsapp.postar_oferta(o, "123@g.us", "chamada")
        return chamadas[0]

    def test_foto_vai_em_base64(self):
        foto = mock.Mock(status_code=200, content=bytes([0xFF, 0xD8]) + b"jpeg", headers={"Content-Type": "image/jpeg"})
        corpo = self._enviar({"return_value": foto})
        self.assertEqual(corpo["media"], "/9hqcGVn")
        self.assertEqual(corpo["mimetype"], "image/jpeg")
        self.assertEqual(corpo["fileName"], "oferta.jpeg")

    def test_sem_conseguir_baixar_manda_o_link(self):
        import requests
        corpo = self._enviar({"side_effect": requests.ConnectionError("sem rede")})
        self.assertEqual(corpo["media"], "https://m.media-amazon.com/images/I/x.jpg")
        self.assertNotIn("mimetype", corpo)


if __name__ == "__main__":
    unittest.main()


class EstiloChamada(unittest.TestCase):
    """Estilo "chamada" (grupos de achadinhos): frase em CAIXA ALTA, nome curto, preço redondo, cupom e link."""

    def test_produto_que_vem_primeiro_no_titulo_decide_a_chamada(self):
        from ofertas import chamadas
        polimento = next(v for k, v in chamadas.AUTOMOTIVO if "politriz" in k)
        frase = chamadas.escolher("Politriz Roto Orbital Sem Fio Brushless 2 Baterias 48v", "ml:1", 240.0)
        self.assertIn(frase, polimento)  # politriz, não bateria
        remendo = next(v for k, v in chamadas.AUTOMOTIVO if "remendo" in k)
        self.assertIn(chamadas.escolher("Refil Para Pneu Remendo Macarrão Caixa-60", "ml:2", 22.0),
                      [f.format(conto="").upper() for f in remendo])  # "pneu" é fraco: remendo ganha

    def test_sem_grupo_usa_frase_generica_e_conto_so_em_produto_barato(self):
        from ofertas import chamadas
        frases = {chamadas.escolher("Kit Brinde Surpresa Xyz", f"ml:{i}", 900.0) for i in range(40)}
        self.assertFalse(any("CONTO" in f for f in frases))
        baratas = {chamadas.escolher("Kit Brinde Surpresa Xyz", f"ml:{i}", 69.9) for i in range(60)}
        self.assertIn("MENOS DE 75 CONTO NISSO AQUI?", baratas)  # mostra R$ 70: "menos de 70" seria mentira

    def test_mesmo_produto_sempre_recebe_a_mesma_frase_e_produtos_variam(self):
        from ofertas import chamadas
        titulo = "Shampoo Automotivo Com Carnaúba Concentrado 5 L"
        self.assertEqual(chamadas.escolher(titulo, "ml:MLB1", 30), chamadas.escolher(titulo, "ml:MLB1", 30))
        self.assertGreater(len({chamadas.escolher(titulo, f"ml:MLB{i}", 30) for i in range(100, 140)}), 4)

    def test_correcoes_do_dono_nos_posts_de_08_12(self):
        from ofertas import chamadas
        from ofertas.nichos import relevante
        n = ["automotivo", "moto"]
        for titulo in ["Pneu 3.00-8 3.25-8 Carriola Carrinho Carga C/ Câmara De Ar A2",
                       "Bico Desentupidor de Tubulação 7 Jatos para Lavadora de Alta Pressão",
                       "Aditivo Combustível Eolys Powerflex 1l Citroën Lbrw005860",
                       "Pedal De Apoio Estribo Biz 125 Anos 2006 A 2012 Ferro Maciço Preto",
                       "Kit 4 Cabo Rca 1 Metro 1m Blindado Prime 5mm Dupla Blindagem",
                       "Bloqueador Trava Suspensão Dianteira Motocross Importadas",
                       "Par Pedaleira Traseira Honda Cg 160 Titan Fan Start 2016-24",
                       "Kit 4 Bicos Ventil Pneu Bmw 320i X5 328i 130i X6 X1 Série M"]:
            self.assertFalse(relevante(titulo, n, categoria="MLB1747"), titulo)
        for titulo in ["Kit 2 Capacete Escamoteável V-pro Jet Factor Promoção Oferta",
                       "Capa de Chuva PVC Impermeável Moto Conjunto Completo Motoqueiro",
                       "Suporte Veicular Carro Para Celular 360 ° Giratório Universal"]:
            self.assertTrue(relevante(titulo, n), titulo)
        self.assertIn("VIDRO", chamadas.escolher("Prizm 500ml Vonixx - Restaurador de Vidros", "x", 28, None, n)
                      + chamadas.escolher("Prizm 500ml Vonixx - Restaurador de Vidros", "y", 28, None, n))

    def test_frases_com_condicao_so_saem_quando_o_titulo_combina(self):
        from ofertas import chamadas
        nichos = ["automotivo", "moto"]

        def frases(titulo):
            return {chamadas.escolher(titulo, f"ml:MLB{i}", 300, None, nichos) for i in range(300)}
        par = frases("Kit 2 Pneus 185/60 R15 Crosswind HP010 84H")
        self.assertTrue(any("ARO 15" in f for f in par))                       # {aro} vem do título
        self.assertTrue(any("PAR" in f for f in par))
        self.assertFalse(any("TODOS DE UMA VEZ" in f or "OS 4" in f for f in par))  # frase de jogo de 4, não de par
        sem_aro = frases("Pneu Barum Bravuris 5HM")
        self.assertFalse(any("ARO" in f or "PAR" in f.split() for f in sem_aro))
        self.assertFalse(any("DUPLA" in f or "KIT" in f for f in frases("Shampoo Automotivo V-mol Vonixx 1,5l")))
        self.assertTrue(any("DUPLA" in f for f in frases("Kit Shampoo V-floc 1,5L + Tira Barro V-mol")))
        for f in par | sem_aro:                                                    # o marcador nunca aparece no post
            self.assertNotRegex(f, r"^(PAR|JOGO4|KIT|DUPLA):|\{")

    def test_cada_canal_usa_o_banco_do_seu_nicho(self):
        from ofertas import chamadas
        # "bota" no Country é frase de rodeio; no Ferramentas, de EPI
        country = next(v for k, v in chamadas.COUNTRY if "texana" in k)
        epi = next(v for k, v in chamadas.FERRAMENTAS if "abafador" in k)
        self.assertIn(chamadas.escolher("Bota Texana Masculina Couro", "ml:1", 400, nichos=["country"]), country)
        self.assertIn(chamadas.escolher("Bota De Segurança Bico Pvc", "ml:1", 150, nichos=["ferramentas"]), epi)
        # jeans é o carro-chefe do Country
        jeans = next(v for k, v in chamadas.COUNTRY if "jeans" in k)
        self.assertIn(chamadas.escolher("Calça Jeans Masculina Ariat M4", "amazon:B1", 500, nichos=["country"]), jeans)
        # a Amazon traduz "Boot Cut" como "Bota": com tamanho 32W x 36L, é calça
        self.assertIn(chamadas.escolher("ARIAT Bota masculina M2 Relaxed Cole Boot Cut, Tamanho 32W x 36L", "amazon:B2",
                                        500, nichos=["country"]), jeans)
        # perfume árabe ganha do grupo genérico "perfume"
        arabe = next(v for k, v in chamadas.PERFUMES if "lattafa" in k)
        self.assertIn(chamadas.escolher("Perfume Lattafa Khamrah Edp 100ml", "ml:2", 300, nichos=["perfumes"]), arabe)

    def test_frase_generica_nunca_fala_de_carro_fora_do_automotivo(self):
        from ofertas import chamadas
        for nicho in ("perfumes", "country", "ferramentas", "arcondicionado"):
            frases = {chamadas.escolher("Kit Brinde Surpresa Xyz", f"x:{i}", 60, 20, nichos=[nicho]) for i in range(80)}
            self.assertFalse(any("CARRO" in f for f in frases), nicho)
        for f in chamadas.GENERICAS:
            self.assertNotIn("CARRO", f.upper())

    def test_nome_curto(self):
        from ofertas.chamadas import nome_curto
        self.assertEqual(nome_curto("Aditivo Radiador Pronto Uso Rosa 5l Paraflu Para Carros Motos E Caminhões"),
                         "Aditivo Radiador Pronto Uso Rosa 5l")
        self.assertEqual(nome_curto("Politriz Angular Vel. Variável Automotiva 7 Polegadas 1300w"),
                         "Politriz Angular Vel. Variável Automotiva")  # sem o "7" solto
        self.assertEqual(nome_curto("Alumax Limpa Alumínio + Removex Chassi 1,5l Vintex Vonixx"), "Alumax Limpa Alumínio")
        self.assertEqual(nome_curto("Scanner Obd2 (Bluetooth) Elm327"), "Scanner Obd2 Elm327")

    def _post(self, **kw):
        from ofertas.formatter import montar_caption
        o = Oferta("mercadolivre", "MLB9", "Aditivo Radiador Pronto Uso Rosa 5l Paraflu", "https://meli.la/abc", **kw)
        with mock.patch.object(config, "aviso_amazon", ""):
            return montar_caption(o, "chamada")

    def test_formato_do_post(self):
        c = self._post(preco=20.9, preco_original=34.9, cupom="OFERTAS35")
        linhas = c.split("\n")
        self.assertTrue(linhas[0].isupper())
        self.assertEqual(linhas[2], "Aditivo Radiador Pronto Uso Rosa 5l")
        self.assertIn("de R$ 34 por R$ 21", c)  # "por" pra cima e "de" pra baixo: nunca exagera a oferta
        self.assertIn("🎟️ Use o Cupom: <b>OFERTAS35</b>", c)
        self.assertEqual(linhas[-1], "https://meli.la/abc")

    def test_desconto_que_some_no_arredondamento_mostra_so_o_por(self):
        c = self._post(preco=32.9, preco_original=33.4)
        self.assertIn("por R$ 33", c)
        self.assertNotIn("de R$", c)

    def test_estilo_do_canal_vence_o_do_config(self):
        from ofertas.canais import _de_dict
        from ofertas.formatter import montar_caption
        canal = _de_dict({"nome": "Auto", "chat_id": "-1", "estilo_post": "Chamada"})
        self.assertEqual(canal.estilo_post, "chamada")
        self.assertEqual(_de_dict({"nome": "Auto", "chat_id": "-1"}).estilo_post, "")
        o = Oferta("mercadolivre", "MLB9", "Shampoo Automotivo 5L", "https://meli.la/x", preco=30, preco_original=50)
        with mock.patch.object(config, "estilo_post", "simples"):
            self.assertIn("de R$ 50 por R$ 30", montar_caption(o, canal.estilo_post))
            self.assertNotIn("de R$ 50 por R$ 30", montar_caption(o, ""))


class IdDoProdutoML(unittest.TestCase):
    def test_produto_up_nao_herda_o_id_da_campanha_de_ofertas(self):
        """Erro real de 2026-12-03: todo card /up/MLBU... saía com o id da campanha (deal:MLB1599405) e o
        bot ficava com 1 só deles por rodada."""
        from bs4 import BeautifulSoup
        from ofertas.sources import mercadolivre
        card = ('<div class="poly-card"><a class="poly-component__title" href="https://www.mercadolivre.com.br/'
                '{slug}?pdp_filters=deal%3AMLB1599405-1#polycard_client=offers">{t}</a></div>')
        html = (card.format(slug="kit-toalha/up/MLBU3237966849", t="Kit Toalha")
                + card.format(slug="glazy-anti-fog/up/MLBU3945289518", t="Glazy")
                + card.format(slug="politriz/p/MLB68596101", t="Politriz"))
        ids = [mercadolivre._parse_card(c).id_produto for c in BeautifulSoup(html, "lxml").select("div.poly-card")]
        self.assertEqual(ids, ["MLBU3237966849", "MLBU3945289518", "MLB68596101"])


class GrupoConcorrente(unittest.TestCase):
    """Leitura dos posts de um grupo concorrente (pelo número do bot no WhatsApp) e comparação com o nosso canal."""

    def test_le_o_post_no_formato_dos_grupos_de_achadinhos(self):
        from ofertas.concorrente import analisar
        p = analisar("CAPACETE FW3 GTX COM ÓCULOS INTERNO PRA RODAR SEGURO\n\nCapacete Moto GTX Star - FW3\n\n"
                     "de R$ 808 por R$ 508 no pix\n🎟 Use o Cupom: *M4MELI*\n\nhttps://meli.la/2BACGWs")
        self.assertEqual((p["nome"], p["preco"], p["de"], p["pix"], p["cupons"], p["loja"]),
                         ("Capacete Moto GTX Star - FW3", 508.0, 808.0, True, ["M4MELI"], "mercadolivre"))
        c = analisar("Cupom Shopee !\n\nR$ 5 OFF em R$ 25\n🎟️ Cupom: *H0R4D0CUP0M5*\n\nResgate aqui:\nhttps://s.shopee.com.br/5V")
        self.assertTrue(c["so_cupom"])
        self.assertEqual(c["cupons"], ["H0R4D0CUP0M5"])  # "Cupom Shopee" e "Resgate aqui" não são código
        s = analisar("Mini Aspirador De Pó Portátil 3 em 1\n\nde R$ 59 por R$ 29\n\nhttps://meli.la/2g6TMSh")
        self.assertEqual((s["chamada"], s["nome"], s["preco"]), ("", "Mini Aspirador De Pó Portátil 3 em 1", 29.0))

    def test_mesmo_produto_exige_nome_parecido_de_verdade(self):
        from ofertas.concorrente import _mesmo_produto
        self.assertTrue(_mesmo_produto("Módulo Amplificador Taramps DS 800X4 800W RMS",
                                       "Módulo Amplificador Taramps DS 800X4 800W RMS para Som Automotivo de 4 Canais"))
        self.assertFalse(_mesmo_produto("Som Automotivo Bluetooth Pioneer", "Som Automotivo Pioneer Mvh X3000BT Com USB"))

    def test_coleta_guarda_so_posts_e_nao_guarda_o_numero(self):
        import pathlib
        import sqlite3
        import tempfile
        from ofertas import concorrente, db
        resp = {"messages": {"pages": 1, "records": [
            {"key": {"id": "A1", "remoteJid": "g@g.us", "participant": "5511999990000@s.whatsapp.net"},
             "messageTimestamp": 1765100000,
             "message": {"imageMessage": {"caption": "FRASE\n\nProduto X\n\npor R$ 10\n\nhttps://meli.la/x"}}},
            {"key": {"id": "A2", "remoteJid": "g@g.us", "participant": "5511999990000@s.whatsapp.net"},
             "messageTimestamp": 1765100100, "message": {"conversation": "bom dia pessoal"}}]}}
        banco = pathlib.Path(tempfile.mkdtemp()) / "c.db"
        with mock.patch.object(db, "_DB", banco), \
             mock.patch.object(concorrente, "ler", return_value=[{"nome": "X", "grupo": "g@g.us", "canal": "c"}]), \
             mock.patch.object(concorrente.whatsapp, "configurado", return_value=True), \
             mock.patch.object(concorrente.whatsapp, "ler", return_value={"instance": "i"}), \
             mock.patch.object(concorrente.whatsapp, "_chamar", return_value=resp):
            self.assertEqual(concorrente.coletar(), 1)   # "bom dia" não é post
            self.assertEqual(concorrente.coletar(), 0)   # a mesma mensagem não entra duas vezes
            linhas = sqlite3.connect(banco).execute("select remetente, texto from concorrente_posts").fetchall()
        self.assertEqual(len(linhas), 1)
        self.assertNotIn("5511", linhas[0][0])           # só um código curto, nunca o número

    def test_grupo_misto_compara_so_o_que_e_do_nicho(self):
        import datetime as dt
        from ofertas.concorrente import _secao
        post = "FRASE\n\n{}\n\npor R$ {}\n\nhttps://meli.la/x"
        linhas = [("2026-12-07T10:00:00", "a", post.format("Ar Condicionado Split Inverter 12000 Btus Frio", 1900)),
                  ("2026-12-07T10:10:00", "a", post.format("Air Fryer Mondial 4L Preta", 299)),
                  ("2026-12-07T10:20:00", "a", post.format("Smart TV 50 Polegadas 4K", 1999))]
        g = {"nome": "Misto", "grupo": "g@g.us", "canal": "ar-condicionado", "so_do_nicho": True}
        txt = _secao(g, dt.date(2026, 12, 7), linhas, ["arcondicionado"], [], [])
        self.assertIn("1 de 3 ofertas são do nicho", txt)
        self.assertIn("Posts: eles 1 ofertas", txt)
        self.assertNotIn("filtro barraria", txt)


class CorrecaoAutomatica(unittest.TestCase):
    """Todo dia o bot aprende buscas e frases com o que os concorrentes postaram (sem repostar nada)."""

    def _aprender(self, posts, canal_nichos=("automotivo", "moto")):
        import datetime as dt
        import pathlib
        import sqlite3
        import tempfile
        from ofertas import aprendizado, concorrente, db
        pasta = pathlib.Path(tempfile.mkdtemp())
        banco = pasta / "a.db"
        c = sqlite3.connect(banco)
        c.execute("CREATE TABLE concorrente_posts (id TEXT PRIMARY KEY, grupo TEXT, ts TEXT, remetente TEXT, texto TEXT)")
        for i, t in enumerate(posts):
            c.execute("INSERT INTO concorrente_posts VALUES (?,?,?,?,?)", (str(i), "g@g.us", "2026-12-08T10:00:00", "", t))
        c.commit()
        c.close()
        canal = mock.Mock(id="automotivo", nichos=list(canal_nichos))
        with mock.patch.object(db, "_DB", banco), mock.patch.object(aprendizado, "ARQ", pasta / "aprendido.json"), \
             mock.patch.object(concorrente, "ler", return_value=[{"nome": "X", "grupo": "g@g.us", "canal": "automotivo"}]), \
             mock.patch.object(config, "canais", [canal]):
            mudou = aprendizado.aprender(dt.date(2026, 12, 8))
            dados = aprendizado.ler()
            from ofertas.nichos import expandir
            from ofertas import chamadas
            ml = expandir(["automotivo"])["ml_buscas"]
            frase = chamadas.escolher("Amplificador Taramps TS 400", "MLB1", 300, 10, ["automotivo"])
        return mudou, dados, ml, frase

    def test_produto_sem_busca_vira_busca_e_frase_entra_no_tipo_certo(self):
        posts = ["PRA USAR NO PROJETÃO DE SOM 😎\n\nCorneta Automotiva Bravox Sinfonia\n\npor R$ 151\n\nhttps://meli.la/x"]
        mudou, dados, ml, _ = self._aprender(posts)
        self.assertIn(("automotivo", "ml_buscas", "corneta automotiva bravox sinfonia"), mudou["buscas"])
        self.assertIn("corneta automotiva bravox sinfonia", ml)           # já entra nas buscas do nicho
        self.assertEqual(mudou["frases"], [("alto-falante", "PRA USAR NO PROJETÃO DE SOM 😎")])

    def test_frase_aprendida_sai_em_produto_do_mesmo_tipo(self):
        from ofertas import aprendizado
        posts = [f"FRASE NOVA NUMERO {x} DO SOM\n\nTweeter Bom\n\npor R$ 50\n\nhttps://meli.la/x" for x in "ABCDE"]
        frases_validas = ["CHEGA DE PASSAR VERGONHA COM O SOM DE FÁBRICA"]
        with mock.patch.object(aprendizado, "frases", return_value=frases_validas * 200):
            from ofertas import chamadas
            saiu = {chamadas.escolher("Amplificador Taramps TS 400", f"MLB{i}", 300, 10, ["automotivo"]) for i in range(60)}
        self.assertIn("CHEGA DE PASSAR VERGONHA COM O SOM DE FÁBRICA", saiu)

    def test_o_que_nao_e_aprendido(self):
        posts = [
            # já coberto por busca nossa ("kit vonixx")
            "QUERO VER SEU CARRO BRILHANDO\n\nKit Shampoo V-Floc Cera Vonixx\n\npor R$ 92\n\nhttps://meli.la/x",
            # o nosso filtro barra (peça de um modelo só; ferramenta no grupo de carro)
            "FAROL NOVO\n\nPar De Farol Principal Vectra 2000 2001\n\npor R$ 432\n\nhttps://meli.la/x",
            "SÓ QUEM TEM SABE\n\nParafusadeira À Bateria Com Kit 134 Peças\n\npor R$ 220\n\nhttps://meli.la/x",
            # frase presa ao produto deles (marca) e frase que fala do preço deles
            "NÃO EXISTE UM MUNDO ONDE PIONEER NÃO SEJA REFERÊNCIA!!!\n\nRadio Bluetooth USB Pioneer MP3\n\npor R$ 304\n\nhttps://meli.la/x",
            "ANTES TAVA POR QUASE MILÃO! 😳\n\nKit 2 Pneus 175 65 R14 Venom\n\npor R$ 435\n\nhttps://meli.la/x",
        ]
        mudou, _, _, _ = self._aprender(posts)
        buscas = [q for _, _, q in mudou["buscas"]]
        self.assertFalse(any("vonixx" in q or "vectra" in q or "parafusadeira" in q for q in buscas), buscas)
        self.assertEqual(mudou["frases"], [])

    def test_busca_que_eles_pararam_de_usar_expira(self):
        import datetime as dt
        from ofertas import aprendizado
        d = {"buscas": {"automotivo": {"ml_buscas": [{"q": "velha", "visto": "2026-11-01", "desde": "2026-11-01"},
                                                     {"q": "nova", "visto": "2026-12-07", "desde": "2026-12-07"}]}},
             "frases": {}}
        self.assertEqual(aprendizado._expirar(d, dt.date(2026, 12, 8)), 1)
        self.assertEqual([b["q"] for b in d["buscas"]["automotivo"]["ml_buscas"]], ["nova"])


class CuponsDosConcorrentes(unittest.TestCase):
    """Os cupons que os grupos acompanhados divulgam são lidos sozinhos, com as condições."""

    def test_le_codigo_e_condicoes_nos_formatos_dos_grupos(self):
        from ofertas.concorrente import cupons_do_post
        a = cupons_do_post("NOVOS CUPONS NO ML\n\n🎁 use o cupom *OFFPRATECHCASA*\n10% OFF no site em compras a partir de "
                           "R$199, limitado a R$150\n\n🎁 use o cupom *OFERTAS*\n- 8% OFF no site em compras a partir de "
                           "R$199, limitado a R$100\n\native aqui: https://meli.la/2NsZ61k")
        self.assertEqual([(c["codigo"], c["pct"], c["minimo"], c["maximo"]) for c in a],
                         [("OFFPRATECHCASA", 10, 199, 150), ("OFERTAS", 8, 199, 100)])
        self.assertEqual(a[0]["loja"], "mercadolivre")
        b = cupons_do_post("🚨 CUPONS LIBERADOS!! MERCADO LIVRE\n\n🎟️ CUPOMPARAVOCE\n30% OFF acima de R$1, máx R$500\n"
                           "Na lista: https://meli.la/22Az2wD")
        self.assertEqual((b[0]["codigo"], b[0]["pct"], b[0]["selecionados"]), ("CUPOMPARAVOCE", 30, True))
        c = cupons_do_post("Cupom Shopee !\n\nR$ 20 OFF em R$ 60\n🎟️ Cupom: *3U4M0MU1T0*\n\nhttps://s.shopee.com.br/9zz")
        self.assertEqual((c[0]["codigo"], c[0]["valor"], c[0]["minimo"], c[0]["loja"]), ("3U4M0MU1T0", 20, 60, "shopee"))

    def test_frase_em_caixa_alta_nao_e_cupom_e_cupom_de_oferta_e_do_produto(self):
        from ofertas.concorrente import cupons_do_post
        self.assertEqual(cupons_do_post("CUPOM ATIVO E PREÇO LÁ EMBAIXO\n\nCaixa Trio\n\npor R$ 447\n\nhttps://meli.la/x"), [])
        d = cupons_do_post("FRASE\n\nToalha\n\nde R$ 19 por R$ 18\n🎟 Use o Cupom: *MUITOBARATO*\n\nhttps://meli.la/x")
        self.assertEqual((d[0]["codigo"], d[0]["produto"]), ("MUITOBARATO", True))

    def test_aviso_na_hora_so_dos_cupons_novos(self):
        from ofertas import concorrente
        lista = [{"codigo": "A1B2", "produto": False, "vezes": 1, "loja": "mercadolivre"},
                 {"codigo": "SOPRODUTO", "produto": True, "vezes": 1, "loja": "mercadolivre"},
                 {"codigo": "GARAGEMPRO", "produto": True, "vezes": 5, "loja": "mercadolivre"}]
        vistos = set()
        with mock.patch.object(concorrente, "cupons_do_dia", return_value=lista):
            self.assertEqual([c["codigo"] for c in concorrente.cupons_novos(vistos)], ["A1B2", "GARAGEMPRO"])
            self.assertEqual(concorrente.cupons_novos(vistos), [])


class AnaliseSemanal(unittest.TestCase):
    """A análise semanal do Claude só vale se os testes passarem; senão tudo é desfeito."""

    def _rodar(self, testes_ok: bool, mudou: bool = True, sujo_antes: bool = False):
        from ofertas import analise_semanal as a
        chamadas_git = []
        estados = iter([" M x" if sujo_antes else "", " M ofertas/nichos.py" if mudou else ""])

        def git(*args, check=False):
            chamadas_git.append(args)
            out = ""
            if args[:1] == ("status",):
                out = next(estados, "")
            return mock.Mock(returncode=0, stdout=out, stderr="")

        claude = mock.Mock(returncode=0, stdout="📊 Análise semanal dos concorrentes\nmudei X", stderr="")
        with mock.patch.object(a, "_git", side_effect=git), \
             mock.patch.object(a.shutil, "which", return_value="claude"), \
             mock.patch.object(a.subprocess, "run", return_value=claude) as run, \
             mock.patch.object(a, "_nao_rastreados", return_value=set()), \
             mock.patch.object(a, "_testes", return_value=(testes_ok, "saida")), \
             mock.patch.object(a, "_reiniciar_bot") as reiniciar, \
             mock.patch.object(a, "_avisar") as avisar:
            cod = a.executar(__import__("datetime").date(2026, 12, 13))
        return cod, chamadas_git, reiniciar, avisar, run

    def test_testes_falhando_desfaz_e_nao_commita(self):
        cod, git, reiniciar, avisar, _ = self._rodar(testes_ok=False)
        self.assertEqual(cod, 1)
        self.assertIn(("checkout", "--", "."), git)
        self.assertFalse(any(g[0] == "commit" for g in git))
        reiniciar.assert_not_called()
        self.assertIn("desfiz tudo", avisar.call_args[0][0])

    def test_testes_passando_commita_reinicia_e_avisa(self):
        cod, git, reiniciar, avisar, _ = self._rodar(testes_ok=True)
        self.assertEqual(cod, 0)
        self.assertTrue(any(g[0] == "commit" for g in git))
        self.assertIn(("push", "-q"), git)
        reiniciar.assert_called_once()
        self.assertIn("Testes passaram", avisar.call_args[0][0])

    def test_codigo_sujo_nao_roda_o_claude(self):
        cod, git, _, avisar, run = self._rodar(testes_ok=True, sujo_antes=True)
        self.assertEqual(cod, 1)
        run.assert_not_called()
        self.assertIn("não rodou", avisar.call_args[0][0])
