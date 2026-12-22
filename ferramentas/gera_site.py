#!/usr/bin/env python3
"""Gera o site estatico na raiz do repositorio a partir dos arquivos de dados/.

    python3 ferramentas/gera_site.py

Nao ha template engine: o site tem cinco paginas e a montagem cabe em funcoes
que devolvem HTML. Todo texto vindo de dados/ passa por `e()` antes de entrar
no HTML.
"""

from __future__ import annotations

import html
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

try:
    import yaml
except ModuleNotFoundError:
    sys.exit("Falta o PyYAML. Instale com:  python3 -m pip install pyyaml")

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "dados"
ATIVOS = RAIZ / "ativos"

# O site sai na raiz do repositorio, e nao em docs/, porque este e o repositorio
# <usuario>.github.io: o GitHub Pages publica a raiz do branch por padrao. Em
# docs/ o Pages caia no padrao e servia o README renderizado como home. O
# .nojekyll escrito aqui embaixo desliga o Jekyll, que senao transformaria o
# README em index.html. Fonte e saida convivem na raiz: o conteudo esta em
# dados/, os ativos em ativos/, e todo .html da raiz e gerado.
SAIDA = RAIZ

PAGINAS = [
    ("index.html", "Início"),
    ("publicacoes.html", "Publicações"),
    ("orientacoes.html", "Orientações"),
    ("projetos.html", "Projetos"),
    ("nerd.html", "O NERD"),
]

ROTULO_TIPO = {
    "artigo": "Artigos",
    "livro": "Livros",
    "capitulo": "Capítulos",
    "evento": "Trabalhos em eventos",
    "preprint": "Preprints",
    "dados": "Dados e software",
    "jornal": "Artigos em jornais",
    "relatorio": "Relatórios",
}

ROTULO_NIVEL = {
    "pos-doutorado": "Pós-doutorado",
    "doutorado": "Doutorado",
    "mestrado": "Mestrado",
    "iniciacao": "Iniciação científica",
    "tcc": "Trabalho de conclusão",
}

ORDEM_NIVEL = ["pos-doutorado", "doutorado", "mestrado", "iniciacao", "tcc"]


# --------------------------------------------------------------------------- #
# utilidades
# --------------------------------------------------------------------------- #

def e(valor) -> str:
    """Escapa para HTML. None e 0 viram string vazia."""
    if valor is None:
        return ""
    return html.escape(str(valor).strip(), quote=True)


def fora(href) -> str:
    """Atributos para um link que sai do site: abre em aba nova.

    Quem clica no ORCID, no Lattes ou num DOI espera consultar e voltar; sem
    isto o site perdia a aba para o destino. A decisao e tomada pelo HREF, e nao
    caso a caso na chamada, para que um link novo nasca com o comportamento
    certo sem ninguem precisar lembrar.

    So endereco absoluto http(s) sai: as paginas do proprio site, os `mailto:` e
    as ancoras continuam na mesma aba, que e o que se espera delas.

    `rel` acompanha por seguranca, nao por estilo: sem `noopener` a pagina de
    destino recebe `window.opener` e pode reescrever o endereco desta.
    """
    h = str(href or "").strip().lower()
    if not h.startswith(("http://", "https://")):
        return ""
    return ' target="_blank" rel="noopener noreferrer"'


def ler(nome: str) -> dict:
    caminho = DADOS / nome
    if not caminho.exists():
        sys.exit(f"Arquivo de dados ausente: {caminho}")
    with caminho.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


# Preprint nao e publicacao avaliada por pares, e somar os dois numa lista so
# infla a producao. Eles ficam na pagina, sob filtro proprio, mas fora da visao
# padrao e fora dos destaques da home.
TIPOS_FORA_DO_GERAL = {"preprint"}


def fora_do_geral(pub: dict) -> bool:
    return (pub.get("tipo") or "") in TIPOS_FORA_DO_GERAL


def publicaveis(itens):
    """Mantem apenas os registros com publicar diferente de false."""
    return [i for i in (itens or []) if i.get("publicar", True)]


def paragrafos(texto: str) -> str:
    """Converte um bloco de texto em <p>, um por linha em branco."""
    if not texto:
        return ""
    blocos = [b.strip() for b in str(texto).split("\n\n") if b.strip()]
    return "\n".join(f"<p>{e(b)}</p>" for b in blocos)


def url_lattes(ident) -> str:
    ident = str(ident or "").strip()
    return f"http://lattes.cnpq.br/{ident}" if ident else ""


def avatar(membro: dict) -> str:
    """Foto do membro, ou as iniciais quando nao ha foto."""
    foto = str(membro.get("foto") or "").strip()
    nome = str(membro.get("nome") or "").strip()
    if foto:
        # O cartao mostra 60px; a miniatura de 120px (tela de alta densidade)
        # pesa um decimo do original. Sem miniatura, cai no original.
        mini = ATIVOS / "fotos" / "mini" / foto
        src = f"fotos/mini/{foto}" if mini.exists() else f"fotos/{foto}"
        return (f'<img class="vp-avatar" src="{e(src)}" width="60" height="60" '
                f'alt="{e(nome)}" loading="lazy">')
    # Primeiro e ultimo nome, ignorando preposicoes: "Vitor de Moraes Peixoto"
    # vira VP, e nao VM.
    partes = [x for x in nome.split()
              if x.lower() not in {"de", "da", "do", "das", "dos", "e"}]
    if len(partes) >= 2:
        iniciais = (partes[0][0] + partes[-1][0]).upper()
    elif partes:
        iniciais = partes[0][0].upper()
    else:
        iniciais = "?"
    return f'<div class="vp-avatar vp-avatar-vazio" aria-hidden="true">{e(iniciais)}</div>'


NUMEROS = {1: "Uma", 2: "Duas", 3: "Três", 4: "Quatro", 5: "Cinco",
           6: "Seis", 7: "Sete", 8: "Oito", 9: "Nove", 10: "Dez"}


def numero_por_extenso(n: int) -> str:
    """Para o titulo da secao acompanhar o numero de linhas em dados/perfil.yml."""
    return NUMEROS.get(n, str(n))


def repo_slug(perfil: dict) -> str:
    """`usuario/repositorio` deste site, para o link do rodape."""
    ids = perfil.get("ids") or {}
    return f"{str(ids.get('github') or '').strip()}/{str(ids.get('repo') or '').strip()}"


# --------------------------------------------------------------------------- #
# moldura
# --------------------------------------------------------------------------- #

def navbar(perfil: dict, atual: str) -> str:
    links = []
    for arquivo, rotulo in PAGINAS:
        atributo = ' aria-current="page"' if arquivo == atual else ""
        links.append(f'<a class="vp-link" href="{arquivo}"{atributo}>{e(rotulo)}</a>')
    return f"""<nav class="vp-nav">
<div class="vp-wrap vp-nav-int">
<a class="vp-marca" href="index.html">{e(perfil.get("nome_curto") or perfil.get("nome"))}</a>
<div class="vp-nav-links">
{chr(10).join(links)}
</div>
<button class="vp-tema" type="button" id="vp-tema" aria-pressed="false" title="Alternar tema claro e escuro">Tema escuro</button>
</div>
</nav>"""


