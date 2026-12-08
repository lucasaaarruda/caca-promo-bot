"""Banco de frases de chamada para o estilo de post "chamada" (a frase em CAIXA ALTA no topo do post).

Como funciona:
- Cada nicho tem o seu banco (BANCOS): o canal só usa os grupos dos nichos dele. Assim "bota" vira frase de rodeio
  no Country e de EPI no Ferramentas, e um perfume nunca recebe frase de carro.
- O título do produto é comparado com as palavras-chave de cada grupo. Vence o grupo cuja palavra aparece MAIS CEDO
  no título (o produto quase sempre vem primeiro: "Politriz ... 2 Baterias" é politriz). Empate: vale a ordem da lista.
  Grupos FRACOS (ex.: "pneu", "perfume") só valem se nenhum outro bater.
- Dentro do grupo, a frase é sorteada de forma fixa por produto (o mesmo produto sempre recebe a mesma frase).
- Nenhum grupo bateu: usa as genéricas do nicho mais as neutras.
- Palavras-chave: minúsculas e sem acento; batem com o começo da palavra ("lampada" pega "lampadas").
- {conto} vira o preço arredondado em "X CONTO" ("21 CONTO"); {conto_mais} é o próximo múltiplo de 5 acima do preço
  ("MENOS DE 25 CONTO"). Frases com eles só valem até R$ 150. {pct} é o desconto; só vale com 10% ou mais.

Para incluir frases ou grupos novos, edite as listas abaixo e reinicie o bot.
"""
import hashlib
import math
import re
import unicodedata

Grupo = tuple[tuple[str, ...], list[str]]

# ═══ AUTOMOTIVO ══════════════════════════════════════════════════════
# lavagem: o grupo "vonixx" (marca) usa as mesmas frases
_CHAVES_LAVAGEM = ("shampoo", "lava auto", "espuma", "detalhamento", "lavagem", "lavar carro", "lava carro",
                   "estetica automotiva", "limpa", "limpar", "limpeza", "higienizador", "estopa")
_FRASES_LAVAGEM = [
    "VOCÊ GASTA MUITO MAIS LAVANDO O CARRO FORA DE CASA!",
    "TRAZENDO A ESTÉTICA PRA SUA CASA!",
    "NÃO PRECISA FALIR PRA DEIXAR SEU CARRO BRILHANDO! 🤣",
    "TÁ MUITO BARATO DEIXAR O CARRO PARECENDO NOVO!",
    "O VIZINHO VAI PEDIR EMPRESTADO. A RESPOSTA É NÃO",
    "PRA BRILHAR MAIS QUE O CARRO DO CUNHADO",
    "O CUNHADO VAI QUERER UM IGUAL",
    "SEU CARRO VAI FICAR UM BRINCO",
    "SEU CARRO VAI SER O MAIS LIMPO DA RUA!",
    "SEGREDO QUE O SEU LAVA RÁPIDO NÃO QUER QUE VOCÊ SAIBA",
    "NUNCA MAIS VOCÊ SAI COM CARRO SUJO!",
    "SEU CARRO MAIS LIMPO E SEU BOLSO AGRADECE!",
    "LAVAGEM QUE RENDE E DURA!",
    "MUITO MAIS BARATO QUE LAVAR FORA DE CASA!",
    "SEU CARRO SEMPRE LIMPO 🫡",
    "O LAVA JATO VAI SENTIR SUA FALTA",
    "KIT:TUDO QUE VOCÊ PRECISA EM UM KIT SÓ",
    "KIT:TEM PRODUTO PRA CADA PARTE DO SEU CARRO!",
    "KIT:COM UM KIT DESSE IMPOSSÍVEL SEU CARRO FICAR SUJO!",
    "KIT:O KIT QUE VOCÊ PRECISA NA SUA GARAGEM!",
    "KIT:VAI DAR ATÉ VONTADE DE LAVAR O CARRO COM TUDO ISSO!",
    "DUPLA:A DUPLA QUE DÁ CONTA DE QUALQUER SUJEIRA! 🏆",
    "DUPLA:SUA LAVAGEM NÃO PODE FICAR SEM ESSA DUPLA AQUI",
    "DUPLA:SEU CARRO NÃO PODE VIVER SEM ESSES DOIS!",
]

