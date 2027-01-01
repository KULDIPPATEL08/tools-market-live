const vm=require('node:vm'),fs=require('fs'),assert=require('assert/strict');
const source=fs.readFileSync('frontend/public/desk.js','utf8');
class Element{
 constructor(){this.children=[];this.value='';this.attrs={}}
 append(el){this.children.push(el)}
 replaceChildren(){this.children=[]}
 setAttribute(k,v){this.attrs[k]=v}
 scrollIntoView(){}
 focus(){}
 querySelector(){return this.children[0]}
 click(){this.onclick?.()}
}
const dom={};
const getElementById=id=>dom[id]??=new Element();
const ctx=vm.createContext({document:{createElement:()=>new Element(),createElementNS:()=>new Element(),getElementById},innerWidth:1200,URL,Blob,AbortSignal,localStorage:{getItem:()=>null}});
vm.runInContext(source,ctx);
(async()=>{
 dom.sample.click();
 assert.equal(dom.list.children.length,2);
 dom.search.value='pricing';dom.search.oninput();
 assert.equal(dom.list.children.length,1);
 dom.search.value='xyz';dom.search.oninput();
 assert.equal(dom.list.children[0].textContent.slice(0,10),'No matches');
 for(let status of [429,500,200]){
 ctx.fetch=async()=>({ok:status===200,status,json:async()=>({opportunities:[],records_scanned:0,duplicate_count:0})});
 await dom.scan.onclick();
 assert(dom.status.textContent.includes(({429:'already',500:'unavailable',200:'No recurring'})[status]));
 assert(!dom.scan.disabled);
 }
 assert.equal(ctx.sourceUrl('javascript:alert(1)'),'');
 assert.equal(ctx.sourceUrl('https://example.org'),'https://example.org/');
 const data=JSON.parse(fs.readFileSync('checks/desk_fixture.json','utf8'));
 const storage=new Map();
 ctx.localStorage={getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)};
 getElementById('threshold').value='0.22';
 getElementById('minimum').value='2';
 getElementById('size').value='500';
 ctx.fetch=async (url,options)=>{
   assert.equal(JSON.parse(options.body).similarity_threshold,.22);
   assert.equal(JSON.parse(options.body).min_cluster_size,2);
   return {ok:true,json:async()=>data};
 };
 await dom.scan.onclick();
 assert.equal(dom.list.children.length,2);
 const field=()=>dom.detail.children.find(e=>e.id==='note');
 const click=text=>dom.detail.children.find(e=>e.textContent===text).click();
 field().value='Check with accounting';
 field().oninput();
 click('Save to browser');
 assert.equal(storage.size,1);
 vm.runInContext('notes.clear()',ctx);
 dom.saved.click();
 assert.equal(field().value,'Check with accounting');
 ctx.fetch=async()=>({ok:false,status:500});
 await dom.scan.onclick();
 assert.equal(field().value,'Check with accounting');
 click('Remove snapshot');
 assert.equal(JSON.parse([...storage.values()][0]).length,0);
 console.log('Desk checks passed');
})();
