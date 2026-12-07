// Rodry Studio · Autor do blog
// Roda todo dia (Cron Trigger), escolhe sozinho um tema que as pessoas estão buscando no Google,
// escreve um artigo com o Workers AI (plano gratuito) e deixa o rascunho guardado no KV.
// O GitHub Actions do repositório rodry-blog busca esse rascunho em GET /rascunho, confere e publica.
//
// Ligações necessárias no Worker (Settings > Bindings):
//   AI    -> Workers AI
//   BLOG  -> KV namespace (ex.: rodry-blog-rascunhos)
// Gatilho: Settings > Triggers > Cron "0 9 * * *" (06:00 em Brasília)

// Modelo principal (mais forte) e reserva, os dois no plano gratuito do Workers AI.
const MODELS = ['@cf/openai/gpt-oss-120b', '@cf/meta/llama-3.3-70b-instruct-fp8-fast'];
const REPO = 'laerciodesigner/rodry-blog';

// Sementes de busca ligadas aos serviços da Rodry Studio. O Worker roda uma por dia.
const SEEDS = [
  'identidade visual para', 'como criar identidade visual', 'logo para', 'como criar um logo',
  'manual de marca', 'manual de identidade visual', 'branding para', 'rebranding',
  'marca forte', 'como valorizar minha marca', 'paleta de cores para', 'tipografia para marca',
  'site para', 'site profissional para', 'página de vendas', 'landing page para',
  'google meu negócio', 'perfil da empresa no google', 'como aparecer no google',
  'mascote para empresa', 'personagem de marca', 'redes sociais para', 'feed do instagram para',
  'quanto custa uma identidade visual', 'quanto custa um logo', 'quanto custa um site',
  'designer de marcas', 'posicionamento de marca', 'marca pessoal', 'naming de empresa',
];

const STOP = new Set('a o as os de da do das dos e em para por com como que um uma no na nos nas sua seu meu minha mais é ou se qual quais quanto custa'.split(' '));

const slugify = s => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
  .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 70).replace(/-+$/, '');
const words = s => new Set(slugify(s).split('-').filter(w => w && !STOP.has(w)));
const today = () => new Date(Date.now() - 3 * 3600e3).toISOString().slice(0, 10); // horário de Brasília

async function existingPosts() {
  const r = await fetch(`https://api.github.com/repos/${REPO}/contents/posts`, {
    headers: { 'User-Agent': 'rodry-blog-autor', Accept: 'application/vnd.github+json' },
  });
  if (!r.ok) return [];
  const list = await r.json();
  return list.filter(f => f.name.endsWith('.md')).map(f => f.name.replace(/^\d{4}-\d{2}-\d{2}-/, '').replace(/\.md$/, ''));
}

async function suggestions(q) {
  const u = 'https://suggestqueries.google.com/complete/search?client=firefox&hl=pt-BR&gl=br&ie=utf-8&oe=utf-8&q=' + encodeURIComponent(q);
  try {
    const r = await fetch(u, { headers: { 'User-Agent': 'Mozilla/5.0' } });
    if (!r.ok) return [];
    const j = JSON.parse(new TextDecoder('utf-8').decode(await r.arrayBuffer()));
    return (j[1] || []).map(String);
  } catch { return []; }
}

// Escolhe o tema: sugestões reais do Google para a semente do dia, sem repetir o que já foi publicado.
async function pickTopic(env, used) {
  const day = Math.floor(Date.now() / 86400e3);
  const usedWords = used.map(words);
  for (let k = 0; k < SEEDS.length; k++) {
    const seed = SEEDS[(day + k) % SEEDS.length];
    const sug = (await suggestions(seed)).filter(s => s.split(' ').length >= 3 && s.length <= 80);
    for (const s of sug) {
      // Temas jurídicos ficam de fora: a IA erra fácil e o estúdio não é escritório de advocacia.
      if (/\binpi\b|registr[oa]r? (de |da |a )?marca|\bpatente|\blei\b|jur[ií]dic/i.test(s)) continue;
      const w = words(s);
      const clash = usedWords.some(u => { let c = 0; w.forEach(x => u.has(x) && c++); return c / Math.max(1, Math.min(w.size, u.size)) >= 0.75; });
      const done = await env.BLOG.get('tema:' + slugify(s));
      if (!clash && !done) return s;
    }
  }
  return null;
}

