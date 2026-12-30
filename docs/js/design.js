{const $=i=>document.getElementById(i);
if($('big'))$('big').onclick=$('sml').onclick=()=>{for(const k of['src','alt']){const t=$('m1')[k];$('m1')[k]=$('m2')[k];$('m2')[k]=t}const t=$('c1').textContent;$('c1').textContent=$('c2').textContent;$('c2').textContent=t};
addEventListener('keydown',e=>{if(e.ctrlKey||e.metaKey||e.altKey||e.shiftKey||e.target.closest('.scroll,.err'))return;const go={ArrowLeft:'prev',ArrowRight:'next',z:'big'}[e.key];if(go&&$(go)){e.preventDefault();$(go).click()}})}
