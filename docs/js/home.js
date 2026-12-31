// Ten random designs: they move by themselves, by the buttons, or by swiping. A click opens the design.
{const box=document.getElementById('show'),COUNT=10,WAIT=6000;if(box){const root=box.dataset.root.replace(/\/?$/,'/'),plain=box.querySelector('noscript').textContent;
const H=(t,c,p,text)=>{const e=document.createElement(t);if(c)e.className=c;if(text!=null)e.textContent=text;p?.append(e);return e};
const icon={prev:'M15 5l-7 7 7 7',next:'M9 5l7 7-7 7',pause:'M9 5v14M15 5v14',play:'M8 5l11 7-11 7z'},draw=(b,k,l)=>{b.innerHTML=`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icon[k]}"/></svg>`;b.setAttribute('aria-label',l);b.title=l};
fetch(root+'designs.json').then(r=>{if(!r.ok)throw r.status;return r.json()}).then(j=>{const D=j.designs.filter(d=>d[10]);if(!D.length)throw'no pictures';
 for(let i=0;i<Math.min(COUNT,D.length);i++){const k=i+Math.floor(Math.random()*(D.length-i));[D[i],D[k]]=[D[k],D[i]]}
 const L=D.slice(0,COUNT),n=L.length,track=H('div','track',box),under=H('div','under-show',box),text=H('p','',under),row=H('div','row',under),calm=matchMedia('(prefers-reduced-motion: reduce)').matches;
 const slides=L.map(([id,title],i)=>{const a=H('a','',track);a.href=root+'designs/'+id.toLowerCase()+'/';const m=H('img','',a);m.width=1200;m.height=900;m.alt=`${id}: ${title}`;return a});
 const count=H('span','count small soft',row),prev=H('button','',row),hold=H('button','',row),next=H('button','',row);for(const b of[prev,hold,next])b.type='button';draw(prev,'prev','Previous design');draw(next,'next','Next design');
 let at=-1,on=!calm,over=false,seen=true,timer;
 const load=i=>{const m=slides[(i+n)%n].firstChild;if(!m.src)m.src=root+'img/designs/'+L[(i+n)%n][0]+'.webp';return m};
 const wait=(t=WAIT)=>{clearTimeout(timer);if(on&&!over&&seen&&!document.hidden&&n>1)timer=setTimeout(()=>load(at+1).complete?go(at+1):wait(500),t)};
 const show=i=>{if(i==at)return;at=i;load(i);load(i+1);const[id,title,s]=L[i];text.textContent='';H('span','chip '+(s=='pass'?'pass':'fail'),text,s=='pass'?'Pass':s?'Fail':'Not tested');text.append(' ');H('b','',text,id);text.append(' '+title);count.textContent=`${i+1} of ${n}`;slides.forEach((a,k)=>a.inert=k!=i);wait()};
 const go=i=>{const k=(i+n)%n;load(k);track.scrollTo({left:k*track.clientWidth,behavior:calm||Math.abs(k-at)>1?'instant':'smooth'});wait()};
 const mode=()=>{draw(hold,on?'pause':'play',on?'Stop moving':'Move by itself');wait()};
 prev.onclick=()=>go(at-1);next.onclick=()=>go(at+1);hold.onclick=()=>{on=!on;mode()};
 track.onscroll=()=>show(Math.max(0,Math.min(n-1,Math.round(track.scrollLeft/track.clientWidth))));
 const stop=v=>()=>{over=v;wait()};track.onpointerenter=e=>{if(e.pointerType=='mouse')stop(true)()};track.onpointerleave=stop(false);track.addEventListener('focusin',stop(true));track.addEventListener('focusout',stop(false));
 document.addEventListener('visibilitychange',()=>wait());new IntersectionObserver(e=>{seen=e.at(-1).isIntersecting;wait()}).observe(track);new ResizeObserver(()=>track.scrollTo({left:at*track.clientWidth,behavior:'instant'})).observe(track);
 show(0);mode()}).catch(e=>{console.error(e);box.innerHTML=plain})}}