AUTOMOTIVO: list[Grupo] = [
    # arrefecimento e combustível
    (("radiador", "aditivo para radiador", "aditivo radiador", "arrefecimento", "liquido de arrefecimento",
      "agua desmineralizada"), [
        "MELHOR PAGAR {conto} DO QUE FERVER O RADIADOR",
        "RADIADOR FERVENDO NO MEIO DA ESTRADA? NUNCA MAIS",
        "RADIADOR SAUDÁVEL, MOTOR FRIO",
        "SE FOR PRA FERVER, QUE SEJA A ÁGUA DO CAFÉ, NÃO O MOTOR! 😂",
        "SEU CARRO NÃO PODE FICAR COM SEDE!",
        "O PONTEIRO DA TEMPERATURA AGRADECE",
    ]),
    (("aditivo combustivel", "aditivo de combustivel", "aditivo para combustivel", "aditivos combustivel",
      "aditivos de combustivel", "aditivo diesel", "aditivo gasolina", "limpa bico", "limpa bicos",
      "descarbonizante"), [
        "PROS SEUS BICOS ENGASGADOS",
        "NÃO VAI DEIXAR GASOLINA RUIM ACABAR COM SEU TANQUE",
        "ANTES INVESTIR NUM DESSE QUE TROCAR OS BICOS...",
        "SEU TANQUE MERECE TRATAMENTO DE QUALIDADE!",
        "PRO CARRO PARAR DE FICAR FALHANDO!",
        "DANDO UMA GERAL NO SISTEMA DE INJEÇÃO 😎",
        "MOTOR LIMPO, CONSUMO NO LUGAR",
    ]),
    # pneu
    (("remendo", "reparo de pneu", "reparo pneu", "kit reparo", "macarrao", "selante", "vacina de pneu"), [
        "PNEU FURADO NÃO VAI MAIS ESTRAGAR SEU DIA",
        "O BORRACHEIRO MAIS PERTO AGORA É VOCÊ",
        "FURO NO PNEU? RESOLVE NA ESTRADA",
        "ESSE AQUI NÃO TE DEIXA NA MÃO",
    ]),
    (("compressor", "calibrador", "enche pneu", "encher pneu", "inflador", "bomba de ar", "bomba eletrica"), [
        "CALIBRAR O PNEU SEM PRECISAR IR NO POSTO",
        "VAI CALIBRAR SEU PNEU EM QUALQUER LUGAR!",
        "PRATICIDADE PRA CALIBRAR ONDE VOCÊ QUISER!",
        "JÁ PASSOU DA HORA DE CALIBRAR",
        "NUNCA MAIS PEGUEI FILA PRA CALIBRAR DEPOIS QUE COMPREI O MEU 🤣",
        "🏆 O ACESSÓRIO MAIS ÚTIL PRA TER NO SEU CARRO! 🏆",
        "PNEU MURCHO DE MANHÃ? RESOLVE NA GARAGEM",
    ]),
    (("pneu",), [
        "PNEU BOM É SEGURANÇA, NÃO É LUXO",
        "CARECA SÓ SE FOR O CABELO, O PNEU NÃO",
        "BORRACHARIA NÃO É PONTO TURÍSTICO, CAMPEÃO",
        "BORA TROCAR ANTES QUE VOCÊ SEJA PARADO NA BLITZ 🤣",
        "VAI VIAJAR COM OS PNEUS CARECAS? E A BLITZ? 🤔",
        "SAPATOS NOVOS PRO SEU CARRO 💪",
        "TEM MEDO DE ANDAR NA CHUVA? É CULPA DOS PNEUS!",
        "🔥 SEGURANÇA MÁXIMA USANDO UM DESSE 🔥",
        "CADÊ O PESSOAL PRECISANDO DE {aro}?",
        "🔥 OPORTUNIDADE PRA GALERA DO {aro} 🔥",
        "NÃO VAI COLOCAR QUALQUER {aro} NO SEU CARRO NÉ?",
        "TÁ ANDANDO DE {aro} CARECA?",
        "VAI PERDER {aro} POR ESSE PREÇO?",
        "PAR:O PAR TÁ BARATINHO 🙏",
        "PAR:TROCANDO O PARZIN COM DESCONTO 🫡",
        "PAR:PRECISANDO DE UM PAR DE {aro}?",
        "PAR:TROCANDO SEU PAR DE {aro} 🔥",
        "JOGO4:PRECINHO PRA TROCAR TODOS DE UMA VEZ!!!",
        "JOGO4:JÁ TÁ NA HORA DE TROCAR O JOGO TODO, PARCEIRO!",
        "JOGO4:TROCANDO LOGO OS 4 DE UMA VEZ!",
    ]),
    # criança
    (("cadeirinha", "cadeira de carro", "cadeira infantil", "cadeira para carro", "assento de elevacao",
      "assento elevacao", "booster", "bebe conforto"), [
        "O PASSAGEIRO MAIS IMPORTANTE VIAJA SEGURO",
        "SEGURANÇA DO PEQUENO NÃO TEM PREÇO... MAS ESSE TÁ ÓTIMO",
        "ISOFIX, CONFORTO E O FILHOTE PROTEGIDO",
        "VIAGEM TRANQUILA PRA VOCÊ E PRO BEBÊ",
    ]),
    # chuva e vidro
    (("palheta", "limpador de parabrisa", "limpador parabrisa", "rain x", "repelente de chuva", "repelente de agua",
      "glaco", "cristalizador"), [
        "DIRIGIR NA CHUVA NÃO PRECISA SER UMA PROVA DE FÉ",
        "QUANDO CHOVE VOCÊ LEMBRA DA IMPORTÂNCIA!",
        "PALHETA NOVA ANTES DA CHUVA DE VERÃO",
        "ÁGUA NO VIDRO NUNCA MAIS SERÁ UM PROBLEMA",
        "SE A PALHETA TÁ CANTANDO, TÁ NA HORA DE TROCAR",
    ]),
    (("anti embacante", "antiembacante", "anti fog", "antifog", "desembacador"), [
        "TEM QUE SEMPRE LIGAR O AR PRA DESEMBAÇAR O VIDRO?",
        "VIDRO EMBAÇADO NUNCA MAIS",
    ]),
    (("limpa vidro", "limpa vidros", "limpador de vidro", "limpador de vidros", "kit vidro", "restaurador de vidro",
      "restaurador de vidros", "polidor de vidro", "polidor de vidros", "removedor de chuva acida", "prizm"), [
        "TÁ NA HORA DE DAR UM TALENTO NOS VIDROS!",
        "SOLUÇÃO PRA VIDRO ENCARDIDO!",
        "O JEITO CERTO DE LIMPAR SEUS VIDROS!",
        "TALENTO NÃO É SÓ NA LATARIA!",
        "VAI ME DIZER QUE VOCÊ LIMPA OS VIDROS COM SHAMPOO? 🤔",
        "PASSE O PRODUTO CERTO NOS SEUS VIDROS 🫵",
    ]),
    (("insulfilm", "quebra-sol", "quebra sol", "protetor solar para", "parasol"), [
        "PARE DE QUEIMAR A MÃO NO VOLANTE",
        "A MELHOR COMPRA PRO SEU CARRO NESSE CALORZÃO! 🫵",
        "SOL NO PAINEL FAZ OS PLÁSTICOS PERDEREM COR 😭",
        "ENTRAR NO CARRO NO SOL NÃO PRECISA SER UMA SAUNA",
    ]),
    # proteção e acabamento
    (("capa chave", "capa de chave", "capa para chave", "chaveiro", "capinha de chave"), [
        "SUA CHAVE COM CARA DE NOVA",
        "CHAVE PROTEGIDA E CONTROLE SEM RISCO",
        "DETALHE QUE TODO DONO DE CARRO CURTE",
    ]),
    (("capa protetora", "capa para carro", "capa de carro", "capa automotiva", "capa cobrir", "capa para cobrir"), [
        "VOCÊ NÃO VAI QUERER SEU CARRO DESBOTADO!",
        "PROTEJA SEU CARRO DO SOL E DA CHUVA",
        "O JEITO MAIS BARATO DA LIMPEZA DURAR POR MAIS TEMPO! 🧼",
        "SOL, CHUVA E COCÔ DE PASSARINHO: TÔ FORA",
    ]),
    (("capa de volante", "capa volante"), [
        "VOLANTE NOVO SEM PAGAR CARO",
        "VOLANTE GASTO ENTREGA A IDADE DO CARRO",
    ]),
    (("capa de banco", "capa banco", "capas de banco", "capa protetora banco", "capa para banco"), [
        "PRA CARONA ENTRAR E ELOGIAR",
        "BANCO MANCHADO NUNCA MAIS",
        "INTERIOR COM CARA DE CARRO NOVO",
        "CACHORRO NO BANCO DE TRÁS SEM SUJEIRA",
    ]),
    (("tapete",), [
        "ESSE É O MAIS FÁCIL DE LIMPAR! 😎",
        "TAPETE NOVO, CARRO COM CARA DE ZERO",
        "BARRO NO ASSOALHO? AQUI NÃO",
    ]),
    (("retoque", "caneta", "removedor de riscos", "remove riscos", "tira risco", "tinta spray", "pintura"), [
        "O JEITO MAIS RÁPIDO DE DISFARÇAR OS RISCOS!",
        "VAI PAGAR CARO PRA COBRIR UM RISQUINHO?",
        "PINTURA NOVA SEM PASSAR NO FUNILEIRO",
    ]),
    (("calota", "calotas"), [
        "E VOCÊ AÍ ANDANDO DE RODA DE FERRO",
        "RODA DE CARA NOVA GASTANDO POUCO",
        "SEU CARRO DE CARA NOVA!",
    ]),
    (("lanterna traseira", "retrovisor", "moldura", "parachoque", "para-choque", "grade", "ponteira", "escapamento",
      "escape", "spoiler", "aerofolio", "friso", "emblema", "soleira"), [
        "VISUAL NOVO PRO SEU CARRO",
        "PEQUENO DETALHE, CARRO COM OUTRA CARA",
        "PRA DEIXAR O CARRO DO SEU JEITO",
    ]),
    # diagnóstico e elétrica
    (("scanner", "obd", "elm327", "elm 327"), [
        "PRA DESCOBRIR O QUE A LUZ DO PAINEL QUER",
        "ANTES DE IR NO MECÂNICO, PERGUNTA PRO SCANNER",
        "LUZ ACESA NO PAINEL NÃO É MAIS MISTÉRIO",
    ]),
    (("power bank", "powerbank", "carregador portatil", "bateria portatil", "bateria externa"), [
        "BATERIA EXTRA NO BOLSO",
        "AGORA VOCÊ CARREGA SEU CELULAR NO BOLSO!",
        "CELULAR COM 1% NUNCA MAIS",
    ]),
    (("bateria moto", "bateria de moto", "bateria para moto"), [
        "SUA MOTO NÃO VAI TE DEIXAR NA MÃO",
        "MOTO PEGANDO DE PRIMEIRA TODO DIA",
    ]),
    (("bateria", "auxiliar de partida", "partida", "booster de bateria", "chupeta", "cabo de bateria", "terminal",
      "carregador de bateria", "carregador inteligente"), [
        "CHEGA DE PEDIR CHUPETA PRO COLEGUINHA",
        "NUNCA MAIS PEÇA CHUPETA PRO AMIGO 😳",
        "CARRO NÃO PEGA DE MANHÃ? TEM SOLUÇÃO",
        "BATERIA DE SOBRA PRO SEU CARRO",
        "BATERIA ARRIADA NÃO VAI TE DEIXAR NA MÃO",
    ]),
    (("starlink",), [
        "INTERNET EM QUALQUER LUGAR QUE VOCÊ ESTEJA!",
        "INTERNET NO MEIO DO NADA",
        "CONECTADO ATÉ ONDE O ASFALTO ACABA",
    ]),
    (("inversor", "conversor"), [
        "TOMADA 110V DENTRO DO CARRO",
        "NOTEBOOK CARREGANDO NA ESTRADA",
    ]),
    (("carregador", "usb veicular", "tomada veicular"), [
        "ACABOU A BAGUNÇA DE CABO NO PAINEL!",
        "CELULAR COM 1% NO MEIO DA VIAGEM? NUNCA MAIS",
        "BATERIA CHEIA ATÉ O FIM DA VIAGEM",
        "CARREGA RÁPIDO ENQUANTO VOCÊ DIRIGE",
    ]),
    (("suporte veicular", "suporte de celular", "suporte celular", "suporte para celular", "suporte magnetico"), [
        "CANSOU DE LEVAR MULTA?",
        "JÁ DEU DE USAR CELULAR NO VOLANTE",
        "GPS NA ALTURA DO OLHO E MÃO NO VOLANTE",
        "CHEGA DE CELULAR CAINDO NA CURVA",
    ]),
    (("camera de re", "sensor de estacionamento", "sensor de re"), [
        "NADA DE BATER O CARRO NA PAREDE!",
        "TÁ COM MEDO DE DAR RÉ, AMIGO?",
        "ATÉ VOCÊ VAI PERDER O MEDO DE DAR RÉ!",
        "BALIZA SEM SUOR",
    ]),
    (("dashcam", "camera veicular", "camera automotiva", "camera gravadora", "camera para carro", "camera wifi automotiva"), [
        "GRAVANDO TODO O SEU PERCURSO!",
        "FLAGRE TUDO NA SUA CÂMERA",
        "TODO MOTORISTA DE APP TEM UMA DESSA!",
        "DEUS TÁ VENDO VOCÊ SE GRAVANDO A 180KM/H",
        "PROVA EM VÍDEO PRA QUALQUER TRETA NO TRÂNSITO",
    ]),
    (("alarme", "trava eletrica", "rastreador", "trava de volante", "trava antifurto", "bloqueador veicular"), [
        "PRA REFORÇAR SUA SEGURANÇA",
        "SEU CARRO MAIS PROTEGIDO POR POUCO",
        "DORMIR TRANQUILO COM O CARRO NA RUA",
    ]),
    # iluminação
    (("revitalizador de farol", "revitalizador de farois", "vitrificador de farol", "vitrificador de farois",
      "restaurador de farol", "restaurador de farois", "polimento de farol"), [
        "O REMÉDIO PRO SEU FAROL AMARELADO E FOSCO",
        "VOCÊ NÃO PRECISA TROCAR O FAROL INTEIRO!!",
        "SEU FAROL TÁ PRECISANDO DE UM TAPA NO VISUAL!",
    ]),
    (("refletor", "holofote"), [
        "SUA GARAGEM VIVE ESCURA?",
        "GARAGEM ESCURA ATRAI LADRÃO",
        "PRA NÃO FICAR NENHUM CANTO ESCURO",
        "NÃO TEM PORQUE DEIXAR SEU CARRO NO ESCURO!",
    ]),
    (("lampada", "farol", "xenon", "super led", "ultra led", "led h4", "led h7", "fita led", "luz led", "pisca",
      "seta", "neblina", "milha"), [
        "FAROL AMARELO É COISA DE TIO",
        "SEU FAROL TÁ PARECENDO VELA DE ANIVERSÁRIO?",
        "FAROL BRANCO PRA ENXERGAR ATÉ O FANTASMA DA SOGRA",
        "NÃO VAI PEGAR ESTRADA COM O FAROL FRACO NÉ",
        "MAIS BARATO QUE TOMAR UMA MULTA POR FAROL QUEIMADO! 👀",
        "EU NÃO SOFRO EM ESTRADA ESCURA COM UM DESSE 🫵",
        "SEU CARRO MERECE ESSE UPGRADE",
    ]),
    # som e multimídia
    (("multimidia", "carplay", "android auto", "central multimidia"), [
        "QUASE 2027 E VOCÊ USANDO RÁDIO??? 😭",
        "RÁDIO NO CARRO É COISA DO PASSADO",
        "VAI APOSENTAR O SEU RÁDIO!",
        "WAZE NA TELA GRANDE, CELULAR NO BOLSO",
        "CARRO ANTIGO COM CARA DE NOVO",
        "UPGRADE NO PAINEL SEM GASTAR UMA FORTUNA",
    ]),
    (("alto-falante", "alto falante", "tweeter", "subwoofer", "woofer", "amplificador", "modulo", "som automotivo",
      "corneta", "driver", "triaxial", "selenium", "radio", "rca", "transmissor", "adaptador bluetooth", "fonte",
      "processador de audio", "caixa amplificada", "som amplificada", "caixa trio", "taramps", "stetsom"), [
        "O MEU ANTIDEPRESSIVO É SOM ALTO!!! 😎",
        "É MUITO BOM TER UM CARRO COM SOMZÃO!!!",
        "SÓ FALTA SEU SOM DEIXAR DE SER ORIGINAL",
        "TÁ NA HORA DE TER UM SOM DE GENTE GRANDE",
        "É POTÊNCIA DE VERDADE PRO SEU SOM 🔥",
        "PRA FAZER O GRAVE BATER NO PEITO",
    ]),
    # limpeza
    (("snow foam", "engate snow foam", "pulverizador", "espumador", "canhao de espuma"), [
        "SEU CARRO COBERTO DE ESPUMA",
        "PRECISANDO DE ESPUMA? AQUI TEM DE SOBRA",
        "SEU SHAMPOO VAI RENDER MUITO MAIS QUE IMAGINA",
        "AGORA DÁ ATÉ GOSTO LAVAR O CARRO",
        "ESPUMA NUNCA MAIS VAI SER PROBLEMA",
        "VOCÊ VAI ME AGRADECER POR TER COMPRADO!",
    ]),
    (("lavadora", "alta pressao", "lava jato"), [
        "AINDA USANDO MANGUEIRA SEM PRESSÃO?",
        "NÃO TEM JEITO MAIS FÁCIL DE LAVAR CARRO!",
        "ALÉM DE LAVAR SEU CARRO MAIS FÁCIL, GASTA MENOS ÁGUA!!!",
        "VOU TE MOSTRAR COMO LAVA O CARRO DE VERDADE! 💪",
        "PRESSÃO QUE LIMPA ATÉ SUA CALÇADA!",
        "FIQUEI ATÉ COM VONTADE DE LAVAR O CARRO!",
        "SUA LAVAGEM VAI SER MAIS FÁCIL DO QUE IMAGINA!",
        "VAI AGUENTAR TANTA PRESSÃO?",
        "PARA DE PAGAR LAVA JATO TODA SEMANA",
    ]),
    (("soprador de ar", "soprador turbo", "soprador portatil", "soprador automotivo", "secador automotivo"), [
        "SECANDO O CARRO DO JEITO MAIS RÁPIDO POSSÍVEL!",
        "PRA VOCÊ NUNCA MAIS SOFRER COM TOALHA!",
        "PRA QUE PERDER TEMPO E ENERGIA?",
    ]),
    (("extratora", "higienizadora"), [
        "SEUS ESTOFADOS VOLTAM A TER COR!",
        "ESTOFADO SUJO É COISA DO PASSADO",
        "QUERO VER TODOS OS SEUS ESTOFADOS LIMPINHOS",
    ]),
    (("aspirador",), [
        "TIRANDO A SUJEIRA DOS SEUS TAPETES SEM ESFORÇO!",
        "SUJEIRA NENHUMA FICA PRESA NO SEU CARRO AGORA",
        "AGORA NÃO TEM MAIS DESCULPINHA",
        "ADEUS FARELO DE BOLACHA NO BANCO",
        "AREIA DA PRAIA NO TAPETE? RESOLVIDO",
    ]),
    (("cheirinho", "aromatizante", "aromatizador", "odorizador", "perfume automotivo", "perfume para carro"), [
        "CARRO COM CHEIRO DE NOVO É OUTRO NÍVEL!",
        "SEU CARRO CHEIROSO POR MESES!",
        "TODO MUNDO VAI QUERER SABER QUAL PERFUME SEU CARRO USA",
        "CHEIRINHO DE CARRO NOVO",
        "PRA ACABAR COM O CHEIRO DE CACHORRO MOLHADO",
    ]),
    (("politriz", "polidora", "polidor eletrico", "lixadeira polidora"), [
        "POLIR EM CASA NÃO É DIFÍCIL COM UMA DESSA!",
        "SUBINDO UM DEGRAU NO DETALHAMENTO CASEIRO 😎",
        "ACABARAM OS RISCOS NA SUA LATARIA!",
        "O RESPONSÁVEL POR DEIXAR SEU CARRO UM BRINCO",
        "PRA DEIXAR SEU CARRO COM CARA DE NOVO!",
    ]),
    (("cera", "polidor", "massa de polir", "polir", "boina", "vitrificador", "verniz", "coating", "polimento",
      "composto", "carnauba"), [
        "SEU CARRO SUJO TÁ FALANDO MAL DE VOCÊ NA RUA",
        "SEU XODÓ MERECE UM ACABAMENTO PROFISSIONAL!",
        "CARRO SUJANDO POUCOS DIAS DEPOIS DE LAVAR? É FALTA DE CERA!",
        "ÓTIMA PRA DAR AQUELE BRILHO DEPOIS DE LAVAR!",
        "AGORA SUA PINTURA VAI FICAR LISA!",
        "POLIMENTO PROFISSIONAL FEITO NA SUA CASA!",
        "BRILHO DE CARRO ZERO SEM SAIR DE CASA",
        "ESPELHADO A PONTO DE VER O PRÓPRIO REFLEXO",
    ]),
    (("pretinho", "limpa pneu", "limpador de pneu", "limpador para pneu", "renova pneu", "brilho para pneu", "delet",
      "pneu 1,5", "pneu 5l", "pneu vonixx"), [
        "PNEU ACINZENTADO? NUNCA MAIS!",
        "PNEU COM CARA DE NOVO!",
        "SEU PNEU TÁ MAIS MARROM DO QUE PRETO?",
        "NÃO ADIANTA LAVAR O CARRO E NÃO PASSAR PRETINHO!",
    ]),
    (("couro", "couros", "higicouro", "hidratante de couro"), [
        "🚨 INDISPENSÁVEL PROS BANCOS DE COURO NÃO RACHAREM!!!",
        "SOLUÇÃO PRA BANCO RESSECADO",
        "VOCÊ NÃO PRECISA TROCAR DE BANCO!",
    ]),
    (("restaurax", "restaurador de plastico", "restaurador de plasticos", "revitalizador de plastico",
      "revitalizador de plasticos", "renova plastico", "renovador de plastico", "plasticos"), [
        "PLÁSTICO RESSECADO DO PAINEL COMO NOVO",
        "SEU PAINEL VAI RESSUSCITAR DOS MORTOS!",
    ]),
    (("sintra", "limpador interno", "limpeza interna", "limpador bactericida", "estofado", "espuma magica"), [
        "O MELHOR PRODUTO PRO INTERIOR DO SEU CARRO!",
        "CARRO POR DENTRO COM CARA DE NOVO",
        "INTERIOR DO SEU CARRO TÁ PRECISANDO DE UM CUIDADO",
        "SUA INTERNA DO CARRO MERECE UM TRATAMENTO DE QUALIDADE",
    ]),
    (("microfibra", "flanela", "toalha", "pano", "panos"), [
        "QUE NUNCA FALTE MICROFIBRA 🙏",
        "USA O MESMO PANO PRO MESMO PRODUTO?",
        "CANSOU DE TORCER TOALHA POR AÍ!",
        "🔥 APROVEITA AGORA PRA RENOVAR SEUS PANOS 🔥",
        "ESSAS NÃO ARRANHAM A LATARIA",
    ]),
    (("escova", "escovas", "pincel", "pinceis", "aplicador", "aplicadores"), [
        "TÁ USANDO ESCOVINHA DE DENTE? 😂",
        "LAVAGEM BOA COMEÇA COM AS ESCOVAS CERTAS!",
        "DETALHAMENTO EM TODOS OS CANTOS DO CARRO!",
        "ADEUS SUJEIRA NO INTERIOR E NAS RODAS",
    ]),
    (("desengraxante", "desengrax", "removedor de piche", "tira piche", "removedor de cola"), [
        "NÃO AGUENTA MAIS MEXER COM GRAXA?",
        "PICHE E COLA SAEM SEM RISCAR A PINTURA",
        "VAI TIRAR SUJEIRA QUE VOCÊ NEM SABIA QUE TINHA 🤣",
    ]),
    (_CHAVES_LAVAGEM, _FRASES_LAVAGEM),
    (("vonixx",), _FRASES_LAVAGEM),  # marca no começo do título: só vale se nenhum tipo de produto bater
    # mecânica
    (("lubrificante para corrente", "lubrificante de corrente", "chain lub", "graxa para corrente"), [
        "A CORRENTE DA SUA MOTO TÁ MAIS SECA QUE SUA CONTA BANCÁRIA!",
        "CORRENTE LUBRIFICADA, RELAÇÃO DURANDO MAIS",
    ]),
    (("oleo", "lubrificante", "fluido", "filtro", "desengripante"), [
        "SUA PRÓXIMA TROCA DE ÓLEO TÁ GARANTIDA!",
        "JÁ VOU PAGAR BARATO PRA NÃO TOMAR FACADA NA REVISÃO 🙏",
        "TROCA DE ÓLEO SEM SUSTO NO PREÇO",
        "SEU MOTOR AGRADECE",
    ]),
    (("freio", "pastilha", "disco de freio", "lona de freio"), [
        "FREIO NÃO É LUGAR DE ECONOMIZAR... MAS NESSE PREÇO DÁ",
        "FREAR BEM É CHEGAR EM CASA",
    ]),
    (("amortecedor", "suspensao", "bandeja", "pivo", "bieleta", "coxim", "mola"), [
        "CHEGA DE BARULHINHO NA LOMBADA",
        "BURACO NA RUA NÃO VAI MAIS DOER NO BOLSO",
    ]),
    (("rolamento", "embreagem", "correia", "vela", "bobina", "bomba de combustivel", "bomba d'agua", "junta",
      "retentor", "sensor", "termostato", "kit embreagem", "cubo de roda", "homocinetica", "pecas"), [
        "SUA PRÓXIMA MANUTENÇÃO NO PRECINHO",
        "PEÇA BOA COM PREÇO DE OFICINA BARATA",
        "MANUTENÇÃO EM DIA, CARRO SEM SURPRESA",
    ]),
    # ferramenta de garagem (o grupo de carro também posta)
    (("chave de impacto", "chave impacto", "parafusadeira", "apertadeira"), [
        "PRA QUEM FICA PULANDO EM CIMA DE CHAVE DE RODA 🫵",
        "FAZ MAIS IMPACTO QUE SUA MÃO SOZINHA",
        "AGILIZANDO SUAS MANUTENÇÕES!",
        "ESSA NÃO PODE SAIR DO SEU LADO NA OFICINA!",
        "VAI QUEBRAR SEU GALHO NA HORA DO APERTO!",
        "KIT:COM UM KIT DESSE QUERO VER PASSAR PERRENGUE AGORA!",
    ]),
    (("jogo de ferramentas", "kit de ferramentas", "kit ferramentas", "kit ferramenta", "caixa de ferramentas",
      "jogo de chaves", "jogo de chave", "kit de chaves", "jogo de soquetes", "jogo de soquete", "kit soquete",
      "kit de soquete", "chave catraca", "chave combinada", "maleta de ferramentas"), [
        "TUDO FICA MAIS FÁCIL COM AS FERRAMENTAS CERTAS 💪",
        "GARAGEM DE RESPEITO TEM A PRÓPRIA CHAVE 10",
        "VAI RESOLVER SUA VIDA NA GARAGEM!",
        "TODO HOMEM SONHA EM TER UM KIT DESSE!",
        "A MALETA DE QUEM SABE RESOLVER B.O. 🛠️",
        "ESSE KIT SALVA SUAS MANUTENÇÕES",
        "ESSE EU DEIXO SEMPRE NO MEU CARRO 🫡",
        "SE VOCÊ MEXE NO CARRO, NÃO DÁ PRA VIVER SEM!",
        "NÃO PODE FALTAR ESSE KIT NA SUA GARAGEM!",
    ]),
    (("macaco", "cavalete", "cavaletes", "chave de roda"), [
        "PRATICIDADE PRA FUÇAR NO CARRO EM CASA 🙏",
        "VAI TRABALHAR NO CARRO DE CASA FÁCIL",
        "NÃO PRECISA MAIS FAZER FORÇA NAS MANUTENÇÕES",
        "SEU MELHOR AMIGO NA OFICINA!",
        "DIFÍCIL É FICAR SEM ISSO",
        "ESSE É PRO SERVIÇO PESADO",
        "CARRO NO ALTO PRAS MANUTENÇÕES FICAREM EM DIA",
    ]),
    (("triangulo", "extintor", "martelo de emergencia", "kit emergencia"), [
        "MAIS BARATO QUE A MULTA, AMIGÃO!",
        "ESSE SALVA DEMAIS (LITERALMENTE)",
        "ITEM QUE TODO PORTA-MALAS PRECISA TER",
        "MELHOR TER E NÃO PRECISAR DO QUE PRECISAR E NÃO TER",
    ]),
    (("guincho",), [
        "ATOLOU? O GUINCHO RESOLVE",
        "PRA QUEM ENCARA TRILHA DE VERDADE",
    ]),
    (("catraca", "cinta", "corda", "elastico", "rede de carga", "reboque"), [
        "CARREGUE QUALQUER COISA ATRÁS COM MAIS SEGURANÇA",
        "CARGA AMARRADA NÃO DÁ SUSTO NA ESTRADA",
        "PRA PRENDER A CARGA SEM PASSAR SUFOCO",
    ]),
    (("cacamba", "capota", "santo antonio", "rack de teto", "rack", "bagageiro de teto", "engate"), [
        "MAIS ESPAÇO PRA CARREGAR TUDO",
        "PICAPE PRONTA PRO TRABALHO E PRO PASSEIO",
    ]),
    (("organizador", "porta-malas", "porta malas", "lixeira", "porta copo"), [
        "LIXO NO CARRO? NUNCA MAIS",
        "PORTA-MALAS ORGANIZADO É OUTRA VIDA",
        "FIM DA BAGUNÇA DENTRO DO CARRO",
    ]),
]

