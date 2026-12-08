"""A página HTML do painel de controle (servida por painel.py)."""

PAGINA = r"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bot de Ofertas · Painel</title>
<style>
  :root{
    --bg:#0b0d11; --side:#0f1217; --card:#14181f; --card2:#1a1f28; --inp:#0f1218;
    --bd:#232a35; --bd2:#2e3644; --tx:#e6e9ef; --tx2:#b4bcc8; --mut:#7d8796;
    --ac:#6c7cff; --ac2:#8592ff; --acbg:rgba(108,124,255,.12);
    --ok:#2fbf7a; --okbg:rgba(47,191,122,.12); --warn:#e5a83b; --warnbg:rgba(229,168,59,.12);
    --err:#ef5b5b; --errbg:rgba(239,91,91,.12);
    --r:12px; --sh:0 1px 2px rgba(0,0,0,.25),0 8px 24px rgba(0,0,0,.18);
  }
  @media (prefers-color-scheme:light){
    :root{ --bg:#f4f6f9; --side:#ffffff; --card:#ffffff; --card2:#f6f8fb; --inp:#ffffff;
           --bd:#e3e7ee; --bd2:#d3d9e2; --tx:#161b24; --tx2:#3c4656; --mut:#6b7585;
           --ac:#4f5ff0; --ac2:#3d4de0; --acbg:rgba(79,95,240,.09);
           --sh:0 1px 2px rgba(16,24,40,.05),0 6px 20px rgba(16,24,40,.06); }
  }
  *{box-sizing:border-box}
  html,body{height:100%}
  body{margin:0;font-family:"Inter","Segoe UI Variable Text","Segoe UI",system-ui,-apple-system,sans-serif;
       background:var(--bg);color:var(--tx);font-size:14px;line-height:1.55;-webkit-font-smoothing:antialiased}
  svg.i{width:16px;height:16px;flex:none;stroke:currentColor;fill:none;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
  code,.mono{font-family:"Cascadia Code","JetBrains Mono",Consolas,monospace;font-size:12.5px}
  a{color:var(--ac2)}
  .hide{display:none!important}

  /* ── layout ── */
  .app{display:grid;grid-template-columns:240px 1fr;min-height:100vh}
  .side{background:var(--side);border-right:1px solid var(--bd);padding:20px 14px;position:sticky;top:0;height:100vh;
        display:flex;flex-direction:column;gap:4px}
  .brand{display:flex;align-items:center;gap:11px;padding:4px 8px 20px}
  .logo{width:34px;height:34px;border-radius:9px;display:grid;place-items:center;color:#fff;
        background:linear-gradient(135deg,var(--ac),#9a6cff);box-shadow:0 4px 14px rgba(108,124,255,.35)}
  .logo svg.i{width:18px;height:18px}
  .brand b{display:block;font-size:14.5px;letter-spacing:-.1px}
  .brand span{display:block;font-size:12px;color:var(--mut)}
  .nav{display:flex;align-items:center;justify-content:flex-start;gap:11px;width:100%;padding:9px 11px;border-radius:9px;border:0;background:none;
       color:var(--tx2);font:inherit;font-weight:500;cursor:pointer;text-align:left;transition:background .12s,color .12s}
  .nav:hover{background:var(--card2);color:var(--tx)}
  .nav.on{background:var(--acbg);color:var(--ac2)}
  @media (prefers-color-scheme:light){.nav.on{color:var(--ac)}}
  .nav .cnt{margin-left:auto;font-size:11.5px;color:var(--mut);font-weight:600}
  .side .foot{margin-top:auto;padding:12px 10px 0;border-top:1px solid var(--bd);font-size:12px;color:var(--mut)}

  .main{min-width:0;display:flex;flex-direction:column}
  .top{position:sticky;top:0;z-index:5;display:flex;align-items:center;gap:14px;flex-wrap:wrap;padding:18px 32px;
       background:color-mix(in srgb,var(--bg) 85%,transparent);backdrop-filter:blur(10px);border-bottom:1px solid var(--bd)}
  .top h1{margin:0;font-size:19px;font-weight:650;letter-spacing:-.2px}
  .top .sub{margin:1px 0 0;color:var(--mut);font-size:13px}
  .top .grow{flex:1}
  .content{padding:26px 32px 60px;max-width:1120px;width:100%}

  /* ── componentes ── */
  .pill{display:inline-flex;align-items:center;gap:8px;font-size:12.5px;font-weight:600;color:var(--tx2);
        padding:6px 12px;border-radius:99px;background:var(--card);border:1px solid var(--bd)}
  .dot{width:8px;height:8px;border-radius:99px;background:var(--mut);flex:none}
  .dot.on{background:var(--ok);box-shadow:0 0 0 3px var(--okbg)}
  .dot.warn{background:var(--warn);box-shadow:0 0 0 3px var(--warnbg)}
  .dot.err{background:var(--err);box-shadow:0 0 0 3px var(--errbg)}

  button{font:inherit;font-weight:550;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;gap:7px;
         padding:8px 14px;border-radius:9px;border:1px solid var(--bd2);background:var(--card2);color:var(--tx);
         transition:background .12s,border-color .12s,opacity .12s;white-space:nowrap}
  button:hover{border-color:var(--mut)}
  button:disabled{opacity:.45;cursor:not-allowed}
  button.pri{background:var(--ac);border-color:var(--ac);color:#fff}
  button.pri:hover{background:var(--ac2);border-color:var(--ac2)}
  button.stop{background:var(--errbg);border-color:transparent;color:var(--err)}
  button.stop:hover{background:var(--err);color:#fff}
  button.ghost{background:none;border-color:transparent;color:var(--tx2)}
  button.ghost:hover{background:var(--card2);color:var(--tx)}
  button.sm{padding:6px 10px;font-size:13px;border-radius:8px}
  button.icon{padding:6px 8px}
  button.danger:hover{color:var(--err);border-color:var(--err)}

  .card{background:var(--card);border:1px solid var(--bd);border-radius:var(--r);padding:20px 22px;margin-bottom:18px;box-shadow:var(--sh)}
  .card-h{display:flex;align-items:flex-start;gap:12px;margin-bottom:16px}
  .card-h h2{margin:0;font-size:15px;font-weight:650}
  .card-h p{margin:2px 0 0;color:var(--mut);font-size:13px}
  .card-h .grow{flex:1}
  .grid{display:grid;gap:18px}
  .g2{grid-template-columns:repeat(2,minmax(0,1fr))}
  .stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px;margin-bottom:18px}
  .stat{background:var(--card);border:1px solid var(--bd);border-radius:var(--r);padding:16px 18px;box-shadow:var(--sh)}
  .stat .lb{display:flex;align-items:center;gap:8px;color:var(--mut);font-size:12.5px;font-weight:550}
  .stat .vl{display:flex;align-items:center;gap:9px;font-size:18px;font-weight:650;margin-top:8px;letter-spacing:-.2px}
  .stat .ds{color:var(--mut);font-size:12.5px;margin-top:2px}

  .fld{margin-bottom:14px}
  .fld>label,.lbl{display:flex;align-items:center;gap:8px;font-weight:550;font-size:13px;margin-bottom:6px;color:var(--tx)}
  .opt{color:var(--mut);font-weight:400}
  input,select,textarea{width:100%;padding:9px 12px;border-radius:9px;border:1px solid var(--bd2);background:var(--inp);
        color:var(--tx);font:inherit;transition:border-color .12s,box-shadow .12s}
  textarea{resize:vertical}
  input:focus,select:focus,textarea:focus{outline:0;border-color:var(--ac);box-shadow:0 0 0 3px var(--acbg)}
  input::placeholder,textarea::placeholder{color:var(--mut)}
  .help{font-size:12.5px;color:var(--mut);margin-top:5px}
  .row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
  .row2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
  .sep{height:1px;background:var(--bd);margin:18px 0}
  .sec-t{font-size:11.5px;text-transform:uppercase;letter-spacing:.7px;color:var(--mut);font-weight:650;margin:4px 0 12px}

  .chk{display:flex;gap:11px;align-items:flex-start;padding:11px 13px;border:1px solid var(--bd);border-radius:10px;
       background:var(--card2);margin-bottom:10px;cursor:pointer;font-size:13px;color:var(--tx2)}
  .chk input{width:16px;height:16px;margin:2px 0 0;accent-color:var(--ac);flex:none}
  .chk b{color:var(--tx);font-weight:600}

  .tag{display:inline-flex;align-items:center;gap:6px;font-size:11.5px;font-weight:600;padding:2px 9px;border-radius:99px;
       background:var(--card2);border:1px solid var(--bd);color:var(--tx2);margin:6px 6px 0 0}
  .tag.ok{background:var(--okbg);border-color:transparent;color:var(--ok)}
  .tag.warn{background:var(--warnbg);border-color:transparent;color:var(--warn)}
  .tag.ac{background:var(--acbg);border-color:transparent;color:var(--ac2)}
  .chip-ok{color:var(--ok);font-size:12px;font-weight:600;display:inline-flex;align-items:center;gap:4px}

  .notice{display:flex;gap:12px;align-items:flex-start;border-radius:10px;padding:12px 14px;font-size:13px;margin-bottom:16px;
          background:var(--warnbg);border:1px solid color-mix(in srgb,var(--warn) 35%,transparent);color:var(--tx2)}
  .notice svg.i{color:var(--warn);margin-top:2px}
  .notice.info{background:var(--acbg);border-color:color-mix(in srgb,var(--ac) 35%,transparent)}
  .notice.info svg.i{color:var(--ac2)}
  .notice .grow{flex:1}

  .log{background:#07090c;color:#c9d2de;font-family:"Cascadia Code","JetBrains Mono",Consolas,monospace;font-size:12.2px;
       line-height:1.6;border-radius:10px;padding:14px 16px;height:300px;overflow:auto;white-space:pre-wrap;border:1px solid var(--bd)}
  .log.tall{height:440px}
  @media (prefers-color-scheme:light){.log{background:#0f131a;border-color:#0f131a}}

  /* ── canais ── */
  .canal{display:grid;grid-template-columns:auto 1fr auto;gap:14px;align-items:center;padding:16px 18px;
         border:1px solid var(--bd);border-radius:var(--r);background:var(--card);margin-bottom:10px;box-shadow:var(--sh)}
  .canal.off{opacity:.6}
  .av{width:40px;height:40px;border-radius:10px;display:grid;place-items:center;font-weight:700;font-size:15px;
      background:var(--acbg);color:var(--ac2)}
  .canal .nm{font-weight:650;font-size:14.5px;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
  .canal .sub{font-size:12px;color:var(--mut)}
  .canal .tags{margin-top:2px}
  .canal .lado{display:flex;flex-direction:column;align-items:flex-end;gap:10px}
  .dest{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end}
  .tgl{display:inline-flex;align-items:center;gap:8px;padding:6px 11px;border-radius:99px;font-size:12.5px;font-weight:600;
       background:var(--card2);border:1px solid var(--bd2);color:var(--tx2)}
  .tgl .st{font-weight:500;color:var(--mut)}
  .tgl.on{background:var(--okbg);border-color:transparent;color:var(--ok)}
  .tgl.on .st{color:inherit;opacity:.8}
  .tgl.paused{background:var(--warnbg);border-color:transparent;color:var(--warn)}
  .tgl.paused .st{color:inherit;opacity:.85}
  .acoes{display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end}
  .vazio{text-align:center;padding:40px 20px;color:var(--mut);border:1px dashed var(--bd2);border-radius:var(--r)}

  .nichos-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:8px}
  .nicho{display:flex;align-items:center;gap:10px;padding:10px 12px;border:1px solid var(--bd2);border-radius:9px;
         background:var(--inp);cursor:pointer;user-select:none;transition:border-color .12s,background .12s;font-size:13px;font-weight:550}
  .nicho:hover{border-color:var(--mut)}
  .nicho .bx{width:16px;height:16px;border-radius:5px;border:1.5px solid var(--bd2);display:grid;place-items:center;flex:none;color:#fff}
  .nicho .bx svg.i{width:11px;height:11px;stroke-width:3;opacity:0}
  .nicho.on{border-color:var(--ac);background:var(--acbg)}
  .nicho.on .bx{background:var(--ac);border-color:var(--ac)}
  .nicho.on .bx svg.i{opacity:1}

  /* painel lateral do formulário de canal */
  .drawer-wrap{position:fixed;inset:0;z-index:20}
  .backdrop{position:absolute;inset:0;background:rgba(5,7,10,.55);backdrop-filter:blur(2px);animation:fade .15s}
  .drawer{position:absolute;top:0;right:0;bottom:0;width:min(680px,100%);background:var(--card);border-left:1px solid var(--bd);
          display:flex;flex-direction:column;box-shadow:-20px 0 50px rgba(0,0,0,.3);animation:slide .2s ease-out}
  .drawer-h{display:flex;align-items:center;gap:12px;padding:18px 24px;border-bottom:1px solid var(--bd)}
  .drawer-h h3{margin:0;font-size:16px;font-weight:650;flex:1}
  .drawer-b{flex:1;overflow:auto;padding:22px 24px}
  .drawer-f{display:flex;gap:10px;justify-content:flex-end;padding:14px 24px;border-top:1px solid var(--bd);background:var(--card2)}
  @keyframes slide{from{transform:translateX(30px);opacity:0}to{transform:none;opacity:1}}
  @keyframes fade{from{opacity:0}to{opacity:1}}

  .ids{margin-top:10px}
  .idbtn{display:flex;width:100%;justify-content:flex-start;margin-top:6px;font-weight:500}
  .idbtn code{margin-left:auto;color:var(--mut)}
  .qr{max-width:240px;display:block;border-radius:10px;border:1px solid var(--bd);margin-top:12px;background:#fff;padding:8px}
  .statusline{display:flex;align-items:center;gap:9px;color:var(--tx2);font-size:13px;margin-top:14px}

  .toast{position:fixed;bottom:22px;right:22px;z-index:50;display:flex;align-items:center;gap:10px;max-width:420px;
         background:var(--card);color:var(--tx);border:1px solid var(--bd);border-left:3px solid var(--ok);box-shadow:var(--sh);
         padding:12px 16px;border-radius:10px;font-weight:550;opacity:0;transform:translateY(8px);transition:.2s;pointer-events:none}
  .toast.show{opacity:1;transform:none}
  .toast.err{border-left-color:var(--err)}

  @media (max-width:980px){
    .app{grid-template-columns:1fr}
    .side{position:static;height:auto;flex-direction:row;flex-wrap:wrap;padding:12px;border-right:0;border-bottom:1px solid var(--bd)}
    .brand{padding:4px 8px;width:100%}
    .nav{width:auto}
    .side .foot{display:none}
    .top,.content{padding-left:18px;padding-right:18px}
    .g2,.row2{grid-template-columns:1fr}
    .canal{grid-template-columns:auto 1fr}
    .canal .lado{grid-column:1/-1;align-items:stretch}
    .dest,.acoes{justify-content:flex-start}
  }
</style>
</head>
<body>
<div class="app">
  <aside class="side">
    <div class="brand">
      <div class="logo"><i data-ic="tag"></i></div>
      <div><b>Bot de Ofertas</b><span>Painel de controle</span></div>
    </div>
    <button class="nav" data-tab="geral" onclick="irPara('geral')"><i data-ic="grid"></i>Visão geral</button>
    <button class="nav" data-tab="canais" onclick="irPara('canais')"><i data-ic="radio"></i>Canais<span class="cnt" id="navCanais"></span></button>
    <button class="nav" data-tab="whatsapp" onclick="irPara('whatsapp')"><i data-ic="msg"></i>WhatsApp</button>
    <button class="nav" data-tab="config" onclick="irPara('config')"><i data-ic="sliders"></i>Configuração</button>
    <button class="nav" data-tab="ferramentas" onclick="irPara('ferramentas')"><i data-ic="wrench"></i>Ferramentas</button>
    <div class="foot">Roda no seu PC. Feche a janela preta para desligar o painel.</div>
  </aside>

  <main class="main">
    <header class="top">
      <div><h1 id="tTitulo">Visão geral</h1><p class="sub" id="tSub"></p></div>
      <span class="grow"></span>
      <span class="pill"><span class="dot" id="dot"></span><span id="stt">verificando…</span></span>
      <button class="hide" id="btnReiniciarTopo" onclick="reiniciarBot()"><i data-ic="rotate"></i>Reiniciar</button>
      <button class="pri" id="btnBot" onclick="toggleBot()"><i data-ic="power"></i><span>Ligar bot</span></button>
    </header>

    <div class="content">

      <!-- Visão geral -->
      <section data-sec="geral">
        <div class="stats">
          <div class="stat"><div class="lb"><i data-ic="power"></i>Bot</div>
            <div class="vl"><span class="dot" id="sBotDot"></span><span id="sBot">—</span></div><div class="ds" id="sBotDs"></div></div>
          <div class="stat"><div class="lb"><i data-ic="radio"></i>Canais ativos</div>
            <div class="vl" id="sCanais">—</div><div class="ds" id="sCanaisDs"></div></div>
          <div class="stat"><div class="lb"><i data-ic="msg"></i>WhatsApp</div>
            <div class="vl"><span class="dot" id="sWppDot"></span><span id="sWpp">—</span></div><div class="ds" id="sWppDs"></div></div>
          <div class="stat"><div class="lb"><i data-ic="zap"></i>Início automático</div>
            <div class="vl" id="sAuto">—</div><div class="ds" id="sAutoDs"></div></div>
        </div>
        <div class="card">
          <div class="card-h"><div class="grow"><h2>Atividade do bot</h2><p>Log ao vivo: coleta, filtros e posts de cada rodada.</p></div></div>
          <div class="log tall" id="logBot">O bot está desligado. Configure e clique em "Ligar bot".</div>
        </div>
      </section>

      <!-- Canais -->
      <section data-sec="canais" class="hide">
        <div class="notice info hide" id="avisoReiniciar"><i data-ic="info"></i>
          <div class="grow">Alterações salvas. O bot lê os canais ao iniciar: reinicie para aplicar.</div>
          <button class="sm pri" id="btnReiniciar" onclick="reiniciarBot()"><i data-ic="rotate"></i>Reiniciar agora</button>
        </div>
        <div class="card-h">
          <div class="grow"><h2>Seus canais</h2>
            <p>Cada canal recebe só as ofertas do seu nicho. No Telegram, o bot precisa ser administrador com permissão de publicar.</p></div>
          <button class="pri" onclick="novoCanal()"><i data-ic="plus"></i>Novo canal</button>
        </div>
        <div id="listaCanais"><div class="vazio">carregando…</div></div>
      </section>

      <!-- WhatsApp -->
      <section data-sec="whatsapp" class="hide">
        <div class="notice"><i data-ic="alert"></i>
          <div>Isto automatiza uma sessão comum de WhatsApp via Evolution API, <b>não a API oficial da Meta</b>.
          Use sempre um <b>número novo e dedicado</b> (chip ou eSIM separado do pessoal): o WhatsApp pode banir o número
          por automação, sem garantia nem recurso.</div>
        </div>
        <div class="grid g2">
          <div class="card" style="margin:0">
            <div class="card-h"><div class="grow"><h2>Conexão</h2><p>Dados da sua instância da Evolution API.</p></div></div>
            <div class="fld">
              <label>URL da Evolution API</label>
              <input id="w_url" placeholder="http://localhost:8080">
            </div>
            <div class="row2">
              <div class="fld"><label>Instância</label><input id="w_instance" placeholder="bot-ofertas"></div>
              <div class="fld"><label>Chave (apikey) <span id="w_tick"></span></label><input id="w_apikey" type="password"></div>
            </div>
            <div class="row">
              <button class="pri" onclick="salvarWpp()">Salvar</button>
              <button onclick="acaoWpp('criar-instancia')">Criar instância</button>
              <button onclick="acaoWpp('status')">Ver status</button>
            </div>
            <div class="statusline"><span class="dot" id="w_dot"></span><span id="w_status">—</span></div>
          </div>
          <div class="card" style="margin:0">
            <div class="card-h"><div class="grow"><h2>Parear número</h2><p>Gere o QR code e escaneie em Aparelhos conectados.</p></div></div>
            <div class="row">
              <button class="pri" onclick="conectarWpp()"><i data-ic="qr"></i>Gerar QR code</button>
              <button class="danger" onclick="acaoWpp('desconectar')">Desconectar</button>
            </div>
            <div id="w_qrbox"></div>
            <div class="sep"></div>
            <div class="fld" style="margin:0">
              <label>Testar envio</label>
              <div class="row">
                <input id="w_testegrupo" placeholder="JID do grupo (120363...@g.us)" style="flex:1;width:auto">
                <button onclick="testarWpp()"><i data-ic="send"></i>Enviar teste</button>
              </div>
              <div class="help">Para postar num grupo, edite o canal em "Canais" e preencha o campo "Grupo do WhatsApp".</div>
            </div>
          </div>
        </div>
      </section>

      <!-- Configuração -->
      <section data-sec="config" class="hide">
        <div class="grid g2" id="campos"></div>
        <div class="card" style="margin-top:18px">
          <div class="row">
            <button class="pri" onclick="salvar()">Salvar configuração</button>
            <button onclick="detectarIds()"><i data-ic="search"></i>Detectar IDs do Telegram</button>
            <span class="opt" id="salvoMsg"></span>
          </div>
          <div class="ids hide" id="idsBox"></div>
        </div>
      </section>

      <!-- Ferramentas -->
      <section data-sec="ferramentas" class="hide">
        <div class="card">
          <div class="card-h"><div class="grow"><h2>Início automático</h2>
            <p>Liga o bot ao entrar no Windows, sem janela, e reinicia se ele cair. Assim o painel só serve para configurar.</p></div></div>
          <div class="row">
            <button id="btnAuto" onclick="alternarAuto()">…</button>
            <button id="btnAutoAgora" class="hide" onclick="iniciarAgora()">Iniciar agora em segundo plano</button>
          </div>
          <div class="help" style="margin-top:10px">Em Configurações, Sistema, Energia, deixe "Suspender" em <b>Nunca</b>: PC dormindo não posta.</div>
        </div>
        <div class="card">
          <div class="card-h"><div class="grow"><h2>Instalação e testes</h2><p>Prepara o navegador, faz login no Mercado Livre e testa cada loja.</p></div></div>
          <div class="sec-t">Preparação</div>
          <div class="row">
            <button onclick="acao('instalar-navegador')" id="a_nav">Instalar navegador</button>
            <button onclick="acao('ml-login')" id="a_ml">Login no Mercado Livre</button>
          </div>
          <div class="sec-t" style="margin-top:18px">Testar fontes</div>
          <div class="row">
            <button onclick="acao('testar-ml')">Mercado Livre</button>
            <button onclick="acao('testar-mlapi')">API do Mercado Livre</button>
            <button onclick="acao('testar-amazon')">Amazon</button>
            <button onclick="acao('testar-shopee')">Shopee</button>
          </div>
          <div class="sec-t" style="margin-top:18px">Saída</div>
          <div class="log" id="logAcao">—</div>
        </div>
      </section>
    </div>
  </main>
</div>

<!-- Formulário de canal (painel lateral) -->
<div class="drawer-wrap hide" id="formCanal">
  <div class="backdrop" onclick="fecharForm()"></div>
  <aside class="drawer">
    <div class="drawer-h"><h3 id="fcTitulo">Novo canal</h3>
      <button class="ghost icon" onclick="fecharForm()" title="Fechar"><i data-ic="x"></i></button></div>
    <div class="drawer-b" id="drawerBody">
      <div class="sec-t">Identificação</div>
      <div class="row2" style="grid-template-columns:110px 1fr">
        <div class="fld"><label>Ícone</label><input id="c_emoji" maxlength="4"></div>
        <div class="fld"><label>Nome do canal</label><input id="c_nome" placeholder="Ex.: Perfumes"></div>
      </div>
      <div class="help" style="margin:-8px 0 14px">O ícone aparece nas mensagens do bot no Telegram (ex.: aviso de bot online).</div>
      <div class="fld">
        <label>ID do canal no Telegram</label>
        <div class="row">
          <input id="c_chat" placeholder="-1001234567890 ou @nomedocanal" style="flex:1;width:auto">
          <button onclick="detectarIds('#idsBoxCanal')"><i data-ic="search"></i>Detectar</button>
        </div>
        <div class="help">Poste algo no canal (ou encaminhe um post ao bot) e clique em Detectar.</div>
        <div class="ids hide" id="idsBoxCanal"></div>
      </div>

      <div class="sep"></div>
      <div class="sec-t">Destinos</div>
      <label class="chk"><input type="checkbox" id="c_telegram_ativo">
        <span><b>Postar no Telegram</b><br>Desmarque para postar só no WhatsApp. O ID do canal continua salvo.</span></label>
      <label class="chk"><input type="checkbox" id="c_whatsapp_ativo">
        <span><b>Postar no WhatsApp</b><br>Pausa só o envio ao grupo, sem apagar o JID abaixo.</span></label>
      <div class="fld">
        <label>Grupo do WhatsApp <span class="opt">opcional · JID terminado em @g.us</span></label>
        <input id="c_wpp" placeholder="120363012345678901@g.us">
        <div class="help">Configure a Evolution API na seção WhatsApp primeiro.</div>
      </div>
      <div class="fld">
        <label>Visual dos posts</label>
        <select id="c_estilo">
          <option value="">Padrão do config.yaml</option>
          <option value="simples">Simples: título, De/Por, cupom e link</option>
          <option value="completo">Completo: selo de desconto, economia, nota e loja</option>
          <option value="chamada">Chamada: frase em caixa alta, nome curto, preço redondo e link</option>
        </select>
        <div class="help">No estilo Chamada, a frase vem do banco de frases por tipo de produto em <code>ofertas/chamadas.py</code>.</div>
      </div>

      <div class="sep"></div>
      <div class="sec-t">Nicho e filtros</div>
      <div class="fld">
        <label>Nichos <span class="opt">um ou mais, ou nenhum e use só palavras-chave</span></label>
        <div class="nichos-grid" id="nichosGrid"></div>
      </div>
      <div class="fld">
        <label>Palavras-chave próprias <span class="opt">opcional</span></label>
        <textarea id="c_palavras" rows="2" placeholder="Separe por vírgula. Ex.: bicicleta, capacete ciclista"></textarea>
        <div class="help">Servem para buscar ofertas e conferir que o produto é do nicho. É assim que se cria um nicho novo.</div>
      </div>
      <div class="fld">
        <label>Nunca postar títulos com <span class="opt">opcional</span></label>
        <textarea id="c_excluir" rows="2" placeholder="Separe por vírgula. Ex.: infantil, capinha"></textarea>
      </div>
      <div class="row2">
        <div class="fld"><label>Desconto mínimo (%) <span class="opt">vazio = padrão</span></label><input id="c_desc" type="number" min="0" max="90"></div>
        <div class="fld"><label>Posts por rodada <span class="opt">vazio = padrão</span></label><input id="c_max" type="number" min="1" max="20"></div>
      </div>
      <label class="chk"><input type="checkbox" id="c_semdesc">
        <span><b>Aceitar produtos sem desconto listado</b>, se muito vendidos (500+) e bem avaliados. Sai do padrão de "só promoção": use com moderação.</span></label>
      <label class="chk"><input type="checkbox" id="c_lider">
        <span><b>Aceitar MercadoLíder Platinum e Loja Indicada</b> bem avaliados, não só loja oficial. Mais volume; evite em nichos com risco de falsificação.</span></label>

      <div class="sep"></div>
      <div class="sec-t">Afiliados e cupom</div>
      <div class="row2">
        <div class="fld"><label>Etiqueta do ML <span class="opt">opcional</span></label><input id="c_mletq" placeholder="Ex.: automotivo"></div>
        <div class="fld"><label>Tag da Amazon <span class="opt">opcional</span></label><input id="c_amztag" placeholder="Ex.: seusite-auto-20"></div>
      </div>
      <div class="help" style="margin:-6px 0 14px">Com etiqueta ou tag própria, o painel de afiliados mostra cliques e comissões deste canal
        em separado. Crie antes no Linkbuilder do ML e em Gerenciar IDs de rastreamento da Amazon. Vazio = usa a padrão.</div>
      <div class="row2">
        <div class="fld"><label>Cupom do ML <span class="opt">opcional</span></label><input id="c_cupom" placeholder="Ex.: OFERTAS"></div>
        <div class="fld"><label>Desconto do cupom (%) <span class="opt">opcional</span></label><input id="c_cupom_desc" type="number" min="0" max="90" placeholder="Ex.: 10"></div>
      </div>
      <div class="help" style="margin-top:-6px">Sem o %, o post mostra o código com o preço de antes do cupom. Com o %, o preço já sai com o cupom
        aplicado: confira o valor testando o código no ML.</div>
    </div>
    <div class="drawer-f">
      <button onclick="fecharForm()">Cancelar</button>
      <button class="pri" onclick="salvarCanal()">Salvar canal</button>
    </div>
  </aside>
</div>

<div class="toast" id="toast"><span id="toastTxt"></span></div>

<script>
const __TOKEN="__TOKEN_PAINEL__";
const __fetch=window.fetch.bind(window);
window.fetch=(u,o={})=>__fetch(u,{...o,headers:{...(o.headers||{}),"X-Painel-Token":__TOKEN}});
const $ = s => document.querySelector(s);
let CFG = {}, statusAtual = {}, WPP = {configurado:false, estado:null};

// ── ícones (traços no estilo Lucide) ────────────────────────────────
const IC = {
  tag:'<path d="M12.6 2.6A2 2 0 0 0 11.2 2H4a2 2 0 0 0-2 2v7.2a2 2 0 0 0 .6 1.4l8.7 8.7a2.4 2.4 0 0 0 3.4 0l6.6-6.6a2.4 2.4 0 0 0 0-3.4z"/><circle cx="7.5" cy="7.5" r="1.2"/>',
  grid:'<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  radio:'<path d="M4.9 19.1C1 15.2 1 8.8 4.9 4.9"/><path d="M7.8 16.2c-2.3-2.3-2.3-6.1 0-8.5"/><circle cx="12" cy="12" r="2"/><path d="M16.2 7.8c2.3 2.3 2.3 6.1 0 8.5"/><path d="M19.1 4.9C23 8.8 23 15.1 19.1 19"/>',
  msg:'<path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z"/>',
  sliders:'<path d="M20 7h-9"/><path d="M14 17H5"/><circle cx="17" cy="17" r="3"/><circle cx="7" cy="7" r="3"/>',
  wrench:'<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.8-3.8a6 6 0 0 1-7.9 7.9l-6.9 6.9a2.1 2.1 0 0 1-3-3l6.9-6.9a6 6 0 0 1 7.9-7.9z"/>',
  power:'<path d="M12 2v10"/><path d="M18.4 6.6a9 9 0 1 1-12.8 0"/>',
  rotate:'<path d="M3 12a9 9 0 1 0 9-9 9.8 9.8 0 0 0-6.7 2.7L3 8"/><path d="M3 3v5h5"/>',
  zap:'<path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/>',
  plus:'<path d="M5 12h14"/><path d="M12 5v14"/>',
  x:'<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  check:'<path d="M20 6 9 17l-5-5"/>',
  info:'<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
  alert:'<path d="m21.7 18-8-14a2 2 0 0 0-3.5 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.7-3Z"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
  search:'<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
  send:'<path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/>',
  edit:'<path d="M12 20h9"/><path d="M16.4 3.6a2.1 2.1 0 1 1 3 3L7 19l-4 1 1-4Z"/>',
  trash:'<path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
  pause:'<rect x="6" y="4" width="4" height="16" rx="1"/><rect x="14" y="4" width="4" height="16" rx="1"/>',
  play:'<path d="m6 3 14 9-14 9z"/>',
  qr:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM20 14v.01M14 20h.01M17 20h4v-3"/>',
  user:'<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
};
const ic = n => `<svg class="i" viewBox="0 0 24 24">${IC[n]||""}</svg>`;
function icones(raiz=document){ raiz.querySelectorAll("i[data-ic]").forEach(el=>{ el.outerHTML = ic(el.dataset.ic); }); }

// ── navegação ───────────────────────────────────────────────────────
const SECOES = {
  geral:["Visão geral","Situação do bot e atividade ao vivo."],
  canais:["Canais","Destinos das ofertas no Telegram e no WhatsApp."],
  whatsapp:["WhatsApp","Conexão com a Evolution API."],
  config:["Configuração","Credenciais do Telegram e das lojas."],
  ferramentas:["Ferramentas","Início automático, instalação e testes."],
};
function irPara(s){
  if(!SECOES[s]) s = "geral";
  document.querySelectorAll("section[data-sec]").forEach(e=>e.classList.toggle("hide", e.dataset.sec!==s));
  document.querySelectorAll(".nav").forEach(e=>e.classList.toggle("on", e.dataset.tab===s));
  $("#tTitulo").textContent = SECOES[s][0]; $("#tSub").textContent = SECOES[s][1];
  if(location.hash !== "#"+s) history.replaceState(null, "", "#"+s);
}

// ── configuração ────────────────────────────────────────────────────
const CAMPOS = [
  ["TELEGRAM_BOT_TOKEN","Token do bot","Telegram",true,"Crie no @BotFather com /newbot e cole aqui."],
  ["TELEGRAM_OWNER_ID","Seu ID de usuário","Telegram",false,"Use \"Detectar IDs\" depois de salvar o token."],
  ["ML_ETIQUETA","Etiqueta do afiliado","Mercado Livre",false,"A \"Etiqueta em uso\" do Linkbuilder."],
  ["ML_APP_ID","App ID da API oficial","Mercado Livre",false,"Opcional. Crie um app em developers.mercadolivre.com.br."],
  ["ML_APP_SECRET","Secret da API oficial","Mercado Livre",true,"Opcional. A chave secreta do mesmo app."],
  ["AMAZON_TAG","Tag de associado","Amazon",false,"Sua tag do Amazon Associados (ex.: seunome-20)."],
  ["AMAZON_CREDENTIAL_ID","Creators API: ID","Amazon",false,"Opcional (busca automática oficial)."],
  ["AMAZON_CREDENTIAL_SECRET","Creators API: Secret","Amazon",true,"Opcional. Aparece só uma vez."],
  ["SHOPEE_APP_ID","App ID","Shopee",false,"Painel de afiliados, \"Abrir API\"."],
  ["SHOPEE_APP_SECRET","App Secret","Shopee",true,"Painel de afiliados, \"Abrir API\"."],
];

function montarCampos(){
  const grupos = {};
  for(const c of CAMPOS){ (grupos[c[2]] = grupos[c[2]] || []).push(c); }
  $("#campos").innerHTML = Object.entries(grupos).map(([grp, lista]) => {
    const n = lista.filter(([k])=>CFG[k+"__set"]).length;
    const flds = lista.map(([k,rot,,seg,ajuda]) => {
      const set = CFG[k+"__set"];
      const tick = set ? `<span class="chip-ok">${ic("check")}preenchido</span>` : "";
      const ph = seg && set ? "•••••• preenchido, deixe em branco para manter" : "";
      return `<div class="fld"><label>${rot} ${tick}</label>
        <input id="f_${k}" type="${seg?'password':'text'}" placeholder="${ph}" value="${seg?'':esc(CFG[k]||'')}">
        <div class="help">${ajuda}</div></div>`;
    }).join("");
    return `<div class="card" style="margin:0"><div class="card-h"><div class="grow"><h2>${grp}</h2>
      <p>${n} de ${lista.length} preenchido(s)</p></div></div>${flds}</div>`;
  }).join("");
}

async function carregarCfg(){ CFG = await (await fetch("/api/config")).json(); montarCampos(); }

async function salvar(){
  const body = {};
  for(const [k] of CAMPOS){ body[k] = $("#f_"+k).value.trim(); }
  await fetch("/api/config",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  toast("Configuração salva.");
  await carregarCfg(); atualizar();
}

async function detectarIds(sel){
  const doCanal = typeof sel === "string";   // chamado de dentro do formulário de canal
  const box = $(doCanal ? sel : "#idsBox"); box.classList.remove("hide");
  box.innerHTML = `<p class="help">Consultando o Telegram…</p>`;
  const r = await (await fetch("/api/detectar-ids",{method:"POST",headers:{"Content-Type":"application/json"},body:"{}"})).json();
  if(r.erro){ box.innerHTML = `<p class="help" style="color:var(--warn)">${esc(r.erro)}</p>`; return; }
  if(r.vazio){
    box.innerHTML = `<p class="help">Nada encontrado ainda. No Telegram, mande <b>/start</b> e <b>/id</b> para o
      bot e <b>encaminhe um post do canal</b> para ele. Depois clique de novo.</p>`; return;
  }
  let h = "";
  if(!doCanal && r.pessoas.length){ h += `<p class="help">Clique no <b>seu usuário</b> (define o dono):</p>`;
    for(const p of r.pessoas) h += `<button class="idbtn" onclick="setId('TELEGRAM_OWNER_ID','${p.id}')">${ic("user")}${esc(p.nome)}<code>${p.id}</code></button>`; }
  if(doCanal){
    if(!r.canais.length) h = `<p class="help">Nenhum canal visto ainda. Poste algo no canal (com o bot como admin) e clique de novo.</p>`;
    else { h += `<p class="help">Clique no canal:</p>`;
      for(const c of r.canais) h += `<button class="idbtn" onclick="$('#c_chat').value='${c.id}'">${ic("radio")}${esc(c.nome)}<code>${c.id}</code></button>`; }
  }
  box.innerHTML = h || `<p class="help">Nada novo para escolher.</p>`;
}
function setId(campo,val){ $("#f_"+campo).value = val; toast("Preenchido. Não esqueça de salvar."); }
function esc(s){ return String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c])); }

async function acao(nome){
  const r = await (await fetch("/api/acao",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({nome})})).json();
  if(r.erro){ toast(r.erro,true); return; }
  if(nome==="ml-login") toast("Abrindo o Chrome. Faça login e feche o navegador.");
  else if(nome==="instalar-navegador") toast("Baixando (~120 MB). Acompanhe a saída.");
}

// ── status ──────────────────────────────────────────────────────────
async function toggleBot(){
  const rota = statusAtual.bot_rodando ? "/api/stop" : "/api/start";
  await fetch(rota,{method:"POST"}); atualizar();
}

async function atualizar(){
  statusAtual = await (await fetch("/api/status")).json();
  const on = statusAtual.bot_rodando;
  $("#dot").className = "dot" + (on?" on":"");
  $("#stt").textContent = on ? (statusAtual.bot_em_segundo_plano ? "Rodando em segundo plano" : "Bot rodando") : (statusAtual.pronto ? "Desligado" : "Falta configurar");
  const b = $("#btnBot"); b.querySelector("span").textContent = on ? "Desligar bot" : "Ligar bot";
  b.className = on ? "stop" : "pri";
  b.disabled = !on && !statusAtual.pronto;
  $("#btnReiniciarTopo").classList.toggle("hide", !on);
  $("#btnAuto").textContent = statusAtual.autostart ? "Desativar início automático" : "Ativar início automático";
  $("#btnAuto").className = statusAtual.autostart ? "" : "pri";
  $("#btnAutoAgora").classList.toggle("hide", !statusAtual.autostart || on);
  $("#a_nav").innerHTML = statusAtual.navegador ? `${ic("check")}Navegador instalado` : "Instalar navegador";
  $("#a_ml").innerHTML = statusAtual.sessao_ml ? `${ic("check")}Login no ML feito (refazer)` : "Login no Mercado Livre";

  $("#sBotDot").className = "dot" + (on?" on":"");
  $("#sBot").textContent = on ? "Rodando" : "Desligado";
  $("#sBotDs").textContent = on ? (statusAtual.bot_em_segundo_plano ? "Em segundo plano" : "Iniciado pelo painel")
                                : (statusAtual.pronto ? "Pronto para ligar" : "Falta configurar o Telegram");
  $("#sAuto").textContent = statusAtual.autostart ? "Ativo" : "Desativado";
  $("#sAutoDs").textContent = statusAtual.autostart ? "Liga junto com o Windows" : "Ative em Ferramentas";
  desenharResumo();
}

function desenharResumo(){
  const ativos = CANAIS.filter(c=>c.ativo);
  $("#sCanais").textContent = CANAIS.length ? `${ativos.length} de ${CANAIS.length}` : "—";
  const wpp = ativos.filter(c=>c.whatsapp_grupo && c.whatsapp_ativo!==false).length;
  const tg = ativos.filter(c=>c.telegram_ativo!==false).length;
  $("#sCanaisDs").textContent = CANAIS.length ? `${tg} no Telegram, ${wpp} no WhatsApp` : "Nenhum canal criado";
  $("#navCanais").textContent = CANAIS.length ? ativos.length : "";
  const e = WPP.estado;
  const [txt, cls, ds] = !WPP.configurado ? ["Não configurado", "", "Configure na seção WhatsApp"]
    : e === "open" ? ["Conectado", " on", "Número pareado e online"]
    : e === "connecting" ? ["Conectando", " warn", "Aguardando o WhatsApp"]
    : e === "erro" ? ["Sem resposta", " err", "A Evolution API está rodando?"]
    : e ? ["Desconectado", " err", "Gere o QR code de novo"] : ["Verificando", "", ""];
  $("#sWpp").textContent = txt; $("#sWppDot").className = "dot" + cls; $("#sWppDs").textContent = ds;
  $("#w_dot").className = "dot" + cls;
}

async function puxarLogs(){
  const [lb, la] = await Promise.all([
    fetch("/api/logs?bot").then(r=>r.json()),
    fetch("/api/logs?acao").then(r=>r.json()),
  ]);
  if(lb.linhas.length){ const e=$("#logBot"); const b=e.scrollTop+e.clientHeight>=e.scrollHeight-30;
    e.textContent = lb.linhas.join("\n"); if(b) e.scrollTop = e.scrollHeight; }
  if(la.linhas.length){ const e=$("#logAcao"); const b=e.scrollTop+e.clientHeight>=e.scrollHeight-30;
    e.textContent = la.linhas.join("\n"); if(b) e.scrollTop = e.scrollHeight; }
}

// ── canais ──────────────────────────────────────────────────────────
let CANAIS = [], CATALOGO = [], EDITANDO = -1, NICHOS_SEL = new Set();
const ESTILOS = {simples:"Simples", completo:"Completo", chamada:"Chamada"};

async function carregarCanais(){
  const r = await (await fetch("/api/canais")).json();
  CANAIS = r.canais || []; CATALOGO = r.catalogo || [];
  desenharCanais(); desenharResumo();
}

function nomeNicho(k){ const n = CATALOGO.find(x=>x.chave===k); return n ? n.nome : k; }
function inicial(nome){ const m = String(nome||"").match(/[A-Za-zÀ-ÿ0-9]/); return m ? m[0].toUpperCase() : "?"; }

function destino(nome, ativo, fn, i){
  const st = ativo ? "Ativo" : "Pausado";
  return `<button class="tgl ${ativo?'on':'paused'}" onclick="${fn}(${i})" title="Clique para ${ativo?'pausar':'ativar'}">
    <span class="dot${ativo?' on':' warn'}" style="box-shadow:none"></span>${nome}<span class="st">${st}</span></button>`;
}

function desenharCanais(){
  if(!CANAIS.length){
    $("#listaCanais").innerHTML = `<div class="vazio">Nenhum canal ainda. Clique em <b>Novo canal</b> para criar o primeiro.</div>`;
    return;
  }
  $("#listaCanais").innerHTML = CANAIS.map((c,i)=>{
    const tags = c.nichos.map(k=>`<span class="tag">${esc(nomeNicho(k))}</span>`).join("")
      + (c.palavras.length ? `<span class="tag">${c.palavras.length} palavra(s)-chave</span>` : "")
      + (c.estilo_post ? `<span class="tag ac">Visual: ${esc(ESTILOS[c.estilo_post]||c.estilo_post)}</span>` : "")
      + (c.aceitar_sem_desconto ? `<span class="tag">Aceita sem desconto</span>` : "")
      + (c.aceitar_lider ? `<span class="tag">Aceita MercadoLíder</span>` : "")
      + (c.ml_etiqueta || c.amazon_tag ? `<span class="tag">Métricas separadas</span>` : "")
      + (c.cupom ? `<span class="tag">Cupom ${esc(c.cupom)}</span>` : "")
      + (!c.nichos.length && !c.palavras.length ? `<span class="tag warn">Sem filtro: posta de tudo</span>` : "");
    const dests = destino("Telegram", c.telegram_ativo!==false, "alternarTelegram", i)
      + (c.whatsapp_grupo ? destino("WhatsApp", c.whatsapp_ativo!==false, "alternarWhatsapp", i) : "");
    return `<div class="canal ${c.ativo?'':'off'}">
      <div class="av">${esc(inicial(c.nome))}</div>
      <div style="min-width:0">
        <div class="nm">${esc(c.nome)} ${c.ativo?'':'<span class="tag warn" style="margin:0">Canal pausado</span>'}</div>
        <div class="sub mono">${esc(c.chat_id)}${c.whatsapp_grupo ? " · " + esc(c.whatsapp_grupo) : ""}</div>
        <div class="tags">${tags}</div>
      </div>
      <div class="lado">
        <div class="dest">${dests}</div>
        <div class="acoes">
          <button class="sm" onclick="testarCanal(${i})">${ic("send")}Testar</button>
          <button class="sm" onclick="editarCanal(${i})">${ic("edit")}Editar</button>
          <button class="sm" onclick="alternarCanal(${i})">${c.ativo ? ic("pause")+"Pausar" : ic("play")+"Ativar"}</button>
          <button class="sm icon danger" onclick="excluirCanal(${i})" title="Excluir canal">${ic("trash")}</button>
        </div>
      </div></div>`;
  }).join("");
}

function desenharNichos(){
  $("#nichosGrid").innerHTML = CATALOGO.map(n =>
    `<div class="nicho${NICHOS_SEL.has(n.chave)?' on':''}" data-k="${n.chave}" onclick="toggleNicho('${n.chave}')">
       <span class="bx">${ic("check")}</span><span>${esc(n.nome)}</span>
     </div>`).join("");
}
function toggleNicho(k){
  const n = CATALOGO.find(x=>x.chave===k);
  if(NICHOS_SEL.has(k)) NICHOS_SEL.delete(k);
  else {
    NICHOS_SEL.add(k);
    if(n && n.desconto_sugerido && !$("#c_desc").value){
      $("#c_desc").value = n.desconto_sugerido;
      toast(`Desconto mínimo sugerido para ${n.nome}: ${n.desconto_sugerido}%`);
    }
  }
  document.querySelector(`.nicho[data-k="${k}"]`).classList.toggle("on");
}

function abrirForm(c, idx){
  EDITANDO = idx;
  $("#fcTitulo").textContent = idx<0 ? "Novo canal" : `Editar canal: ${c.nome}`;
  $("#c_emoji").value = c.emoji; $("#c_nome").value = c.nome; $("#c_chat").value = c.chat_id;
  $("#c_palavras").value = c.palavras.join(", "); $("#c_excluir").value = c.excluir.join(", ");
  $("#c_desc").value = c.desconto_minimo ?? ""; $("#c_max").value = c.max_posts_por_ciclo ?? "";
  $("#c_semdesc").checked = !!c.aceitar_sem_desconto;
  $("#c_lider").checked = !!c.aceitar_lider;
  $("#c_mletq").value = c.ml_etiqueta || ""; $("#c_amztag").value = c.amazon_tag || ""; $("#c_cupom").value = c.cupom || "";
  $("#c_cupom_desc").value = c.cupom_desconto || "";
  $("#c_wpp").value = c.whatsapp_grupo || "";
  $("#c_telegram_ativo").checked = c.telegram_ativo !== false;
  $("#c_whatsapp_ativo").checked = c.whatsapp_ativo !== false;
  $("#c_estilo").value = c.estilo_post || "";
  NICHOS_SEL = new Set(c.nichos); desenharNichos();
  $("#idsBoxCanal").classList.add("hide");
  $("#formCanal").classList.remove("hide");
  $("#drawerBody").scrollTop = 0;
  setTimeout(()=>$("#c_nome").focus(), 50);
}
function novoCanal(){
  abrirForm({emoji:"📢",nome:"",chat_id:"",nichos:[],palavras:[],excluir:[],desconto_minimo:null,max_posts_por_ciclo:null,ativo:true,whatsapp_grupo:"",telegram_ativo:true,whatsapp_ativo:true,estilo_post:""}, -1);
}
function editarCanal(i){ abrirForm(CANAIS[i], i); }
function fecharForm(){ $("#formCanal").classList.add("hide"); EDITANDO = -1; }
document.addEventListener("keydown", e => { if(e.key==="Escape" && !$("#formCanal").classList.contains("hide")) fecharForm(); });

async function gravarCanais(msg){
  const r = await (await fetch("/api/canais",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({canais:CANAIS})})).json();
  if(r.erro){ toast(r.erro,true); return false; }
  toast(msg);
  if(statusAtual.bot_rodando) $("#avisoReiniciar").classList.remove("hide");
  await carregarCanais(); atualizar();
  return true;
}

async function salvarCanal(){
  const lista = t => t.split(/[,\n]/).map(x=>x.trim()).filter(Boolean);
  const num = v => v===""? null : parseInt(v,10);
  const antigo = EDITANDO>=0 ? CANAIS[EDITANDO] : null;
  const c = {
    id: antigo ? antigo.id : "", ativo: antigo ? antigo.ativo : true,
    emoji: $("#c_emoji").value.trim() || "📢", nome: $("#c_nome").value.trim(), chat_id: $("#c_chat").value.trim(),
    nichos: [...NICHOS_SEL], palavras: lista($("#c_palavras").value), excluir: lista($("#c_excluir").value),
    desconto_minimo: num($("#c_desc").value), max_posts_por_ciclo: num($("#c_max").value),
    aceitar_sem_desconto: $("#c_semdesc").checked,
    aceitar_lider: $("#c_lider").checked,
    ml_etiqueta: $("#c_mletq").value.trim(), amazon_tag: $("#c_amztag").value.trim(), cupom: $("#c_cupom").value.trim(),
    cupom_desconto: num($("#c_cupom_desc").value) || 0,
    whatsapp_grupo: $("#c_wpp").value.trim(),
    telegram_ativo: $("#c_telegram_ativo").checked,
    whatsapp_ativo: $("#c_whatsapp_ativo").checked,
    estilo_post: $("#c_estilo").value,
  };
  if(!c.nome || !c.chat_id){ toast("Preencha o nome e o ID do canal.", true); return; }
  if(!c.nichos.length && !c.palavras.length &&
     !confirm("Este canal está sem nicho e sem palavras-chave: vai postar ofertas de TUDO. Continuar?")) return;
  const copia = CANAIS.slice();
  if(EDITANDO>=0) CANAIS[EDITANDO] = c; else CANAIS.push(c);
  if(await gravarCanais("Canal salvo.")) fecharForm(); else CANAIS = copia;
}

async function alternarCanal(i){ CANAIS[i].ativo = !CANAIS[i].ativo; await gravarCanais(CANAIS[i].ativo ? "Canal ativado." : "Canal pausado."); }
async function alternarTelegram(i){
  CANAIS[i].telegram_ativo = CANAIS[i].telegram_ativo === false;
  await gravarCanais(CANAIS[i].telegram_ativo ? "Telegram ativado." : "Telegram pausado.");
}
async function alternarWhatsapp(i){
  CANAIS[i].whatsapp_ativo = CANAIS[i].whatsapp_ativo === false;
  await gravarCanais(CANAIS[i].whatsapp_ativo ? "WhatsApp ativado." : "WhatsApp pausado.");
}
async function excluirCanal(i){
  if(!confirm(`Excluir o canal "${CANAIS[i].nome}"? (O canal no Telegram não é afetado; só o bot deixa de postar nele.)`)) return;
  CANAIS.splice(i,1); await gravarCanais("Canal excluído.");
}
async function testarCanal(i){
  const r = await (await fetch("/api/canal-teste",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({chat_id:CANAIS[i].chat_id, nome:CANAIS[i].nome})})).json();
  if(r.ok) toast("Mensagem de teste enviada. Confira o canal."); else toast(r.erro || "Falhou.", true);
}
async function reiniciarBot(){
  $("#avisoReiniciar").classList.add("hide");
  $("#btnReiniciarTopo").classList.add("hide");
  await fetch("/api/stop",{method:"POST"}); await new Promise(r=>setTimeout(r,1500));
  await fetch("/api/start",{method:"POST"}); toast("Bot reiniciado."); atualizar();
}

async function alternarAuto(){
  const acao = statusAtual.autostart ? "remover" : "instalar";
  const r = await (await fetch("/api/autostart",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({acao})})).json();
  if(!r.ok){ toast(r.erro || "Não consegui alterar.", true); return; }
  toast(acao==="instalar" ? "Ativado. O bot vai iniciar sozinho quando você entrar no Windows." : "Início automático desativado.");
  atualizar();
}
async function iniciarAgora(){
  const r = await (await fetch("/api/autostart",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({acao:"iniciar"})})).json();
  toast(r.ok ? "Iniciando em segundo plano. Aguarde alguns segundos." : (r.erro || "Falhou."), !r.ok);
  setTimeout(atualizar, 4000);
}

// ── WhatsApp (Evolution API) ────────────────────────────────────────
async function carregarWpp(){
  const c = await (await fetch("/api/whatsapp")).json();
  WPP.configurado = !!c.configurado;
  $("#w_url").value = c.base_url || ""; $("#w_instance").value = c.instance || "";
  $("#w_apikey").placeholder = c.apikey__set ? "•••••• preenchida, deixe em branco para manter" : "";
  $("#w_tick").innerHTML = c.apikey__set ? `<span class="chip-ok">${ic("check")}preenchida</span>` : "";
  $("#w_status").textContent = c.configurado ? "Configurado." : "Preencha e salve os campos para começar.";
  if(c.configurado) estadoWpp();
  desenharResumo();
}
async function estadoWpp(){
  if(!WPP.configurado) return;
  try{
    const r = await (await fetch("/api/whatsapp-acao",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({nome:"status"})})).json();
    WPP.estado = r.erro ? "erro" : (r.estado || "desconhecido");
  }catch(e){ WPP.estado = "erro"; }
  const rot = {open:"Conectado e online.", connecting:"Conectando…", close:"Desconectado. Gere o QR code de novo.", erro:"A Evolution API não respondeu."};
  $("#w_status").textContent = rot[WPP.estado] || ("Status: " + WPP.estado);
  desenharResumo();
}
async function salvarWpp(){
  const body = {base_url: $("#w_url").value.trim(), instance: $("#w_instance").value.trim(), apikey: $("#w_apikey").value.trim()};
  await fetch("/api/whatsapp",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  $("#w_apikey").value = "";
  toast("Configuração do WhatsApp salva.");
  await carregarWpp();
}
async function acaoWpp(nome){
  $("#w_status").textContent = "Processando…";
  const r = await (await fetch("/api/whatsapp-acao",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({nome})})).json();
  if(r.erro){ $("#w_status").textContent = "Erro: " + r.erro; toast(r.erro, true); return; }
  if(nome==="criar-instancia") $("#w_status").textContent = "Instância criada. Gere o QR code para parear.";
  else if(nome==="status"){ WPP.estado = r.estado || "desconhecido"; estadoWpp(); }
  else if(nome==="desconectar"){ $("#w_qrbox").innerHTML = ""; estadoWpp(); }
}
async function conectarWpp(){
  $("#w_status").textContent = "Gerando QR code…";
  const r = await (await fetch("/api/whatsapp-acao",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({nome:"conectar"})})).json();
  if(r.erro){ $("#w_status").textContent = "Erro: " + r.erro; toast(r.erro, true); return; }
  if(!r.qr){ $("#w_status").textContent = "Não veio QR code: a instância já deve estar conectada."; estadoWpp(); return; }
  const src = r.qr.startsWith("data:") ? r.qr : "data:image/png;base64," + r.qr;
  $("#w_qrbox").innerHTML = `<img class="qr" src="${src}">`;
  $("#w_status").textContent = "Escaneie no WhatsApp do celular: Aparelhos conectados, Conectar um aparelho.";
}
async function testarWpp(){
  const grupo = $("#w_testegrupo").value.trim();
  if(!grupo){ toast("Informe o JID do grupo para testar.", true); return; }
  const r = await (await fetch("/api/whatsapp-acao",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({nome:"testar", grupo})})).json();
  if(r.erro){ toast(r.erro, true); return; }
  toast("Mensagem de teste enviada. Confira o grupo.");
}

let toastT;
function toast(msg,err){ const t=$("#toast"); $("#toastTxt").textContent=msg; t.className="toast show"+(err?" err":"");
  clearTimeout(toastT); toastT=setTimeout(()=>t.className="toast"+(err?" err":""),3400); }

icones();
irPara(location.hash.slice(1) || "geral");
window.addEventListener("hashchange", () => irPara(location.hash.slice(1)));
carregarCfg(); carregarCanais(); carregarWpp(); atualizar(); puxarLogs();
setInterval(atualizar, 2500);
setInterval(puxarLogs, 1500);
setInterval(estadoWpp, 30000);
</script>
</body>
</html>
"""
