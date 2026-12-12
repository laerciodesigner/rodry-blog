#!/usr/bin/env python3
"""Gera o blog da Rodry Studio: posts/*.md -> site/ (servido em rodrystudio.com.br/blog/).

Cada post começa com um frontmatter simples:
---
title: Título do artigo
description: Resumo de 150 a 160 caracteres para o Google
slug: url-do-artigo
date: 2026-11-30
tags: identidade visual, branding
cover: https://images.example.com/capa.jpg
cover_alt: Descrição da foto de capa
cover_credit: Nome de quem fotografou
cover_source: https://example.com/pagina-da-foto
faq: Pergunta 1? | Resposta 1 || Pergunta 2? | Resposta 2
---
A primeira tag é a categoria principal do artigo (vira /blog/categoria/<slug>/).
Sem cover, o artigo usa um fundo neutro no lugar da foto.

Gera também: páginas de categoria, /blog/busca/, /blog/search.json, /blog/blog.js,
sitemap.xml, feed.xml e llms.txt.
Sem dependências externas: rode `python3 build.py`.
"""
import hashlib, html, json, re, shutil
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, quote

ROOT = Path(__file__).parent
POSTS, OUT = ROOT / 'posts', ROOT / 'site'
BASE = 'https://rodrystudio.com.br'
BLOG = BASE + '/blog/'
AUTHOR_PHOTO = '/img/laercio-hd.jpg'
DEFAULT_SHARE_IMAGE = BASE + '/img/og-rodry.jpg'
DIAG = '/#diagnostico'
WA = 'https://wa.me/5584996358039?text=' + 'Ol%C3%A1%2C%20La%C3%A9rcio!%20Vim%20pelo%20blog%20e%20quero%20conversar%20sobre%20a%20minha%20marca.'
MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
BIO = ('Brand designer há mais de 10 anos, formado em Administração e pós-graduado em Gestão Estratégica de Negócios (UFRN). '
       'Fundador da Rodry Studio, estúdio de branding em Campinas (SP) que atende todo o Brasil e o exterior.')

# Categorias que aparecem sempre primeiro (quando houver artigos com essa tag).
CORE_CATS = ['branding', 'identidade-visual', 'logo', 'rebranding']
CAT_LABELS = {'branding': 'Branding', 'identidade-visual': 'Identidade visual', 'logo': 'Logo', 'rebranding': 'Rebranding',
              'designer-de-marcas': 'Designer de marcas', 'fitness-e-bem-estar': 'Fitness e bem-estar'}
CAT_DESC = {
    'branding': 'Estratégia, posicionamento e percepção de marca: como fazer o seu negócio ser lembrado e escolhido pelo valor, não pelo preço.',
    'identidade-visual': 'Cores, tipografia, símbolo e aplicações: como construir um sistema visual coerente que faz a sua marca ser reconhecida em qualquer lugar.',
    'logo': 'Tipos de logo, o que faz um logo funcionar e quando ele sozinho não basta para a sua empresa.',
    'rebranding': 'Quando e como renovar a marca: os sinais de que ela ficou para trás e a diferença entre um ajuste e um rebranding completo.',
    'designer-de-marcas': 'Como escolher, contratar e trabalhar com um designer de marcas, do briefing à entrega.',
    'fitness-e-bem-estar': 'Branding e identidade visual para academias, studios e profissionais de fitness e bem-estar.',
}
# "Comece por aqui": artigos de base, que respondem às primeiras dúvidas de quem vai investir na marca.
# Se algum não existir, completa com os artigos mais aprofundados (mais longos).
START_HERE = ['logo-ou-identidade-visual', 'quanto-custa-identidade-visual', 'quando-fazer-rebranding']


def esc(s):
    return html.escape(str(s), quote=True)


def slugify(t):
    t = t.lower().translate(str.maketrans('áàâãäéèêëíìîïóòôõöúùûüç', 'aaaaaeeeeiiiiooooouuuuc'))
    return re.sub(r'[^a-z0-9]+', '-', t).strip('-')


def inline(s):
    s = esc(s)
    s = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', s)
    s = re.sub(r'(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?!\w)', r'<em>\1</em>', s)
    s = re.sub(r'`(.+?)`', r'<code>\1</code>', s)

    def link(m):
        txt, url = m.group(1), html.unescape(m.group(2))
        ext = url.startswith('http') and 'rodrystudio.com.br' not in url
        return f'<a href="{esc(url)}"' + (' target="_blank" rel="noopener"' if ext else '') + f'>{txt}</a>'
    return re.sub(r'\[(.+?)\]\((.+?)\)', link, s)


def img_size(url, default=(1440, 900)):
    """Largura e altura a partir da URL (?w=1440&h=900), para reservar o espaço da imagem."""
    q = parse_qs(urlsplit(url).query)
    try:
        return int(q['w'][0]), int(q['h'][0])
    except (KeyError, ValueError, IndexError):
        return default


def md(text):
    out, para, lst, toc = [], [], None, []

    def flush():
        nonlocal para, lst
        if para:
            out.append('<p>' + inline(' '.join(para)) + '</p>'); para = []
        if lst:
            tag, items = lst
            out.append(f'<{tag}>' + ''.join(f'<li>{inline(i)}</li>' for i in items) + f'</{tag}>'); lst = None

    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            flush(); continue
        if re.match(r'^<!--.*-->$', line.strip()):
            continue
        m = re.match(r'^!\[(.*?)\]\((https://[^)\s]+)\)$', line.strip())
        if m:
            flush()
            w, h = img_size(m.group(2))
            out.append(f'<figure><img src="{esc(m.group(2))}" alt="{esc(m.group(1))}" width="{w}" height="{h}" loading="lazy" decoding="async"></figure>'); continue
        m = re.match(r'^(#{2,3})\s+(.*)', line)
        if m:
            flush()
            lvl, t = len(m.group(1)), m.group(2).strip()
            # Mesmo cálculo de antes, para não mudar as âncoras (#secao) já indexadas.
            hid = re.sub(r'[^a-z0-9]+', '-', t.lower().translate(str.maketrans('áàâãéêíóôõúüç', 'aaaaeeiooouuc'))).strip('-')
            if lvl == 2:
                toc.append((hid, t))
            out.append(f'<h{lvl} id="{hid}">{inline(t)}</h{lvl}>'); continue
        if line.startswith('> '):
            flush(); out.append('<blockquote><p>' + inline(line[2:]) + '</p></blockquote>'); continue
        m = re.match(r'^\s*(?:[-*]|(\d+)\.)\s+(.*)', line)
        if m:
            if para:
                out.append('<p>' + inline(' '.join(para)) + '</p>'); para = []
            tag = 'ol' if m.group(1) else 'ul'
            if not lst or lst[0] != tag:
                flush(); lst = (tag, [])
            lst[1].append(m.group(2)); continue
        if lst:
            flush()
        para.append(line.strip())
    flush()
    return '\n'.join(out), toc


def parse(path):
    raw = path.read_text(encoding='utf-8')
    m = re.match(r'^---\n(.*?)\n---\n(.*)$', raw, re.S)
    if not m:
        raise SystemExit(f'{path.name}: falta o frontmatter')
    meta = {}
    for ln in m.group(1).splitlines():
        if ':' in ln:
            k, v = ln.split(':', 1); v = v.strip()
            if len(v) > 1 and v[0] == v[-1] and v[0] in '"\'':
                v = v[1:-1]
            meta[k.strip()] = v
    for k in ('title', 'description', 'slug', 'date'):
        if not meta.get(k):
            raise SystemExit(f'{path.name}: falta "{k}" no frontmatter')
    meta['tags'] = [t.strip() for t in meta.get('tags', '').split(',') if t.strip()]
    meta['faq'] = [tuple(x.strip() for x in p.split('|', 1)) for p in meta.get('faq', '').split('||') if '|' in p]
    for key in ('cover', 'cover_source'):
        url = urlsplit(meta.get(key, ''))
        if url.scheme != 'https' or not url.hostname:
            meta.pop(key, None)
    meta['body'] = m.group(2).strip()
    meta['words'] = len(re.findall(r'\w+', meta['body']))
    meta['mins'] = max(1, round(meta['words'] / 200))
    first = meta['tags'][0] if meta['tags'] else 'Branding'
    meta['cat'] = slugify(first) or 'branding'
    meta['tag_slugs'] = [slugify(t) for t in meta['tags']] or ['branding']
    return meta