def rodape(perfil: dict) -> str:
    endereco = "\n".join(str(l) for l in (perfil.get("endereco") or []))
    perfis = "".join(
        f'<li><a href="{e(p.get("url"))}"{fora(p.get("url"))}>{e(p.get("rotulo"))}</a></li>'
        for p in (perfil.get("perfis") or [])
    )
    return f"""<footer class="vp-rodape">
<div class="vp-wrap">
<div class="vp-rodape-grid">
<div>
<p class="vp-rodape-titulo">Endereço</p>
<p>{e(endereco)}</p>
</div>
<div>
<p class="vp-rodape-titulo">Perfis</p>
<ul>{perfis}</ul>
</div>
<div>
<p class="vp-rodape-titulo">O site</p>
<p>Gerado a partir dos arquivos em <code>dados/</code>.
Código e conteúdo em <a href="https://github.com/{e(repo_slug(perfil))}" target="_blank" rel="noopener noreferrer">github.com/{e(repo_slug(perfil))}</a>.</p>
</div>
</div>
<div class="vp-rodape-fim">{e(perfil.get("nome"))} · Atualizado em {date.today().strftime("%d/%m/%Y")}</div>
</div>
</footer>"""


# A ESCOLHA de tema tem de ser aplicada antes da primeira pintura, e por isso
# este pedaco vai no <head>, antes da folha de estilo: quem salvou "escuro" num
# sistema claro via a pagina pintar clara e so depois virar. O resto do
# comportamento (o botao) continua no fim do <body>, onde o botao ja existe.
SCRIPT_TEMA_CEDO = """<script>
(function () {
  try {
    var salvo = localStorage.getItem("vp-tema");
    if (salvo) document.documentElement.setAttribute("data-tema", salvo);
  } catch (erro) { /* navegacao privada: segue no tema do sistema */ }
})();
</script>"""

SCRIPT_TEMA = """<script>
(function () {
  var raiz = document.documentElement;
  var botao = document.getElementById("vp-tema");
  if (!botao) return;
  function escuroAgora() {
    var t = raiz.getAttribute("data-tema");
    if (t) return t === "escuro";
    return window.matchMedia("(prefers-color-scheme: dark)").matches;
  }
  // O rotulo diz o que o clique faz; aria-pressed diz se o escuro esta ligado.
  function rotula() {
    var escuro = escuroAgora();
    botao.textContent = escuro ? "Tema claro" : "Tema escuro";
    botao.setAttribute("aria-pressed", String(escuro));
  }
  rotula();
  botao.addEventListener("click", function () {
    var novo = escuroAgora() ? "claro" : "escuro";
    raiz.setAttribute("data-tema", novo);
    try { localStorage.setItem("vp-tema", novo); } catch (erro) { /* idem */ }
    rotula();
  });
})();
</script>"""

SCRIPT_FILTRO = r"""<script>
(function () {
  var botoes = document.querySelectorAll("[data-filtro]");
  var itens = document.querySelectorAll("[data-tipo]");
  var grupos = document.querySelectorAll("[data-grupo-ano]");
  var busca = document.getElementById("vp-busca");
  var aviso = document.getElementById("vp-resultado");
  if (!botoes.length) return;
  var alvo = "todos";
  // Sem acento e em minusculas, para "eleicao" achar "Eleição".
  function plano(t) {
    return (t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  }
  itens.forEach(function (item) { item.setAttribute("data-texto", plano(item.textContent)); });
  function aplica() {
    var termos = plano(busca ? busca.value : "").split(/\s+/).filter(Boolean);
    var n = 0;
    itens.forEach(function (item) {
      // "todos" quer dizer "todos os publicados": o que esta marcado como
      // fora do geral (preprint) so aparece pelo filtro proprio.
      var mostra = alvo === "todos"
        ? item.getAttribute("data-fora-do-geral") !== "1"
        : item.getAttribute("data-tipo") === alvo;
      if (mostra && termos.length) {
        var texto = item.getAttribute("data-texto");
        mostra = termos.every(function (t) { return texto.indexOf(t) !== -1; });
      }
      item.hidden = !mostra;
      if (mostra) n += 1;
    });
    // O ano sem nenhum item visivel some.
    grupos.forEach(function (g) {
      g.hidden = !g.querySelector("[data-tipo]:not([hidden])");
    });
    if (aviso) {
      aviso.textContent = termos.length || alvo !== "todos"
        ? (n === 1 ? "1 item encontrado." : n + " itens encontrados.")
        : "";
    }
  }
  botoes.forEach(function (botao) {
    botao.addEventListener("click", function () {
      alvo = botao.getAttribute("data-filtro");
      botoes.forEach(function (b) {
        b.setAttribute("aria-pressed", String(b === botao));
      });
      aplica();
    });
  });
  if (busca) busca.addEventListener("input", aplica);
})();
</script>"""


def json_ld(dados: dict) -> str:
    """Bloco schema.org. `</` escapado para o JSON nao fechar o <script>."""
    texto = json.dumps(dados, ensure_ascii=False, indent=1).replace("</", "<\\/")
    return f'<script type="application/ld+json">\n{texto}\n</script>'


def pessoa_ld(perfil: dict) -> dict:
    base = str(perfil.get("site_url") or "").rstrip("/")
    sameas = [p.get("url") for p in (perfil.get("perfis") or [])
              if str(p.get("url") or "").startswith("http")]
    pessoa = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": perfil.get("nome"),
        "jobTitle": perfil.get("titulo"),
        "affiliation": {"@type": "CollegeOrUniversity",
                        "name": perfil.get("instituicao")},
        "sameAs": sameas,
    }
    if base:
        pessoa["url"] = base + "/"
        if perfil.get("foto"):
            pessoa["image"] = f"{base}/fotos/{perfil['foto']}"
    if perfil.get("email"):
        pessoa["email"] = f"mailto:{perfil['email']}"
    return pessoa


def pagina(perfil: dict, arquivo: str, titulo: str, descricao: str,
           corpo: str, scripts: str = "", dados_ld: str = "",
           cabeca_extra: str = "") -> str:
    nome = perfil.get("nome", "")
    # Na home o titulo diz quem e e de onde: e o que aparece na aba e na busca.
    titulo_completo = (f"{nome} · {perfil.get('titulo_aba')}"
                       if arquivo == "index.html" and perfil.get("titulo_aba")
                       else nome if arquivo == "index.html" else f"{titulo} · {nome}")
    base = str(perfil.get("site_url") or "").rstrip("/")
    # Codigo do Google Search Console (campo google_verificacao em perfil.yml).
    cod = str(perfil.get("google_verificacao") or "").strip()
    verificacao = (f'<meta name="google-site-verification" content="{e(cod)}">'
                   if cod and arquivo == "index.html" else "")
    canonical = ""
    if base:
        endereco = base + "/" + ("" if arquivo == "index.html" else arquivo)
        canonical = (f'<link rel="canonical" href="{e(endereco)}">\n'
                     f'<meta property="og:url" content="{e(endereco)}">')
        # Sem og:image o link colado em WhatsApp, e-mail ou rede social sai sem
        # rosto. A foto e quadrada, o que pede o cartao "summary".
        if perfil.get("foto"):
            canonical += (f'\n<meta property="og:image" content="{e(base)}/fotos/{e(perfil["foto"])}">'
                          f'\n<meta property="og:image:alt" content="{e(nome)}">')
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(titulo_completo)}</title>
<meta name="description" content="{e(descricao)}">
<meta name="author" content="{e(nome)}">
{verificacao}
<meta property="og:title" content="{e(titulo_completo)}">
<meta property="og:description" content="{e(descricao)}">
<meta property="og:type" content="{"profile" if arquivo == "index.html" else "website"}">
<meta property="og:locale" content="pt_BR">
<meta property="og:site_name" content="{e(nome)}">
<meta name="twitter:card" content="summary">
{canonical}
<link rel="icon" type="image/png" sizes="32x32" href="fav-32.png">
<link rel="apple-touch-icon" href="apple-touch-icon.png">
{dados_ld}
{cabeca_extra}
{SCRIPT_TEMA_CEDO}
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Source+Sans+3:ital,wght@0,400;0,600;0,700;1,400&family=Source+Serif+4:opsz,wght@8..60,600&family=JetBrains+Mono:wght@400;500&display=swap">
<link rel="stylesheet" href="estilo.css">
</head>
<body>
<a class="vp-pular" href="#conteudo">Pular para o conteúdo</a>
{navbar(perfil, arquivo)}
<main id="conteudo">
{corpo}
</main>
{rodape(perfil)}
{SCRIPT_TEMA}
{scripts}
</body>
</html>
"""


# --------------------------------------------------------------------------- #
# blocos reutilizados
# --------------------------------------------------------------------------- #

def cabecalho_pagina(kicker: str, titulo: str, lead: str = "", imagem: str = "",
                     rodape: str = "") -> str:
    linha_lead = f'<p class="vp-lead">{e(lead)}</p>' if lead else ""
    texto = f"""<span class="vp-kicker">{e(kicker)}</span>
