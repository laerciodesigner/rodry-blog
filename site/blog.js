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