def data_br(iso):
    y, m, d = map(int, iso.split('-'))
    return f'{d} de {MESES[m - 1]} de {y}'


CSS = """
:root{--blue:#1100dd;--ink:#0b0b0c;--ink2:#47474b;--muted:#8a8a8e;--line:rgba(11,11,12,.1);--soft:#f5f5f2}
*{box-sizing:border-box;margin:0}
html{-webkit-text-size-adjust:100%}
body{background:#fff;color:var(--ink);font:400 17px/1.7 Manrope,system-ui,sans-serif;-webkit-font-smoothing:antialiased}
a{color:inherit}
img{max-width:100%;display:block}
button{font-family:inherit}
.wrap{width:min(1280px,100% - 48px);margin-inline:auto}
header{position:sticky;top:0;z-index:20;background:rgba(255,255,255,.88);backdrop-filter:saturate(1.4) blur(14px);-webkit-backdrop-filter:saturate(1.4) blur(14px);border-bottom:1px solid var(--line)}
.nav{display:flex;align-items:center;justify-content:space-between;gap:16px;height:72px}
.nav nav{display:flex;gap:26px;font-size:14px;font-weight:600}
.nav nav a{text-decoration:none;color:var(--ink2)}.nav nav a:hover,.nav nav a[aria-current]{color:var(--ink)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:10px;padding:14px 24px;border-radius:999px;font-weight:700;font-size:15px;line-height:1.2;text-decoration:none;border:0;cursor:pointer;font-family:inherit;transition:transform .2s,background .2s,color .2s}
.btn-primary{background:var(--blue);color:#fff}.btn-primary:hover{transform:translateY(-1px);background:#0d00b0}
.btn-ghost{border:1.5px solid var(--ink);background:#fff;color:var(--ink)}.btn-ghost:hover{background:var(--ink);color:#fff}
.nav .btn{padding:10px 18px;font-size:14px}
.eyebrow{font-size:12px;font-weight:700;letter-spacing:.22em;text-transform:uppercase;color:var(--muted)}
.eyebrow i{font-style:normal;color:var(--blue);margin-right:10px}
.eyebrow a{text-decoration:none}.eyebrow a:hover{color:var(--ink)}
.crumbs{font-size:13px;color:var(--muted);margin:32px 0 18px}.crumbs a{text-decoration:none}.crumbs a:hover{color:var(--ink)}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}

/* mídia dos cards: foto ou fundo neutro (posts sem cover) */
.media{position:relative;aspect-ratio:16/10;overflow:hidden;border-radius:4px;background:var(--soft)}
.media img{width:100%;height:100%;object-fit:cover;transition:transform .6s cubic-bezier(.2,.7,.2,1)}
.ph{background:linear-gradient(135deg,#f5f5f2 0%,#ecebe5 100%);display:flex;align-items:flex-end;padding:7% 7%}
.ph::before{content:'';position:absolute;top:7%;left:7%;width:10px;height:10px;border-radius:50%;background:var(--blue)}
.ph span{font-weight:800;font-size:clamp(20px,2.6vw,34px);line-height:1;letter-spacing:-.045em;color:rgba(11,11,12,.16)}

/* cards */
.card{min-width:0}
.card>a{display:grid;gap:16px;text-decoration:none;height:100%;align-content:start}
.card .copy{display:grid;gap:8px;align-content:start}
.tag{justify-self:start;font-size:12px;font-weight:700;padding:5px 11px;border-radius:999px;background:#e9eeff;color:var(--blue);line-height:1.4}
.card h3{font-size:20px;line-height:1.22;letter-spacing:-.025em;font-weight:800;transition:color .2s;text-wrap:pretty}
.card p{font-size:15px;color:var(--ink2);line-height:1.55;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.when{font-size:13px;color:var(--muted)}
.card>a:hover h3,.feature>a:hover h2{color:var(--blue)}
.card>a:hover .media img,.feature>a:hover .media img{transform:scale(1.03)}
.grid{display:grid;gap:40px 28px;grid-template-columns:repeat(4,minmax(0,1fr))}
.grid.c3{grid-template-columns:repeat(3,minmax(0,1fr))}
.grid.c2{grid-template-columns:repeat(2,minmax(0,1fr))}

/* topo do blog */
.masthead{display:grid;grid-template-columns:minmax(0,1fr) minmax(300px,420px);align-items:end;gap:40px;padding:8px 0 36px;border-bottom:1px solid var(--ink)}
.masthead h1{font-size:clamp(54px,8.6vw,118px);line-height:.92;letter-spacing:-.065em;font-weight:800;margin:16px 0 0}
.masthead .intro{display:grid;gap:18px;padding-bottom:6px}
.masthead .intro p{color:var(--ink2);line-height:1.55}
.search{display:flex;align-items:center;gap:6px;border:1.5px solid var(--ink);border-radius:999px;padding:5px 5px 5px 20px;background:#fff;transition:box-shadow .2s}
.search:focus-within{box-shadow:0 0 0 4px rgba(17,0,221,.12);border-color:var(--blue)}
.search svg{width:18px;height:18px;flex:none;stroke:var(--muted)}
.search input{flex:1;min-width:0;border:0;outline:0;background:transparent;font:500 16px/1.4 inherit;font-family:inherit;color:var(--ink);padding:9px 4px}
.search input::-webkit-search-cancel-button{cursor:pointer}
.search .btn{padding:11px 20px;font-size:14px}
.chips{display:flex;flex-wrap:wrap;gap:8px;padding:22px 0;border-bottom:1px solid var(--line)}
.chip{display:inline-flex;align-items:center;gap:8px;padding:8px 16px;border:1px solid var(--line);border-radius:999px;font-size:14px;font-weight:600;color:var(--ink2);text-decoration:none;white-space:nowrap;transition:border-color .2s,color .2s,background .2s}
.chip small{font-size:12px;color:var(--muted);font-weight:600}
.chip:hover{border-color:var(--ink);color:var(--ink)}
.chip[aria-current]{background:var(--ink);border-color:var(--ink);color:#fff}.chip[aria-current] small{color:#b9b9bf}

/* destaques */
.highlights{display:grid;grid-template-columns:minmax(0,1.75fr) minmax(0,1fr);gap:40px;margin:44px 0 0}
.feature>a{display:grid;gap:22px;text-decoration:none}
.feature .copy{display:grid;gap:12px;max-width:62ch}
.feature h2{font-size:clamp(30px,3.6vw,52px);line-height:1.02;letter-spacing:-.045em;font-weight:800;text-wrap:balance;transition:color .2s}
.feature p{color:var(--ink2);font-size:18px;line-height:1.55}
.hl-side{display:grid;gap:32px;align-content:start}
.hl-side .card h3{font-size:22px}
.hl-side .card+.card{padding-top:32px;border-top:1px solid var(--line)}

/* faixas por categoria */
.band{margin-top:96px}
.band-head{display:flex;align-items:end;justify-content:space-between;gap:20px;padding-bottom:16px;margin-bottom:28px;border-bottom:1px solid var(--ink)}
.band-head h2{font-size:clamp(26px,3vw,38px);line-height:1.05;letter-spacing:-.04em;font-weight:800}
.band-head p{font-size:15px;color:var(--ink2);margin-top:6px;max-width:60ch;line-height:1.5}
.more{flex:none;font-size:14px;font-weight:700;color:var(--blue);text-decoration:none;white-space:nowrap}
.more:hover{text-decoration:underline;text-underline-offset:4px}

/* últimos artigos + barra lateral */
.latest{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:64px;align-items:start}.latest>*{min-width:0}
.sidebar{display:grid;gap:20px;position:sticky;top:96px}
.box{border:1px solid var(--line);border-radius:20px;padding:24px}
.box-title{display:block;font-size:12px;font-weight:700;letter-spacing:.2em;text-transform:uppercase;color:var(--muted);margin-bottom:14px}
.about .who{display:flex;align-items:center;gap:14px;margin-bottom:12px}
.about img{width:64px;height:64px;border-radius:50%;object-fit:cover;flex:none}
.about b{display:block;font-size:17px;line-height:1.3}.about .who span{font-size:14px;color:var(--muted)}
.about p{font-size:14px;line-height:1.6;color:var(--ink2);margin-bottom:12px}
.about a.more{font-size:14px}
.cat-list{list-style:none;padding:0;display:grid}
.cat-list a{display:flex;justify-content:space-between;gap:10px;padding:9px 0;border-bottom:1px solid var(--line);font-size:15px;font-weight:600;text-decoration:none;color:var(--ink2)}
.cat-list li:last-child a{border-bottom:0}
.cat-list a:hover{color:var(--blue)}.cat-list small{color:var(--muted);font-size:13px;font-weight:600}
.start{list-style:none;padding:0;counter-reset:s;display:grid;gap:14px}
.start li{counter-increment:s;display:grid;grid-template-columns:34px 1fr;gap:6px;align-items:start}
.start li::before{content:counter(s,decimal-leading-zero);font-size:13px;font-weight:800;color:var(--blue);padding-top:3px}
.start a{font-size:15px;font-weight:700;line-height:1.35;text-decoration:none;letter-spacing:-.01em}
.start a:hover{color:var(--blue)}
.dark{background:var(--ink);color:#fff;border-radius:20px;padding:26px}
.dark strong{display:block;font-size:20px;line-height:1.2;letter-spacing:-.025em}
.dark p{font-size:15px;line-height:1.5;color:#c9c9d1;margin:8px 0 18px}
.dark .btn{width:100%}
.dark .btn+.btn{margin-top:10px}
.dark .btn-ghost{background:transparent;color:#fff;border-color:rgba(255,255,255,.4)}.dark .btn-ghost:hover{background:#fff;color:var(--ink)}
.all-link{margin-top:40px}
.page-end{height:110px}

/* busca */
.results{margin-top:40px}
.results[hidden],[data-hide-on-search][hidden]{display:none}
.results-head{font-size:15px;color:var(--ink2);margin-bottom:24px}
.results-head b{color:var(--ink)}
.empty{padding:40px;border:1px dashed var(--line);border-radius:20px;text-align:center;color:var(--ink2)}
.empty .chips{justify-content:center;border:0;padding-bottom:0}

/* páginas de categoria e busca */
.cat-head{display:grid;grid-template-columns:minmax(0,1fr) minmax(280px,420px);gap:40px;align-items:end;padding:8px 0 32px;border-bottom:1px solid var(--ink)}
.cat-head h1{font-size:clamp(44px,7vw,96px);line-height:.95;letter-spacing:-.06em;font-weight:800;margin:14px 0 0;text-wrap:balance}
.cat-head .intro{display:grid;gap:12px;padding-bottom:6px}
.cat-head .intro p{color:var(--ink2);line-height:1.55}
.cat-head .count{font-size:14px;color:var(--muted);font-weight:600}
.sub-h{font-size:22px;letter-spacing:-.03em;font-weight:800;margin:0 0 24px}
.cta-band{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:32px;align-items:center;margin-top:96px;background:var(--blue);color:#fff;border-radius:28px;padding:44px 48px}
.cta-band h2{font-size:clamp(26px,3vw,38px);letter-spacing:-.04em;line-height:1.08}
.cta-band p{color:#dfe5ff;margin-top:10px;max-width:56ch}
.cta-band .row{display:flex;flex-wrap:wrap;gap:12px}
.cta-band .btn-primary{background:#fff;color:var(--blue)}.cta-band .btn-ghost{background:transparent;border-color:rgba(255,255,255,.6);color:#fff}.cta-band .btn-ghost:hover{background:#fff;color:var(--blue)}

/* artigo */
.progress{position:fixed;top:0;left:0;right:0;height:3px;z-index:40;background:var(--blue);transform:scaleX(0);transform-origin:0 50%;pointer-events:none}
.art-head{max-width:980px}
.art-head h1{font-size:clamp(38px,5.8vw,80px);line-height:1;letter-spacing:-.05em;font-weight:800;margin:16px 0 20px;text-wrap:balance}
.art-head .lede{font-size:clamp(18px,1.7vw,21px);line-height:1.55;color:var(--ink2);max-width:62ch}
.meta{display:flex;flex-wrap:wrap;align-items:center;gap:10px 18px;margin:26px 0 0;font-size:14px;color:var(--muted)}
.meta img{width:40px;height:40px;border-radius:50%;object-fit:cover}
.meta b{color:var(--ink)}
.share{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.share>span{font-size:13px;font-weight:700;color:var(--muted);margin-right:4px}
.sbtn{display:inline-flex;align-items:center;gap:8px;padding:8px 14px;border:1px solid var(--line);border-radius:999px;background:#fff;font-size:13px;font-weight:700;color:var(--ink2);text-decoration:none;cursor:pointer;transition:border-color .2s,color .2s}
.sbtn svg{width:16px;height:16px;fill:currentColor;flex:none}
.sbtn:hover{border-color:var(--ink);color:var(--ink)}
.post .sbtn{color:var(--ink2);text-decoration:none}.post .sbtn:hover{color:var(--ink)}.sbtn.ok,.post .sbtn.ok{border-color:var(--blue);color:var(--blue)}
.art-head .share{margin-top:22px}
.article-cover{margin:40px 0 0}
.article-cover .media{aspect-ratio:2/1}
.article-cover .ph{aspect-ratio:4/1}
.article-cover figcaption{font-size:12px;color:var(--ink2);margin-top:8px;text-align:right}
.article-cover a{text-underline-offset:3px}
.art-layout{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:96px;margin:56px 0 0;align-items:start}
.art-aside{position:sticky;top:96px;display:grid;gap:18px;max-height:calc(100vh - 120px);overflow:auto;scrollbar-width:thin}
.toc-box{border:1px solid var(--line);border-radius:20px;padding:20px 20px 14px}
.toc-box ol,.toc-m ol{list-style:none;padding:0;margin:0;counter-reset:t}
.toc-box li,.toc-m li{counter-increment:t}
.toc-box a,.toc-m a{display:grid;grid-template-columns:26px 1fr;font-size:14px;line-height:1.4;color:var(--ink2);text-decoration:none;padding:7px 0;transition:color .2s}
.toc-box a::before,.toc-m a::before{content:counter(t,decimal-leading-zero);font-size:11px;font-weight:800;color:var(--muted);padding-top:2px}
.toc-box a:hover,.toc-m a:hover{color:var(--blue)}
.toc-box a.on{color:var(--ink);font-weight:700}.toc-box a.on::before{color:var(--blue)}
.toc-m{display:none;border:1px solid var(--line);border-radius:18px;margin:0 0 32px}
.toc-m summary{cursor:pointer;list-style:none;display:flex;justify-content:space-between;align-items:center;gap:12px;padding:16px 20px;font-weight:700;font-size:15px}
.toc-m summary::-webkit-details-marker{display:none}
.toc-m summary::after{content:'+';color:var(--blue);font-size:22px;line-height:1}
.toc-m[open] summary::after{content:'–'}
.toc-m summary small{font-weight:600;color:var(--muted);font-size:13px;margin-left:auto}
.toc-m ol{padding:0 20px 12px}
.post{max-width:740px;font-size:clamp(17px,1.7vw,19px);line-height:1.8}
.post h2{font-size:clamp(26px,3vw,34px);line-height:1.15;letter-spacing:-.035em;font-weight:800;margin:52px 0 14px;scroll-margin-top:96px}
.post h3{font-size:21px;line-height:1.3;letter-spacing:-.02em;font-weight:800;margin:32px 0 8px;scroll-margin-top:96px}
.post p{margin:0 0 18px;color:#2a2a2e}
.post ul,.post ol{margin:0 0 22px;padding-left:22px;color:#2a2a2e}.post li{margin:6px 0}
.post a{color:var(--blue);text-underline-offset:3px}
.post blockquote{margin:28px 0;padding:22px 26px;background:var(--soft);border-radius:18px;font-size:19px;font-weight:600;letter-spacing:-.01em;line-height:1.55}.post blockquote p{margin:0;color:var(--ink)}
.post figure{margin:32px 0}.post figure img{width:100%;height:auto;border-radius:4px;background:var(--soft)}
.post code{background:var(--soft);padding:2px 6px;border-radius:6px;font-size:.9em}
.post>:first-child{margin-top:0}
.inline-cta{display:grid;grid-template-columns:minmax(0,1fr);gap:16px;margin:44px 0;padding:30px 32px;background:var(--soft);border-radius:24px;border-left:4px solid var(--blue);font-size:16px;line-height:1.55}
.post .inline-cta strong{display:block;font-size:22px;line-height:1.2;letter-spacing:-.025em;color:var(--ink);margin-top:8px}
.post .inline-cta p{margin:0;color:var(--ink2)}
.inline-cta .row{display:flex;flex-wrap:wrap;gap:10px}
.post .inline-cta .btn{font-size:15px;padding:12px 22px}
.post .inline-cta .btn-primary{color:#fff}.post .inline-cta .btn-ghost{color:var(--ink);background:transparent}.post .inline-cta .btn-ghost:hover{color:#fff;background:var(--ink)}
.faq{margin-top:56px}.post .faq h2{margin-top:0}
.faq details{border-bottom:1px solid var(--line);padding:18px 0}
.faq summary{cursor:pointer;font-weight:700;font-size:18px;line-height:1.4;list-style:none;display:flex;justify-content:space-between;gap:16px}
.faq summary::-webkit-details-marker{display:none}
.faq summary::after{content:'+';color:var(--blue);font-size:22px;line-height:1}.faq details[open] summary::after{content:'–'}
.faq details p{margin:10px 0 0;color:var(--ink2)}
.share-end{margin:48px 0 0;padding:22px 0;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.author{display:grid;grid-template-columns:88px 1fr;gap:22px;align-items:start;margin:40px 0 0;padding:28px;border:1px solid var(--line);border-radius:24px;font-size:15px;line-height:1.6}
.author img{width:88px;height:88px;border-radius:50%;object-fit:cover}
.author .eyebrow{font-size:11px}
.author b{display:block;font-size:20px;letter-spacing:-.02em;margin:4px 0 2px}
.post .author p{margin:6px 0 12px;font-size:15px;color:var(--ink2);line-height:1.6}
.author .links{display:flex;flex-wrap:wrap;gap:8px 18px;font-size:14px;font-weight:700}
.post .author .links a{text-decoration:none}.post .author .links a:hover{text-decoration:underline}
.end-cta{margin:40px 0 0;background:var(--blue);color:#fff;border-radius:28px;padding:40px 36px}
.post .end-cta h2{color:#fff;margin:0 0 10px;font-size:clamp(24px,3vw,32px);letter-spacing:-.035em;line-height:1.15}
.post .end-cta p{color:#dfe5ff;margin:0 0 24px}
.end-cta .row{display:flex;flex-wrap:wrap;gap:12px}
.post .end-cta .btn{color:var(--blue)}
.end-cta .btn-primary{background:#fff;color:var(--blue)}.post .end-cta .btn-ghost{background:transparent;border-color:rgba(255,255,255,.6);color:#fff}.post .end-cta .btn-ghost:hover{background:#fff;color:var(--blue)}

footer{border-top:1px solid var(--line);padding:28px 0;font-size:14px;color:var(--muted);margin-top:96px}
.foot{display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px}.foot nav{display:flex;gap:18px}.foot a{text-decoration:none}.foot a:hover{color:var(--ink)}
.float{position:fixed;right:18px;bottom:18px;z-index:30;width:56px;height:56px;border-radius:50%;background:#25d366;display:grid;place-items:center;box-shadow:0 12px 30px -8px rgba(0,0,0,.35)}
.float svg{width:28px;height:28px;fill:#fff}

@media (max-width:1180px){.grid{grid-template-columns:repeat(3,minmax(0,1fr))}.latest{grid-template-columns:minmax(0,1fr) 300px;gap:44px}.art-layout{gap:56px;grid-template-columns:minmax(0,1fr) 260px}}
@media (max-width:1023px){.art-layout{grid-template-columns:1fr;margin-top:40px}.art-aside{display:none}.toc-m{display:block}.post{max-width:none}}
@media (max-width:960px){.nav nav{display:none}.masthead,.cat-head{grid-template-columns:1fr;gap:22px}.highlights{grid-template-columns:1fr;gap:40px}
.hl-side{grid-template-columns:1fr 1fr;gap:28px}.hl-side .card+.card{padding-top:0;border-top:0}
.latest{grid-template-columns:1fr}.sidebar{position:static;grid-template-columns:1fr 1fr}.sidebar .about{grid-column:1/-1}
.grid,.grid.c3{grid-template-columns:repeat(2,minmax(0,1fr))}.cta-band{grid-template-columns:1fr;padding:36px 32px}}
@media (max-width:640px){
body{font-size:16px}.wrap{width:calc(100% - 32px)}.nav{height:64px}.nav .btn{padding:9px 14px;font-size:13px}
.crumbs{margin:22px 0 12px}
.masthead{padding-bottom:26px}.masthead h1{font-size:clamp(46px,15vw,72px)}
.chips{flex-wrap:nowrap;overflow-x:auto;margin-inline:-16px;padding-inline:16px;scrollbar-width:none;-webkit-overflow-scrolling:touch}.chips::-webkit-scrollbar{display:none}
.highlights{margin-top:28px}.feature p{font-size:16px}
.hl-side{grid-template-columns:1fr;gap:24px}
.hl-side .card>a,.grid.c2 .card>a,.list-mode .card>a{grid-template-columns:116px 1fr;gap:14px}
.hl-side .card .media,.grid.c2 .card .media,.list-mode .card .media{aspect-ratio:1/1}
.hl-side .card h3,.grid.c2 .card h3,.list-mode .card h3{font-size:17px}
.hl-side .card p,.grid.c2 .card p,.list-mode .card p{display:none}
.hl-side .card .tag,.grid.c2 .card .tag,.list-mode .card .tag{font-size:11px;padding:3px 9px}
.hl-side .ph span,.grid.c2 .ph span,.list-mode .ph span{display:none}
.grid.c2{grid-template-columns:1fr;gap:22px}
.band{margin-top:72px}.band-head{flex-wrap:wrap}
.band-scroll .grid{display:flex;overflow-x:auto;scroll-snap-type:x mandatory;gap:16px;margin-inline:-16px;padding:0 16px 6px;scrollbar-width:none}.band-scroll .grid::-webkit-scrollbar{display:none}
.band-scroll .grid .card{flex:0 0 80%;scroll-snap-align:start}
.grid.c3{grid-template-columns:1fr}
.sidebar{grid-template-columns:1fr}
.cta-band{padding:30px 22px;border-radius:22px;margin-top:72px}.cta-band .btn{flex:1 1 100%}
.art-head h1{font-size:clamp(34px,10vw,48px)}
.article-cover{margin-top:28px;margin-inline:-16px}.article-cover .media{aspect-ratio:16/10;border-radius:0}.article-cover .ph{aspect-ratio:2/1}.article-cover figcaption{padding:0 16px}
.share>span{width:100%}
.inline-cta{padding:24px 20px;margin-inline:-4px}.post .inline-cta .btn{flex:1 1 100%}
.end-cta{padding:30px 22px;border-radius:22px}.end-cta .btn{flex:1 1 100%}
.author{grid-template-columns:60px 1fr;gap:16px;padding:20px}.author img{width:60px;height:60px}
.empty{padding:28px 16px}
}
@media (prefers-reduced-motion:reduce){*{transition:none!important;scroll-behavior:auto!important}}
"""

