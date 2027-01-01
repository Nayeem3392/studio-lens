const $=s=>document.querySelector(s),H={'X-Studio-Lens':'1'};
let last=null;
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function analyze(file){
  if(!file)return;$('#status').textContent='🎬 Analyzing '+file.name+' … measuring frames, cuts and audio.';
  const fd=new FormData();fd.append('file',file);
  try{const r=await fetch('/api/analyze',{method:'POST',headers:H,body:fd});
    const d=await r.json();if(!r.ok)throw new Error(d.detail||'Analysis failed');
    last=d;render(d);$('#status').textContent='✅ Done — '+esc(d.name);loadHistory();
  }catch(e){$('#status').textContent='⚠️ '+e.message}}
function render(d){
  $('#result').hidden=false;
  const stats=[[d.duration_seconds+'s','Duration'],[d.fps+' fps','Frame rate'],[d.dominant_color_style,'Colour style'],
    [d.pacing.label,'Pacing'],[d.pacing.cuts_per_minute+'/min','Cuts'],[d.motion_label,'Motion'],
    [d.aspect.ratio,'Aspect'],[d.avg_brightness,'Brightness'],[d.avg_contrast,'Contrast']];
  $('#stats').innerHTML=stats.map(([v,l])=>`<div class="stat"><b>${esc(v)}</b><small>${l}</small></div>`).join('');
  $('#palette').innerHTML=d.palette.map(p=>`<div style="background:${p.hex};flex:${p.share}">${p.hex} ${p.share}%</div>`).join('');
  $('#thumbs').innerHTML=d.thumbnails.filter(t=>t.src).map(t=>`<figure><img src="${t.src}" alt="frame"><figcaption>${t.time}s</figcaption></figure>`).join('');
  $('#cuts').innerHTML=d.cuts.length?d.cuts.map(c=>`<span class="chip">✂️ ${c.time}s · ${esc(c.type)}</span>`).join(''):'No hard cuts detected in sampled frames.';
  const a=d.audio;$('#audio').innerHTML=a?`<span class="chip">🔊 ${a.loudness_dbfs??'—'} dBFS</span>
    <span class="chip">🤫 silence ${a.silence_percent}%</span><span class="chip">${a.speech_like?'🗣️ speech-like':'🎵 not speech-like'}</span>
    <span class="chip">🥁 ${a.tempo_bpm?a.tempo_bpm+' BPM':'tempo n/a'}</span><p class="honest">${esc(a.tempo_note)}</p>`
    :'No audio track could be read (ffmpeg missing or silent file).';
  $('#blueprint').innerHTML=d.blueprint.map(c=>`<div class="tile">${c.swatches?`<div class="swatches">${c.swatches.map(s=>`<i style="background:${s}"></i>`).join('')}</div>`:''}
    <h4>${esc(c.title)}</h4><p class="honest">${esc(c.why)}</p><ul>${c.steps.map(s=>`<li>${esc(s)}</li>`).join('')}</ul></div>`).join('');
  $('#honesty').textContent=d.honesty;drawChart(d.brightness_timeline);
  $('#result').scrollIntoView({behavior:'smooth'})}
function drawChart(tl){const c=$('#chart'),x=c.getContext('2d');x.clearRect(0,0,c.width,c.height);
  if(!tl.length)return;const max=Math.max(...tl.map(p=>p.v),1);
  x.strokeStyle='#e63b2e';x.lineWidth=4;x.beginPath();
  tl.forEach((p,i)=>{const px=i/(tl.length-1||1)*(c.width-30)+15,py=c.height-15-(p.v/max)*(c.height-30);
    i?x.lineTo(px,py):x.moveTo(px,py)});x.stroke()}
const drop=$('#drop');
drop.onclick=()=>$('#file').click();
$('#file').onchange=e=>analyze(e.target.files[0]);
['dragover','dragleave','drop'].forEach(ev=>drop.addEventListener(ev,e=>{e.preventDefault();
  drop.classList.toggle('over',ev==='dragover');if(ev==='drop')analyze(e.dataTransfer.files[0])}));
