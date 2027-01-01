'use strict';
const $ = id => document.getElementById(id);
function node(tag, text, parent, className) {
  const el = document.createElement(tag);
  el.textContent = text;
  if (className) el.className = className;
  parent.append(el);
  return el;
}

// Engraved ridgelines. Decorative, independent of the research data.
function landscape() {
  const svg = $('print');
  function shape(tag, attrs) {
    const el = document.createElementNS(svg.namespaceURI, tag);
    for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
    svg.append(el);
  }
  shape('circle',{cx:421,cy:118,r:94,fill:'#d94b28'});
  for (let layer=0;layer<3;layer++) {
    for (let i=0;i<73;i++) {
      let d='';
      for(let x=0;x<=640;x+=2) {
        const t=x+layer*127-i*.42;
        const crest=99*Math.exp(-(((t-328)/137)**2));
        const y=213+layer*44-crest+26*Math.sin(t/66)+10*Math.sin(t/22)+3*Math.sin(t/8)+1.3*Math.sin(t/3)+i*3.35+Math.max(0,155-x)*.86;
        d+=(x?'L':'M')+x+' '+y.toFixed(1);
      }
      if(!i) shape('path',{d:d+'V430H0Z',fill:'#f8f6ef'});
      shape('path',{d,stroke:'#20241f','stroke-width':.85+layer*.34,fill:'none'});
    }
  }
}
landscape();
const examples=[
  ['Teams lose notes between customer calls',86,'Interview notes end up in three separate places.','It takes an hour to find the last customer quote.'],
  ['Teams cannot trace pricing changes',72,'The pricing page changed before we could compare plans.','We keep screenshots so we can explain old quotes.']
].map(([title,evidence_score,a,b],i)=>({
  title,evidence_score,cluster_id:'sample-'+i,support_count:2,source_host_count:0,
  score_components:{},suggested_next_step:'Ask someone to walk you through the last time this happened.',
  evidence:[a,b].map((problem_excerpt,j)=>({record_id:2*i+j+1,title:'Fictional interview '+(j+1),problem_excerpt}))
}));
let rows=[], current, example=false, run='';
const notes=new Map();
function sourceUrl(value){
  try { const url=new URL(value); if(['http:','https:'].includes(url.protocol)) return url.href; } catch {}
  return '';
}
function show(data, demo){
  rows=data.opportunities;
  example=demo;
  current=null;
  $('search').value='';
  $('limits').replaceChildren();
  for(const note of data.limitations||[]) node('p',note,$('limits'));
  run=demo?'EXAMPLE · Fictional records and scores':
    [data.records_scanned+' records scanned',data.duplicate_count+' duplicates',rows.length+' groups shown',data.embedding_backend,new Date().toLocaleString()].join(' · ');
  $('status').textContent=run+(rows.length?'':' · No recurring problems found. Add more sources or increase the scan size.');
  $('results').hidden=!rows.length;
  render();
}
function render(){
  const q=$('search').value.trim().toLowerCase();
  const key=$('sort').value;
  const items=rows.filter(r=>[r.title,...r.evidence.flatMap(e=>[e.title,e.source_host,e.source_name,e.problem_excerpt])].join(' ').toLowerCase().includes(q)).sort((a,b)=>b[key]-a[key]);
  if(!items.includes(current)) current=items[0];
  const list=$('list'), detail=$('detail');
  list.replaceChildren();
  detail.replaceChildren();
  if(!current){ node('p','No matches. Try a different topic.',list); return; }
  for(const item of items){
    const btn=node('button','',list);
    node('small',item.evidence_score+' / 100 · '+item.support_count+' records',btn);
    btn.append(item.title);
    btn.setAttribute('aria-pressed',String(item===current));
    btn.onclick=()=>{
      current=item;
      render();
      list.querySelector('[aria-pressed=true]').focus({preventScroll:true});
      if(innerWidth<=780) detail.scrollIntoView();
    };
  }
  const r=current;
  const noteKey=JSON.stringify([example,r.cluster_id,r.evidence.map(e=>e.record_id)]);
  node('small',example?'Fictional example':'Unvalidated hypothesis',detail);
  node('h3',r.title,detail);
  node('p',r.suggested_next_step,detail);
  const stats=node('details','',detail);
  node('summary','Evidence score '+r.evidence_score+'/100 · '+r.source_host_count+' source domains',stats);
  for(const [name,value] of Object.entries(r.score_components)) node('div',name.replaceAll('_',' ')+': '+value,stats);
  node('p','A ranking signal, not a probability of success.',stats);
  const lines=['# '+r.title,run,'Unvalidated hypothesis · Evidence score '+r.evidence_score+'/100',r.suggested_next_step];
  for(const e of r.evidence){
    const section=node('section','',detail,'source');
    const meta=['#'+e.record_id,e.source_host||e.source_name,(e.published_at||e.collected_at||'').slice(0,10)].filter(Boolean).join(' · ');
    node('small',meta,section);
    const url=sourceUrl(e.url);
    node('div','',section);
    const title=node(url?'a':'strong',e.title,section);
    if(url) Object.assign(title,{href:url,target:'_blank',rel:'noopener noreferrer'});
    node('p',e.problem_excerpt,section);
    lines.push(meta+' — '+e.title,e.problem_excerpt,url);
  }
  node('label','Review note · temporary until exported',detail).htmlFor='note';
  const note=node('textarea','',detail);
  note.id='note';
  note.rows=3;
  note.placeholder='What would disprove this hypothesis?';
  note.value=notes.get(noteKey)||'';
  note.oninput=()=>notes.set(noteKey,note.value);
  node('button','Export brief ↓',detail).onclick=()=>{
    const link=document.createElement('a');
    link.href=URL.createObjectURL(new Blob([[...lines,'Review note',note.value].join('\n\n')],{type:'text/plain;charset=utf-8'}));
    link.download='scoutboard-brief.txt';
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),10000);
  };
}
$('method').onclick=()=>document.querySelector('dialog').showModal();
$('search').oninput=render;
$('sort').onchange=render;
$('sample').onclick=()=>{
  show({opportunities:examples},true);
  $('desk').scrollIntoView();
};
$('scan').onclick=async()=>{
  $('scan').disabled=$('sample').disabled=true;
  $('results').hidden=true;
  $('limits').replaceChildren();
  $('status').textContent='Grouping stored records…';
  $('desk').scrollIntoView();
  try{
    const headers={'Content-Type':'application/json'};
    const token=localStorage.getItem('scoutboard_token');
    if(token) headers.Authorization='Bearer '+token;
    const res=await fetch('/api/v1/opportunities/discover',{
      method:'POST',headers,signal:AbortSignal.timeout(90000),
      body:JSON.stringify({max_records:Number($('size').value),method:'lsa'})
    });
    if(!res.ok) throw new Error(String(res.status));
    show(await res.json(),false);
  }catch(err){
    $('status').textContent=err.message==='429'?'A scan is already running. Try again shortly.':'Scan unavailable. Check the backend and retry, or explore the fictional example.';
  }finally{
    $('scan').disabled=$('sample').disabled=false;
  }
};
