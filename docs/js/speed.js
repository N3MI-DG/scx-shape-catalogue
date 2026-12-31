{const NS='http://www.w3.org/2000/svg',S=(t,a,p,text)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);if(text!=null)e.textContent=text;p?.append(e);return e};
const H=(t,c,p,text)=>{const e=document.createElement(t);if(c)e.className=c;if(text!=null)e.textContent=text;p?.append(e);return e};
const $=i=>document.getElementById(i),f=$('f'),root=f.dataset.root.replace(/\/?$/,'/'),keys=['by','result','order'],NAMES={feature:'features',shape:'shapes',test:'tests',pair:'pairs'};
const time=(ms,s)=>s=='timeout'?`over ${Math.round(ms/1000)} s`:ms<10?ms.toFixed(1)+' ms':ms<1000?Math.round(ms)+' ms':ms<10000?(ms/1000).toFixed(2)+' s':(ms/1000).toFixed(1)+' s';
const tick=ms=>ms<1000?ms+' ms':ms/1000+' s',page=d=>root+'designs/'+d.id.toLowerCase()+'/',many=(n,w='design')=>`${n.toLocaleString('en')} ${w}${n==1?'':'s'}`;
const over=L=>L.filter(d=>d.ms>1000).length,middle=L=>(L[(L.length-1)>>1].ms+L[L.length>>1].ms)/2;
const tip=H('div','tip',document.body);tip.hidden=true;tip.setAttribute('role','status');
const KERNELS=f.dataset.scx?['scx','solidcore']:['scx'],LABEL=f.dataset; // which graphs each group has
let D=[],lo=0,hi=1;
const tidy=()=>{tip.hidden=true};
// Dots of about the same time are stacked. They get smaller until the highest stack fits.
function stack(L,W,X){for(let d=9;;d--){const n=new Map,P=L.map(x=>{const c=Math.round(X(x.ms)/d),k=n.get(c)||0;n.set(c,k+1);return{x,cx:c*d,k}}),top=Math.max(...n.values());if(top*d<=250||d==4)return{P,d,top}}}
function draw(sec){const{L,name}=sec.graph,box=sec.querySelector('.plot'),W=Math.max(260,box.clientWidth),A=26,X=ms=>14+(W-28)*(Math.log10(Math.max(ms,10**lo))-lo)/(hi-lo),{P,d,top}=stack(L,W,X),h=Math.max(44,top*d+12)+A,Y=k=>h-A-2-d*(k+.5);box.textContent='';
 const g=S('svg',{width:W,height:h,viewBox:`0 0 ${W} ${h}`,role:'img',tabindex:0,'aria-label':`${name}: ${many(L.length)}. The slowest is ${L.at(-1).id}, ${time(L.at(-1).ms,L.at(-1).s)}. Left and right arrows go through them by time, Enter opens one.`},box);
 for(let e=Math.ceil(lo);e<=hi;e++){const x=X(10**e);S('line',{x1:x,x2:x,y1:0,y2:h-A,class:'gridline'},g);if(W>560||e%2==0)S('text',{x:Math.max(20,Math.min(W-22,x)),y:h-8,'text-anchor':'middle'},g,tick(10**e))}
 S('line',{x1:0,x2:W,y1:h-A,y2:h-A,class:'axis'},g);
 for(const p of P){p.cy=Y(p.k);p.el=S('circle',{cx:p.cx,cy:p.cy,r:d/2-.5,class:p.x.s=='pass'?'c1':'c2'},g)}
 const ring=S('circle',{class:'ringed',r:d/2+3,visibility:'hidden'},g);let at=-1;
 const show=i=>{if(i==at&&!tip.hidden)return;at=i;const p=P[i],x=p.x;ring.setAttribute('cx',p.cx);ring.setAttribute('cy',p.cy);ring.setAttribute('visibility','visible');tip.textContent='';
  const r=H('div','',tip);H('i',x.s=='pass'?'c1':'c2',r);H('b','',r,time(x.ms,x.s));r.append(' '+x.id+', '+(x.s=='pass'?'pass':'fail'));H('div','',tip,x.t);H('div','small soft',tip,x.test[0]);tip.hidden=false;
  const b=g.getBoundingClientRect(),q=b.left+p.cx,w=tip.offsetWidth;tip.style.left=Math.max(8,Math.min(innerWidth-w-8,q+(q+w+24>innerWidth?-w-16:16)))+scrollX+'px';tip.style.top=Math.max(scrollY+60,b.top+scrollY+p.cy-tip.offsetHeight-8)+'px'};
 const hide=()=>{at=-1;tidy();ring.setAttribute('visibility','hidden');g.style.cursor=''};
 const near=e=>{const b=g.getBoundingClientRect(),x=e.clientX-b.left,y=e.clientY-b.top;let m=-1,s=24*24;P.forEach((p,i)=>{const q=(p.cx-x)**2+(p.cy-y)**2;if(q<s){s=q;m=i}});return m};
 let touched=-1;g.onpointerdown=e=>{touched=e.pointerType=='mouse'?-1:at};
 g.onpointermove=e=>{if(e.pointerType!='mouse')return;const i=near(e);if(i<0)hide();else{show(i);g.style.cursor='pointer'}};
 g.onpointerleave=e=>{if(e.pointerType=='mouse')hide()};
 g.onclick=e=>{const i=near(e);if(i<0)return hide();if(e.pointerType!='mouse'&&touched!=i)return show(i);if(e.ctrlKey||e.metaKey)open(page(P[i].x));else location.href=page(P[i].x)};
 g.onblur=hide;g.onfocus=()=>{if(g.matches(':focus-visible'))show(P.length-1)};
 g.onkeydown=e=>{const s={ArrowLeft:-1,ArrowRight:1}[e.key];if(s||e.key=='Home'||e.key=='End'){e.preventDefault();show(e.key=='Home'?0:e.key=='End'?P.length-1:Math.max(0,Math.min(P.length-1,(at<0?P.length:at)+s)))}else if(e.key=='Enter'&&at>=0)location.href=page(P[at].x);else if(e.key=='Escape')hide()};
 for(const a of sec.querySelectorAll('[data-id]')){const i=P.findIndex(p=>p.x.id==a.dataset.id);a.onpointerenter=e=>{if(e.pointerType=='mouse')show(i)};a.onpointerleave=hide;a.onfocus=()=>{if(a.matches(':focus-visible'))show(i)};a.onblur=hide}}