const SYSTEM = `Você é Laércio Rodry, brand designer e fundador da Rodry Studio (estúdio de branding e design estratégico em Campinas, que atende o Brasil todo e o exterior). Escreve o blog do estúdio em português do Brasil, em primeira pessoa, com tom direto, prático e sem jargão. Serviços: identidade visual, manual de marca, rebranding, personagens de marca (mascotes 3D), social media com identidade, sites e páginas de vendas, Google e SEO (Perfil da Empresa no Google).
Regras:
- Nada de promessas exageradas, números inventados ou estatísticas sem fonte. Se citar um dado, cite a fonte real e conhecida; na dúvida, não cite número.
- Não invente clientes, empresas, nomes nem resultados. Exemplos são sempre hipotéticos e começam com "Imagine". Fatos sobre o estúdio: mais de 10 anos criando marcas, atende online no Brasil e no exterior.
- Termos de design com definição correta: logotipo é o nome desenhado; símbolo é a imagem; logo combinado junta os dois; identidade visual é o sistema completo (logo, cores, tipografia, grafismos, aplicações); manual de marca reúne as regras de uso.
- Nada de frases genéricas repetidas. Cada parágrafo traz uma ideia nova, com exemplo concreto do dia a dia de um pequeno negócio.
- Frases curtas. Parágrafos de 2 a 4 frases. Sem emojis.
- Responda SOMENTE no formato pedido, sem nenhum texto antes ou depois.`;

function prompt(topic) {
  return `Escreva um artigo de blog otimizado para o Google sobre a busca: "${topic}".
Responda exatamente neste formato (as 6 primeiras linhas, depois uma linha só com ---, depois o artigo):
TITULO: título com a palavra-chave, até 65 caracteres
DESCRICAO: resumo de 140 a 160 caracteres para o Google
TAGS: 3 a 4 tags curtas separadas por vírgula
FAQ: pergunta 1? | resposta de 1 a 3 frases || pergunta 2? | resposta || pergunta 3? | resposta || pergunta 4? | resposta
IMAGEM: 3 a 6 palavras em inglês para buscar uma foto realista de capa num banco gratuito (pessoas, lugares ou objetos do tema; sem texto e sem logotipos)
ALT: descrição curta em português da foto ideal de capa
---
(artigo em Markdown)
Regras do artigo:
- Pelo menos 1200 palavras. Cada seção ## com 3 a 4 parágrafos completos e exemplos práticos.
- Comece com 2 parágrafos que respondem direto à busca (sem título no começo).
- Use 5 a 7 seções com "## " e, se precisar, subtópicos com "### ".
- Inclua pelo menos uma lista com "- ".
- Inclua uma seção de passo a passo ou checklist prático.
- Termine com a seção "## Próximo passo", convidando a fazer o diagnóstico gratuito em [rodrystudio.com.br](https://rodrystudio.com.br/#diagnostico) ou a falar comigo.
- Não use tabelas, imagens nem HTML.`;
}

function parseOut(txt) {
  txt = String(txt || '').replace(/\r/g, '');
  const i = txt.search(/^---\s*$/m);
  const head = i >= 0 ? txt.slice(0, i) : '', body = i >= 0 ? txt.slice(i).replace(/^---\s*\n/, '') : '';
  const get = k => ((head.match(new RegExp('^\\**' + k + '\\**\\s*:\\s*(.+)$', 'mi')) || [])[1] || '').replace(/^[*"\s]+|[*"\s]+$/g, '');
  const faq = get('FAQ').split('||').map(p => p.split('|')).filter(p => p.length >= 2).map(p => ({ q: p[0], a: p.slice(1).join(' ') }));
  return { image: get('IMAGEM'), alt: get('ALT'), title: get('TITULO'), description: get('DESCRICAO'), tags: get('TAGS').split(',').map(t => t.trim()).filter(Boolean), faq, body };
}

const clean = s => String(s || '').replace(/[\r\n]+/g, ' ').replace(/\|/g, '/').replace(/\s+/g, ' ').trim();

function textOf(res) {
  if (!res) return '';
  if (typeof res === 'string') return res;
  if (typeof res.response === 'string') return res.response;
  const c = res.choices && res.choices[0];
  if (c && c.message && typeof c.message.content === 'string') return c.message.content;
  if (typeof res.output_text === 'string') return res.output_text;
  if (Array.isArray(res.output)) {
    for (const o of res.output.slice().reverse()) {
      const parts = (o.content || []).map(x => x.text || '').join('');
      if (parts.trim()) return parts;
    }
  }
  return '';
}

