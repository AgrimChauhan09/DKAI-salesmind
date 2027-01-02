// Theme, account requests and saved chats. A guest's chats stay in this browser. After login they are kept in the account.
const Theme={
 get(){try{return localStorage.getItem('dkai.theme')}catch{return null}},
 dark(){const t=this.get();return t?t==='dark':matchMedia('(prefers-color-scheme: dark)').matches},
 apply(){document.documentElement.dataset.theme=this.dark()?'dark':'light'},
 toggle(){const next=this.dark()?'light':'dark';try{localStorage.setItem('dkai.theme',next)}catch{}this.apply()}
};
Theme.apply();

const Api={
 user:null,mail:false,expired(){},
 // With live, pieces of the reply are passed to it as they arrive. The full reply is still returned at the end.
 async post(path,data={},signal,live){
 // The account id goes with every request, so an old tab cannot write into another account.
 const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...data,user:this.user?.id}),signal});
 const d=live&&r.headers?.get('Content-Type')?.startsWith('text/event-stream')?await this.read(r.body.getReader(),live):await r.json();
 if(r.status===401&&this.user)this.expired();
 if(!r.ok)throw Object.assign(Error(d.error||'Request rejected'),{login:d.login,status:r.status});
 return d
 },
 async read(from,live){
 const words=new TextDecoder();let rest='';
 for(;;){
 const {done,value}=await from.read();
 if(done)throw Error('The reply stopped early. Try again.');
 const parts=(rest+words.decode(value,{stream:true})).split('\n\n');rest=parts.pop();
 for(const part of parts){
 const d=JSON.parse(part.slice(6));
 if(d.error)throw Error(d.error);
 if(d.done)return d.done;
 live(d)
 }
 }
 }
};

const Store=(()=>{
 const LOCAL='dkai.chat.',all=new Map(),tabs=new BroadcastChannel('dkai');
 let queue=Promise.resolve();
 // Everything a chat knows lives inside its own object. Nothing is shared between chats.
 const blank=(temp=false)=>({id:crypto.randomUUID(),title:'',renamed:false,temp,updated:Date.now(),lead:null,evidence:null,known:[],memory:{},view:[]});
 function read(s){
 if(!s||typeof s.id!=='string'||!Array.isArray(s.view))return null;
 const view=s.view.filter(m=>m&&(m.role==='user'?typeof m.text==='string':m.role==='bot'&&typeof m.d?.answer==='string'&&Array.isArray(m.d.sources)));
 return {...blank(),...s,view,temp:false}
 }
 const tell=m=>tabs.postMessage({...m,user:Api.user?.id??null});
 function keep(s){
 try{localStorage.setItem(LOCAL+s.id,JSON.stringify(s));return true}
 // This browser is full. The messages matter more than the lead lists and the packed doctors.
 catch{if(!s.lists&&!s.radar?.saved)return false;const {lists,...rest}=s;if(rest.radar)rest.radar={session:rest.radar.session};return keep(rest)}
 }
 function drop(id){try{localStorage.removeItem(LOCAL+id)}catch{}}
 // Guest chats kept in this browser.
 function loadLocal(){
 all.clear();
 try{for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);if(k.startsWith(LOCAL))try{const s=read(JSON.parse(localStorage.getItem(k)));if(s)all.set(s.id,s)}catch{}}}catch{}
 }
 // Open an account and move every guest chat into it. A chat leaves this browser only after the account has it.
 async function join(user){
 Api.user=user;
 try{
 const r=await fetch('/chats');if(!r.ok)throw Error('Could not load your chats.');
 const mine=(await r.json()).map(read).filter(Boolean),guest=[...all.values()];
 for(const s of mine)if(!(all.get(s.id)?.updated>=s.updated))all.set(s.id,s);
 let moved=0;for(const s of guest)if(await save(all.get(s.id)||s)){drop(s.id);moved++}
 return {moved,left:guest.length-moved}
 }catch(err){Api.user=null;throw err}
 }
 // One after another, so an older copy never overwrites a newer one. Resolves to false if it was not saved.
 function send(path,data){return queue=queue.then(()=>Api.post(path,data)).then(()=>true,()=>false)}
 function save(s){
 if(s.temp)return Promise.resolve(true);
 const chat=JSON.parse(JSON.stringify(s));all.set(s.id,s);tell({chat});
 return Api.user?send('/chats/save',{chat}):Promise.resolve(keep(chat))
 }
 async function remove(ids){
 if(Api.user&&!await send('/chats/remove',{ids}))return false;
 ids.forEach(id=>{all.delete(id);drop(id)});tell({gone:ids});return true
 }
 // Another tab of the same login, or another guest tab, changed something. Returns the ids it touched.
 function sync(m){
 if(m.user!==(Api.user?.id??null))return [];
 if(m.chat){const s=read(m.chat);if(!s)return [];all.set(s.id,s);return [s.id]}
 (m.gone||[]).forEach(id=>all.delete(id));return m.gone||[]
 }
 // What the model sees: answered questions of this chat only. Refused and unanswered ones are left out.
 function turns(s){
 const out=[];
 s.view.forEach((m,i)=>{const b=s.view[i+1];if(m.role==='user'&&b?.role==='bot'&&!b.d.refused)out.push({role:'user',content:m.text},{role:'assistant',content:b.d.answer})});
 return out
 }
 function list(find=''){
 const words=find.trim().toLowerCase(),text=s=>[s.title,...Object.values(s.lead||{}),...s.view.map(m=>m.text||m.d.answer)].join(' ').toLowerCase();
 return [...all.values()].filter(s=>!words||text(s).includes(words)).sort((a,b)=>b.updated-a.updated)
 }
 return {tabs,blank,loadLocal,join,save,remove,sync,turns,list,get:id=>all.get(id)}
})();