const wide=new WeakMap,size=new ResizeObserver(L=>L.forEach(e=>{const w=Math.round(e.contentRect.width),s=e.target.closest('.one');if(s.seen&&wide.get(s)!=w){wide.set(s,w);draw(s)}}));
const see=new IntersectionObserver(L=>L.forEach(e=>{if(!e.isIntersecting)return;const s=e.target;see.unobserve(s);s.seen=true;const b=s.querySelector('.plot');wide.set(s,Math.round(b.clientWidth));draw(s);b.style.minHeight='';size.observe(b)}),{rootMargin:'600px'});
function run(save){const v=k=>f.elements[k].value,by=v('by')||'feature',U=D.filter(d=>!v('result')||(d.s=='pass')==(v('result')=='pass')),G=new Map;tidy();see.disconnect();size.disconnect();
 for(const d of U)for(const n of d[by]){if(!G.has(n))G.set(n,{scx:[],solidcore:[]});G.get(n)[d.k].push(d)}
 const list=[...G].map(([name,by])=>{const L=by.scx.length?by.scx:by.solidcore;return{name,by,L,typical:middle(L),slow:over(L)}});list.sort((a,b)=>(v('order')=='typical'?b.typical-a.typical:v('order')=='slow'?b.slow-a.slow:0)||b.L.length-a.L.length);
 const said=KERNELS.map(k=>{const L=U.filter(d=>d.k==k);return`${KERNELS.length>1?k+': ':''}${many(L.length)}, ${over(L).toLocaleString('en')} over 1 s and ${L.filter(d=>d.ms>10000).length.toLocaleString('en')} over 10 s.`});
 $('n').textContent=U.length?`${many(list.length,by=='pair'?'pair':by)}. ${said.join(' ')}${list.reduce((n,g)=>n+g.by.scx.length+g.by.solidcore.length,0)>U.length?` A design with several ${by=='pair'?'pairs':NAMES[by]} is in the graphs of each.`:''}`:'No design has this result.';
 $('graphs').textContent='';for(const g of list){const s=H('section','block speed',$('graphs'));H('h2','',s,g.name);
  for(const k of KERNELS){const L=g.by[k],o=H('div','one',s);if(KERNELS.length>1)H('h3','',o,LABEL[k]);
   if(!L.length){H('p','small soft',o,v('result')?`No design ${v('result')=='pass'?'passes':'fails'} here.`:'Not tested yet.');continue}
   const slow=over(L);o.graph={L,name:KERNELS.length>1?`${g.name}, ${k}`:g.name};H('p','small soft',o,`${many(L.length)}, median time ${time(middle(L))}${slow?`, ${slow.toLocaleString('en')} over 1 s`:''}`);H('div','plot',o).style.minHeight='90px';
   const p=H('p','small slowest',o);H('span','',p,'Slowest:');L.slice(-5).reverse().forEach(d=>{const w=H('span','',p),a=H('a','',w,d.id);a.href=page(d);a.dataset.id=d.id;a.title=d.t;w.append(' '+time(d.ms,d.s));p.append(' ')});
   if(k=='scx'){const a=H('a','',p,'All, slowest first');a.href=root+'browse/?'+new URLSearchParams({...(v('result')?{result:v('result')}:{}),[by]:g.name,sort:'slow'})}see.observe(o)}}
 if(save){const q=new URLSearchParams;for(const k of keys)if(v(k)&&!(k=='by'&&v(k)=='feature'))q.set(k,v(k));history.replaceState(null,'',q.size?'?'+q:location.pathname)}}
const read=()=>{const p=new URLSearchParams(location.search);for(const k of keys){const s=f.elements[k];s.value=p.get(k)||'';if(s.selectedIndex<0)s.selectedIndex=0}};
fetch(root+'designs.json').then(r=>{if(!r.ok)throw r.status;return r.json()}).then(j=>{D=j.designs.flatMap(([id,t,s,ms,a,b,c,p,,,,,,o])=>{const n=(k,x)=>x.map(i=>j.names[k][i]),d={id,t,feature:n('features',a),shape:n('shapes',b),test:n('tests',c),pair:n('pairs',p)};return[...(s?[{...d,s,ms,k:'scx'}]:[]),...(o&&o[2]!='unlike'?[{...d,s:o[0],ms:o[1],k:'solidcore'}]:[])]}).sort((a,b)=>a.ms-b.ms);
 if(!D.length){$('n').textContent='No version has been tested yet.';return}
 lo=Math.log10(Math.max(.1,D[0].ms)*.8);hi=Math.log10(D.at(-1).ms*1.2);read();run();f.oninput=()=>run(true);f.onsubmit=e=>e.preventDefault();addEventListener('popstate',()=>{read();run()})}).catch(e=>{console.error(e);$('n').textContent='The designs could not be loaded. Reload the page to try again.'})}