$('#linkBtn').onclick=async()=>{const url=$('#url').value.trim();if(!url)return;
  $('#linkOut').textContent='Inspecting…';
  const r=await fetch('/api/link-info',{method:'POST',headers:{...H,'Content-Type':'application/json'},body:JSON.stringify({url})});
  const d=await r.json();
  $('#linkOut').innerHTML=r.ok?`<div class="tile"><h4>${esc(d.title)}</h4><p>${esc(d.uploader)} · ${d.duration?Math.round(d.duration)+'s':''}</p><p class="honest">${esc(d.note)}</p></div>`
    :'⚠️ '+esc(d.detail||'Failed')};
$('#exportBtn').onclick=()=>{if(!last)return;
  const txt=`STUDIO LENS REPORT\n${last.name}\nDuration ${last.duration_seconds}s · ${last.fps}fps · ${last.width}x${last.height}\nColour ${last.dominant_color_style} · Pacing ${last.pacing.label} (${last.pacing.cuts_per_minute} cuts/min)\nPalette ${last.palette.map(p=>p.hex).join(' ')}\nCuts ${last.cuts.map(c=>c.time+'s '+c.type).join(', ')||'none'}\n\nBLUEPRINT\n`+
   last.blueprint.map(c=>`\n## ${c.title}\n${c.why}\n`+c.steps.map(s=>'- '+s).join('\n')).join('\n');
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([txt],{type:'text/plain'}));
  a.download='studio-lens-report.txt';a.click()};
async function loadStyles(){const d=await(await fetch('/api/styles')).json();
  const draw=q=>{$('#styleGrid').innerHTML=d.styles.filter(s=>JSON.stringify(s).toLowerCase().includes(q))
    .map(s=>`<div class="tile"><div class="swatches">${s.swatches.map(x=>`<i style="background:${x}"></i>`).join('')}</div>
    <h4>${esc(s.name)}</h4><p>${esc(s.vibe)} · best for ${esc(s.best_for)}</p><ul>${s.steps.map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div>`).join('')};
  draw('');$('#styleSearch').oninput=e=>draw(e.target.value.toLowerCase());
  $('#resources').innerHTML=d.resources.map(r=>`<div class="tile"><small>${esc(r.group)}</small><h4><a href="${r.url}" target="_blank" rel="noopener">${esc(r.name)}</a></h4><p>${esc(r.note)}</p></div>`).join('')}
async function loadHistory(){const d=await(await fetch('/api/history')).json();
  $('#historyList').innerHTML=d.items.length?d.items.map(i=>`<p>🎞️ <b>${esc(i.name)}</b> · ${esc(i.summary.dominant_color_style)} · ${esc(i.summary.pacing.label)} · ${i.summary.duration_seconds}s
   <button class="ghost" onclick="delHist(${i.id})">Delete</button></p>`).join(''):'No analyses yet. Your first one will live here.'}
window.delHist=async id=>{await fetch('/api/history/'+id,{method:'DELETE'});loadHistory()};
async function ask(){const q=$('#q').value.trim();if(!q)return;$('#q').value='';
  $('#chat').innerHTML+=`<div class="msg me">${esc(q)}</div>`;
  const r=await fetch('/api/ask',{method:'POST',headers:{...H,'Content-Type':'application/json'},body:JSON.stringify({question:q,result:last})});
  const d=await r.json();$('#chat').innerHTML+=`<div class="msg bot">${esc(d.answer||d.detail)}</div>`}
$('#askBtn').onclick=ask;$('#q').addEventListener('keydown',e=>{if(e.key==='Enter')ask()});
loadStyles();loadHistory();
if('serviceWorker' in navigator)navigator.serviceWorker.register('/static/sw.js').catch(()=>{});