JS = r"""
(function(){
  var d=document;
  // Barra de progresso de leitura
  var bar=d.querySelector('.progress'),art=d.querySelector('.post');
  if(bar&&art){var tick=false;var upd=function(){tick=false;var r=art.getBoundingClientRect(),h=r.height-window.innerHeight*.6;var p=h>0?Math.min(1,Math.max(0,-r.top/h)):1;bar.style.transform='scaleX('+p+')';};
    window.addEventListener('scroll',function(){if(!tick){tick=true;requestAnimationFrame(upd);}},{passive:true});window.addEventListener('resize',upd);upd();}
  // Índice: marca a seção atual
  var links=[].slice.call(d.querySelectorAll('.toc-box a'));
  if(links.length&&'IntersectionObserver' in window){var map={};links.forEach(function(a){map[a.getAttribute('href').slice(1)]=a;});
    var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){links.forEach(function(a){a.classList.remove('on');});var a=map[e.target.id];if(a)a.classList.add('on');}});},{rootMargin:'-90px 0px -70% 0px'});
    Object.keys(map).forEach(function(id){var el=d.getElementById(id);if(el)io.observe(el);});}
  // Copiar link
  [].forEach.call(d.querySelectorAll('[data-copy]'),function(b){b.hidden=false;b.addEventListener('click',function(){var u=b.getAttribute('data-copy'),lb=b.querySelector('span'),old=lb.textContent;
    var done=function(){b.classList.add('ok');lb.textContent='Link copiado';setTimeout(function(){b.classList.remove('ok');lb.textContent=old;},2200);};
    if(navigator.clipboard){navigator.clipboard.writeText(u).then(done,function(){window.prompt('Copie o link:',u);});}else{window.prompt('Copie o link:',u);}});});
  // Busca instantânea (lê /blog/search.json)
  var form=d.querySelector('form[data-search]');if(!form)return;
  var input=form.querySelector('input'),out=d.getElementById('resultados'),hide=[].slice.call(d.querySelectorAll('[data-hide-on-search]')),data=null,loading=null;
  if(!input||!out)return;
  var norm=function(s){return String(s||'').normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase();};
  var esc=function(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});};
  var load=function(){if(!loading){loading=fetch('/blog/search.json').then(function(r){if(!r.ok)throw 0;return r.json();}).then(function(j){data=j.map(function(p){p._t=norm(p.title);p._all=norm([p.title,p.description,p.category,(p.tags||[]).join(' ')].join(' '));return p;});return data;});}return loading;};
  var card=function(p){var m=p.cover?'<div class="media"><img src="'+esc(p.cover)+'" alt="" width="1440" height="900" loading="lazy" decoding="async"></div>':'<div class="media ph" aria-hidden="true"><span>'+esc(p.category)+'</span></div>';
    return '<article class="card"><a href="'+esc(p.url)+'">'+m+'<div class="copy"><span class="tag">'+esc(p.category)+'</span><h3>'+esc(p.title)+'</h3><p>'+esc(p.description)+'</p><small class="when">'+esc(p.date)+' · '+esc(p.readingTime)+'</small></div></a></article>';};
  var show=function(on){out.hidden=!on;hide.forEach(function(el){el.hidden=on;});};
  var run=function(){var q=norm(input.value).trim();if(q.length<2){show(false);out.innerHTML='';return;}
    load().then(function(list){if(norm(input.value).trim()!==q)return;var terms=q.split(/\s+/);
      var res=list.filter(function(p){return terms.every(function(t){return p._all.indexOf(t)>-1;});}).map(function(p){var s=0;terms.forEach(function(t){if(p._t.indexOf(t)>-1)s+=2;});return [s,p];}).sort(function(a,b){return b[0]-a[0];}).map(function(x){return x[1];});
      var head='<p class="results-head" role="status">'+(res.length?'<b>'+res.length+'</b> '+(res.length>1?'artigos encontrados':'artigo encontrado')+' para “'+esc(input.value.trim())+'”':'')+'</p>';
      out.innerHTML=res.length?head+'<div class="grid c3">'+res.map(card).join('')+'</div>':'<div class="empty" role="status"><p>Nenhum artigo encontrado para “'+esc(input.value.trim())+'”. Tente outra palavra ou navegue pelas categorias:</p>'+(d.querySelector('.chips')?'<div class="chips">'+d.querySelector('.chips').innerHTML+'</div>':'')+'</div>';
      show(true);}).catch(function(){show(false);});};
  var t;input.addEventListener('input',function(){clearTimeout(t);t=setTimeout(run,120);});
  input.addEventListener('focus',load,{once:true});
  form.addEventListener('submit',function(e){e.preventDefault();clearTimeout(t);run();input.blur();});
  var q0=new URLSearchParams(location.search).get('q');if(q0){input.value=q0;run();}
})();
"""

