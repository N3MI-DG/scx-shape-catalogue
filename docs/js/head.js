// The latest scx on crates.io, in the title bar. Marked when it has not been tested yet. Asked at most once an hour.
{const a=document.getElementById('crate'),KEY='scx-on-crates-io';
const show=v=>{const tested=a.dataset.tested.split(' ').includes(v);a.textContent=`crates.io: ${v}${tested?' ✓':''}`;a.href='https://crates.io/crates/scx-brep/'+v;a.className=tested?'':'old';a.title=tested?'The latest scx on crates.io has been tested':'The latest scx on crates.io has not been tested yet';a.hidden=false};
let had;try{had=JSON.parse(localStorage.getItem(KEY))}catch{}
if(had&&Date.now()-had.at<36e5)show(had.v);
else fetch('https://crates.io/api/v1/crates/scx-brep').then(r=>{if(!r.ok)throw r.status;return r.json()}).then(j=>{const v=j.crate.max_stable_version||j.crate.newest_version;show(v);try{localStorage.setItem(KEY,JSON.stringify({v,at:Date.now()}))}catch{}}).catch(()=>{if(had)show(had.v)})}