# ═══ MOTO (também usado no canal Automotivo, que recebe produtos de moto) ═
MOTO: list[Grupo] = [
    (("intercomunicador", "fone para capacete", "fone de ouvido para capacete", "fone bluetooth para capacete",
      "fone de ouvido bluetooth para capacete", "headset para capacete"), [
        "MELHOR DO QUE A PATROA RECLAMAR QUE VOCÊ NÃO ATENDE",
        "AGORA VOCÊ TEM COMPANHIA NAS ENTREGAS DO DIA A DIA!",
        "GPS E MÚSICA DENTRO DO CAPACETE",
        "CONVERSA COM A GARUPA SEM PRECISAR GRITAR",
    ]),
    (("suporte de capacete", "suporte para capacete"), [
        "CAPACETE NO LUGAR E CHAVE À MÃO",
        "CAPACETE NO LUGAR CERTO, GARAGEM ORGANIZADA",
    ]),
    (("capacete",), [
        "O BÁSICO QUE NÃO DÁ PRA IGNORAR",
        "CABEÇA PROTEGIDA, ROLÊ GARANTIDO",
        "CAPACETE BOM É O MELHOR INVESTIMENTO DO MOTOCICLISTA",
        "PRA RODAR COM SEGURANÇA E ESTILO",
    ]),
    (("motocross", "trilha", "enduro", "off road", "oculos"), [
        "PRA ENCARAR A TRILHA DO JEITO CERTO",
        "BARRO, POEIRA E DIVERSÃO",
    ]),
    (("capa de chuva", "conjunto de chuva", "roupa de chuva"), [
        "CHUVA NÃO PARA O SEU ROLÊ",
        "VOCÊ PROTEGIDO DA CHUVA!",
        "O CÉU NUBLADO É UM SINAL...",
    ]),
    (("jaqueta", "bota", "luva", "segunda pele", "balaclava", "colete", "calca de moto"), [
        "PRECINHO PRA FICAR ESTILOSO",
        "CHUVA E FRIO NÃO VÃO TE PARAR",
        "EQUIPADO DOS PÉS À CABEÇA",
        "MOTOCICLISTA PROTEGIDO VOLTA PRA CASA",
    ]),
    (("trava disco", "trava de disco", "cadeado de disco", "trava de guidao", "corrente antifurto"), [
        "MOTO NA RUA SEM DOR DE CABEÇA",
        "LADRÃO VAI PROCURAR OUTRA MOTO",
    ]),
    (("bau", "bauleto", "alforje", "bagageiro"), [
        "VÃO PERGUNTAR SE PRECISAVA. PRECISAVA",
        "ESPAÇO DE SOBRA NA GARUPA",
        "LEVA TUDO SEM PRECISAR DE MOCHILA",
    ]),
    (("carenagem", "kit relacao", "relacao", "corrente", "manete", "pedaleira", "guidao", "protetor de motor",
      "slider"), [
        "QUANDO É A PRÓXIMA MANUTENÇÃO DA SUA MOTO?",
        "SUA MOTO COM CARA DE NOVA",
        "PEÇA DE MOTO SEM PREÇO DE CONCESSIONÁRIA",
    ]),
]

