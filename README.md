# Blog da Rodry Studio

Artigos publicados em https://rodrystudio.com.br/blog/

- `posts/*.md`: artigos com frontmatter (title, description, slug, date, tags, faq).
- `python3 build.py`: gera o site estático em `site/`.
  - A primeira tag de cada post é a categoria principal; cada categoria vira `/blog/categoria/<slug>/` (textos e ordem das categorias ficam no topo do `build.py`).
  - Também gera a busca estática (`/blog/search.json` + `/blog/blog.js`, com a página `/blog/busca/` como alternativa sem JavaScript), sitemap, feed e llms.txt.
  - Post sem `cover` usa um fundo neutro no lugar da foto.
- O servidor do rodrystudio.com.br baixa a pasta `site/` deste repositório de hora em hora e publica em `/blog/`.

## Publicação automática (todo dia, de graça)

1. **Worker `rodry-blog-autor` (Cloudflare)**, código em `worker/worker.js`. Às 06:00 (Brasília) ele escolhe sozinho um tema que as pessoas buscam no Google (sugestões do Google para buscas ligadas a marca, logo, site e Google Meu Negócio), sem repetir o que já foi publicado, e escreve o artigo com o Workers AI (plano gratuito). O rascunho fica guardado no KV `rodry-blog-rascunhos`.
   - `/status` mostra o último rascunho e o último erro.
   - `/rascunho` entrega o rascunho do dia.
   - `/gerar` gera o artigo do dia na hora, se ainda não houver um.
2. **GitHub Actions** (`.github/workflows/blog-diario.yml`). Às 07:17 busca o rascunho, confere (data, tamanho, seções, nada de HTML), salva em `posts/`, roda `build.py` e envia.
3. O servidor do rodrystudio.com.br baixa `site/` de hora em hora, como antes.
4. **Worker `rodry-blog-site` (Cloudflare)**, código em `worker/site-worker.js`. Serve `/blog/*` direto da pasta `site/` deste repositório, sem depender do cron do servidor. Só passa a valer quando as rotas `rodrystudio.com.br/blog*` e `www.rodrystudio.com.br/blog*` estiverem ligadas a ele (modo "Fail open": se o Worker falhar, o site usa a cópia do servidor). Para voltar ao jeito antigo, basta apagar essas rotas.

O Worker `rodry-blog-autor` precisa do gatilho Cron `0 9 * * *` (Settings > Trigger events). Se o Worker for reimplantado e o gatilho sumir, o blog para de receber artigos.

Para pausar, desative o workflow em Actions ou o gatilho Cron do Worker.
