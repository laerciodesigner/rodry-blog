#!/usr/bin/env python3
"""Gera o blog da Rodry Studio: posts/*.md -> site/ (servido em rodrystudio.com.br/blog/).

Cada post começa com um frontmatter simples:
---
title: Título do artigo
description: Resumo de 150 a 160 caracteres para o Google
slug: url-do-artigo
date: 2026-11-30
tags: identidade visual, branding
faq: Pergunta 1? | Resposta 1 || Pergunta 2? | Resposta 2
---
Sem dependências externas: rode `python3 build.py`.
"""
import html, json, re, shutil
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent
POSTS, OUT = ROOT / 'posts', ROOT / 'site'
BASE = 'https://rodrystudio.com.br'
BLOG = BASE + '/blog/'
WA = 'https://wa.me/5584996358039?text=' + 'Ol%C3%A1%2C%20La%C3%A9rcio!%20Vim%20pelo%20blog%20e%20quero%20conversar%20sobre%20a%20minha%20marca.'
MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']


def esc(s):
    return html.escape(str(s), quote=True)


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
        m = re.match(r'^(#{2,3})\s+(.*)', line)
        if m:
            flush()
            lvl, t = len(m.group(1)), m.group(2).strip()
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
    meta['body'] = m.group(2).strip()
    meta['words'] = len(re.findall(r'\w+', meta['body']))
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
.wrap{width:min(1160px,100% - 32px);margin-inline:auto}
header{position:sticky;top:0;z-index:20;background:rgba(255,255,255,.88);backdrop-filter:saturate(1.4) blur(14px);border-bottom:1px solid var(--line)}
.nav{display:flex;align-items:center;justify-content:space-between;gap:16px;height:72px}
.nav nav{display:flex;gap:26px;font-size:14px;font-weight:600}
.nav nav a{text-decoration:none;color:var(--ink2)}.nav nav a:hover,.nav nav a[aria-current]{color:var(--ink)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:10px;padding:14px 24px;border-radius:999px;font-weight:700;font-size:15px;text-decoration:none;border:0;cursor:pointer;font-family:inherit;transition:transform .2s,background .2s}
.btn-primary{background:var(--blue);color:#fff}.btn-primary:hover{transform:translateY(-1px);background:#0d00b0}
.btn-ghost{border:1.5px solid var(--ink);background:#fff;color:var(--ink)}.btn-ghost:hover{background:var(--ink);color:#fff}
.nav .btn{padding:10px 18px;font-size:14px}
.eyebrow{font-size:12px;font-weight:700;letter-spacing:.22em;text-transform:uppercase;color:var(--muted)}
.eyebrow i{font-style:normal;color:var(--blue);margin-right:10px}
.crumbs{font-size:13px;color:var(--muted);margin:36px 0 18px}.crumbs a{text-decoration:none}.crumbs a:hover{color:var(--ink)}
.hero h1{font-size:clamp(36px,5.4vw,64px);line-height:1.04;letter-spacing:-.045em;font-weight:800;max-width:18ch;margin:14px 0 18px;text-wrap:balance}
.hero p{font-size:clamp(17px,1.6vw,20px);color:var(--ink2);max-width:58ch}
.meta{display:flex;flex-wrap:wrap;align-items:center;gap:10px 18px;margin:24px 0 0;font-size:14px;color:var(--muted)}
.meta img{width:40px;height:40px;border-radius:50%;object-fit:cover}
.meta b{color:var(--ink)}
.layout{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:64px;margin:48px auto 96px}
.toc{position:sticky;top:100px;align-self:start;display:grid;gap:18px}
.toc-box{border:1px solid var(--line);border-radius:20px;padding:20px}
.toc-box b{display:block;font-size:12px;letter-spacing:.2em;text-transform:uppercase;color:var(--muted);margin-bottom:10px}
.toc-box a{display:block;font-size:14px;line-height:1.4;color:var(--ink2);text-decoration:none;padding:6px 0}.toc-box a:hover{color:var(--blue)}
.side-cta{background:var(--ink);color:#fff;border-radius:20px;padding:22px}
.side-cta p{font-size:15px;line-height:1.5;color:#c9c9d1;margin:6px 0 16px}.side-cta strong{font-size:18px;letter-spacing:-.02em}
.side-cta .btn{width:100%}
.post{max-width:720px}
.post h2{font-size:clamp(26px,3vw,34px);line-height:1.15;letter-spacing:-.035em;font-weight:800;margin:52px 0 14px;scroll-margin-top:96px}
.post h3{font-size:21px;letter-spacing:-.02em;font-weight:800;margin:32px 0 8px}
.post p{margin:0 0 18px;color:#2a2a2e}
.post ul,.post ol{margin:0 0 22px;padding-left:22px;color:#2a2a2e}.post li{margin:6px 0}
.post a{color:var(--blue);text-underline-offset:3px}
.post blockquote{margin:28px 0;padding:22px 26px;background:var(--soft);border-radius:18px;font-size:19px;font-weight:600;letter-spacing:-.01em}.post blockquote p{margin:0;color:var(--ink)}
.post code{background:var(--soft);padding:2px 6px;border-radius:6px;font-size:.9em}
.faq{margin-top:56px}.faq h2{margin-top:0}
.faq details{border-bottom:1px solid var(--line);padding:18px 0}
.faq summary{cursor:pointer;font-weight:700;font-size:18px;list-style:none;display:flex;justify-content:space-between;gap:16px}
.faq summary::after{content:'+';color:var(--blue);font-size:22px;line-height:1}.faq details[open] summary::after{content:'–'}
.faq details p{margin:10px 0 0;color:var(--ink2)}
.author{display:grid;grid-template-columns:72px 1fr;gap:18px;align-items:center;margin:56px 0 0;padding:24px;border:1px solid var(--line);border-radius:22px}
.author img{width:72px;height:72px;border-radius:50%;object-fit:cover}
.author b{display:block;font-size:17px}.author p{margin:4px 0 0;font-size:15px;color:var(--ink2);line-height:1.55}
.end-cta{margin:40px 0 0;background:var(--blue);color:#fff;border-radius:28px;padding:40px 36px}
.end-cta h2{color:#fff;margin:0 0 10px;font-size:clamp(24px,3vw,32px);letter-spacing:-.035em;line-height:1.15}
.end-cta p{color:#dfe5ff;margin:0 0 24px}
.end-cta .row{display:flex;flex-wrap:wrap;gap:12px}
.end-cta .btn-primary{background:#fff;color:var(--blue)}.end-cta .btn-ghost{background:transparent;border-color:rgba(255,255,255,.6);color:#fff}.end-cta .btn-ghost:hover{background:#fff;color:var(--blue)}
.related{margin:72px 0 0}.related h2{font-size:24px;letter-spacing:-.03em;margin:0 0 18px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:16px}
.card{display:flex;flex-direction:column;gap:12px;border:1px solid var(--line);border-radius:22px;padding:24px;text-decoration:none;transition:border-color .25s,transform .25s}
.card:hover{border-color:var(--ink);transform:translateY(-3px)}
.card .tag{align-self:flex-start;font-size:12px;font-weight:700;padding:6px 11px;border-radius:999px;background:#e9eeff;color:var(--blue)}
.card h3{font-size:21px;line-height:1.2;letter-spacing:-.025em;font-weight:800}
.card p{font-size:15px;color:var(--ink2);line-height:1.55;flex:1}
.card small{font-size:13px;color:var(--muted)}
.list{margin:48px auto 96px}
footer{border-top:1px solid var(--line);padding:28px 0;font-size:14px;color:var(--muted)}
.foot{display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px}.foot nav{display:flex;gap:18px}.foot a{text-decoration:none}.foot a:hover{color:var(--ink)}
.float{position:fixed;right:18px;bottom:18px;z-index:30;width:56px;height:56px;border-radius:50%;background:#25d366;display:grid;place-items:center;box-shadow:0 12px 30px -8px rgba(0,0,0,.35)}
.float svg{width:28px;height:28px;fill:#fff}
@media (max-width:960px){.layout{grid-template-columns:1fr;gap:0}.toc{position:static;order:2;margin-top:48px}.toc-box{display:none}.nav nav{display:none}}
@media (max-width:600px){body{font-size:16px}.end-cta{padding:30px 22px;border-radius:22px}.end-cta .btn{flex:1 1 100%}.author{grid-template-columns:56px 1fr;padding:18px}.author img{width:56px;height:56px}}
"""

WA_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M17.5 14.4c-.3-.1-1.8-.9-2-1-.3-.1-.5-.1-.7.1-.2.3-.8 1-.9 1.2-.2.2-.3.2-.6.1-.3-.1-1.3-.5-2.4-1.5-.9-.8-1.5-1.8-1.7-2.1-.2-.3 0-.5.1-.6l.4-.5c.2-.2.2-.3.3-.5.1-.2 0-.4 0-.5l-.9-2.2c-.2-.6-.5-.5-.7-.5h-.6c-.2 0-.5.1-.8.4-.3.3-1 1-1 2.5s1.1 2.9 1.2 3.1c.1.2 2.1 3.2 5.1 4.5.7.3 1.3.5 1.7.6.7.2 1.4.2 1.9.1.6-.1 1.8-.7 2-1.4.2-.7.2-1.3.2-1.4-.1-.1-.3-.2-.6-.3zM12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2z"/></svg>'


def page(title, desc, url, body, schema, og_type='website', active=''):
    return f'''<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{url}">
<meta name="robots" content="index, follow, max-image-preview:large">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="Rodry Studio">
<meta property="og:locale" content="pt_BR">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{BASE}/img/og-rodry.jpg">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/img/rodry-simbolo.svg" type="image/svg+xml">
<link rel="alternate" type="application/rss+xml" title="Blog da Rodry Studio" href="{BLOG}feed.xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>{CSS}</style>
<script type="application/ld+json">{json.dumps(schema, ensure_ascii=False)}</script>
</head>
<body>
<header>
  <div class="wrap nav">
    <a href="/" aria-label="Rodry Studio, página inicial"><img src="/img/rodry-logo-dark.svg" alt="Rodry Studio de Design" style="height:32px;width:auto"></a>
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
<script src="/diag.js?v=3" defer></script>
</body>
</html>
'''


AUTHOR = {'@type': 'Person', '@id': BASE + '/#laercio', 'name': 'Laércio Rodry', 'jobTitle': 'Brand designer', 'url': BASE + '/',
          'sameAs': ['https://www.instagram.com/laerciorodry/', 'https://www.behance.net/laerciodesign']}
ORG = {'@type': 'ProfessionalService', '@id': BASE + '/#estudio', 'name': 'Rodry Studio', 'url': BASE + '/', 'logo': BASE + '/img/rodry-logo.png'}


def card(p):
    tag = p['tags'][0] if p['tags'] else 'Branding'
    return (f'<a class="card" href="/blog/{p["slug"]}/"><span class="tag">{esc(tag)}</span><h3>{esc(p["title"])}</h3>'
            f'<p>{esc(p["description"])}</p><small>{data_br(p["date"])} · {max(1, round(p["words"] / 200))} min de leitura</small></a>')


def build():
    posts = sorted((parse(f) for f in POSTS.glob('*.md')), key=lambda p: p['date'], reverse=True)
    slugs = [p['slug'] for p in posts]
    if len(set(slugs)) != len(slugs):
        raise SystemExit('slug repetido')
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()

    for p in posts:
        url = f'{BLOG}{p["slug"]}/'
        body_html, toc = md(p['body'])
        faq_html = ''
        if p['faq']:
            faq_html = '<section class="faq"><h2 id="perguntas-frequentes">Perguntas frequentes</h2>' + ''.join(
                f'<details><summary>{esc(q)}</summary><p>{inline(a)}</p></details>' for q, a in p['faq']) + '</section>'
        toc_html = ''.join(f'<a href="#{h}">{esc(t)}</a>' for h, t in toc)
        rel = [q for q in posts if q is not p and set(q['tags']) & set(p['tags'])][:3] or [q for q in posts if q is not p][:3]
        mins = max(1, round(p['words'] / 200))
        body = f'''<article class="wrap">
  <nav class="crumbs" aria-label="Você está em"><a href="/">Início</a> › <a href="/blog/">Blog</a> › {esc(p["title"])}</nav>
  <div class="hero">
    <p class="eyebrow"><i>●</i>{esc(p["tags"][0] if p["tags"] else "Branding")}</p>
    <h1>{esc(p["title"])}</h1>
    <p>{esc(p["description"])}</p>
    <div class="meta"><img src="/img/laercio.jpg" alt="Laércio Rodry"><span>Por <b>Laércio Rodry</b>, brand designer</span><span>{data_br(p["date"])}</span><span>{mins} min de leitura</span></div>
  </div>
  <div class="layout">
    <div class="post">
{body_html}
{faq_html}
      <div class="author"><img src="/img/laercio.jpg" alt="Laércio Rodry"><div><b>Laércio Rodry</b><p>Brand designer há mais de 10 anos, formado em Administração e pós-graduado em Gestão Estratégica de Negócios (UFRN). Fundador da Rodry Studio, estúdio de branding em Campinas (SP) que atende todo o Brasil e o exterior.</p></div></div>
      <div class="end-cta"><h2>Quer saber como está a sua marca?</h2><p>Faça o diagnóstico gratuito em 3 minutos ou me chame no WhatsApp para conversar sobre o seu momento.</p><div class="row"><button type="button" class="btn btn-primary" data-diag="marca">Fazer o diagnóstico grátis</button><a class="btn btn-ghost" href="{WA}" target="_blank" rel="noopener">Conversar no WhatsApp</a></div></div>
      <section class="related"><h2>Continue lendo</h2><div class="cards">{"".join(card(q) for q in rel)}</div></section>
    </div>
    <aside class="toc">
      {f'<div class="toc-box"><b>Neste artigo</b>{toc_html}</div>' if toc_html else ''}
      <div class="side-cta"><strong>Sua marca vende pelo valor?</strong><p>Descubra a nota da sua marca em 3 minutos, com um plano em 3 passos.</p><button type="button" class="btn btn-primary" data-diag="marca">Fazer o diagnóstico</button></div>
    </aside>
  </div>
</article>'''
        graph = [
            {'@type': 'BlogPosting', '@id': url + '#artigo', 'headline': p['title'], 'description': p['description'],
             'datePublished': p['date'], 'dateModified': p.get('updated', p['date']), 'inLanguage': 'pt-BR',
             'mainEntityOfPage': url, 'url': url, 'image': BASE + '/img/og-rodry.jpg', 'wordCount': p['words'],
             'keywords': ', '.join(p['tags']), 'author': AUTHOR, 'publisher': ORG},
            {'@type': 'BreadcrumbList', 'itemListElement': [
                {'@type': 'ListItem', 'position': 1, 'name': 'Início', 'item': BASE + '/'},
                {'@type': 'ListItem', 'position': 2, 'name': 'Blog', 'item': BLOG},
                {'@type': 'ListItem', 'position': 3, 'name': p['title'], 'item': url}]},
        ]
        if p['faq']:
            graph.append({'@type': 'FAQPage', 'mainEntity': [
                {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in p['faq']]})
        d = OUT / p['slug']; d.mkdir()
        (d / 'index.html').write_text(page(f'{p["title"]} | Rodry Studio', p['description'], url, body,
                                           {'@context': 'https://schema.org', '@graph': graph}, 'article', 'blog'), encoding='utf-8')

    lista = ''.join(card(p) for p in posts)
    body = f'''<section class="wrap">
  <nav class="crumbs" aria-label="Você está em"><a href="/">Início</a> › Blog</nav>
  <div class="hero"><p class="eyebrow"><i>●</i>Blog da Rodry Studio</p><h1>Branding na prática, sem enrolação.</h1>
  <p>Identidade visual, rebranding e posicionamento explicados por quem cria marcas há mais de 10 anos, com casos reais de academias, studios e empresas em crescimento.</p></div>
  <div class="list"><div class="cards">{lista}</div></div>
</section>'''
    schema = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'Blog', '@id': BLOG + '#blog', 'name': 'Blog da Rodry Studio', 'url': BLOG, 'inLanguage': 'pt-BR', 'publisher': ORG, 'author': AUTHOR,
         'blogPost': [{'@type': 'BlogPosting', 'headline': p['title'], 'url': f'{BLOG}{p["slug"]}/', 'datePublished': p['date']} for p in posts]}]}
    (OUT / 'index.html').write_text(page('Blog sobre identidade visual e branding | Rodry Studio',
                                         'Artigos sobre identidade visual, logo, rebranding e posicionamento de marca, com casos reais de academias, studios e empresas. Por Laércio Rodry.',
                                         BLOG, body, schema, active='blog'), encoding='utf-8')

    urls = [(BLOG, posts[0]['date'] if posts else date.today().isoformat())] + [(f'{BLOG}{p["slug"]}/', p.get('updated', p['date'])) for p in posts]
    (OUT / 'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
                                     ''.join(f'  <url><loc>{u}</loc><lastmod>{d}</lastmod></url>\n' for u, d in urls) + '</urlset>\n', encoding='utf-8')
    items = ''.join(f'<item><title>{esc(p["title"])}</title><link>{BLOG}{p["slug"]}/</link><guid>{BLOG}{p["slug"]}/</guid>'
                    f'<pubDate>{p["date"]}</pubDate><description>{esc(p["description"])}</description></item>' for p in posts)
    (OUT / 'feed.xml').write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>Blog da Rodry Studio</title><link>{BLOG}</link>'
                                  f'<description>Identidade visual e branding na prática</description><language>pt-br</language>{items}</channel></rss>\n', encoding='utf-8')
    (OUT / 'llms.txt').write_text('# Blog da Rodry Studio\n\n> Artigos de Laércio Rodry, brand designer, sobre identidade visual, branding e rebranding.\n\n## Artigos\n\n' +
                                  ''.join(f'- [{p["title"]}]({BLOG}{p["slug"]}/): {p["description"]}\n' for p in posts), encoding='utf-8')
    print(f'{len(posts)} artigos gerados em site/')


if __name__ == '__main__':
    build()