WA_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M17.5 14.4c-.3-.1-1.8-.9-2-1-.3-.1-.5-.1-.7.1-.2.3-.8 1-.9 1.2-.2.2-.3.2-.6.1-.3-.1-1.3-.5-2.4-1.5-.9-.8-1.5-1.8-1.7-2.1-.2-.3 0-.5.1-.6l.4-.5c.2-.2.2-.3.3-.5.1-.2 0-.4 0-.5l-.9-2.2c-.2-.6-.5-.5-.7-.5h-.6c-.2 0-.5.1-.8.4-.3.3-1 1-1 2.5s1.1 2.9 1.2 3.1c.1.2 2.1 3.2 5.1 4.5.7.3 1.3.5 1.7.6.7.2 1.4.2 1.9.1.6-.1 1.8-.7 2-1.4.2-.7.2-1.3.2-1.4-.1-.1-.3-.2-.6-.3zM12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2z"/></svg>'
LI_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4.98 3.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zM3 9.5h4V21H3zM9.5 9.5h3.8v1.6h.1c.5-1 1.8-2 3.8-2 4 0 4.8 2.6 4.8 6V21h-4v-5.2c0-1.2 0-2.8-1.7-2.8s-2 1.3-2 2.7V21h-4z"/></svg>'
LINK_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10.6 13.4a1 1 0 0 1 0-1.4l3.5-3.5a1 1 0 1 1 1.4 1.4L12 13.4a1 1 0 0 1-1.4 0zm-2.8 5.7a4 4 0 0 1-2.9-6.8l2.1-2.1a1 1 0 1 1 1.4 1.4l-2.1 2.1a2 2 0 1 0 2.8 2.8l2.1-2.1a1 1 0 1 1 1.4 1.4l-2.1 2.1a4 4 0 0 1-2.7 1.2zm7.8-5.3a1 1 0 0 1-.7-1.7l2.1-2.1a2 2 0 1 0-2.8-2.8L12.1 9.3a1 1 0 1 1-1.4-1.4l2.1-2.1a4 4 0 1 1 5.6 5.6l-2.1 2.1a1 1 0 0 1-.7.3z"/></svg>'
SEARCH_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>'
JS_VERSION = hashlib.sha1(JS.encode()).hexdigest()[:8]