<h1>{e(titulo)}</h1>
{linha_lead}"""
    if imagem:
        texto = f'<div class="vp-hero-logo"><div>{texto}\n{rodape}</div>\n{imagem}</div>'
    return f"""<div class="vp-hero">
<div class="vp-wrap vp-secao">
{texto}
</div>
</div>"""


def links_publicacao(pub: dict) -> str:
    partes = []
    if pub.get("pagina"):
        partes.append(f'<a class="vp-ext" href="{e(pub["pagina"])}.html">página do artigo</a>')
    doi = str(pub.get("doi") or "").strip()
    if doi:
        doi = doi.replace("https://doi.org/", "").replace("http://dx.doi.org/", "")
        partes.append(f'<a class="vp-doi" href="https://doi.org/{e(doi)}"'
                      f' target="_blank" rel="noopener noreferrer">doi:{e(doi)}</a>')
    url = str(pub.get("url") or "").strip()
    if url:
        # Livro sem DOI aponta para a livraria, nao para o texto: "acessar"
        # prometia leitura onde ha uma pagina de compra.
        if pub.get("rotulo_url"):
            rotulo = e(pub["rotulo_url"])
        elif doi:
            rotulo = "texto integral"
        elif (pub.get("tipo") or "") == "livro":
            rotulo = "onde comprar"
        else:
            rotulo = "acessar"
        partes.append(f'<a class="vp-ext" href="{e(url)}"{fora(url)}>{rotulo}</a>')
    if not partes:
        return ""
    return f'<div class="vp-links">{"".join(partes)}</div>'


# As grafias do proprio nome que o Lattes produz: "PEIXOTO, VITOR",
# "PEIXOTO, VÍTOR", "PEIXOTO, Vitor de Moraes", "DE MORAES PEIXOTO, Vitor".
NOME_PROPRIO = re.compile(r"(?:DE MORAES )?PEIXOTO,\s*V[IÍ]TOR(?: DE MORAES)?", re.IGNORECASE)


def autores_html(autores) -> str:
    """Escapa a lista de autores e poe o proprio nome em negrito."""
    texto = e(autores)
    return NOME_PROPRIO.sub(lambda m: f"<strong>{m.group(0)}</strong>", texto)


def item_publicacao(pub: dict, com_ano: bool = True) -> str:
    ano = pub.get("ano") or ""
    ano_txt = e(ano) if ano and str(ano) != "0" else "s/d"
    titulo = e(pub.get("titulo"))
    url = str(pub.get("url") or "").strip()
    doi = str(pub.get("doi") or "").strip()
    destino = f"https://doi.org/{doi.replace('https://doi.org/', '')}" if doi else url
    titulo_html = f'<a href="{e(destino)}"{fora(destino)}>{titulo}</a>' if destino else titulo

    veiculo = e(pub.get("veiculo"))
    detalhe = e(pub.get("detalhe"))
    linha_veiculo = ""
    if veiculo or detalhe:
        junto = f"<em>{veiculo}</em>" if veiculo else ""
        if pub.get("tipo") == "capitulo" and veiculo:
            nomes = [n.strip() for n in str(pub.get("organizadores") or "").split(";") if n.strip()]
            # Lista longa de organizadores vira "Primeiro et al."
            nomes = f"{nomes[0]} et al." if len(nomes) > 4 else "; ".join(nomes)
            org = f"{e(nomes)} (org.), " if nomes else ""
            junto = f"In: {org}{junto}" + (f", {e(pub['editora'])}" if pub.get("editora") else "")
        if detalhe:
            junto = f"{junto}, {detalhe}" if junto else detalhe
        linha_veiculo = f'<p class="vp-veiculo">{junto}</p>'
    # Republicacao: diz onde o texto saiu primeiro, para nao parecer trabalho novo.
    antes = pub.get("publicado_antes") or {}
    if antes:
        endereco = f"https://doi.org/{antes['doi']}"
        linha_veiculo += (f'<p class="vp-veiculo">Publicado originalmente em <a href="{e(endereco)}"'
                          f'{fora(endereco)}><em>{e(antes["periodico"])}</em>, {e(antes["ano"])}</a>.</p>')

    autores = autores_html(pub.get("autores"))
    linha_autores = f'<p class="vp-autores">{autores}</p>' if autores else ""

    marca = ' data-fora-do-geral="1" hidden' if fora_do_geral(pub) else ""
    # Na pagina de publicacoes o ano ja esta no cabecalho do grupo; repetir em
    # cada item so ocupava uma coluna.
    classe = "vp-item" if com_ano else "vp-item vp-item-sem-ano"
    coluna_ano = f'<div class="vp-ano">{ano_txt}</div>\n' if com_ano else ""
    return f"""<li class="{classe}" data-tipo="{e(pub.get("tipo") or "artigo")}"{marca}>
{coluna_ano}<div>
<h3 class="vp-item-titulo">{titulo_html}</h3>
{linha_autores}
{linha_veiculo}
{links_publicacao(pub)}
</div>
</li>"""


def caixa_vazia(texto: str, comando: str = "") -> str:
    bloco = f'<div class="vp-codigo">{e(comando)}</div>' if comando else ""
    return f'<div class="vp-vazio"><p>{e(texto)}</p>{bloco}</div>'


# --------------------------------------------------------------------------- #
# paginas
# --------------------------------------------------------------------------- #

def pagina_inicio(perfil, pubs, projetos, equipe) -> str:
    ids = perfil.get("ids", {})

    perfis = "".join(
        f'<li><a href="{e(p.get("url"))}"{fora(p.get("url"))}>{e(p.get("rotulo"))}</a></li>'
        for p in (perfil.get("perfis") or [])
    )

    lista_linhas = perfil.get("linhas") or []
    linhas = "".join(
        f'<div class="vp-card vp-card-teal"><h3>{e(l.get("titulo"))}</h3>'
        f'<p>{e(l.get("texto"))}</p></div>'
        for l in lista_linhas
    )
    # Quatro por fileira; com cinco, tres em cima e dois mais largos embaixo
    # (vp-grade-5), em vez de uma fileira de tres com um buraco na segunda.
    n_linhas = len(lista_linhas)
    if n_linhas == 5:
        grade_linhas = "vp-grade-5"
    else:
        colunas = 3 if n_linhas % 4 == 1 else 4
        grade_linhas = f"vp-grade-{min(colunas, max(n_linhas, 1))}"

    publicados = [p for p in pubs if not fora_do_geral(p)]
    destaques = [p for p in publicados if p.get("destaque")][:4]
    if not destaques:
        # Texto de jornal entra na lista de publicacoes, mas nao toma o lugar
        # de artigo e capitulo entre os quatro destaques da home. Republicacao
        # tambem nao: o texto ja saiu antes, em outro veiculo.
        destaques = [p for p in publicados if p.get("tipo") not in ("relatorio", "jornal")
                     and not p.get("publicado_antes")][:4]
    lista_destaques = "".join(item_publicacao(p) for p in destaques)

    codigo_destaque = [c for c in publicaveis(projetos.get("codigo")) if c.get("destaque")]
    bloco_codigo = ""
    if codigo_destaque:
        c = codigo_destaque[0]
        destino = c.get("url") or f"https://github.com/{ids.get('github')}/{c.get('repo')}"
        bloco_codigo = f"""<div class="vp-card vp-card-laranja">