# ═══ AR CONDICIONADO ════════════════════════════════════════════════
AR_CONDICIONADO: list[Grupo] = [
    (("controle remoto", "controle universal", "controle para ar"), [
        "PERDEU O CONTROLE DO AR? RESOLVIDO",
        "CONTROLE NOVO SEM PAGAR O PREÇO DA ASSISTÊNCIA",
    ]),
    (("suporte para condensadora", "suporte condensadora", "kit instalacao", "tubulacao", "tubo de cobre",
      "mangueira de dreno", "bomba de dreno", "manifold", "bomba de vacuo"), [
        "INSTALAÇÃO SEM PAGAR CARO EM MATERIAL",
        "TUDO PRA INSTALAR O AR NO CAPRICHO",
    ]),
    (("limpa ar", "limpeza de ar", "higienizador", "bactericida", "limpa serpentina"), [
        "AR LIMPINHO E SEM CHEIRO DE MOFO",
        "LIMPEZA EM DIA, AR GELANDO DE NOVO",
    ]),
    (("ar condicionado", "split", "inverter", "btu", "janela"), [
        "CHEGA DE DORMIR SUANDO",
        "VERÃO CHEGANDO E O PREÇO CAINDO",
        "BTU DE SOBRA, CALOR DE MENOS",
        "QUEM TEM AR CONDICIONADO NÃO PASSA CALOR",
        "SEU QUARTO NA TEMPERATURA CERTA",
        "ESSE PREÇO TÁ GELADO",
    ]),
    (("climatizador", "ventilador", "circulador", "umidificador", "desumidificador", "purificador"), [
        "VENTO FRESCO SEM GASTAR MUITO",
        "PRA ESSE CALOR, SÓ ISSO RESOLVE",
        "AR MAIS LEVE DENTRO DE CASA",
    ]),
]

