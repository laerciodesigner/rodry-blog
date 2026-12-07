// Rodry Studio · Blog no ar (Worker "rodry-blog-site")
// Serve rodrystudio.com.br/blog/* direto da pasta site/ deste repositório no GitHub.
// Assim, todo artigo que o GitHub Actions publica entra no site em poucos minutos,
// sem depender de cron no servidor (cPanel).
//
// Rotas (Cloudflare > rodrystudio.com.br > Workers Routes):
//   rodrystudio.com.br/blog*      -> rodry-blog-site
//   www.rodrystudio.com.br/blog*  -> rodry-blog-site
// Para voltar ao jeito antigo (arquivos no cPanel), basta apagar essas duas rotas.

const RAW = 'https://raw.githubusercontent.com/laerciodesigner/rodry-blog/main/site';
const TYPES = {
  html: 'text/html; charset=utf-8', xml: 'application/xml; charset=utf-8', txt: 'text/plain; charset=utf-8',
  css: 'text/css; charset=utf-8', js: 'application/javascript; charset=utf-8', json: 'application/json; charset=utf-8',
  svg: 'image/svg+xml', jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', webp: 'image/webp', avif: 'image/avif', gif: 'image/gif',
};

export default {
  async fetch(req) {
    const url = new URL(req.url);
    const path = url.pathname;
    // Só cuida de /blog e /blog/...; o resto (ex.: /blogueiro) segue para o servidor normal.
    if (path === '/blog') return Response.redirect(url.origin + '/blog/' + url.search, 301);
    if (!path.startsWith('/blog/')) return fetch(req);
    if (req.method !== 'GET' && req.method !== 'HEAD') return new Response('Método não permitido', { status: 405 });

    let rel = decodeURIComponent(path.slice('/blog/'.length));
    if (rel.includes('..')) return new Response('Não encontrado', { status: 404 });
    const last = rel.split('/').pop();
    if (!last.includes('.')) {
      // Endereço de página sem barra no fim: redireciona para a versão com barra (a canônica).
      if (rel && !rel.endsWith('/')) return Response.redirect(url.origin + path + '/' + url.search, 301);
      rel += 'index.html';
    }

    const ext = rel.split('.').pop().toLowerCase();
    const r = await fetch(`${RAW}/${rel.split('/').map(encodeURIComponent).join('/')}`, {
      cf: { cacheTtl: ext === 'html' || ext === 'xml' || ext === 'txt' ? 300 : 86400, cacheEverything: true },
    });
    if (r.status === 404) {
      const home = await fetch(`${RAW}/index.html`, { cf: { cacheTtl: 300, cacheEverything: true } });
      return new Response(req.method === 'HEAD' ? null : home.body, { status: 404, headers: { 'content-type': TYPES.html } });
    }
    if (!r.ok) return fetch(req); // GitHub fora do ar: tenta a cópia antiga do servidor.

    const h = new Headers({
      'content-type': TYPES[ext] || 'application/octet-stream',
      'cache-control': ext === 'html' || ext === 'xml' || ext === 'txt' ? 'public, max-age=300' : 'public, max-age=86400',
      'x-content-type-options': 'nosniff',
    });
    return new Response(req.method === 'HEAD' ? null : r.body, { status: 200, headers: h });
  },
};