<span class="vp-kicker vp-kicker-laranja">Software</span>
<h3>{e(c.get("nome"))}</h3>
<p>{e(c.get("resumo"))}</p>
<p style="margin-top:12px"><a class="vp-btn vp-btn-nu" href="{e(destino)}"{fora(destino)}>Ver o pacote &rarr;</a></p>
</div>"""

    n_membros = len(equipe.get("membros") or [])
    nucleo = equipe.get("nucleo", {})

    # Com `foto:` em perfil.yml, o retrato redondo entra ao lado do nome.
    foto = perfil.get("foto")
    h1 = f'<h1>{e(perfil.get("nome"))}</h1>'
    if foto:
        nome_hero = (f'<div class="vp-hero-nome">'
                     f'<img class="vp-foto" src="fotos/{e(foto)}" width="168" height="168" '
                     f'alt="{e(perfil.get("nome"))}">{h1}</div>')
    else:
        nome_hero = h1

    return f"""<div class="vp-hero">
<div class="vp-wrap vp-hero-grid">
<div class="vp-hero-texto">
<span class="vp-kicker">{e(perfil.get("kicker"))}</span>
{nome_hero}
<p class="vp-lead">{e(perfil.get("resumo"))}</p>
<div class="vp-cta">
<a class="vp-btn vp-btn-laranja" href="publicacoes.html">Publicações</a>
<a class="vp-btn vp-btn-claro" href="projetos.html">Projetos</a>
<a class="vp-btn vp-btn-nu" href="orientacoes.html">Orientações</a>
</div>
<ul class="vp-perfis">{perfis}</ul>
</div>
<div class="vp-cartao-perfil">
<p class="vp-cartao-perfil-titulo">Vínculo</p>
<dl>
<dt>Cargo</dt><dd>{e(perfil.get("titulo"))}</dd>
<dt>Instituição</dt><dd>{e(perfil.get("instituicao"))}</dd>
<dt>Programa</dt><dd>{e(perfil.get("programa"))}</dd>
<dt>Grupo</dt><dd><a href="nerd.html">{e(nucleo.get("nome"))} — {e(nucleo.get("nome_completo"))}</a> · {n_membros} integrantes</dd>
<dt>Contato</dt><dd><a href="mailto:{e(perfil.get("email"))}">{e(perfil.get("email"))}</a></dd>
</dl>
</div>
</div>
</div>

<div class="vp-wrap vp-secao">
<span class="vp-kicker">O que eu pesquiso</span>
<h2>{e(numero_por_extenso(len(lista_linhas)))} linhas, um mesmo objeto: como a competição política se forma e o que ela produz</h2>
<div class="{grade_linhas}" style="margin-top:28px">{linhas}</div>
</div>

<div class="vp-secao-sup">
<div class="vp-wrap vp-secao">
<span class="vp-kicker vp-kicker-laranja">Em destaque</span>
<h2>Trabalhos recentes</h2>
<ul class="vp-lista" style="margin-top:24px">{lista_destaques}</ul>
<p style="margin-top:24px"><a class="vp-btn vp-btn-claro" href="publicacoes.html">Ver todas as publicações</a></p>
</div>
</div>

<div class="vp-wrap vp-secao">
<div class="vp-grade-2">
<div>
<span class="vp-kicker">Sobre</span>
<h2>Percurso</h2>
<div style="margin-top:18px">{paragrafos(perfil.get("bio"))}</div>
</div>
<div>{bloco_codigo}</div>
</div>
</div>"""


def pagina_publicacoes(perfil, pubs) -> str:
    if not pubs:
        corpo = caixa_vazia(
            "Nenhuma publicação no ar ainda em dados/publicacoes.yml.",
            "python3 ferramentas/importa_lattes.py ~/Downloads/curriculo.xml\n"
            "python3 ferramentas/coleta_publicacoes.py\n"
            "python3 ferramentas/gera_site.py",
        )
        return cabecalho_pagina("Produção", "Publicações") + \
            f'<div class="vp-wrap vp-secao">{corpo}</div>'

    tipos = []
    for p in pubs:
        t = p.get("tipo") or "artigo"
        if t not in tipos:
            tipos.append(t)
    ordem = [t for t in ROTULO_TIPO if t in tipos] + [t for t in tipos if t not in ROTULO_TIPO]

    publicados = [p for p in pubs if not fora_do_geral(p)]
    contagem = {t: sum(1 for p in pubs if (p.get("tipo") or "artigo") == t) for t in ordem}
    filtros = ['<button class="vp-filtro" type="button" data-filtro="todos" aria-pressed="true">'
               f'Tudo <span class="vp-qtd">{len(publicados)}</span></button>']
    for t in ordem:
        filtros.append(
            f'<button class="vp-filtro" type="button" data-filtro="{e(t)}" '
            f'aria-pressed="false">{e(ROTULO_TIPO.get(t, t.title()))} '
            f'<span class="vp-qtd">{contagem[t]}</span></button>'
        )

    # Um grupo por ano, com <h2> e ancora (publicacoes.html#a2019). Ano
    # ausente vai para o fim.
    por_ano: dict[str, list] = {}
    for p in pubs:
        ano = p.get("ano")
        chave = str(ano) if ano and str(ano) != "0" else "s/d"
        por_ano.setdefault(chave, []).append(p)
    grupos = []
    for chave, lista in por_ano.items():
        ancora = "sd" if chave == "s/d" else f"a{chave}"
        # Ano so com preprint comeca escondido, como os proprios itens.
        so_fora = all(fora_do_geral(p) for p in lista)
        oculto = " hidden" if so_fora else ""
        grupos.append(f"""<section class="vp-grupo-ano" id="{ancora}" data-grupo-ano="{e(chave)}"{oculto}>
<h2 class="vp-ano-titulo">{e(chave)}</h2>
<ul class="vp-lista">{"".join(item_publicacao(p, com_ano=False) for p in lista)}</ul>
</section>""")
    # O texto de abertura descreve as areas da producao; fica em perfil.yml
    # (campo publicacoes_apresentacao) para ser editado sem mexer no codigo.
    lead = str(perfil.get("publicacoes_apresentacao") or "").strip()

    return cabecalho_pagina("Produção", "Publicações", lead) + f"""