def ld(schema):
    return json.dumps(schema, ensure_ascii=False).replace('</', '<\\/')


def page(title, desc, url, body, schema, og_type='website', active='', image=DEFAULT_SHARE_IMAGE,
         robots='index, follow, max-image-preview:large', before=''):
    return f'''<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{url}">
<meta name="robots" content="{robots}">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="Rodry Studio">
<meta property="og:locale" content="pt_BR">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{esc(image)}">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/img/rodry-simbolo.svg" type="image/svg+xml">
<link rel="alternate" type="application/rss+xml" title="Blog da Rodry Studio" href="{BLOG}feed.xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>{CSS}</style>
<script type="application/ld+json">{ld(schema)}</script>
</head>
<body>
{before}<header>
  <div class="wrap nav">
    <a href="/" aria-label="Rodry Studio, página inicial"><img src="/img/rodry-logo-dark.svg" alt="Rodry Studio de Design" width="146" height="32" style="height:32px;width:auto"></a>
    <nav aria-label="Seções">
      <a href="/#projetos">Projetos</a><a href="/#servicos">Serviços</a><a href="/#processo">Processo</a><a href="/blog/"{' aria-current="page"' if active == 'blog' else ''}>Blog</a><a href="/#diagnostico">Diagnóstico</a>
    </nav>
    <a class="btn btn-primary" href="{WA}" target="_blank" rel="noopener">Pedir proposta</a>
  </div>
</header>
<main>
{body}
</main>
<footer>
  <div class="wrap foot">
    <span>© {date.today().year} Rodry Studio · Branding e identidade visual · Campinas (SP)</span>
    <nav aria-label="Redes"><a href="https://www.instagram.com/laerciorodry/" target="_blank" rel="noopener">Instagram</a><a href="https://www.behance.net/laerciodesign" target="_blank" rel="noopener">Behance</a><a href="{WA}" target="_blank" rel="noopener">WhatsApp</a></nav>
  </div>
</footer>
<a class="float" href="{WA}" target="_blank" rel="noopener" aria-label="Conversar no WhatsApp">{WA_SVG}</a>
<script src="/blog/blog.js?v={JS_VERSION}" defer></script>
<script src="/diag.js?v=5" defer></script>
</body>
</html>
'''