# ═══ COUNTRY ════════════════════════════════════════════════════════
COUNTRY: list[Grupo] = [
    (("cavalo", "cavalos", "equino", "equina", "ranilha", "cabresto", "sela", "baixeiro", "redea", "cabecada", "espora",
      "horse"), [
        "PRA QUEM CUIDA DO CAVALO COMO GENTE DA FAMÍLIA",
        "SEU CAVALO MERECE O MELHOR",
        "ACHADO PRA LIDA COM CAVALO",
        "CAVALO BEM CUIDADO É OUTRO NÍVEL",
        "QUEM TEM CAVALO SABE O VALOR DISSO",
    ]),
    (("calca", "jeans"), [
        "O JEANS QUE TODO COWBOY QUER NO ARMÁRIO",
        "JEANS IMPORTADO COM PREÇO DE AMIGO",
        "VESTE BEM NO RODEIO E NO DIA A DIA",
        "CALÇA DE QUALIDADE QUE AGUENTA A LIDA",
        "CORTE BOM, LAVAGEM BONITA E PREÇO CERTO",
    ]),
    (("camisa", "camiseta", "polo", "blusa", "regata"), [
        "CAMISA XADREZ É UNIFORME DE COUNTRY",
        "PRA IR NO RODEIO NO ESTILO",
        "ESTILO COUNTRY SEM GASTAR MUITO",
    ]),
    (("bota", "botina", "texana", "coturno", "chelsea", "bota cano"), [
        "BOTA BOA DURA ANOS",
        "PISADA FIRME NA LIDA E NA FESTA",
        "TEXANA NO PÉ, ESTILO NA ALMA",
    ]),
    (("chapeu",), [
        "SOL NA LIDA? CHAPÉU NA CABEÇA",
        "O CHAPÉU QUE COMPLETA O VISUAL COUNTRY",
    ]),
    (("bone",), [
        "BONÉ DE QUEM É DO AGRO",
        "PRA COMPLETAR O VISUAL COUNTRY",
    ]),
    (("cinto", "fivela"), [
        "FIVELA BONITA É ASSINATURA DE COWBOY",
        "O DETALHE QUE FECHA O VISUAL",
    ]),
    (("bolsa", "carteira", "mochila", "pochete"), [
        "BOLSA COM CARA DE RODEIO",
        "ESTILO COUNTRY ATÉ NOS ACESSÓRIOS",
    ]),
    (("jaqueta", "casaco", "colete", "moletom", "blusao"), [
        "PRO FRIO DA MADRUGADA NO RODEIO",
        "QUENTINHO E COM ESTILO",
    ]),
]