<div class="vp-wrap vp-secao vp-secao-pub">
<div class="vp-ferramentas">
<label class="vp-busca-rotulo" for="vp-busca">Buscar</label>
<input class="vp-busca" id="vp-busca" type="search" placeholder="Título, coautor, periódico…" autocomplete="off">
<div class="vp-filtros" role="group" aria-label="Filtrar por tipo">{"".join(filtros)}</div>
<p class="vp-resultado" id="vp-resultado" role="status" aria-live="polite"></p>
</div>
{"".join(grupos)}
</div>"""


def programa_curto(programa, instituicao) -> str:
    """Tira o nome da instituicao do proprio site, que se repetia em quase
    todas as linhas: "Sociologia Política — UENF por extenso" vira
    "Sociologia Política". Outra instituicao continua por extenso."""
    texto = str(programa or "").strip()
    inst = str(instituicao or "").strip()
    if inst and texto == inst:
        return ""
    if inst and texto.endswith(" — " + inst):
        return texto[: -len(" — " + inst)]
    return texto


def pagina_orientacoes(perfil, orientacoes) -> str:
    if not orientacoes:
        corpo = caixa_vazia(
            "A lista de orientações ainda não foi publicada. Ela está no seu "
            "currículo Lattes e entra por uma linha de comando: baixe o XML do "
            "currículo em lattes.cnpq.br e rode a importação.",
            "python3 ferramentas/importa_lattes.py ~/Downloads/curriculo.xml\n"
            "python3 ferramentas/gera_site.py",
        )
        return cabecalho_pagina("Formação", "Orientações") + \
            f'<div class="vp-wrap vp-secao">{corpo}</div>'

    grupos: dict[str, list] = {}
    for o in orientacoes:
        grupos.setdefault(o.get("nivel") or "mestrado", []).append(o)

    ordem = [n for n in ORDEM_NIVEL if n in grupos] + \
            [n for n in grupos if n not in ORDEM_NIVEL]

    secoes, indice = [], []
    for nivel in ordem:
        itens = sorted(grupos[nivel], key=lambda o: (-(o.get("ano") or 0),
                                                     str(o.get("orientando") or "")))
        linhas = []
        for o in itens:
            ano = o.get("ano") or 0
            andamento = o.get("situacao") != "concluida"
            # Na orientacao em andamento o ano e o de inicio; sem o "desde" ele
            # se lia como ano de defesa.
            ano_txt = (f"desde {e(ano)}" if andamento else e(ano)) if ano else "&mdash;"
            nome = e(o.get("orientando")) or "<em>nome a preencher</em>"
            lattes = url_lattes(o.get("lattes"))
            if lattes:
                nome = f'<a href="{e(lattes)}"{fora(lattes)}>{nome}</a>'
            titulo = e(o.get("titulo"))
            url = str(o.get("url") or "").strip()
            if titulo and url:
                titulo = f'<a href="{e(url)}"{fora(url)}>{titulo}</a>'
            tag = "" if o.get("situacao") == "concluida" else \
                '<span class="vp-tag">em andamento</span>'
            linha_titulo = f'<p class="vp-tese">{titulo}</p>' if titulo else ""
            programa = programa_curto(o.get("programa"), perfil.get("instituicao"))
            linha_programa = f'<p class="vp-veiculo">{e(programa)}</p>' if programa else ""
            linhas.append(f"""<li class="vp-item">
<div class="vp-ano">{ano_txt}</div>
<div>
<p class="vp-item-titulo">{nome}{tag}</p>
{linha_titulo}
{linha_programa}
</div>
</li>""")
        # Pos-doutorado nao e orientacao: o pesquisador ja e doutor, e o
        # docente o supervisiona.
        def rotulo_qtd(nivel, n):
            if nivel == "pos-doutorado":
                return "supervisão" if n == 1 else "supervisões"
            return "orientação" if n == 1 else "orientações"

        rotulo = ROTULO_NIVEL.get(nivel, nivel.title())
        indice.append(f'<a href="#{e(nivel)}">{e(rotulo)} <span class="vp-qtd">{len(itens)}</span></a>')
        secoes.append(f"""<section class="vp-grupo-nivel" id="{e(nivel)}">
<span class="vp-kicker">{e(rotulo)}</span>
<h2>{len(itens)} {rotulo_qtd(nivel, len(itens))}</h2>
<ul class="vp-lista" style="margin-top:20px">{"".join(linhas)}</ul>
</section>""")

    lead = ("Teses, dissertações, iniciações científicas e trabalhos de conclusão "
            "de curso, e as supervisões de pós-doutorado. Salvo indicação, todas "
            f"na {perfil.get('instituicao')}.")
    return cabecalho_pagina("Formação", "Orientações", lead) + \
        f"""<div class="vp-wrap vp-secao">
<nav class="vp-anos vp-indice" aria-label="Ir para o nível">{"".join(indice)}</nav>
{"".join(secoes)}
</div>"""


def pagina_projetos(perfil, projetos) -> str:
    github = perfil.get("ids", {}).get("github", "")

    def cartao_projeto(p) -> str:
        periodo = str(p.get("periodo") or "").strip()
        meta = " · ".join(x for x in [e(p.get("agencia")), e(p.get("processo")),
                                      e(periodo)] if x)
        tag = "" if p.get("situacao") == "concluido" else \
            '<span class="vp-tag">em andamento</span>'
        resumo = f'<p style="margin-top:10px">{e(p.get("resumo"))}</p>' if p.get("resumo") else ""
        # Sem agencia nem processo o <p> saia vazio e deixava um degrau entre o
        # titulo e o resumo — visivel so no cartao que nao tem financiamento.
        linha_meta = f'<p class="vp-fraco">{meta}</p>' if meta else ""
        # `links:` em projetos.yml: lista de {rotulo, url}, como botoes no pe.
        links = "".join(
            f'<a class="vp-ext" href="{e(l.get("url"))}"{fora(l.get("url"))}>{e(l.get("rotulo"))}</a>'
            for l in (p.get("links") or []) if l.get("url"))
        bloco_links = f'<div class="vp-links">{links}</div>' if links else ""
        return f"""<div class="vp-card vp-card-teal">
<h3>{e(p.get("titulo"))}{tag}</h3>
{linha_meta}
{resumo}
{bloco_links}
</div>"""

    cartoes_pesquisa = [cartao_projeto(p) for p in publicaveis(projetos.get("pesquisa"))]
    cartoes_extensao = [cartao_projeto(p) for p in publicaveis(projetos.get("extensao"))]
    secao_extensao = ""
    if cartoes_extensao:
        secao_extensao = f"""<div class="vp-wrap vp-secao">
<span class="vp-kicker">Projetos de extensão</span>
<h2>Atuação em projeto de extensão universitária</h2>
<div class="vp-grade-2" style="margin-top:28px">{"".join(cartoes_extensao)}</div>
</div>"""

    codigo = publicaveis(projetos.get("codigo"))
    cartoes_codigo = []
    for c in codigo:
        repo = str(c.get("repo") or "").strip()
        links = []
        if c.get("url"):
            links.append(f'<a class="vp-ext" href="{e(c["url"])}"{fora(c["url"])}>site</a>')
        if repo and github:
            links.append(f'<a class="vp-ext" href="https://github.com/{e(github)}/{e(repo)}"'
                         f' target="_blank" rel="noopener noreferrer">código</a>')
        bloco = f'<div class="vp-links">{"".join(links)}</div>' if links else ""
        cartoes_codigo.append(f"""<div class="vp-card">