async function write(env, topic) {
  let res, last;
  for (const model of MODELS) {
    try {
      res = await env.AI.run(model, {
        messages: [{ role: 'system', content: SYSTEM }, { role: 'user', content: prompt(topic) }],
        max_tokens: 9000, temperature: 0.6,
      });
      if (textOf(res).includes('---')) break;
    } catch (e) { last = e; res = null; }
  }
  if (!res) throw last || new Error('sem resposta da IA');
  const j = parseOut(textOf(res));
  if (!j.title) throw new Error('resposta sem título'); if (/exemplo real|caso real|cliente meu|em \d+ meses|aumentou em/i.test(j.body)) throw new Error('caso inventado');
  const body = String(j.body || '').trim();
  const nwords = (body.match(/[\p{L}\p{N}]+/gu) || []).length;
  if (nwords < 500 || !/^## /m.test(body)) throw new Error('artigo curto ou sem seções: ' + nwords + ' palavras');
  const date = today();
  const slug = slugify(j.title || topic);
  const faq = (j.faq || []).slice(0, 5).map(f => `${clean(f.q)} | ${clean(f.a)}`).join(' || ');
  const md = `---
title: ${clean(j.title)}
description: ${clean(j.description)}
slug: ${slug}
date: ${date}
tags: ${(j.tags || []).map(clean).join(', ')}
faq: ${faq}
image_query: ${clean(j.image)}
image_alt: ${clean(j.alt)}
---
${body}
`;
  return { date, slug, topic, words: nwords, file: `posts/${date}-${slug}.md`, markdown: md };
}

async function run(env) {
  const used = await existingPosts();
  const topic = await pickTopic(env, used);
  if (!topic) return { ok: false, error: 'nenhum tema novo encontrado hoje' };
  let lastErr;
  for (let i = 0; i < 2; i++) {
    try {
      const post = await write(env, topic);
      if (used.includes(post.slug)) throw new Error('slug repetido');
      await env.BLOG.put('rascunho', JSON.stringify(post));
      await env.BLOG.put('tema:' + slugify(topic), post.date);
      return { ok: true, ...post, markdown: undefined };
    } catch (e) { lastErr = String(e); }
  }
  await env.BLOG.put('erro', JSON.stringify({ when: new Date().toISOString(), topic, error: lastErr }));
  return { ok: false, topic, error: lastErr };
}

export default {
  async scheduled(event, env, ctx) { await run(env); }, // espera a escrita terminar (waitUntil corta em ~30 s)
  async fetch(req, env) {
    const url = new URL(req.url);
    const json = (o, s = 200) => new Response(JSON.stringify(o, null, 2), { status: s, headers: { 'content-type': 'application/json; charset=utf-8' } });
    if (url.pathname === '/rascunho') {
      const r = await env.BLOG.get('rascunho');
      return r ? new Response(r, { headers: { 'content-type': 'application/json; charset=utf-8' } }) : json({ ok: false, error: 'sem rascunho' }, 404);
    }
    if (url.pathname === '/gerar') {
      // Gera o artigo do dia na hora, só se ainda não houver rascunho de hoje (não dá para abusar).
      const r = JSON.parse((await env.BLOG.get('rascunho')) || 'null');
      if (r && r.date === today()) return json({ ok: true, ja_gerado: true, date: r.date, slug: r.slug });
      return json(await run(env));
    }
    if (url.pathname === '/teste') {
      const k = 'teste:' + today(), n = +((await env.BLOG.get(k)) || 0);
      if (n >= 3) return json({ ok: false, error: 'limite de testes de hoje' }, 429);
      await env.BLOG.put(k, String(n + 1), { expirationTtl: 172800 });
      const used = await existingPosts();
      const topic = url.searchParams.get('tema') || await pickTopic(env, used);
      try { const p = await write(env, topic); return new Response(p.markdown, { headers: { 'content-type': 'text/plain; charset=utf-8' } }); }
      catch (e) { return json({ ok: false, topic, error: String(e) }, 500); }
    }
    if (url.pathname === '/status') {
      const r = JSON.parse((await env.BLOG.get('rascunho')) || 'null');
      return json({ ultimo: r && { date: r.date, slug: r.slug, topic: r.topic, words: r.words }, erro: JSON.parse((await env.BLOG.get('erro')) || 'null') });
    }
    return json({ servico: 'Autor do blog da Rodry Studio', rotas: ['/rascunho', '/status', '/gerar'] });
  },
};
