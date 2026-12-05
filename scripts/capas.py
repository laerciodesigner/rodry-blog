#!/usr/bin/env python3
"""Escolhe a foto de capa dos artigos que ainda não têm uma.

Busca no Openverse (https://openverse.org), que reúne fotos de bancos gratuitos com licença aberta
(Flickr, Wikimedia e outros), só com licenças que permitem uso comercial. Baixa a foto, corta em
1440x900, salva em imagens/<slug>.jpg (servida em /blog/imagens/) e registra no artigo o crédito
e o link da foto original, como pede a licença.

Usa a linha "image_query" do artigo (escrita pelo Autor do blog). Sem ela, o artigo fica sem capa.
"""
import io, json, re, sys, urllib.parse, urllib.request
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
POSTS, IMGS = ROOT / 'posts', ROOT / 'imagens'
BASE = 'https://rodrystudio.com.br/blog/imagens/'
UA = {'User-Agent': 'rodry-blog/1.0 (+https://rodrystudio.com.br/blog/)'}
LIC = {'cc0': 'CC0', 'pdm': 'Domínio público', 'by': 'CC BY', 'by-sa': 'CC BY-SA'}


def get(url, timeout=30):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def search(q):
    params = {'q': q, 'license': 'cc0,pdm,by,by-sa', 'category': 'photograph', 'aspect_ratio': 'wide',
              'size': 'large', 'mature': 'false', 'page_size': '20'}
    data = json.loads(get('https://api.openverse.org/v1/images/?' + urllib.parse.urlencode(params)))
    return data.get('results', [])


def choose(results):
    for r in results:
        if (r.get('width') or 0) < 1200 or not r.get('url', '').startswith('http'):
            continue
        try:
            im = Image.open(io.BytesIO(get(r['url'], 40)))
            im = ImageOps.exif_transpose(im).convert('RGB')
        except Exception:
            continue
        if im.width < 1100 or im.height < 650:
            continue
        return r, im
    return None, None


def front(md):
    m = re.match(r'^---\n(.*?)\n---\n(.*)$', md, re.S)
    return (m.group(1), m.group(2)) if m else (None, None)


def field(fm, k):
    m = re.search(rf'^{k}:\s*(.*)$', fm, re.M)
    return m.group(1).strip() if m else ''


PT_EN = {'logo': 'logo design', 'logotipo': 'logo design', 'marca': 'brand', 'branding': 'branding',
         'identidade visual': 'brand identity', 'mascote': 'mascot', 'site': 'website design',
         'redes sociais': 'social media', 'cores': 'color palette', 'tipografia': 'typography',
         'embalagem': 'packaging', 'empresa': 'small business', 'design': 'graphic design'}


def fallback(tags):
    words = [PT_EN[t.strip().lower()] for t in tags.split(',') if t.strip().lower() in PT_EN]
    return ' '.join(words[:2]) or 'graphic designer studio'


changed = 0
IMGS.mkdir(exist_ok=True)
for path in sorted(POSTS.glob('*.md')):
    md = path.read_text(encoding='utf-8')
    fm, body = front(md)
    if fm is None or field(fm, 'cover'):
        continue
    q = field(fm, 'image_query') or fallback(field(fm, 'tags'))
    slug = field(fm, 'slug')
    if not q or not slug:
        continue
    queries = [q, ' '.join(q.split()[:3])]
    r = im = None
    for qq in queries:
        try:
            r, im = choose(search(qq))
        except Exception as e:
            print('Openverse indisponível:', e)
            r = im = None
        if r:
            break
    if not r:
        print(f'{path.name}: nenhuma foto adequada para "{q}"')
        continue
    im = ImageOps.fit(im, (1440, 900), Image.LANCZOS, centering=(0.5, 0.45))
    im.save(IMGS / f'{slug}.jpg', 'JPEG', quality=80, optimize=True, progressive=True)
    lic = LIC.get(r.get('license', ''), 'CC ' + r.get('license', '').upper())
    ver = r.get('license_version') or ''
    who = (r.get('creator') or 'Autor desconhecido').replace('|', '/').strip()
    credit = f'{who} · {lic} {ver}'.strip() + f' · {r.get("source", "").title()}'.rstrip(' ·')
    alt = field(fm, 'image_alt') or (r.get('title') or '').replace('|', '/')
    extra = (f'cover: {BASE}{slug}.jpg\ncover_alt: {alt}\ncover_credit: {credit}\n'
             f'cover_source: {r.get("foreign_landing_url") or r.get("url")}')
    path.write_text(f'---\n{fm}\n{extra}\n---\n{body}', encoding='utf-8')
    print(f'{path.name}: capa de {r.get("foreign_landing_url")}')
    changed += 1

print('capas novas:', changed)