<h3>{e(c.get("nome"))}</h3>
<p>{e(c.get("resumo"))}</p>
{bloco}
</div>""")

    secao_codigo = ""
    if cartoes_codigo:
        secao_codigo = f"""<div class="vp-secao-sup">
<div class="vp-wrap vp-secao">
<span class="vp-kicker vp-kicker-laranja">Dados e código</span>
<h2>Software, bases e material de replicação</h2>
<div class="vp-grade-3" style="margin-top:28px">{"".join(cartoes_codigo)}</div>
</div>
</div>"""

    lead = "Projetos de pesquisa e de extensão, e o código que sai deles."
    return cabecalho_pagina("Pesquisa", "Projetos", lead) + f"""
<div class="vp-wrap vp-secao">
<span class="vp-kicker">Projetos de pesquisa</span>
<h2>Financiamento e agenda</h2>
<div class="vp-grade-2" style="margin-top:28px">{"".join(cartoes_pesquisa)}</div>
</div>
{secao_extensao}
{secao_codigo}"""


def pagina_nerd(perfil, equipe) -> str:
    nucleo = equipe.get("nucleo", {})

    objetivos = "".join(
        f'<li style="margin-bottom:10px">{e(o)}</li>'
        for o in (nucleo.get("objetivos") or [])
    )

    cartoes = []
    for m in (equipe.get("membros") or []):
        lattes = url_lattes(m.get("lattes"))
        nome = e(m.get("nome"))
        nome_html = f'<a href="{e(lattes)}"{fora(lattes)}>{nome}</a>' if lattes else nome
        contatos = []
        if m.get("email"):
            contatos.append(f'<a href="mailto:{e(m["email"])}">{e(m["email"])}</a>')
        if lattes:
            contatos.append(f'<a href="{e(lattes)}"{fora(lattes)}>Lattes</a>')
        bloco = f'<div class="vp-contato">{"".join(contatos)}</div>' if contatos else ""
        cartoes.append(f"""<div class="vp-membro">
{avatar(m)}
<div class="vp-membro-texto">
<span class="vp-papel">{e(m.get("papel"))}</span>
<h3>{nome_html}</h3>
<p class="vp-vinculo">{e(m.get("vinculo"))}</p>
{bloco}
</div>
</div>""")

    eixos = "".join(
        f'<div class="vp-card vp-card-teal"><h3>{e(x.get("titulo"))}</h3>'
        f'<p>{e(x.get("texto"))}</p></div>'
        for x in (nucleo.get("eixos") or [])
    )
    secao_eixos = ""
    if eixos:
        secao_eixos = f"""<div class="vp-wrap vp-secao" style="padding-top:0">
<span class="vp-kicker">Eixos de pesquisa</span>
<h2>As três dimensões que orientam a agenda</h2>
<div class="vp-grade-3" style="margin-top:24px">{eixos}</div>
</div>"""

    site_nucleo = ""
    if nucleo.get("site"):
        site_nucleo = (f'<p style="margin-top:18px"><a class="vp-btn vp-btn-claro" '
                       f'href="{e(nucleo["site"])}"{fora(nucleo["site"])}>'
                       f'Site do núcleo &rarr;</a></p>')

    # Marcas do registro no CNPq, separadas pelo que dizem: o selo atesta o
    # grupo e fica junto do nome, com o link; as do diretorio e do CNPq assinam
    # embaixo da logo. Um link por lugar, para nao repetir paradas de teclado.
    cert = nucleo.get("certificacao") or {}
    destino = cert.get("url")

    def marcas_cnpq(posicao: str, classe: str, texto: str = "") -> str:
        miolo = "".join(
            f'<img src="{e(x["arquivo"])}" width="{e(x["largura"])}"'
            f' height="{e(x["altura"])}" alt="{e(x["alt"])}">'
            for x in (cert.get("imagens") or []) if x.get("posicao") == posicao)
        if not miolo:
            return ""
        if not destino:
            return f'<div class="{classe}">{miolo}</div>'
        if texto:
            miolo += f' <span>{e(texto)} &rarr;</span>'
        return f'<a class="{classe}" href="{e(destino)}"{fora(destino)}>{miolo}</a>'

    return cabecalho_pagina(
        "Grupo de pesquisa",
        f'{nucleo.get("nome", "NERD")} — {nucleo.get("nome_completo", "")}',
        nucleo.get("resumo", ""),
        imagem='<div class="vp-logo"><img class="vp-logo-img" src="nerd-logo.webp" width="828"'
               ' height="741" alt="Logo do NERD">\n'
               f'{marcas_cnpq("logo", "vp-assinatura")}</div>',
        rodape=marcas_cnpq("nome", "vp-registro", cert.get("texto") or ""),
    ) + f"""
<div class="vp-wrap vp-secao">
<div class="vp-grade-2">
<div>
<span class="vp-kicker">O núcleo</span>
<h2>De onde vem e o que faz</h2>
<div style="margin-top:18px">{paragrafos(nucleo.get("texto"))}</div>
<figure class="vp-figura">
<img src="nerd_diagrama_venn.webp" width="447" height="460" loading="lazy" alt="Diagrama do NERD: a interseção entre governos, comportamento eleitoral e partidos políticos">
<figcaption class="vp-fraco" style="margin-top:8px">As três dimensões que o núcleo cruza.</figcaption>
</figure>
{site_nucleo}
</div>
<div class="vp-card vp-card-laranja">
<span class="vp-kicker vp-kicker-laranja">Objetivos</span>
<ul style="margin:14px 0 0; padding-left:20px; font-size:15.5px">{objetivos}</ul>
</div>
</div>
</div>

{secao_eixos}