# ═══ PERFUMES ═══════════════════════════════════════════════════════
PERFUMES: list[Grupo] = [
    (("miniatura", "kit perfume", "decant", "travel size", "mini perfume"), [
        "PRA LEVAR NA BOLSA E NÃO FICAR SEM",
        "TAMANHO PEQUENO, CHEIRO GIGANTE",
    ]),
    (("body splash", "splash", "body mist", "deo colonia", "colonia", "desodorante", "hidratante", "body spray"), [
        "CHEIRINHO BOM O DIA INTEIRO GASTANDO POUCO",
        "PRA BORRIFAR SEM DÓ",
        "O CHEIRO QUE TODO MUNDO ELOGIA",
    ]),
    (("arabe", "lattafa", "armaf", "wataniah", "orientica", "maison alhambra", "alhambra", "haramain", "rasasi",
      "asdaaf", "fakhar", "yara", "khamrah", "club de nuit", "sabah", "kuf", "wazeer", "mawwal", "rayhaan", "qaed",
      "afnan", "ard al zaafaran", "zimaya", "french avenue", "fragrance world", "al rehab", "bade'e", "badee",
      "asad", "oud", "sospiro", "vulcan"), [
        "PERFUME ÁRABE QUE FIXA O DIA TODO",
        "CHEIRO DE IMPORTADO, PREÇO DE ÁRABE",
        "PROJEÇÃO QUE CHAMA ATENÇÃO NA FILA DO PÃO",
        "O ÁRABE QUE TODO MUNDO PERGUNTA O NOME",
    ]),
    (("natura", "boticario", "eudora", "granado", "phebo", "jequiti", "avon", "kaiak", "malbec", "egeo", "quasar",
      "essencial", "lily", "zaad"), [
        "O CLÁSSICO BRASILEIRO COM DESCONTO",
        "AQUELE CHEIRO QUE NÃO SAI DE MODA",
        "PERFUME NACIONAL QUE ENTREGA MUITO",
    ]),
    (("armani", "hugo boss", "boss", "paco rabanne", "rabanne", "carolina herrera", "herrera", "calvin klein",
      "azzaro", "lancome", "jean paul", "gaultier", "versace", "dior", "chanel", "ralph lauren", "montblanc",
      "invictus", "million", "acqua di gio", "eternity", "cacharel", "givenchy", "yves saint laurent", "ysl",
      "prada", "bvlgari", "nautica", "adidas", "antonio banderas", "banderas", "ferrari", "kenzo", "dolce",
      "mercedes", "tommy", "lacoste", "diesel", "carolina", "212", "good girl", "la vie est belle", "sabatini",
      "gabriela sabatini", "ciclo"), [
        "IMPORTADO ORIGINAL COM PREÇO QUE DÁ GOSTO",
        "PERFUME DE GRIFE COM DESCONTO DE VERDADE",
        "ASSINATURA DE PERFUME DE RESPEITO",
    ]),
    (("perfume", "eau de parfum", "eau de toilette", "edp", "edt", "parfum", "fragrancia"), [
        "O CHEIRO QUE MARCA PRESENÇA",
        "PERFUME BOM É ELOGIO GARANTIDO",
        "QUEM PASSA, VIRA O PESCOÇO",
    ]),
]