AUTHOR = {'@type': 'Person', '@id': BASE + '/#laercio', 'name': 'Laércio Rodry', 'jobTitle': 'Brand designer', 'url': BASE + '/',
          'image': BASE + AUTHOR_PHOTO, 'sameAs': ['https://www.instagram.com/laerciorodry/', 'https://www.behance.net/laerciodesign']}
ORG = {'@type': 'ProfessionalService', '@id': BASE + '/#estudio', 'name': 'Rodry Studio', 'url': BASE + '/', 'logo': BASE + '/img/rodry-logo.png'}


class Cats:
    """Categorias: a primeira tag de cada post é a principal. As páginas de categoria
    mostram os posts com essa categoria principal e, depois, os que têm a tag em outra posição."""

    def __init__(self, posts):
        self.label, seen = {}, {}
        for p in posts:
            for t, s in zip(p['tags'] or ['Branding'], p['tag_slugs']):
                seen.setdefault(s, t[:1].upper() + t[1:])
        primary = {p['cat'] for p in posts}
        slugs = [s for s in CORE_CATS if s in seen] + sorted(primary - set(CORE_CATS))
        self.members = {}
        for s in slugs:
            self.label[s] = CAT_LABELS.get(s, seen[s])
            ms = [p for p in posts if s in p['tag_slugs']]
            self.members[s] = sorted(ms, key=lambda p: (p['cat'] != s, [-ord(c) for c in p['date']]))
        core = [s for s in slugs if s in CORE_CATS]
        rest = sorted((s for s in slugs if s not in CORE_CATS), key=lambda s: (-len(self.members[s]), self.label[s]))
        self.order = core + rest

    def name(self, slug):
        return self.label.get(slug, slug)

    def desc(self, slug):
        return CAT_DESC.get(slug) or (f'Artigos sobre {self.name(slug).lower()} no blog da Rodry Studio, '
                                       'com orientações práticas de Laércio Rodry, brand designer.')


CATS = None


def cat_label(p):
    return CATS.name(p['cat'])


def media(p, priority=False):
    if not p.get('cover'):
        return f'<div class="media ph" aria-hidden="true"><span>{esc(cat_label(p))}</span></div>'
    w, h = img_size(p['cover'])
    loading = 'fetchpriority="high"' if priority else 'loading="lazy"'
    return f'<div class="media"><img src="{esc(p["cover"])}" alt="" width="{w}" height="{h}" decoding="async" {loading}></div>'


def card(p, desc=True):
    return (f'<article class="card"><a href="/blog/{p["slug"]}/">{media(p)}<div class="copy">'
            f'<span class="tag">{esc(cat_label(p))}</span><h3>{esc(p["title"])}</h3>'
            + (f'<p>{esc(p["description"])}</p>' if desc else '') +
            f'<small class="when">{data_br(p["date"])} · {p["mins"]} min de leitura</small></div></a></article>')


def feature(p):
    return (f'<article class="feature"><a href="/blog/{p["slug"]}/">{media(p, priority=True)}<div class="copy">'
            f'<p class="eyebrow"><i>●</i>{esc(cat_label(p))}</p><h2>{esc(p["title"])}</h2>'
            f'<p>{esc(p["description"])}</p><small class="when">{data_br(p["date"])} · {p["mins"]} min de leitura</small></div></a></article>')


def grid(ps, cols=3, extra=''):
    c = {2: ' c2', 3: ' c3'}.get(cols, '')
    return f'<div class="grid{c}{extra}">' + ''.join(card(p) for p in ps) + '</div>'


def chips(active=None, home=True):
    cur_all = ' aria-current="page"' if active == '' else ''
    items = [f'<a class="chip" href="/blog/"{cur_all}>Todos</a>'] if home else []
    for s in CATS.order:
        cur = ' aria-current="page"' if s == active else ''
        items.append(f'<a class="chip" href="/blog/categoria/{s}/"{cur}>{esc(CATS.name(s))} <small>{len(CATS.members[s])}</small></a>')
    return '<nav class="chips" aria-label="Categorias">' + ''.join(items) + '</nav>'


def search_form(value=''):
    return (f'<form class="search" action="/blog/busca/" method="get" role="search" data-search>'
            f'<label class="sr" for="q">Buscar no blog</label>{SEARCH_SVG}'
            f'<input id="q" type="search" name="q" value="{esc(value)}" placeholder="Buscar artigos: logo, cores, rebranding…" autocomplete="off" enterkeyhint="search">'
            f'<button class="btn btn-primary" type="submit">Buscar</button></form>')


def diag_buttons(primary='Fazer o diagnóstico grátis'):
    return (f'<a class="btn btn-primary" href="{DIAG}" data-diag="marca">{primary}</a>'
            f'<a class="btn btn-ghost" href="{WA}" target="_blank" rel="noopener">Conversar no WhatsApp</a>')


def cta_band():
    return (f'<section class="cta-band"><div><h2>Quer saber como está a sua marca?</h2><p>Faça o diagnóstico gratuito em 3 minutos '
            f'ou me chame no WhatsApp para conversar sobre o seu momento.</p></div><div class="row">{diag_buttons()}</div></section>')


def share(url, title, label='Compartilhe'):
    wa = 'https://wa.me/?text=' + quote(f'{title} {url}')
    li = 'https://www.linkedin.com/sharing/share-offsite/?url=' + quote(url, safe='')
    return (f'<div class="share"><span>{label}</span>'
            f'<a class="sbtn" href="{esc(wa)}" target="_blank" rel="noopener">{WA_SVG}WhatsApp</a>'
            f'<a class="sbtn" href="{esc(li)}" target="_blank" rel="noopener">{LI_SVG}LinkedIn</a>'
            f'<button class="sbtn" type="button" data-copy="{esc(url)}" hidden>{LINK_SVG}<span>Copiar link</span></button></div>')


def crumbs(*items):
    parts = [f'<a href="{u}">{esc(n)}</a>' if u else esc(n) for n, u in items]
    return '<nav class="crumbs" aria-label="Você está em">' + ' › '.join(parts) + '</nav>'