<div class="vp-secao-sup">
<div class="vp-wrap vp-secao">
<span class="vp-kicker">Equipe</span>
<h2>{len(cartoes)} integrantes</h2>
<div class="vp-grade-3" style="margin-top:28px">{"".join(cartoes)}</div>
</div>
</div>"""


TIPO_LD = {"artigo": "ScholarlyArticle", "capitulo": "Chapter", "livro": "Book",
           "evento": "ScholarlyArticle", "preprint": "ScholarlyArticle",
           "dados": "Dataset", "relatorio": "Report",
           "jornal": "OpinionNewsArticle"}


def publicacoes_ld(perfil: dict, pubs: list) -> dict:
    """Lista schema.org das publicacoes, para buscadores academicos."""
    autor = {"@type": "Person", "name": perfil.get("nome")}
    if perfil.get("site_url"):
        autor["url"] = str(perfil["site_url"]).rstrip("/") + "/"
    obras = []
    for i, p in enumerate(pubs, 1):
        obra = {"@type": TIPO_LD.get(p.get("tipo") or "artigo", "CreativeWork"),
                "name": p.get("titulo"), "author": autor}
        if p.get("ano"):
            obra["datePublished"] = str(p["ano"])
        if p.get("veiculo"):
            obra["isPartOf"] = {"@type": "CreativeWork", "name": p["veiculo"]}
        doi = str(p.get("doi") or "").strip().replace("https://doi.org/", "")
        if doi:
            obra["identifier"] = {"@type": "PropertyValue", "propertyID": "DOI", "value": doi}
            obra["url"] = f"https://doi.org/{doi}"
        elif p.get("url"):
            # Arquivo do proprio site: no JSON-LD o endereco vai completo.
            local = "://" not in p["url"] and perfil.get("site_url")
            obra["url"] = (str(perfil["site_url"]).rstrip("/") + "/" if local else "") + p["url"]
        obras.append({"@type": "ListItem", "position": i, "item": obra})
    return {"@context": "https://schema.org", "@type": "ItemList",
            "name": f"Publicações de {perfil.get('nome')}", "itemListElement": obras}


# --------------------------------------------------------------------------- #
# montagem
# --------------------------------------------------------------------------- #

# --------------------------------------------------------------------------- #
# pagina propria de um artigo (campo `pagina:` em publicacoes.yml)
# --------------------------------------------------------------------------- #

def _autor_citacao(nome: str) -> str:
    """'NICOLAU, Jairo' -> 'Nicolau, Jairo' (o Scholar espera Sobrenome, Nome)."""
    nome = nome.strip()
    if "," in nome:
        sob, pre = [x.strip() for x in nome.split(",", 1)]
        return f"{sob.title() if sob.isupper() else sob}, {pre}"
    return nome


def pagina_artigo(perfil: dict, pub: dict) -> tuple[str, str, str]:
    """Devolve (corpo, cabeca_extra com etiquetas citation_* e JSON-LD, descricao)."""
    base = str(perfil.get("site_url") or "").rstrip("/")
    doi = str(pub.get("doi") or "").replace("https://doi.org/", "").strip()
    autores = [a.strip() for a in str(pub.get("autores") or "").split(";") if a.strip()]
    autores_cit = [_autor_citacao(a) for a in autores]
    paginas = re.search(r"p\.\s*(\d+)\s*-\s*(\d+)", str(pub.get("detalhe") or ""))
    numero = re.search(r"n\.\s*(\w+)", str(pub.get("detalhe") or ""))
    volume = re.search(r"\bv\.\s*(\w+)", str(pub.get("detalhe") or ""))
    pdf = str(pub.get("pdf") or "").strip()
    pdf_abs = "" if not pdf else (pdf if pdf.startswith("http") or not base else f"{base}/{pdf}")
    endereco = f"{base}/{pub['pagina']}.html" if base else ""
    resumo = str(pub.get("resumo") or "").strip()
    chaves = pub.get("palavras_chave") or []

    meta = [("citation_title", pub.get("titulo"))]
    meta += [("citation_author", a) for a in autores_cit]
    capitulo = pub.get("tipo") == "capitulo"
    evento = pub.get("tipo") == "evento"
    nome_evento = pub.get("evento") or pub.get("veiculo")
    livro = pub.get("livro") or pub.get("veiculo")
    meta += [("citation_publication_date", str(pub.get("ano") or "")),
             ("citation_inbook_title" if capitulo else
              "citation_conference_title" if evento else "citation_journal_title",
              livro if capitulo else nome_evento if evento else
              (pub.get("periodico") or pub.get("veiculo"))),
             ("citation_isbn", pub.get("isbn") or ""),
             ("citation_publisher", pub.get("editora") or ""),
             ("citation_volume", volume.group(1) if volume else ""),
             ("citation_issue", numero.group(1) if numero else ""),
             ("citation_firstpage", paginas.group(1) if paginas else ""),
             ("citation_lastpage", paginas.group(2) if paginas else ""),
             ("citation_doi", doi),
             ("citation_pdf_url", pdf_abs),
             ("citation_abstract_html_url", endereco),
             ("citation_language", pub.get("idioma") or "pt")]
    meta += [("citation_keywords", k) for k in chaves]
    etiquetas = "\n".join(f'<meta name="{n}" content="{e(v)}">' for n, v in meta if v)

    ld = {"@context": "https://schema.org", "@type": "Chapter" if capitulo else "ScholarlyArticle",
          "headline": pub.get("titulo"), "name": pub.get("titulo"),
          "author": [{"@type": "Person", "name": a} for a in autores_cit],
          "datePublished": str(pub.get("ano") or ""),
          "inLanguage": pub.get("idioma") or "pt-BR",
          "isPartOf": ({"@type": "Book", "name": livro, "isbn": pub.get("isbn") or None,
                        "editor": pub.get("organizadores") or None,
                        "publisher": pub.get("editora") or None}
                       if capitulo else
                       {"@type": "PublicationIssue",
                        "issueNumber": numero.group(1) if numero else None,
                        "isPartOf": {"@type": "PublicationVolume",
                                     "volumeNumber": volume.group(1) if volume else None,
                                     "isPartOf": {"@type": "Periodical",
                                     "name": pub.get("periodico") or pub.get("veiculo")}}})}
    if not capitulo and not volume:
        ld["isPartOf"]["isPartOf"] = ld["isPartOf"]["isPartOf"]["isPartOf"]
    if evento:
        del ld["isPartOf"]
        ld["recordedAt"] = {"@type": "Event", "name": nome_evento,
                            "location": pub.get("cidade") or None,
                            "startDate": pub.get("data_evento") or None}
    if paginas:
        ld["pageStart"], ld["pageEnd"] = paginas.group(1), paginas.group(2)
    if doi:
        ld["identifier"] = {"@type": "PropertyValue", "propertyID": "DOI", "value": doi}
        ld["sameAs"] = f"https://doi.org/{doi}"
    if resumo:
        ld["abstract"] = resumo
    if chaves:
        ld["keywords"] = ", ".join(chaves)
    if endereco:
        ld["url"] = endereco
    if pdf:
        ld["encoding"] = {"@type": "MediaObject", "contentUrl": pdf_abs,
                          "encodingFormat": "application/pdf"}

    # Citacao sugerida (ABNT simplificada)
    def abnt(a):
        sob, _, pre = a.partition(",")
        return f"{sob.strip().upper()}, {pre.strip()}"
    cit = "; ".join(abnt(a) for a in autores_cit)
    if capitulo:
        cit += f". {e(pub.get('titulo'))}. In: "
        if pub.get("organizadores"):
            cit += f"{e(pub['organizadores'])} (org.). "
        cit += f"<em>{e(livro)}</em>."
        if pub.get("edicao"):
            cit += f" {e(pub['edicao'])}. ed."
        local = ": ".join(x for x in (pub.get("cidade"), pub.get("editora")) if x)
        cit += f" {e(local)}," if local else ""
        cit += f" {e(pub.get('ano'))}"
        if paginas:
            cit += f". p. {e(paginas.group(1))}-{e(paginas.group(2))}"
        cit += "."
    elif evento:
        cit += f". {e(pub.get('titulo'))}. In: <em>{e(nome_evento)}</em>"
        cit += f", {e(pub['cidade'])}" if pub.get("cidade") else ""
        cit += f", {e(pub.get('ano'))}."
    else:
        cit += f". {e(pub.get('titulo'))}. <em>{e(pub.get('periodico') or pub.get('veiculo'))}</em>"
        if volume:
            cit += f", v. {e(volume.group(1))}"
        if numero:
            cit += f", n. {e(numero.group(1))}"
        if paginas:
            cit += f", p. {e(paginas.group(1))}-{e(paginas.group(2))}"
        cit += f", {e(pub.get('ano'))}."
    if doi:
        cit += f' DOI: <a href="https://doi.org/{e(doi)}">{e(doi)}</a>.'

    botoes = []
    if pdf:
        botoes.append(f'<a class="vp-btn vp-btn-laranja" href="{e(pdf)}"{fora(pdf)}>Baixar o PDF</a>')
    url_pub = str(pub.get("url") or "").strip()
    if not pdf and url_pub and "doi.org" not in url_pub:
        rotulo = "Página do livro" if pub.get("tipo") == "capitulo" else "Acessar o texto"
        botoes.append(f'<a class="vp-btn vp-btn-laranja" href="{e(url_pub)}"{fora(url_pub)}>{rotulo}</a>')
    for rep_ in pub.get("repositorios") or []:
        botoes.append(f'<a class="vp-ext" href="{e(rep_["url"])}"{fora(rep_["url"])}>{e(rep_["nome"])}</a>')
    if doi:
        botoes.append(f'<a class="vp-ext" href="https://doi.org/{e(doi)}"{fora("https://doi.org/")}>doi:{e(doi)}</a>')
    resumo_html = paragrafos(resumo) if resumo else ""
    resumo_en = str(pub.get("resumo_en") or "").strip()
    resumo_en_html = (f'<h2>Abstract</h2>\n<div class="vp-artigo-resumo" lang="en">{paragrafos(resumo_en)}</div>'
                      if resumo_en else "")
    chaves_html = (f'<p class="vp-artigo-chaves"><strong>Palavras-chave:</strong> '
                   f'{e("; ".join(chaves))}</p>') if chaves else ""
    nota = (f'<div class="vp-artigo-nota">{paragrafos(str(pub["nota"]))}</div>'
            if pub.get("nota") else "")
    # [texto](endereco) na nota vira link (o texto ja passou por e())
    nota = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', nota)
    detalhe = e(pub.get("detalhe"))
    if capitulo:
        linha_fonte = "In: " + (f"{e(pub['organizadores'])} (org.), " if pub.get("organizadores") else "")
        linha_fonte += f"<em>{e(livro)}</em>"
        linha_fonte += "".join(f", {e(x)}" for x in (pub.get("editora"),) if x)
        linha_fonte += f", {detalhe}" if detalhe else ""
        if pub.get("isbn"):
            linha_fonte += f" · ISBN {e(pub['isbn'])}"
    elif evento:
        linha_fonte = f"<em>{e(nome_evento)}</em>"
        linha_fonte += "".join(f", {e(x)}" for x in (pub.get("sessao"), pub.get("cidade"),
                                                      pub.get("data_texto")) if x)
    else:
        linha_fonte = (f"<em>{e(pub.get('periodico') or pub.get('veiculo'))}</em>"
                       + (f", {detalhe}" if detalhe else ""))
    corpo = f"""<div class="vp-hero">