# ═══ FERRAMENTAS ════════════════════════════════════════════════════
FERRAMENTAS: list[Grupo] = [
    (("parafusadeira", "chave de impacto", "apertadeira", "parafusadeira de impacto"), [
        "MONTAR MÓVEL VIROU BRINCADEIRA",
        "TORQUE DE SOBRA PRA QUALQUER SERVIÇO",
        "APERTA E SOLTA SEM FORÇA NO BRAÇO",
        "APERTAR PARAFUSO NA MÃO É COISA DE DOIDO!",
        "COM UMA DESSA O SERVIÇO É BEM MENOS DEMORADO!",
        "FAZ MAIS IMPACTO QUE SUA MÃO SOZINHA",
        "VAI ELEVAR O NÍVEL DO SEU SERVIÇO!",
        "NÃO TE DECEPCIONA NA HORA DO APERTO!",
        "VAI FICAR SUA FAVORITA NA OFICINA!",
        "KIT:COM UM KIT DESSE QUERO VER PASSAR PERRENGUE AGORA!",
    ]),
    (("furadeira", "martelete", "rompedor", "perfurador", "broca", "brocas"), [
        "FURO NA PAREDE SEM CHAMAR NINGUÉM",
        "PRA PENDURAR TUDO QUE TÁ ENCOSTADO NO CANTO",
        "POTÊNCIA PRA FURAR ATÉ CONCRETO",
        "JÁ PODE PARAR DE FAZER FORÇA MANUAL",
        "PRA FAZER O TRABALHO COMPLETO! 💪",
    ]),
    (("serra", "serrote", "tico-tico", "tico tico", "esquadrejadeira", "cortadeira"), [
        "CORTE RETO SEM SOFRIMENTO",
        "MADEIRA, PISO OU AZULEJO: CORTA TUDO",
    ]),
    (("esmerilhadeira", "lixadeira", "disco de corte", "disco flap", "disco", "lixa", "plaina", "tupia", "retifica",
      "politriz", "desbaste"), [
        "ACABAMENTO DE PROFISSIONAL EM CASA",
        "PRA DEIXAR LISINHO E NO PONTO",
        "DÁ CONTA DO SERVIÇO PESADO!",
    ]),
    (("solda", "inversora", "eletrodo", "macarico", "mig", "tig", "maquina de solda"), [
        "SOLDA EM CASA SEM DEPENDER DE SERRALHEIRO",
        "FAÍSCA BOA É SERVIÇO BEM FEITO",
    ]),
    (("jogo de ferramentas", "kit de ferramentas", "kit ferramentas", "maleta", "caixa de ferramentas",
      "jogo de chaves", "jogo de soquetes", "soquete", "soquetes", "catraca", "bits", "chave combinada",
      "chave allen", "chave de fenda", "chaves", "jogo", "ferramentas", "chave"), [
        "A CAIXA DE FERRAMENTAS QUE TODA CASA PRECISA",
        "TEM CHAVE PRA TUDO AQUI",
        "O FAZ-TUDO DE CASA AGRADECE",
        "TUDO FICA MAIS FÁCIL COM AS FERRAMENTAS CERTAS 💪",
        "TODO HOMEM SONHA EM TER UM KIT DESSE!",
        "A MALETA DE QUEM SABE RESOLVER B.O. 🛠️",
        "O MAIOR CUSTO BENEFÍCIO DAS FERRAMENTAS!!!",
        "GARAGEM DE RESPEITO TEM A PRÓPRIA CHAVE 10",
        "VAI RESOLVER SUA VIDA NA GARAGEM!",
    ]),
    (("alicate", "torquimetro", "martelo", "estilete", "tesoura", "grampo", "sargento", "morsa", "torno de bancada", "lima",
      "talhadeira", "marreta", "pe de cabra", "cortador de vergalhao"), [
        "FERRAMENTA BOA DURA A VIDA INTEIRA",
        "NA HORA DO APERTO, ELA RESOLVE",
        "FERRAMENTA CERTA NA HORA CERTA, SEM GAMBIARRA",
        "MAIS ÚTIL QUE MUITO CUNHADO NA HORA DO CONSERTO!",
        "O FAMOSO BÁSICO QUE FUNCIONA",
    ]),
    (("trena", "nivel", "laser", "esquadro", "medidor", "multimetro", "detector", "paquimetro", "alicate amperimetro"), [
        "MEDIDA CERTA, SERVIÇO SEM RETRABALHO",
        "NADA TORTO NA SUA PAREDE",
    ]),
    (("botina", "bota", "luva", "mascara", "respirador", "abafador", "protetor auricular", "oculos", "capacete",
      "colete", "epi", "cinto de seguranca", "talabarte", "protetor facial", "avental"), [
        "SEGURANÇA EM PRIMEIRO LUGAR NA OBRA",
        "VOLTA PRA CASA INTEIRO TODO DIA",
        "EPI BOM É O QUE VOCÊ NEM SENTE QUE TÁ USANDO",
    ]),
    (("desempenadeira", "colher de pedreiro", "nivelador", "cortador de piso", "cortador de porcelanato",
      "riscadeira", "porcelanato", "espacador", "misturador", "betoneira", "argamassa", "prumo", "cortador",
      "ventosa"), [
        "PISO ALINHADO E ACABAMENTO DE RESPEITO",
        "A OBRA ANDA MAIS RÁPIDO COM ISSO",
    ]),
    (("pistola de pintura", "pintura", "airless", "compressor", "rolo", "pincel", "aerografo"), [
        "PINTURA LISINHA SEM MARCA DE ROLO",
        "PAREDE NOVA EM UM FIM DE SEMANA",
    ]),
    (("lavadora", "alta pressao", "aspirador", "soprador", "extratora"), [
        "LIMPEZA PESADA SEM ESFORÇO",
        "QUINTAL LIMPO EM MINUTOS",
    ]),
    (("motosserra", "moto serra", "mini motosserra"), [
        "ESSA QUEBRA UM GALHO (LITERALMENTE)",
        "QUERO VER QUEM FICA NA SUA FRENTE AGORA",
        "INDISPENSÁVEL NO MEIO DOS TRILHEIROS!",
    ]),
    (("rocadeira", "cortador de grama", "podador", "tesoura de poda", "mangueira", "pulverizador"), [
        "JARDIM EM DIA SEM PAGAR JARDINEIRO",
        "QUINTAL BONITO NO FIM DE SEMANA",
    ]),
    (("finca pino", "fixador", "rebitador", "grampeador", "pistola de cola", "cola quente", "bucha", "parafuso",
      "pistola"), [
        "FIXA EM QUALQUER LUGAR NUM PISCAR DE OLHOS",
        "SERVIÇO DE FIXAÇÃO SEM DOR DE CABEÇA",
        "ITEM OBRIGATÓRIO NA SUA BANCADA!",
        "FERRAMENTA QUE FACILITA SUA VIDA NO DIA A DIA!",
        "VOCÊ NÃO VAI MAIS CONSEGUIR VIVER SEM!",
    ]),
    (("manifold", "bomba de vacuo", "flangeador", "cortador de tubo", "vacuometro"), [
        "PRA QUEM INSTALA AR CONDICIONADO NO CAPRICHO",
        "REFRIGERAÇÃO NO PADRÃO PROFISSIONAL",
    ]),
    (("bateria", "carregador"), [
        "PRA FERRAMENTA NÃO PARAR NO MEIO DO SERVIÇO",
    ]),
    (("bancada", "organizador", "bolsa", "cinto porta", "porta ferramentas", "carrinho"), [
        "CADA FERRAMENTA NO SEU LUGAR",
        "OFICINA ORGANIZADA RENDE O DOBRO",
        "NINGUÉM QUER SABER DE OFICINA DESARRUMADA!",
    ]),
]

# ═══ PS5 / GTA VI ═══════════════════════════════════════════════════
GAMES: list[Grupo] = [
    (("controle", "dualsense", "joystick"), [
        "PLAYER 2 PRECISA DE CONTROLE TAMBÉM",
        "CONTROLE NOVO, DESCULPA A MENOS PRA PERDER",
    ]),
    (("ps5", "playstation", "console"), [
        "GTA VI CHEGANDO E VOCÊ SEM PS5?",
        "SEU PRÓXIMO CONSOLE COM PREÇO BAIXO",
    ]),
    (("gta", "jogo", "midia fisica"), [
        "PRA ZERAR NO FIM DE SEMANA",
        "LANÇAMENTO COM PREÇO DE PROMOÇÃO",
    ]),
]

# Nicho (chave do catálogo em nichos.py) -> grupos usados pelo canal
BANCOS: dict[str, list[Grupo]] = {
    "automotivo": AUTOMOTIVO + MOTO,
    "moto": MOTO + AUTOMOTIVO,
    "arcondicionado": AR_CONDICIONADO,
    "country": COUNTRY,
    "perfumes": PERFUMES,
    "ferramentas": FERRAMENTAS,
    "ps5_gta6": GAMES,
}

# Grupos genéricos demais: só valem se nenhum outro grupo bater no título
FRACOS = {("pneu",), ("vonixx",), PERFUMES[-1][0]}

# Nenhum grupo bateu: genéricas do nicho + as neutras
GENERICAS_NICHO: dict[str, list[str]] = {
    "automotivo": ["O ACHADO QUE TODO DONO DE CARRO PRECISA", "🔥 TÁ TODO MUNDO QUERENDO ESSE 🔥",
                   "POR ESSE PREÇO VOCÊ NÃO VÊ POR AÍ!", "🚨 ALERTA DE PRECINHO!!! 🚨", "SEU CARRO MERECE ESSE UPGRADE",
                   "VOCÊ VAI ME AGRADECER POR TER COMPRADO!"],
    "moto": ["ACHADO PRA QUEM VIVE EM CIMA DA MOTO", "MOTOCICLISTA, OLHA ESSE PREÇO"],
    "arcondicionado": ["CALOR NÃO É DESCULPA PRA SOFRER", "FRESQUINHO PRO VERÃO", "ESSE PREÇO TÁ GELADO"],
    "country": ["ACHADO COUNTRY DO DIA", "TODO COWBOY PRECISA VER ISSO", "ESTILO COUNTRY COM PREÇO BAIXO"],
    "perfumes": ["SEU NOVO PERFUME FAVORITO TÁ AQUI", "PRECINHO CHEIROSO", "CHEIRO BOM COM PREÇO MELHOR AINDA"],
    "ferramentas": ["FERRAMENTA BOA POR PREÇO JUSTO", "PRA QUEM GOSTA DE FAZER O PRÓPRIO SERVIÇO",
                    "MELHOR CUSTO BENEFÍCIO DO MERCADO!", "OLHA SÓ ESSE CUSTO BENEFÍCIO 🔥",
                    "🚨 ALERTA DE PRECINHO!!! 🚨"],
    "ps5_gta6": ["GAMER, OLHA ESSE PREÇO"],
}
GENERICAS = [
    "ESSE PREÇO NÃO VAI DURAR",
    "ACHADO DO DIA",
    "PRECINHO QUE DÁ GOSTO",
    "CORRE QUE TÁ BARATO",
    "OLHA O PREÇO DISSO",
    "MENOS DE {conto_mais} NISSO AQUI?",
    "{pct}% MAIS BARATO, NÃO É TODO DIA",
]

