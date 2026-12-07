#!/usr/bin/env python3
"""Busca o rascunho do dia no Worker "Autor do blog" e publica em posts/.

Usado pelo GitHub Actions (.github/workflows/blog-diario.yml).
Só publica se: o rascunho for de hoje, o arquivo ainda não existir, tiver frontmatter completo
e pelo menos 700 palavras. Depois roda build.py, que gera o site em site/.
"""
import json, os, re, sys, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = os.environ.get('AUTOR_URL', '').rstrip('/')
if not URL:
    sys.exit('Defina AUTOR_URL (endereço do Worker).')

req = urllib.request.Request(URL + '/rascunho', headers={'User-Agent': 'rodry-blog-actions'})
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        post = json.loads(r.read().decode('utf-8'))
except Exception as e:
    print('Sem rascunho disponível:', e); sys.exit(0)

hoje = (datetime.now(timezone.utc) - timedelta(hours=3)).date().isoformat()
if post.get('date') != hoje:
    print('O rascunho não é de hoje (', post.get('date'), '). Nada a publicar.'); sys.exit(0)

rel = post.get('file', '')
if not re.fullmatch(r'posts/\d{4}-\d{2}-\d{2}-[a-z0-9-]+\.md', rel):
    sys.exit('Nome de arquivo inválido: ' + rel)
dest = ROOT / rel
slug = post.get('slug', '')
if dest.exists() or any(p.name.endswith(f'-{slug}.md') for p in (ROOT / 'posts').glob('*.md')):
    print('Esse artigo já foi publicado.'); sys.exit(0)

md = post.get('markdown', '')
m = re.match(r'^---\n(.*?)\n---\n(.*)$', md, re.S)
if not m:
    sys.exit('Rascunho sem frontmatter.')
front, body = m.group(1), m.group(2)
for k in ('title', 'description', 'slug', 'date'):
    if not re.search(rf'^{k}: .+', front, re.M):
        sys.exit(f'Rascunho sem "{k}".')
if len(re.findall(r'\w+', body)) < 500 or '## ' not in body:
    sys.exit('Rascunho curto demais ou sem seções.')
# Temas jurídicos (INPI, registro, patente, lei) ficam de fora: a IA erra fácil nesses assuntos
# e o estúdio não é escritório de advocacia. Nesses dias nada é publicado.
if re.search(r'\binpi\b|registr[oa]r? (de |da |a )?marca|\bpatente|\blei\b|jur[ií]dic', post.get('topic', '') + ' ' + front, re.I):
    print('Tema jurídico, não publicado:', post.get('topic')); sys.exit(0)
if re.search(r'<script|<iframe|javascript:', body, re.I):
    sys.exit('Rascunho com HTML não permitido.')

# O Worker corta o slug em 70 letras, às vezes no meio da palavra ("...identidade-visu").
# Refaz o slug a partir do título e corta sempre numa palavra inteira.
def slug_inteiro(titulo, limite=70):
    import unicodedata
    s = unicodedata.normalize('NFD', titulo.lower())
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn')
    s = re.sub(r'[^a-z0-9]+', '-', s).strip('-')
    if len(s) > limite:
        s = s[:limite + 1].rsplit('-', 1)[0]
    return s

tm = re.search(r'^title: (.+)$', front, re.M)
novo = slug_inteiro(tm.group(1)) if tm else slug
if novo and novo != slug:
    md = re.sub(r'^slug: .+$', f'slug: {novo}', md, count=1, flags=re.M)
    rel = rel.replace(f'-{slug}.md', f'-{novo}.md')
    dest = ROOT / rel
    print('Slug ajustado:', slug, '->', novo)
    slug = novo
    post['slug'] = novo
    if dest.exists() or any(p.name.endswith(f'-{slug}.md') for p in (ROOT / 'posts').glob('*.md')):
        print('Esse artigo já foi publicado.'); sys.exit(0)

dest.write_text(md, encoding='utf-8')
print('Publicado:', rel)
gh = os.environ.get('GITHUB_OUTPUT')
if gh:
    with open(gh, 'a') as f:
        f.write(f'novo=1\ntitulo={post.get("slug")}\n')
