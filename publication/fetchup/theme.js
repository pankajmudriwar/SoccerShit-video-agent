(()=>{
 const by=id=>document.getElementById(id),mode=by('od-mode'),menu=by('od-menu'),search=by('od-search'),nav=by('od-nav'),form=by('finder'),root=document.documentElement;
 const pressed=()=>mode.setAttribute('aria-pressed',String(root.dataset.od==='dark'));
 pressed();
 mode.onclick=()=>{root.dataset.od=root.dataset.od==='dark'?'light':'dark';pressed();try{localStorage.setItem('fetchup_theme',root.dataset.od)}catch{}};
 const close=()=>{form.hidden=true;nav.classList.remove('open');[menu,search].forEach(b=>b.setAttribute('aria-expanded','false'))};
 menu.onclick=()=>{let open=!nav.classList.contains('open');close();if(open){nav.classList.add('open');menu.setAttribute('aria-expanded','true');nav.querySelector('a').focus()}};
 search.onclick=()=>{let open=form.hidden;close();if(open){form.hidden=false;search.setAttribute('aria-expanded','true');form.querySelector('input').focus()}};
 document.addEventListener('keydown',e=>{if(e.key==='Escape'){if(!form.hidden)search.focus();else if(nav.classList.contains('open'))menu.focus();close()}});
 document.addEventListener('click',e=>{if(!e.target.closest('.od-top'))close()});
 matchMedia('(max-width:760px)').addEventListener('change',close);
})();