TETO_CONTO = 150  # acima disso, "X CONTO" soa estranho


def _normalizar(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


# Frases com condição: "PAR:..." só em kit de 2 pneus, "JOGO4:..." em kit de 4, "KIT:..." em kit/combo,
# "DUPLA:..." em combo de 2 itens ("Shampoo + Cera"). "{aro}" vira "ARO 14" e só vale se o título disser o aro.
_ARO = re.compile(r"(?:\baro\s?|\d\s?r\s?)(1[2-9]|2[0-2])\b")
_CONDICOES = {
    "PAR": re.compile(r"\bpar\b|\b(kit|jogo|combo) (de |com )?2\b|\b2 (pneus?|un|und|unidades)\b"),
    "JOGO4": re.compile(r"\b(kit|jogo|combo) (de |com )?4\b|\b4 pneus?\b|\bjogo de pneus\b"),
    "KIT": re.compile(r"\bkit\b|\bcombo\b|\+"),
    "DUPLA": re.compile(r"^[^+]*\+[^+]*$"),
}


def _condicao(frase: str) -> tuple[str | None, str]:
    cond, sep, resto = frase.partition(":")
    return (cond, resto) if sep and cond in _CONDICOES else (None, frase)


def _serve(frase: str, preco: float | None, pct: int | None, titulo_norm: str = "") -> bool:
    cond, frase = _condicao(frase)
    if cond and not _CONDICOES[cond].search(titulo_norm):
        return False
    if "{aro}" in frase and not _ARO.search(titulo_norm):
        return False
    if "{conto" in frase and not (preco and preco <= TETO_CONTO):
        return False
    if "{pct}" in frase and not (pct and pct >= 10):
        return False
    return True


def _posicao(titulo_norm: str, chave: str) -> int | None:
    m = re.search(r"(?<![a-z0-9])" + re.escape(chave), titulo_norm)
    return m.start() if m else None


def _grupos_do_canal(nichos: list[str] | None) -> list[Grupo]:
    """Grupos dos nichos do canal; canal sem nicho conhecido (só palavras-chave) usa todos."""
    conhecidos = [n for n in (nichos or []) if n in BANCOS]
    if not conhecidos:
        conhecidos = list(BANCOS)
    grupos, vistos = [], set()
    for n in conhecidos:
        for g in BANCOS[n]:
            if id(g) not in vistos:
                vistos.add(id(g))
                grupos.append(g)
    return grupos


# Calça com tamanho americano ("32W x 36L") é jeans, mesmo quando a Amazon traduz "Boot Cut" como "Bota"
_TAMANHO_JEANS = re.compile(r"\b\d{2}\s*w\s*x\s*\d{2}\s*l\b|\bboot\s?cut\b")


def _grupo(titulo_norm: str, grupos: list[Grupo] | None = None) -> list[str] | None:
    par = grupo_do_titulo(titulo_norm, grupos)
    return par[1] if par else None


def grupo_do_titulo(titulo_norm: str, grupos: list[Grupo] | None = None) -> Grupo | None:
    """O grupo (chaves, frases) cuja palavra-chave aparece MAIS CEDO no título: o produto quase sempre vem primeiro e os
    acessórios/usos depois ("Politriz ... 2 Baterias" é politriz, não bateria). Empate: vale a ordem da lista.
    Grupos FRACOS (ex.: "pneu") só valem se nenhum outro bater ("Refil Para Pneu Remendo" é remendo)."""
    melhor = None
    for ordem, (chaves, frases) in enumerate(grupos if grupos is not None else _grupos_do_canal(None)):
        posicoes = [p for p in (_posicao(titulo_norm, k) for k in chaves) if p is not None]
        if posicoes:
            chave = (chaves in FRACOS, min(posicoes), ordem)
            if melhor is None or chave < melhor[0]:
                melhor = (chave, (chaves, frases))
    return melhor[1] if melhor else None


def escolher(titulo: str, uid: str, preco: float | None = None, pct: int | None = None,
             nichos: list[str] | None = None) -> str:
    """Frase de chamada para o produto, já preenchida e em caixa alta. `nichos` = os do canal."""
    t = _normalizar(titulo)
    if _TAMANHO_JEANS.search(t):
        t = "jeans " + t
    par = grupo_do_titulo(t, _grupos_do_canal(nichos))
    frases = list(par[1]) if par else []
    if par:  # + as frases que os concorrentes usaram nesse mesmo tipo de produto (ofertas/aprendizado.py)
        from .aprendizado import frases as aprendidas
        frases += [f for f in aprendidas(par[0][0]) if f not in frases]
    opcoes = [f for f in frases if _serve(f, preco, pct, t)]
    if not opcoes:
        genericas = [f for n in (nichos or [])[:1] for f in GENERICAS_NICHO.get(n, [])] + GENERICAS
        opcoes = [f for f in genericas if _serve(f, preco, pct, t)]
    # md5, não crc32: o crc é linear e ids que só mudam uns dígitos (MLB123..., MLB124...) caíam quase sempre na mesma frase
    frase = _condicao(opcoes[int(hashlib.md5(uid.encode()).hexdigest(), 16) % len(opcoes)])[1]
    mostrado = math.ceil(preco - 0.001) if preco else 0  # o mesmo valor que o post mostra no "por"
    # "menos de X conto": o próximo múltiplo de 5 ACIMA do preço mostrado (R$ 21 -> 25; R$ 70 -> 75)
    conto_mais = (mostrado // 5 + 1) * 5
    aro = _ARO.search(t)
    return frase.format(conto=f"{mostrado} CONTO", conto_mais=f"{conto_mais} CONTO", pct=pct or 0,
                        aro=f"ARO {aro.group(1)}" if aro else "").upper()


# ── nome curto do produto ────────────────────────────────────────────

_SEPARADORES = re.compile(r"\s+[-–—|/]\s+|,|;|\s\+\s")
_SOBRA_NO_FIM = {"de", "da", "do", "das", "dos", "para", "pra", "p/", "com", "e", "em", "a", "o", "no", "na",
                 "c/", "-", "+", "/", "ou", "kit"}


def _sobra(palavra: str) -> bool:
    """Palavra que não pode fechar o nome: conectivo ("de", "para") ou número solto, que perdeu a unidade no
    corte ("Pretinho 500" sem o "ml", "Politriz 7" sem o "polegadas")."""
    return palavra.lower() in _SOBRA_NO_FIM or re.fullmatch(r"[\d.,x]+", palavra.lower()) is not None


def nome_curto(titulo: str, max_palavras: int = 6, max_chars: int = 44) -> str:
    """Nome direto do produto, sem a enxurrada de palavras-chave do anúncio:
    "Aditivo Radiador Pronto Uso Rosa 5l Paraflu Para Carros, Motos E Caminhões" -> "Aditivo Radiador Pronto Uso Rosa 5l Paraflu"."""
    t = re.sub(r"[\(\[].*?[\)\]]", " ", titulo)  # tira o que está entre parênteses/colchetes
    t = " ".join(t.split())
    primeiro = _SEPARADORES.split(t, maxsplit=1)[0].strip()
    if len(primeiro.split()) >= 2:  # o trecho antes do primeiro separador já é um nome
        t = primeiro
    palavras = []
    for p in t.split():
        if len(palavras) >= max_palavras or len(" ".join(palavras + [p])) > max_chars:
            break
        palavras.append(p)
    while len(palavras) > 2 and _sobra(palavras[-1]):
        palavras.pop()
    return " ".join(palavras) or " ".join(titulo.split()[:max_palavras])