def crumbs_ld(*items):
    return {'@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i, 'name': n, 'item': u} for i, (n, u) in enumerate(items, 1)]}


def article_cover(p):
    if not p.get('cover'):
        return f'<div class="article-cover"><div class="media ph" aria-hidden="true"><span>{esc(cat_label(p))}</span></div></div>'
    w, h = img_size(p['cover'])
    image = f'<div class="media"><img src="{esc(p["cover"])}" alt="{esc(p.get("cover_alt", ""))}" width="{w}" height="{h}" decoding="async" fetchpriority="high"></div>'
    credit, source = p.get('cover_credit'), p.get('cover_source')
    caption = f'<figcaption>Foto ilustrativa: <a href="{esc(source)}">{esc(credit)}</a></figcaption>' if credit and source else ''
    return f'<figure class="article-cover">{image}{caption}</figure>'


def related(p, posts):
    def score(q):
        return (q['cat'] == p['cat'], len(set(q['tag_slugs']) & set(p['tag_slugs'])), q['date'])
    return sorted((q for q in posts if q is not p), key=score, reverse=True)[:3]


def insert_mid_cta(body_html, cta):
    """Coloca a chamada depois da 2ª seção (antes do 3º ##); com só 2 seções, antes do 2º."""
    idx = [m.start() for m in re.finditer(r'<h2 ', body_html)]
    if len(idx) >= 3:
        at = idx[2]
    elif len(idx) == 2:
        at = idx[1]
    else:
        return body_html
    return body_html[:at] + cta + '\n' + body_html[at:]


def build_article(p, posts):
    url = f'{BLOG}{p["slug"]}/'
    cat = p['cat']
    cat_url = f'{BLOG}categoria/{cat}/'
    body_html, toc = md(p['body'])
    faq_html = ''
    if p['faq']:
        faq_html = '<section class="faq"><h2 id="perguntas-frequentes">Perguntas frequentes</h2>' + ''.join(
            f'<details><summary>{esc(q)}</summary><p>{inline(a)}</p></details>' for q, a in p['faq']) + '</section>'
        toc = toc + [('perguntas-frequentes', 'Perguntas frequentes')]
    mid = (f'<aside class="inline-cta" aria-label="Diagnóstico gratuito"><div><span class="eyebrow"><i>●</i>Diagnóstico gratuito</span>'
           f'<strong>Sua marca está ajudando ou atrapalhando as vendas?</strong></div>'
           f'<p>Descubra a nota da sua marca em 3 minutos, com um plano em 3 passos. Se preferir, me chame no WhatsApp.</p>'
           f'<div class="row">{diag_buttons()}</div></aside>')
    body_html = insert_mid_cta(body_html, mid)
    toc_items = ''.join(f'<li><a href="#{h}">{esc(t)}</a></li>' for h, t in toc)
    toc_side = f'<nav class="toc-box" aria-label="Neste artigo"><span class="box-title">Neste artigo</span><ol>{toc_items}</ol></nav>' if toc else ''
    toc_mob = f'<details class="toc-m"><summary>Neste artigo <small>{len(toc)} seções</small></summary><ol>{toc_items}</ol></details>' if toc else ''
    share_image = p.get('cover', DEFAULT_SHARE_IMAGE)
    rel = related(p, posts)
    body = f'''<article>
<div class="wrap">
  {crumbs(("Início", "/"), ("Blog", "/blog/"), (cat_label(p), f"/blog/categoria/{cat}/"), (p["title"], None))}
  <div class="art-head">
    <p class="eyebrow"><i>●</i><a href="/blog/categoria/{cat}/">{esc(cat_label(p))}</a></p>
    <h1>{esc(p["title"])}</h1>
    <p class="lede">{esc(p["description"])}</p>
    <div class="meta"><img src="{AUTHOR_PHOTO}" alt="" width="40" height="40" decoding="async"><span>Por <b>Laércio Rodry</b>, brand designer</span><span><time datetime="{p["date"]}">{data_br(p["date"])}</time></span><span>{p["mins"]} min de leitura</span></div>
    {share(url, p["title"])}
  </div>
  {article_cover(p)}
  <div class="art-layout">
    <div class="post">
{toc_mob}
{body_html}
{faq_html}
      <div class="share-end">{share(url, p["title"], "Gostou? Compartilhe este artigo")}</div>
      <section class="author" aria-label="Sobre o autor"><img src="{AUTHOR_PHOTO}" alt="Laércio Rodry" width="88" height="88" loading="lazy" decoding="async"><div><span class="eyebrow">Quem escreve</span><b>Laércio Rodry</b><p>{BIO}</p><div class="links"><a href="/">Conheça a Rodry Studio →</a><a href="/#projetos">Ver projetos</a><a href="https://www.instagram.com/laerciorodry/" target="_blank" rel="noopener">Instagram</a></div></div></section>
      <section class="end-cta"><h2>Quer saber como está a sua marca?</h2><p>Faça o diagnóstico gratuito em 3 minutos ou me chame no WhatsApp para conversar sobre o seu momento.</p><div class="row">{diag_buttons()}</div></section>
    </div>
    <aside class="art-aside">
      {toc_side}
      <div class="dark"><strong>Sua marca vende pelo valor?</strong><p>Descubra a nota da sua marca em 3 minutos, com um plano em 3 passos.</p><a class="btn btn-primary" href="{DIAG}" data-diag="marca">Fazer o diagnóstico</a></div>
    </aside>
  </div>
</div>
</article>
<section class="wrap band band-scroll" aria-labelledby="continue">
  <div class="band-head"><h2 id="continue">Continue lendo</h2><a class="more" href="/blog/categoria/{cat}/">Mais sobre {esc(cat_label(p).lower())} →</a></div>
  {grid(rel, 3)}
</section>'''
    graph = [
        {'@type': 'BlogPosting', '@id': url + '#artigo', 'headline': p['title'], 'description': p['description'],
         'datePublished': p['date'], 'dateModified': p.get('updated', p['date']), 'inLanguage': 'pt-BR',
         'mainEntityOfPage': url, 'url': url, 'image': share_image, 'wordCount': p['words'],
         'keywords': ', '.join(p['tags']), 'articleSection': cat_label(p), 'author': AUTHOR, 'publisher': ORG},
        crumbs_ld(('Início', BASE + '/'), ('Blog', BLOG), (cat_label(p), cat_url), (p['title'], url)),
    ]
    if p['faq']:
        graph.append({'@type': 'FAQPage', 'mainEntity': [
            {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in p['faq']]})
    d = OUT / p['slug']; d.mkdir()
    (d / 'index.html').write_text(page(f'{p["title"]} | Rodry Studio', p['description'], url, body,
                                       {'@context': 'https://schema.org', '@graph': graph}, 'article', 'blog', share_image,
                                       before='<div class="progress" aria-hidden="true"></div>\n'), encoding='utf-8')


def build_home(posts):
    lead = next((p for p in posts if p['date'] == posts[0]['date'] and p.get('featured') == 'true'), posts[0])
    side = [p for p in posts if p is not lead][:2]
    shown = {lead['slug']} | {p['slug'] for p in side}

    bands = []
    for s in CATS.order:
        ms = CATS.members[s]
        if len(ms) < 3 or len(bands) == 4:
            continue
        n = 4 if len(ms) >= 4 else 3
        pick = sorted(ms, key=lambda p: (p['slug'] in shown, p['cat'] != s, [-ord(c) for c in p['date']]))[:n]
        pick.sort(key=lambda p: (p['cat'] != s, [-ord(c) for c in p['date']]))
        shown |= {p['slug'] for p in pick}
        bands.append(f'''<section class="band band-scroll" aria-labelledby="cat-{s}">
  <div class="band-head"><div><h2 id="cat-{s}">{esc(CATS.name(s))}</h2><p>{esc(CATS.desc(s))}</p></div><a class="more" href="/blog/categoria/{s}/">Ver todos ({len(ms)}) →</a></div>
  {grid(pick, n)}
</section>''')

    start = [p for s in START_HERE for p in posts if p['slug'] == s]
    start += [p for p in sorted(posts, key=lambda p: -p['words']) if p not in start][:3 - len(start)]
    latest = posts[:12]
    cat_items = ''.join(f'<li><a href="/blog/categoria/{s}/">{esc(CATS.name(s))}<small>{len(CATS.members[s])}</small></a></li>' for s in CATS.order)
    sidebar = f'''<aside class="sidebar">
    <section class="box about" aria-label="Sobre o autor"><div class="who"><img src="{AUTHOR_PHOTO}" alt="Laércio Rodry" width="64" height="64" loading="lazy" decoding="async"><div><b>Laércio Rodry</b><span>Brand designer · Rodry Studio</span></div></div>
      <p>{BIO}</p><a class="more" href="/">Conheça o estúdio →</a></section>
    <section class="box"><span class="box-title">Comece por aqui</span><ol class="start">{"".join(f'<li><a href="/blog/{p["slug"]}/">{esc(p["title"])}</a></li>' for p in start)}</ol></section>
    <section class="box"><span class="box-title">Categorias</span><ul class="cat-list">{cat_items}</ul></section>
    <section class="dark"><strong>Diagnóstico gratuito da sua marca</strong><p>Descubra a nota da sua marca em 3 minutos, com um plano em 3 passos.</p>{diag_buttons("Fazer o diagnóstico")}</section>
  </aside>'''
    more = f'<p class="all-link"><a class="btn btn-ghost" href="/blog/busca/">Ver todos os {len(posts)} artigos</a></p>' if len(posts) > len(latest) else ''
    body = f'''<div class="wrap">
  {crumbs(("Início", "/"), ("Blog", None))}
  <section class="masthead"><div><p class="eyebrow"><i>●</i>Blog da Rodry Studio</p><h1>Branding na prática.</h1></div>
    <div class="intro"><p>Identidade visual, rebranding e posicionamento, com casos reais de academias, studios e empresas em crescimento.</p>{search_form()}</div></section>
  {chips("")}
  <section id="resultados" class="results" aria-live="polite" hidden></section>
  <div data-hide-on-search>
  <section class="highlights" aria-label="Destaques">{feature(lead)}<div class="hl-side">{"".join(card(p) for p in side)}</div></section>
  {"".join(bands)}
  <section class="band" aria-labelledby="ultimos">
    <div class="band-head"><h2 id="ultimos">Últimos artigos</h2></div>
    <div class="latest"><div>{grid(latest, 2)}{more}</div>
  {sidebar}
    </div>
  </section>
  </div>
</div>'''
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'Blog', '@id': BLOG + '#blog', 'name': 'Blog da Rodry Studio', 'url': BLOG, 'inLanguage': 'pt-BR', 'publisher': ORG, 'author': AUTHOR,
         'blogPost': [{'@type': 'BlogPosting', 'headline': p['title'], 'url': f'{BLOG}{p["slug"]}/', 'datePublished': p['date']} for p in posts]}]}
    (OUT / 'index.html').write_text(page('Blog sobre identidade visual e branding | Rodry Studio',
                                         'Artigos sobre identidade visual, logo, rebranding e posicionamento de marca, com casos reais de academias, studios e empresas. Por Laércio Rodry.',
                                         BLOG, body, schema, active='blog'), encoding='utf-8')