<div class="vp-wrap vp-secao">
<span class="vp-kicker">{"Capítulo de livro" if capitulo else "Trabalho em evento" if evento else "Artigo"} · {e(pub.get("ano"))}</span>
<h1>{e(pub.get("titulo"))}</h1>
<p class="vp-lead">{autores_html("; ".join(autores))}</p>
<p class="vp-veiculo">{linha_fonte}</p>
<div class="vp-links">{"".join(botoes)}</div>
</div>
</div>
<div class="vp-wrap vp-secao"><div class="vp-artigo">
<h2>Resumo</h2>
<div class="vp-artigo-resumo">{resumo_html}</div>
{chaves_html}
{resumo_en_html}
{nota}
<h2>Como citar</h2>
<p class="vp-artigo-citacao">{cit}</p>
<p><a href="publicacoes.html">← Todas as publicações</a></p>
</div></div>"""
    descricao = (resumo[:155] + "…") if len(resumo) > 160 else (resumo or str(pub.get("titulo")))
    return corpo, etiquetas + "\n" + json_ld(ld), descricao


def escreve_robots_sitemap(perfil: dict, extras=()) -> None:
    """robots.txt libera tudo e aponta o sitemap; o sitemap lista as cinco
    paginas. Ambos saem de site_url em perfil.yml; sem ele, nao ha o que
    escrever (o sitemap exige endereco absoluto)."""
    base = str(perfil.get("site_url") or "").rstrip("/")
    if not base:
        return
    (SAIDA / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")
    hoje = date.today().isoformat()
    urls = "".join(
        f"  <url>\n    <loc>{html.escape(base + '/' + ('' if arq == 'index.html' else arq))}</loc>\n"
        f"    <lastmod>{hoje}</lastmod>\n  </url>\n"
        for arq in [a for a, _ in PAGINAS] + list(extras))
    (SAIDA / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}</urlset>\n", encoding="utf-8")


def main() -> None:
    perfil = ler("perfil.yml")
    pubs_raw = ler("publicacoes.yml").get("publicacoes") or []
    orientacoes_raw = ler("orientacoes.yml").get("orientacoes") or []
    projetos = ler("projetos.yml")
    equipe = ler("equipe.yml")

    pubs = sorted(publicaveis(pubs_raw),
                  key=lambda p: (-(p.get("ano") or 0), str(p.get("titulo") or "")))
    orientacoes = publicaveis(orientacoes_raw)

    SAIDA.mkdir(parents=True, exist_ok=True)

    escritos = {
        "index.html": pagina(perfil, "index.html", "Início",
                             perfil.get("resumo", ""),
                             pagina_inicio(perfil, pubs, projetos, equipe),
                             dados_ld=json_ld(pessoa_ld(perfil))),
        "publicacoes.html": pagina(perfil, "publicacoes.html", "Publicações",
                                   f"Publicações de {perfil.get('nome')}, com DOI e link.",
                                   pagina_publicacoes(perfil, pubs), SCRIPT_FILTRO,
                                   dados_ld=json_ld(publicacoes_ld(perfil, pubs))),
        "orientacoes.html": pagina(perfil, "orientacoes.html", "Orientações",
                                   f"Orientações de {perfil.get('nome')}.",
                                   pagina_orientacoes(perfil, orientacoes)),
        "projetos.html": pagina(perfil, "projetos.html", "Projetos",
                                f"Projetos de pesquisa e software de {perfil.get('nome')}.",
                                pagina_projetos(perfil, projetos)),
        "nerd.html": pagina(perfil, "nerd.html", "O NERD",
                            equipe.get("nucleo", {}).get("resumo", ""),
                            pagina_nerd(perfil, equipe)),
    }

    artigos = []
    for pub in pubs:
        if pub.get("pagina"):
            corpo, cabeca, desc = pagina_artigo(perfil, pub)
            arq = f"{pub['pagina']}.html"
            escritos[arq] = pagina(perfil, arq, str(pub.get("titulo")), desc, corpo,
                                   cabeca_extra=cabeca)
            artigos.append(arq)

    for nome, conteudo in escritos.items():
        (SAIDA / nome).write_text(conteudo, encoding="utf-8")

    # Os .html e os ativos da raiz sao saida descartavel: saem de dados/ + ativos/.
    for ativo in sorted(ATIVOS.iterdir()):
        if ativo.is_file():
            shutil.copyfile(ativo, SAIDA / ativo.name)
        elif ativo.is_dir():  # ativos/fotos/ e afins
            shutil.copytree(ativo, SAIDA / ativo.name, dirs_exist_ok=True)
    (SAIDA / ".nojekyll").write_text("", encoding="utf-8")
    escreve_robots_sitemap(perfil, artigos)

    ocultos_pub = len(pubs_raw) - len(pubs)
    ocultos_ori = len(orientacoes_raw) - len(orientacoes)

    print(f"site gerado na raiz: {len(escritos)} paginas")
    print(f"  publicacoes  {len(pubs)} no ar" +
          (f", {ocultos_pub} com publicar: false" if ocultos_pub else ""))
    print(f"  orientacoes  {len(orientacoes)} no ar" +
          (f", {ocultos_ori} com publicar: false" if ocultos_ori else ""))
    print(f"  equipe       {len(equipe.get('membros') or [])} integrantes")


if __name__ == "__main__":
    main()