def build_category(s):
    label, ms = CATS.name(s), CATS.members[s]
    url = f'{BLOG}categoria/{s}/'
    desc = CATS.desc(s)
    main = [p for p in ms if p['cat'] == s]
    also = [p for p in ms if p['cat'] != s]
    blocks = ''
    if main:
        blocks += grid(main, 3)
    if also:
        blocks += (f'<section class="band"><div class="band-head"><h2>{"Também falam de " + esc(label.lower()) if main else "Artigos"}</h2></div>'
                   f'{grid(also, 3)}</section>')
    n = len(ms)
    body = f'''<div class="wrap">
  {crumbs(("Início", "/"), ("Blog", "/blog/"), (label, None))}
  <div class="cat-head"><div><p class="eyebrow"><i>●</i>Categoria</p><h1>{esc(label)}</h1></div>
    <div class="intro"><p>{esc(desc)}</p><span class="count">{n} {"artigo" if n == 1 else "artigos"}</span></div></div>
  {chips(s)}
  <div style="margin-top:44px">{blocks}</div>
  {cta_band()}
</div>'''
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'CollectionPage', '@id': url + '#pagina', 'name': f'{label} | Blog da Rodry Studio', 'description': desc, 'url': url,
         'inLanguage': 'pt-BR', 'isPartOf': {'@id': BLOG + '#blog'}, 'publisher': ORG,
         'mainEntity': {'@type': 'ItemList', 'itemListElement': [
             {'@type': 'ListItem', 'position': i, 'url': f'{BLOG}{p["slug"]}/', 'name': p['title']} for i, p in enumerate(ms, 1)]}},
        crumbs_ld(('Início', BASE + '/'), ('Blog', BLOG), (label, url))]}
    d = OUT / 'categoria' / s; d.mkdir(parents=True)
    meta_desc = desc if len(desc) <= 160 else desc[:157].rsplit(' ', 1)[0] + '…'
    (d / 'index.html').write_text(page(f'{label}: artigos sobre {label.lower()} | Blog da Rodry Studio', meta_desc, url, body,
                                       schema, active='blog', image=ms[0].get('cover', DEFAULT_SHARE_IMAGE)), encoding='utf-8')
    return url, max(p.get('updated', p['date']) for p in ms)


def build_search(posts):
    data = [{'title': p['title'], 'description': p['description'], 'category': cat_label(p), 'categoryUrl': f'/blog/categoria/{p["cat"]}/',
             'tags': p['tags'], 'url': f'/blog/{p["slug"]}/', 'cover': p.get('cover', ''), 'date': data_br(p['date']),
             'readingTime': f'{p["mins"]} min de leitura'} for p in posts]
    (OUT / 'search.json').write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    url = BLOG + 'busca/'
    body = f'''<div class="wrap">
  {crumbs(("Início", "/"), ("Blog", "/blog/"), ("Buscar", None))}
  <div class="cat-head"><div><p class="eyebrow"><i>●</i>Blog da Rodry Studio</p><h1>Buscar no blog</h1></div>
    <div class="intro"><p>Digite um assunto para encontrar o artigo certo. Abaixo, todos os artigos publicados.</p>{search_form()}</div></div>
  {chips(None)}
  <section id="resultados" class="results" aria-live="polite" hidden></section>
  <section data-hide-on-search style="margin-top:44px"><h2 class="sub-h">Todos os artigos ({len(posts)})</h2>{grid(posts, 3)}</section>
  {cta_band()}
</div>'''
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'SearchResultsPage', 'name': 'Buscar no blog da Rodry Studio', 'url': url, 'inLanguage': 'pt-BR'},
        crumbs_ld(('Início', BASE + '/'), ('Blog', BLOG), ('Buscar', url))]}
    d = OUT / 'busca'; d.mkdir()
    (d / 'index.html').write_text(page('Buscar no blog | Rodry Studio', 'Busque artigos sobre identidade visual, logo, branding e rebranding no blog da Rodry Studio.',
                                       url, body, schema, active='blog', robots='noindex, follow'), encoding='utf-8')


def build():
    global CATS
    posts = sorted((parse(f) for f in sorted(POSTS.glob('*.md'))),
                   key=lambda p: p['date'], reverse=True)
    if not posts:
        raise SystemExit('nenhum post em posts/')
    slugs = [p['slug'] for p in posts]
    if len(set(slugs)) != len(slugs):
        raise SystemExit('slug repetido')
    if {'categoria', 'busca'} & set(slugs):
        raise SystemExit('slug reservado (categoria/busca)')
    CATS = Cats(posts)
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    if (ROOT / 'imagens').exists():
        shutil.copytree(ROOT / 'imagens', OUT / 'imagens')
    (OUT / 'blog.js').write_text(JS.strip() + '\n', encoding='utf-8')

    for p in posts:
        build_article(p, posts)
    build_home(posts)
    cat_urls = [build_category(s) for s in CATS.order]
    build_search(posts)

    urls = ([(BLOG, posts[0]['date'])] + cat_urls +
            [(f'{BLOG}{p["slug"]}/', p.get('updated', p['date'])) for p in posts])
    (OUT / 'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
                                     ''.join(f'  <url><loc>{u}</loc><lastmod>{d}</lastmod></url>\n' for u, d in urls) + '</urlset>\n', encoding='utf-8')
    items = ''.join(f'<item><title>{esc(p["title"])}</title><link>{BLOG}{p["slug"]}/</link><guid>{BLOG}{p["slug"]}/</guid>'
                    f'<pubDate>{p["date"]}</pubDate><description>{esc(p["description"])}</description></item>' for p in posts)
    (OUT / 'feed.xml').write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>Blog da Rodry Studio</title><link>{BLOG}</link>'
                                  f'<description>Identidade visual e branding na prática</description><language>pt-br</language>{items}</channel></rss>\n', encoding='utf-8')
    (OUT / 'llms.txt').write_text('# Blog da Rodry Studio\n\n> Artigos de Laércio Rodry, brand designer, sobre identidade visual, branding e rebranding.\n\n## Artigos\n\n' +
                                  ''.join(f'- [{p["title"]}]({BLOG}{p["slug"]}/): {p["description"]}\n' for p in posts) +
                                  '\n## Categorias\n\n' + ''.join(f'- [{CATS.name(s)}]({BLOG}categoria/{s}/): {CATS.desc(s)}\n' for s in CATS.order), encoding='utf-8')
    print(f'{len(posts)} artigos, {len(CATS.order)} categorias gerados em site/')


if __name__ == '__main__':
    build()
