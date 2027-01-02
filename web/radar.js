// Doctor Radar: find the right doctors around the rep, look at one in depth and plan the approach.
// Every search is a normal chat: it is in Recents, and it opens again with its lists, filters and doctors. The exact GPS position is never saved.
const Radar=(()=>{
const WAIT=1300,EXAMPLES=['Find doctors within 20 km of Salt Lake, Kolkata who work in breast cancer, attend conferences and have experience with AI','Find cancer doctors in Varanasi who publish research','Find doctors near me who operate on cancer patients, with 15+ years of experience','Find heart doctors in Vadodara'];
const ASK='Describe the doctors you are looking for, their expertise, experience, research interests or a reference doctor...';
const ACTIVITY={research:'Research',conference:'Conferences',leadership:'Leadership',international:'International',ai:'AI and technology',collaboration:'Collaboration'};
const before={...hooks};
const el=(p,tag,t='',cl='')=>node(p,tag,t,cl),plural=(n,w)=>n+' '+w+(n===1?'':'s'),post=(action,body,signal)=>Api.post('/radar/'+action,body,signal);
function btn(p,t,run,cl='a-btn',pic=''){const b=el(p,'button','',cl);b.type='button';if(pic)icon(b,pic);el(b,'span',t);b.onclick=run;return b}
function pick(p,label,options,value,run){const l=el(p,'label','','r-pick');el(l,'span',label);const s=el(l,'select');let box,last;options.forEach(([v,t,g])=>{if(g&&g!==last){box=el(s,'optgroup');box.label=last=g}const o=el(g?box:s,'option',t);o.value=v;if(v===value)o.selected=true});s.value=value;s.onchange=()=>run(s.value);return s}
const sayError=err=>err instanceof TypeError?'Could not reach the app. Check your internet and try again.':err.message;
const busy=s=>{if(!pending.has(s.id))return false;toast('Wait for the current request, or stop it first.');return true};
let last=null;

// ---------- opening ----------
$('radar').onclick=async()=>{
 if(current.radar&&!current.view.length){if(narrow.matches)sidebar(false);return $('q').focus()}
 if(!ready)return notReady();
 if(!await leave())return;
 const s=Store.blank();s.radar={};s.agent={on:true};wake(s);
 setCurrent(s);$('q').focus();await begin(s)
};
// A saved chat keeps only the packed session. What the page needs while it is open is made again here.
function wake(s){
 if(s?.radar&&!s.radar.profiles){const {session=null,saved='',loose=false}=s.radar;
 s.radar={session,saved,loose,view:null,bar:false,panel:'',profiles:new Map(),open:new Set(),chosen:new Set(),map:false,all:false,toJSON(){return {session:this.session,saved:this.saved,loose:this.loose}}}}
 return s?.radar
}
// The server forgets a session after a restart or two hours. Then the copy in the chat opens it again, and the request is repeated.
async function call(s,action,body,signal){
 const r=s.radar,run=()=>post(action,{session:r.session,...body},signal);let d;
 try{d=await run()}catch(err){
 if(err.status!==410||!r.saved)throw err;
 r.opening??=post('restore',{session:r.session,saved:r.saved}).catch(e=>{if(e.status===410)r.saved='';throw e}).finally(()=>r.opening=null);
 await r.opening;d=await run()
 }
 if(d.saved!==undefined)r.saved=d.saved||'';return d
}
async function begin(s){
 if(s.radar.session)return;
 try{const r=await post('open');s.radar.session=r.view.session;s.radar.view=r.view;s.radar.loose=!!newest(s);s.radar.profiles.clear();s.radar.open.clear();s.radar.chosen.clear();if(s===current)drawTop()}
 catch(err){if(err.login){openAuth(false);authError(err.message)}else toast(sayError(err));throw err}
}
hooks.top=empty=>{
 const s=current,live=!!wake(s);document.body.classList.toggle('radar-on',live);$('radar-filters').hidden=!live;if(!live)$('radar-bar').hidden=true;
 if(!live){last=null;return before.top(empty)}
 document.body.classList.toggle('agent-on',false);if(empty)document.title='Doctor Radar · DKAI Sales assistant';
 $('q').placeholder=s.radar.view?.inside.length||s.view.length?'Ask about these doctors, or search again':ASK;drawBar(s);last=s;
 if(!empty)return;
 $('hero-title').textContent='Whom should you meet next?';$('hero-text').textContent='Say it in your own words. I find medical professionals who fit, and show what is proven and what is not.';
 const box=$('examples');box.replaceChildren();EXAMPLES.forEach(t=>btn(box,t,()=>{if(!pending.has(s.id))send(s,t)},'','search'))
};

// ---------- the filters, opened with the button beside the send button ----------
$('radar-filters').onclick=()=>{if(current.radar)showBar(current,!current.radar.bar)};
function showBar(s,on){const r=s.radar;r.bar=on;if(!on)r.panel='';r.drawn=null;if(s===current)drawBar(s);if(on&&!r.view)begin(s).catch(()=>{})}
// The filters that a question was asked with, shown under that question.
function used(v){
 const at=v.start,area=v.area,known=new Set([area.toLowerCase()]),fresh=t=>{const k=t.toLowerCase();return !known.has(k)&&known.add(k)};
 return [['Place',at&&(at.kind==='gps'?'Your location, ':'')+at.label],['Radius',at&&v.radius+' km'],['Medical focus',area],['Similar to',v.reference?.name],
 ['Looking for',v.wants.map(w=>w.text+(w.must?'':' (if possible)')).filter(fresh).join(', ')],['Filters',v.chips.map(c=>c.text).filter(fresh).join(', ')]].filter(x=>x[1])
}
function showUsed(box,rows){[...box.children].filter(c=>c.className==='r-used').forEach(c=>c.remove());if(!rows?.length)return;const u=el(box,'div','','r-used');rows.forEach(([k,v])=>{const p=el(u,'span');el(p,'b',k+': ');el(p,'span',v)})}
hooks.asked=(box,m)=>{if(!current.radar)return;const job=pending.get(current.id);if(job?.message===m)job.box=box;showUsed(box,m.used)};
const KIND={gps:'Your location',manual:'Typed place'};
function drawBar(s){
 const r=s.radar,v=r.view,bar=$('radar-bar'),b=$('radar-filters');bar.hidden=!r.bar;b.setAttribute('aria-expanded',String(r.bar));b.classList.toggle('on',r.bar);if(!r.bar){r.drawn=null;return void bar.replaceChildren()}
 // What is being typed in the bar must not vanish when the chat is drawn again.
 if(r.panel&&bar.children.length&&r.drawn===r.panel&&last===s)return;
 r.drawn=r.panel;bar.replaceChildren();if(!v)return void el(bar,'p','Starting Doctor Radar…','a-hint');
 const top=el(bar,'div','','r-place'),at=v.start;icon(top,'pin');
 const where=el(top,'div');el(where,'strong',at?at.label:'Where do you want to search?');
 if(at)el(where,'small',[KIND[at.kind],at.accuracy?'accurate to about '+(at.accuracy<1000?at.accuracy+' m':Math.round(at.accuracy/1000)+' km'):'',at.rough?'approximate':''].filter(Boolean).join(' · ')).title=at.note;
 btn(top,at?.kind==='gps'?'Refresh':'Use my location',()=>gps(s),'a-btn','target');btn(top,at?'Change':'Type a place',()=>panel(s,'place'),'a-btn','pencil');btn(top,'Close',()=>showBar(s,false),'a-btn','x').ariaLabel='Close the filters';
 if(at?.note)el(bar,'p',at.note,'a-hint');
 if(r.panel==='place')typed(bar,s,'City, area, PIN code or landmark','Search here',t=>place(s,{text:t}));
 const row=el(bar,'div','','r-row'),km=el(row,'div','','r-km');km.setAttribute('role','group');km.ariaLabel='Search radius in kilometres';
 const own=!v.radii.includes(v.radius);[...v.radii,...(own?[v.radius]:[])].forEach(n=>{const b=btn(km,n+' km',()=>radius(s,n),'r-chip');b.setAttribute('aria-pressed',String(n===v.radius))});btn(km,'Other',()=>panel(s,'km'),'r-chip');
 if(r.panel==='km')typed(bar,s,'Radius in km, 1 to 500','Set radius',t=>{const n=Number(t);if(!(n>=1&&n<=500))return toast('Enter a number from 1 to 500.');r.panel='';radius(s,n)});
 const more=el(bar,'div','','r-row');pick(more,'Medical Focus',v.focuses,v.focus,x=>set(s,{focus:x}));
 btn(more,v.reference?'Similar to '+v.reference.name:'Reference doctor (optional)',()=>panel(s,'reference'),'a-btn','doctor').title=v.reference?.about||'';
 if(v.reference)btn(more,'Remove',()=>change(s,'reference',{clear:true}),'a-btn','x').ariaLabel='Remove the reference doctor';
 btn(more,'Find Doctors',()=>{if(busy(s))return;$('q').value.trim()?$('form').onsubmit({preventDefault(){}}):send(s,'Find doctors')},'a-btn a-main r-find','search');
 if(r.panel==='reference')askReference(bar,s)
}
function panel(s,name){const r=s.radar;r.bar=true;r.panel=r.panel===name?'':name;r.drawn=null;drawBar(s);$('radar-bar').all?.(c=>c.tag==='input')[0]?.focus()}
function typed(box,s,label,action,run){const f=el(box,'form','','r-form'),i=el(f,'input');i.placeholder=i.ariaLabel=label;i.maxLength=120;i.autocomplete='off';const b=el(f,'button',action,'a-btn a-main');b.type='submit';f.onsubmit=e=>{e.preventDefault();if(i.value.trim())run(i.value.trim())};i.focus()}
function askReference(box,s){
 const f=el(box,'form','','r-form r-ref'),t=el(f,'textarea');t.rows=2;t.maxLength=8000;t.placeholder=t.ariaLabel='Full name with hospital and city, a link to a profile, or a pasted biography or CV';
 const b=el(f,'button','Use this doctor','a-btn a-main');b.type='submit';
 const file=el(f,'input');file.type='file';file.hidden=true;file.accept='.pdf,.docx,.txt,image/png,image/jpeg,image/webp';file.ariaLabel='CV or screenshot of the reference doctor';btn(f,'Upload CV, PDF or screenshot',()=>file.click(),'a-btn','file');
 file.onchange=async()=>{const x=file.files[0];if(!x||busy(s))return;if(x.size>8e6)return toast('Choose a file of up to 8 MB.');const data=await new Promise((ok,no)=>{const q=new FileReader();q.onload=()=>ok(String(q.result).split(',')[1]);q.onerror=()=>no(q.error);q.readAsDataURL(x)}).catch(()=>null);if(!data)return toast('This file could not be read.');s.radar.panel='';run(s,'Use this reference: '+x.name,'reference',{file:{name:x.name,data}})};
 f.onsubmit=e=>{e.preventDefault();const text=t.value.trim();if(!text||busy(s))return;s.radar.panel='';run(s,'Use this reference: '+(text.length>90?text.slice(0,89)+'…':text),'reference',{text})};
 el(f,'small','The file itself is not saved. Facts about this doctor stay with this chat. Do not upload patient records.','a-hint')
}
// A change without a question: the list on the page is drawn again.
async function change(s,action,body,quiet=false){
 if(busy(s))return false;
 try{await begin(s);const r=await call(s,action,body);s.radar.view=r.view;s.radar.drawn=null;
 // A new place, focus or reference is for the next search. The list that is already in the chat stays as it was.
 if(s.view.length){if(action==='locate'||action==='reference'||body.focus)s.radar.loose=true;refresh(s);save(s)}
 if(r.answer&&!quiet)toast(r.answer.replace(/\*\*/g,''));if(s===current)keepPlace(draw);return true}
 catch(err){closed(s,err);toast(sayError(err));return false}
}
function keepPlace(run){const at=$('scroll').scrollTop;run();$('scroll').scrollTop=at}
const set=(s,body)=>change(s,'set',body);
async function radius(s,n){
 s.radar.panel='';
 // A wider circle needs a search of the new area. A smaller one only hides doctors.
 const v=s.radar.view;if(s.view.length&&!s.radar.loose&&v.start&&n>v.radius&&(v.inside.length||v.unsure.length||v.counts.outside))return send(s,'Change the radius to '+n+' km');
 return set(s,{radius:n})
}
async function place(s,body){s.radar.panel='';return change(s,'locate',body)}
// The browser asks for permission. Only a click or "near me" leads here, and the position is read once.
const position=()=>new Promise(done=>navigator.geolocation?navigator.geolocation.getCurrentPosition(p=>done({at:{lat:p.coords.latitude,lon:p.coords.longitude,accuracy:p.coords.accuracy}}),e=>done({why:e?.code===1?'Location is blocked for this page. Allow it in the browser, or type a place.':'Your device could not find its position. Type a place instead.'}),{enableHighAccuracy:true,timeout:15000,maximumAge:0}):done({why:'This browser has no location service. Type a place instead.'}));
async function gps(s){if(busy(s))return;toast('Detecting your location…');const p=await position();if(!p.at){panel(s,'place');return toast(p.why)}if(await place(s,{at:p.at}))toast('Your location is set.')}

// ---------- sending ----------
function send(s,text,extra={}){const again=s.radar.again;s.radar.again=null;if(again&&again.text===text)return run(s,text,again.action,again.body);return run(s,text,'say',{text,...extra})}
async function run(s,text,action,body){
 if(busy(s))return;if(!ready)return notReady();
 const message={role:'user',text,action:'agent'},job={control:new AbortController(),began:Date.now(),agent:true,radar:true,step:'',message};
 wake(s);s.view.push(message);s.updated=Date.now();autoTitle(s,text);showBar(s,false);pending.set(s.id,job);save(s);if(s===current){draw();toEnd()}else drawList();
 const here=()=>pending.get(s.id)===job,signal=job.control.signal;
 try{
 await begin(s);const ask_=more=>call(s,action,{known:s.known,...body,...more},signal);let r=await ask_(),asked=false;
 // Understanding a message can take a moment, so the position or the normal chat may be wanted only after the first wait.
 for(;;){
 if(!here()){if(r.running)post('stop',{session:s.radar.session}).catch(()=>{});return}
 if(r.do==='locate'&&!asked){
 asked=true;job.state=null;job.step='Detecting your location';job.show?.();const p=await position();if(!here())return;
 if(p.at)await call(s,'locate',{at:p.at},signal);else toast(p.why);
 job.step='';r=await ask_({located:true});continue
 }
 s.radar.view=r.view;
 if(r.do==='chat'){
 // A sales question, or a presentation and email. The normal chat does this, with the checked facts of these doctors.
 s.view.pop();pending.delete(s.id);s.profile=r.profile||'';if(r.known)s.known=r.known;
 return ask(s,text,r.action,r.doctor?{doctor:r.doctor}:{})
 }
 if(!r.running)break;
 job.run=message.run=s.radar.session;save(s);r=await watch(s,job);if(!r)return
 }
 finish(s,r,job)
 }catch(err){if(!here())return;closed(s,err);delete message.run;message.error=sayError(err);s.radar.again={text,action,body};if(err.login){openAuth(false);authError(err.message)}settle(s)}
}
// Without a copy in the chat, the next request starts a new session. The lists in the chat stay.
function closed(s,err){if(err.status===410){s.radar.session=null;s.radar.view=null;s.radar.drawn=null;if(s===current)drawTop()}}
async function watch(s,job){
 let misses=0;job.control.signal.addEventListener?.('abort',()=>post('stop',{session:job.run}).catch(()=>{}));
 for(;;){
 if(s===current)job.show?.();
 await new Promise(r=>setTimeout(r,WAIT));if(pending.get(s.id)!==job)return null;
 try{
 const d=await post('state',{session:job.run,version:s.radar.view?.version},job.control.signal);misses=0;if(pending.get(s.id)!==job)return null;
 if(d.same){job.state=d.job;continue}
 s.radar.view=d.view;job.state=d.view.job;if(s===current)drawBar(s);if(!d.running)return d
 }catch(err){if(!(err instanceof TypeError||err.status>=500)||++misses>8){post('stop',{session:job.run}).catch(()=>{});throw err}}
 }
}
// A copy of the list for the saved chat, so every answer keeps its own list. Distances from the rep's own position are rounded.
function slim(v){
 const gps=v.start?.kind==='gps',near=d=>d&&(({at,...d})=>gps?{...d,km:d.km&&Math.max(1,Math.round(d.km)),to:d.to&&Math.round(d.to)}:d)(d);
 return ({phone,...x})=>({...x,distance:near(x.distance)})
}
function keep(v){
 const row=slim(v);
 return JSON.parse(JSON.stringify({start:v.start&&{label:v.start.label},radius:v.radius,nearest:v.nearest,inside:v.inside.map(row),unsure:v.unsure.map(row)}))
}
const newest=s=>s.view.findLast(m=>m.d?.agent?.list)?.d.agent,ROOM=8e5;
// The newest list follows the filters and the research. The ones before it stay as they were.
function refresh(s){
 const a=newest(s),v=s.radar.view;if(a&&v&&!s.radar.loose)a.view=keep(v);
 // A very long chat keeps the whole newest list, and the first ten doctors of older ones.
 const lists=s.view.filter(m=>m.d?.agent?.view).map(m=>m.d.agent),size=()=>JSON.stringify(lists.map(x=>x.view)).length;
 for(const x of lists){if(x===a||size()<=ROOM)break;x.view.inside.splice(10);x.view.unsure.splice(0)}
}
function finish(s,r,job){
 const m=s.view.at(-1);delete m.run;s.radar.again=null;
 if(r.list){s.radar.loose=false;m.used=used(r.view)}else if(job.run&&r.view.job?.kind==='find')s.radar.loose=true;
 const ids=(r.view.job?.kind==='deep'&&r.view.job.ids)||[];ids.forEach(id=>s.radar.profiles.delete(id));s.radar.view=r.view;s.radar.drawn=null;
 s.view.push({role:'bot',d:{answer:r.answer||'Done.',sources:[],suggestions:r.suggestions||[],...(r.refused?{refused:true}:{}),agent:{radar:true,blocks:(r.blocks||[]).map(b=>b.rows?{...b,rows:b.rows.map(slim(r.view))}:b),list:!!r.list}}});refresh(s);settle(s)
}
function settle(s){pending.delete(s.id);s.updated=Date.now();save(s);if(s!==current){unread.add(s.id);return drawList()}draw();const f=$('feed').children;f[f.length-2]?.scrollIntoView({block:'start'});nearEnd()}
hooks.send=(s,text,extra)=>s.radar?send(s,text,extra):before.send?.(s,text,extra);
hooks.stop=s=>{if(!s.radar)return before.stop(s);const job=pending.get(s.id);if(job.stopping)return;job.stopping=true;job.show?.();post('stop',{session:job.run}).catch(()=>{job.stopping=false;toast('Could not stop. Try again.')})};
// An old chat gets its doctors back, and a search that is still running on the server is picked up again.
hooks.open=async s=>{
 if(!wake(s))return before.open(s);
 const m=s.view.at(-1),waits=m?.role==='user'&&m.run;if(!s.radar.session||pending.has(s.id)||!ready||s.radar.view&&!waits)return;
 const job=waits&&{control:new AbortController(),began:Date.now(),agent:true,radar:true,step:'Opening the search again',message:m,run:m.run};if(job){pending.set(s.id,job);if(s===current)draw()}
 try{
 let r=await call(s,'state',{});if(job&&pending.get(s.id)!==job)return;s.radar.view=r.view;s.radar.drawn=null;
 if(!job){if(s===current)keepPlace(draw);return}
 if(r.running)r=await watch(s,job);if(!r)return;
 if(!r.answer)throw Error('This search was interrupted. Try again.');finish(s,r,job)
 }catch(err){if(job){if(pending.get(s.id)!==job)return;closed(s,err);delete m.run;m.error=sayError(err);settle(s)}else closed(s,err)}
};

// ---------- progress ----------
hooks.waiting=(feed,job)=>{
 if(!job.radar)return before.waiting(feed,job);
 const s=current,box=el(feed,'article','','bot a-work');box.setAttribute('role','status');
 const more=el(box,'details','','a-progress');more.open=!!job.open;more.ontoggle=()=>job.open=more.open;
 const top=el(more,'summary','','waiting'),dots=el(top,'span','','dots');for(let i=0;i<3;i++)el(dots,'i');
 const label=el(top,'span'),clock=el(top,'span','','clock');clock.ariaHidden='true';job.tick=()=>clock.textContent=Math.round((Date.now()-job.began)/1000)+'s';job.tick();
 const steps=el(more,'ol','','a-steps'),facts=el(more,'p','','a-hint'),log=el(more,'ul','','a-log'),early=el(box,'div','','a-block');log.ariaHidden='true';early.ariaLive='off';let drawn='';
 job.show=()=>{
 const j=job.state,v=s.radar.view;label.textContent=job.stopping?'Stopping and keeping what was found…':j?j.now+'…':job.step?job.step+'…':'Understanding your request…';
 steps.replaceChildren();log.replaceChildren();steps.hidden=facts.hidden=log.hidden=!j;if(!j)return;
 j.steps.forEach((t,i)=>el(steps,'li',t,i<j.at?'done':i===j.at?'now':''));
 facts.textContent=[plural(v.inside.length,'doctor')+' inside the radius',v.unsure.length?v.unsure.length+' with an unverified distance':'',plural(v.stats.pages,'page')+' read'].filter(Boolean).join(' · ');
 j.log.forEach(t=>el(log,'li',t));
 if(j.kind!=='find')return;
 const now=used(v),line=JSON.stringify(now);if(v.start&&job.box&&line!==job.line){job.line=line;job.message.used=now;showUsed(job.box,now)}
 const mark=JSON.stringify(v.inside.map(x=>[x.id,x.name,x.hospital]));if(mark===drawn)return;drawn=mark;early.replaceChildren();
 if(v.inside.length){el(early,'p','Found so far. The list may still change.','a-hint');const u=el(early,'ol','','r-early');v.inside.slice(0,8).forEach(x=>{const l=el(u,'li');el(l,'strong',x.name);el(l,'span',' '+[x.specialties[0],x.hospital,far(x)].filter(Boolean).join(' · '),'a-hint')});if(v.inside.length>8)el(early,'p','and '+(v.inside.length-8)+' more','a-hint')}
 };
 job.show()
};

// ---------- the list ----------
function far(x){const d=x.distance;if(!d)return '';const km=d.km===null?'':d.to?d.km+' to '+d.to+' km':d.km+' km';return d.status==='verified'?km:d.status==='branch'&&km?km+', branch to confirm':'distance not verified'}
hooks.reply=(box,d)=>{
 if(!d.agent?.radar)return before.reply(box,d);
 const s=current;if(!wake(s))return;
 for(const b of d.agent.blocks||[])BLOCK[typeof b==='string'?b:b.kind]?.(el(box,'div','','a-block'),s,b);
 // Every answer keeps its own list. The newest one can also be sorted and filtered.
 const live=newest(s)===d.agent&&s.radar.view&&!s.radar.loose&&!pending.has(s.id),v=live?s.radar.view:d.agent.view;
 if(d.agent.list&&v)(live?list:still)(el(box,'section','','a-block r-list'),s,v,d)
};
// A list from earlier in the chat: the same cards, without the controls that would change it.
function still(box,s,v,d){const at='m'+s.view.findIndex(m=>m.d===d)+'-';rows(box,s,v,at)}
function list(box,s,v){
 const r=s.radar;
 if(v.wants.length){const w=el(box,'div','','r-wants');el(w,'span','Looking for','a-hint');v.wants.forEach(q=>btn(w,q.text+(q.must?'':' (if possible)'),()=>set(s,{drop:q.id}),q.must?'r-chip r-filter':'r-chip','x').ariaLabel='Remove this requirement: '+q.text)}
 const head=el(box,'div','','r-head');pick(head,'Sort by',Object.entries(v.sorts),v.sort,x=>set(s,{sort:x}));
 const see=el(head,'div','','r-see');[['List',false],['Map',true]].forEach(([t,on])=>btn(see,t,()=>{r.map=on;keepPlace(draw)},'r-chip').setAttribute('aria-pressed',String(r.map===on)));
 v.chips.forEach(c=>btn(head,c.text,()=>set(s,{clear:c.key}),'r-chip r-filter','x').ariaLabel='Remove filter: '+c.text);
 const chosen=[...r.chosen].filter(id=>[...v.inside,...v.unsure].some(x=>x.id===id));if(chosen.length>1)btn(head,'Compare '+chosen.length,()=>send(s,'Compare the chosen doctors',{ids:chosen}),'a-btn a-main');
 if(!v.searched&&v.start)btn(box,'Search '+v.radius+' km around '+v.start.label,()=>send(s,'Find more doctors'),'a-btn a-main','search');
 if(r.map)map(box,v);
 rows(box,s,v,'')
}
function rows(box,s,v,at){
 if(v.inside.length)cards(box,s,v.inside,1,at);else el(box,'p',v.nearest?'No doctor with a verified place of work is inside this radius. The nearest one that I found is about '+v.nearest.km+' km away. Choose a wider radius to include it.':'No doctor with a verified place of work is inside this radius.','a-hint');
 if(v.unsure.length)fold(box,'Distance not verified · '+v.unsure.length,d=>{el(d,'p','A page names these doctors, but the exact place of work is not confirmed. Call the hospital before you plan a visit.','a-hint');cards(d,s,v.unsure,v.inside.length+1,at)},!v.inside.length);
 const o=el(box,'p','Distances are straight lines, not travel distances. Map data ','a-hint');link(o,{url:'https://www.openstreetmap.org/copyright'},'© OpenStreetMap contributors')
}
function fold(box,title,make,open=false,cl='a-fold'){const d=el(box,'details','',cl);d.open=open;el(d,'summary',title);make(d);return d}
function cards(box,s,rows,from,at=''){
 const wrap=el(box,'ol','','r-cards');let shown=s.radar.all&&!at?rows.length:Math.min(10,rows.length);for(let i=0;i<shown;i++)card(wrap,s,rows[i],from+i,at);
 if(shown<rows.length){const b=btn(box,'Show all '+rows.length,()=>{if(!at)s.radar.all=true;for(let i=shown;i<rows.length;i++)card(wrap,s,rows[i],from+i,at);b.hidden=true})}
}
const SCORE={requirement:'Requirement match',similarity:'Reference similarity',combined:'Combined match',default:'Target profile match'},scoreName=m=>SCORE[m.kind];
const STATE=[['matched','Matches'],['unmatched','Not met']];
function needs(c,n){for(const [k,t] of STATE)if(n[k].length){const l=el(c,'p','','r-need '+k);el(l,'b',t+': ');el(l,'span',n[k].map(q=>q.text).join(', '))}}
function card(wrap,s,x,number,at=''){
 const r=s.radar,key=at+x.id,c=el(wrap,'li','',x.reviewed?'r-card seen':'r-card');c.id='doctor-'+key;
 const top=el(c,'div','','r-top');if(number)el(top,'span',String(number),'r-num');
 const who=el(top,'div'),name=el(who,'button',x.name,'a-name');name.type='button';
 el(who,'p',[...x.specialties,x.experience?x.experience+' years':''].filter(Boolean).join(' · ')||'Specialty not known','r-spec');
 const m=x.match,score=el(top,'div','','r-score');el(score,'strong',m.points===null?'–':m.points+'%');el(score,'small',scoreName(m));score.title=m.label+(m.provisional?', provisional':'')+'. '+m.coverage+'% of the factors are known.';
 const p=el(c,'p','','r-where');icon(p,'pin');el(p,'span',[x.hospital||'Hospital not confirmed',x.area].filter(Boolean).join(', '));const d=el(p,'span',far(x)||'distance not verified',x.distance?.status==='verified'?'a-badge medium':'a-badge check-first');d.title=[x.distance?.note,x.distance?.source&&'Source: '+x.distance.source].filter(Boolean).join(' ');
 if(x.distance?.status==='branch'&&x.distance.note)el(c,'p',x.distance.note,'a-hint');
 if(x.more_places)el(c,'p','Also works at '+plural(x.more_places,'other place')+'. Open the profile to see '+(x.more_places>1?'them':'it')+'.','a-hint');
 needs(c,x.needs);
 if(x.why.length){const u=el(c,'ul','','r-why');x.why.forEach(w=>el(u,'li',w))}
 x.check.forEach(t=>el(c,'p',t,'a-warn'));
 if(x.scores){const w=el(c,'div','','r-pots');for(const [k,t] of [['purchase','Purchase potential'],['partnership','Partnership potential']]){const q=x.scores[k],b=el(w,'div','','r-pot');b.title=q.label+', confidence '+q.confidence+'. '+(q.estimate?'Estimated from the pages that the search read. Research the doctor to check it.':'Checked in the deep research.')+' It is not a chance of a sale.';
 el(b,'span',t);if(q.points===null)el(b,'em','not enough evidence');else{const m=el(b,'meter');m.min=0;m.max=100;m.value=q.points;m.ariaLabel=t;el(b,'strong',q.points+' of 100')}if(q.estimate)el(b,'small','estimate')}}
 const facts=el(c,'p','','r-facts');el(facts,'span','Evidence: '+x.confidence,'a-badge');if(x.medical.state!=='verified')el(facts,'span',x.medical.state==='researcher'?'Medical researcher':'Medical identity to confirm','a-badge check-first').title=x.medical.text;if(x.saved)el(facts,'span','Saved','a-badge medium');if(x.reviewed)el(facts,'span','Reviewed','a-badge');
 x.sources.forEach((q,i)=>link(facts,q,host(q.url)+(q.opened===false?' (search result)':''),'a-src').title=q.opened===false?'The page itself was not opened':q.kind);
 const a=el(c,'div','','a-row');btn(a,x.analysed?'Open research':'Research Doctor',()=>x.analysed?show(true):research(s,x),'a-btn a-main','search');if(x.directions)link(a,{url:x.directions},'Get Directions','a-btn');btn(a,'Find Similar',()=>send(s,'Find doctors like '+x.name,{ids:[x.id]}),'a-btn','doctor');
 if(!at){const l=el(a,'label','','r-check'),k=el(l,'input');k.type='checkbox';k.checked=r.chosen.has(x.id);k.onchange=()=>{k.checked?r.chosen.add(x.id):r.chosen.delete(x.id);keepPlace(draw)};el(l,'span','Compare')}
 const body=el(c,'div','','r-open');body.hidden=true;name.setAttribute('aria-expanded','false');
 function show(want){body.hidden=!want;name.setAttribute('aria-expanded',String(want));want?r.open.add(key):r.open.delete(key);if(want&&!body.children.length)profile(body,s,x.id)}
 name.onclick=()=>show(body.hidden);if(r.open.has(key))show(true);return c
}
const research=(s,x)=>run(s,'Research '+x.name,'research',{ids:[x.id]});
const SIDES=['north','north-east','east','south-east','south','south-west','west','north-west'],toward=at=>Math.hypot(at.x,at.y)<.05?'':SIDES[Math.round(Math.atan2(at.x,at.y)/Math.PI*4+8)%8];
// A plain drawing in kilometres: the rep is in the middle, and doctors at one hospital share a dot. The names stand beside the circle, on the side where the doctors are.
// A dot or a name opens the place on Google Maps in a new tab. Only the hospital is in that link, never where the rep is.
function map(box,v){
 const NS='http://www.w3.org/2000/svg',put=(p,tag,a,t)=>{const n=document.createElementNS(NS,tag);for(const k in a)n.setAttribute(k,String(a[k]));if(t!==undefined)n.textContent=t;p.append(n);return n};
 const spots=new Map(),off=[];v.inside.forEach(x=>{const at=x.distance?.at;if(!at)return off.push(x);const key=at.x.toFixed(1)+' '+at.y.toFixed(1);if(!spots.has(key))spots.set(key,{at,name:x.hospital,km:x.distance.km,url:x.map,people:[]});spots.get(key).people.push(x)});
 const R=150,LINE=14,MOST=6,k=R/v.radius,all=[...spots.values()].sort((a,b)=>a.km-b.km);
 all.forEach((q,i)=>{q.n=i+1;q.x=q.at.x*k;q.y=-q.at.y*k;q.names=q.people.slice(0,MOST).map(x=>x.name);if(q.people.length>MOST)q.names.push('and '+(q.people.length-MOST)+' more');q.h=q.names.length*LINE+4});
 // Each side is a column from north to south. A label moves down only when it would cover the one above it.
 const sides=[all.filter(q=>q.x<0),all.filter(q=>q.x>=0)].map(s=>s.sort((a,b)=>a.y-b.y)),H=Math.max(172,...sides.map(s=>s.reduce((n,q)=>n+q.h,0)/2+6));
 for(const s of sides){let low=-H+4;for(const q of s){q.top=Math.max(low,q.y-q.h/2);low=q.top+q.h}let high=H-4;for(const q of [...s].reverse()){q.top=Math.min(q.top,high-q.h);high=q.top}}
 const wrap=el(box,'figure','','r-map'),svg=put(el(wrap,'div','','r-draw'),'svg',{viewBox:`-330 ${-H} 660 ${2*H}`,role:'group','aria-label':'Doctors around '+(v.start?.label||'the start')});
 [1,2/3,1/3].forEach(f=>{put(svg,'circle',{r:R*f,class:'r-ring'});put(svg,'text',{x:3,y:-R*f+11,class:'r-tick'},+(v.radius*f).toFixed(1)+' km')});
 [['N',0,-R-7],['S',0,R+15],['W',-R-9,4],['E',R+9,4]].forEach(([t,x,y])=>put(svg,'text',{x,y,class:'r-north','text-anchor':'middle'},t));put(put(svg,'circle',{r:4,class:'r-me'}),'title',{},'You: '+(v.start?.label||'the start'));
 const legend=el(wrap,'ol','','r-legend');
 for(const q of all){
 const side=q.x<0?-1:1,mid=q.top+q.h/2,open=/^https:/.test(q.url||'')?put(svg,'a',{href:q.url,target:'_blank',rel:'noopener noreferrer','aria-label':'Open '+(q.name||'this place')+' on Google Maps: '+q.names.join(', ')}):svg;
 const g=put(open,'g',{class:'r-dot'});put(g,'title',{},(q.name||'Place of work')+', '+q.km+' km '+toward(q.at)+'. Click to open it on Google Maps.');
 put(g,'path',{d:`M${q.x} ${q.y}L${side*(R+18)} ${mid}H${side*(R+24)}`,class:'r-lead'});put(g,'circle',{cx:q.x,cy:q.y,r:8});put(g,'text',{x:q.x,y:q.y+3.5,'text-anchor':'middle',class:'r-no'},q.n);
 q.names.forEach((t,i)=>put(g,'text',{x:side*(R+28),y:q.top+LINE*(i+1)-2,'text-anchor':side<0?'end':'start',class:'r-who'},t.length>27?t.slice(0,26)+'…':t));
 const l=el(legend,'li');if(open!==svg)link(l,{url:q.url},q.name||'Open the place','r-spot').title='Open on Google Maps';else el(l,'strong',q.name);el(l,'span',' '+q.km+' km '+toward(q.at)+' · ','a-hint');q.people.forEach((x,i)=>{if(i)l.append(', ');btn(l,x.name,()=>{$('doctor-'+x.id)?.scrollIntoView({block:'center',behavior:'smooth'})},'r-link').title='Go to the card'})
 }
 if(!all.length)el(wrap,'p','There is no verified position to show yet.','a-hint');
 if(off.length){const p=el(wrap,'p','Not on the map, because the exact building is not confirmed: ','a-hint');off.forEach((x,i)=>{if(i)p.append(', ');x.map?link(p,{url:x.map},x.name):p.append(x.name)})}
}

// ---------- one doctor ----------
async function profile(box,s,id){
 const r=s.radar,p=el(box,'p','Loading…','a-hint');
 try{if(!r.profiles.has(id))r.profiles.set(id,(await call(s,'doctor',{id})).doctor);p.remove();box.replaceChildren();detail(box,s,r.profiles.get(id))}catch(err){closed(s,err);p.textContent=sayError(err)}
}
const cites=(p,list)=>list.forEach((q,i)=>{const a=link(p,q,String(i+1),'cite');a.title=(q.hospital?'About the hospital: ':'')+(q.quote||'');a.ariaLabel='Source: '+host(q.url)});
function claims(box,title,rows){if(!rows?.length)return;el(box,'h4',title);const u=el(box,'ul');rows.forEach(c=>{const l=el(u,'li',c.text+' ');if(c.weak)el(l,'span','To confirm','a-badge check-first').title='Seen only in a search result. The page itself was not opened.';cites(l,c.sources)})}
function items(box,title,rows){if(!rows?.length)return;if(title)el(box,'h4',title);const u=el(box,'ul');rows.forEach(t=>el(u,'li',t))}
function line(box,k,v){if(v===null||v===undefined||v===''||Array.isArray(v)&&!v.length)return;const r=el(box,'div','','a-line');el(r,'span',k);return el(r,'span',Array.isArray(v)?v.join(', '):String(v))}
function scoreOf(box,title,q){
 const top=el(box,'div','','r-big');el(top,'strong',q.points===null?'–':q.points+' of 100');const t=el(top,'div');el(t,'b',title+': '+q.label+(q.provisional?' (provisional)':''));el(t,'small','Confidence '+q.confidence+' · '+q.coverage+'% of the factors are known'+(q.points===null?'':' · could be '+q.low+' to '+q.high+' once the rest is clear'),'a-hint');
 for(const f of q.factors){const r=el(box,'div','','factor');el(r,'span',f.label+(f.must?' (must-have)':''));if(f.points===null)el(r,'em','Unknown');else{const m=el(r,'meter');m.min=0;m.max=f.weight;m.value=f.points;m.ariaLabel=f.label+' '+f.points+' of '+f.weight}const w=el(r,'small',f.reason+' ');cites(w,f.sources.map(url=>({url})))}
}
// The app picks the products. The rep never has to choose one.
function products(b,x){
 if(!x.dkai.length)return void el(b,'p','No DKAI product clearly fits this doctor yet.','a-hint');
 el(b,'p','How well each product suits the work of this doctor, from public facts.','a-hint');
 x.dkai.forEach((q,i)=>{if(!i)scoreOf(b,'Best fit: '+q.name,q);else{const v=line(b,q.name,q.points===null?'Not enough evidence':q.points+' of 100');if(v&&q.note)el(v,'small',q.note)}});if(x.dkai[0].note)el(b,'p',x.dkai[0].note,'a-warn')
}
function detail(box,s,x){
 const d=x.deep,say=(text,extra={})=>()=>send(s,text,{ids:[x.id],...extra}),a=el(box,'div','','a-row');
 btn(a,d?'Research Further':'Research Doctor',()=>run(s,(d?'Research further: ':'Research ')+x.name,'research',{ids:[x.id]}),'a-btn a-main','search');
 btn(a,'Ask Sales Copilot',()=>{$('q').value='About '+x.name+': ';fit();$('q').focus()},'a-btn','talk');btn(a,'PPT and PDF',say(Pitch.words(x.name,false)),'a-btn','file');btn(a,'Draft Email',say(Pitch.words(x.name,true)),'a-btn','talk');btn(a,'Prepare Meeting',say('Prepare a meeting plan for '+x.name),'a-btn','visit');btn(a,'Find Similar',say('Find doctors like '+x.name),'a-btn','doctor');
 if(x.directions)link(a,{url:x.directions},'Get Directions','a-btn');if(x.contacts.some(c=>!c.doubt))btn(a,'Copy Business Contact',()=>copy([x.name,x.hospital,...x.contacts.filter(c=>!c.doubt).map(c=>c.label+': '+c.show)].filter(Boolean).join('\n')),'a-btn','copy');
 for(const [key,on,off] of [['saved','Save','Saved'],['reviewed','Mark as Reviewed','Reviewed']]){const b=btn(a,x[key]?off:on,async()=>{x[key]=!x[key];if(!await change(s,'mark',{ids:[x.id],key,on:x[key]}))x[key]=!x[key]},'a-btn',x[key]?'check':'');b.setAttribute('aria-pressed',String(!!x[key]))}
 const part=(title,make,open=false)=>fold(box,title,make,open,'a-fold r-part');
 part('About',b=>{if(d?.about){const p=el(b,'p',d.about+' ');cites(p,d.about_sources)}line(b,'Specialty',x.specialties);line(b,'Medical identity',x.medical.text);line(b,'Position',x.designation);line(b,'Qualifications',x.qualifications);line(b,'Expertise',x.expertise);line(b,'Experience',x.experience?x.experience+' years':x.experience_note);
 x.places.forEach((y,i)=>{const v=line(b,i?'Also works at':'Place of work',[y.name||'Hospital not confirmed',y.address||y.locality,y.city,y.pin].filter(Boolean).join(', '));if(v&&y.status)el(v,'small',far({distance:y})+(y.source?'. Position from: '+y.source:'')+(y.note?'. '+y.note:''))});line(b,'Worked before at',x.former);
 x.contacts.forEach(c=>{const v=line(b,c.label,' ');v.textContent='';c.type==='website'||c.type==='booking'?link(v,{url:c.value},host(c.value)):el(v,'span',c.show);if(c.doubt)el(v,'small','Conflicting. Check before use.');link(v,{url:c.source},' Source','a-src')});if(!x.contacts.length)el(b,'p','No business contact was found on a source page.','a-hint')},true);
 part('Why recommended',b=>{needs(b,x.needs);items(b,'',x.why);scoreOf(b,scoreName(x.match)+(x.reference?' with '+x.reference:''),x.factors);if(x.factors.not_compared?.length)el(b,'p','Not known for the reference, so not compared: '+x.factors.not_compared.join(', ')+'.','a-hint')},!d);
 const P=x.potential,worth=(k,t)=>t+': '+(P[k].points===null?'not enough evidence':P[k].points+' of 100')+(P[k].estimate?' (estimate)':''),NOTE='What public evidence supports. It is not a chance of a sale.',GUESS=' Estimated from the pages that the search read.';
 if(!d){for(const [k,t] of [['purchase','Purchase potential'],['partnership','Partnership potential']])part(worth(k,t),b=>{el(b,'p',NOTE+GUESS,'a-hint');scoreOf(b,t,P[k])},true);if(x.signals.length)part('Activity found so far',b=>{const u=el(b,'ul');x.signals.forEach(q=>{const l=el(u,'li',ACTIVITY[q.kind]+': '+q.text+' ');cites(l,[q])})},true);part('DKAI products that may fit',b=>products(b,x));el(box,'p','Both potentials are estimates from the pages that the search read. Research this doctor to check them, and to get the sales strategy and the questions. That takes a few minutes.','a-hint')}
 else{
 const B=d.background,S=d.strategy;
 part('Professional background',b=>{claims(b,'Summary',B.summary);claims(b,'Clinical interests',B.clinical_interests);claims(b,'Leadership',B.leadership);claims(b,'Memberships',B.memberships);claims(b,'International experience',B.international);claims(b,'Conferences',B.conferences)});
 part('Research and innovation',b=>{claims(b,'Publications',B.publications);claims(b,'Clinical trials',B.clinical_trials);claims(b,'AI research',d.technology.ai_research);claims(b,'Digital projects',d.technology.digital_initiatives);claims(b,'Technology in use',d.technology.existing_technology);if(d.papers.length){el(b,'h4','Recent papers');const u=el(b,'ul');d.papers.forEach(w=>{const l=el(u,'li');link(l,{url:w.url},w.title);l.append([w.venue&&', '+w.venue,w.year&&', '+w.year].filter(Boolean).join(''))})}d.trials.forEach(t=>{const p=el(b,'p');link(p,{url:t.url},t.title);p.append(' ('+t.status+')')});if(!b.children.length||b.children.length===1)el(b,'p','No research was found that is certainly by this doctor.','a-hint')});
 part('Professional network',b=>{el(b,'p',d.network.summary);claims(b,'Collaborations',d.network.collaborations);if(d.network.team.length){el(b,'h4','Writes papers with');const u=el(b,'ul');d.network.team.forEach(t=>{const l=el(u,'li',t.name+(t.place?', '+t.place:'')+': '+plural(t.papers,'paper')+' ');link(l,{url:t.url},'Source','a-src')});el(b,'p','Writing a paper together does not mean that they will introduce you.','a-hint')}});
 part('DKAI match',b=>{products(b,x);el(b,'h4','For this doctor: '+d.match.product);el(b,'p',d.match.why);items(b,'How it could help',d.match.helps);items(b,'Open points',d.match.gaps);if(!d.match.listed){const p=el(b,'p','Official product that is available: ','a-hint');link(p,{url:d.match.official.url},d.match.official.name)}});
 part(worth('purchase','Purchase potential'),b=>{el(b,'p',NOTE+(P.purchase.estimate?GUESS:''),'a-hint');scoreOf(b,'Purchase potential',P.purchase)},true);
 part(worth('partnership','Partnership potential'),b=>{scoreOf(b,'Partnership potential',P.partnership);if(d.types.length){el(b,'h4','Possible ways to work together');const u=el(b,'ul');d.types.forEach(t=>{const l=el(u,'li');el(l,'strong',t.type);l.append(': '+t.why+' ');cites(l,t.sources.map(url=>({url})))})}},true);
 part('Sales strategy',b=>{line(b,'Approach as',S.approach_as);line(b,'Why this doctor',S.why);line(b,'Why now',S.why_now);line(b,'How',S.approach);if(d.inferences.length){items(b,'Possible, but not confirmed',d.inferences)}},true);
 part('What to say',b=>{el(b,'h4','To start the conversation');el(b,'p',S.starter);el(b,'h4','Short pitch');el(b,'p',S.pitch);btn(b,'Copy',()=>copy(S.starter+'\n\n'+S.pitch),'a-btn','copy')});
 part('Questions to ask',b=>items(b,'',S.questions));
 part('Objections',b=>d.objections.forEach(o=>{el(b,'h4',o.label);el(b,'p',o.reply)}));
 part('Next action',b=>{el(b,'p',S.next);items(b,'Confirm first',d.confirm)},true)
 }
 part('Sources and verification',b=>{
 el(b,'p','Evidence confidence: '+x.confidence+'.'+(d?' Analysis by '+d.by+'.':''));items(b,'Not known',d?d.unknowns:x.missing);if(d?.missing?.length){items(b,'Not found on public pages',d.missing);el(b,'p','Some information could not be verified. You can provide additional details or upload a profile screenshot.','a-warn')}items(b,'Sources disagree',x.conflicts.map(c=>c.field+': '+c.values.join(' or ')+'. '+c.why));items(b,'Possible doubles',x.similar.map(q=>q.name+', '+(q.place||'place not known')+'. '+q.why));items(b,'Notes',[...x.notes,...(d?d.notes:[])]);
 el(b,'h4','Facts');x.facts.forEach(f=>{const v=line(b,f.field.replace(/_/g,' '),f.value);if(!v)return;el(v,'small',f.state+' ');f.sources.slice(0,3).forEach(url=>link(v,{url},'Source ','a-src'))});
 if(d){el(b,'h4','Pages used for the analysis');const seen=new Set(),u=el(b,'ul');d.sources.forEach(q=>{if(seen.has(q.url))return;seen.add(q.url);const l=el(u,'li');link(l,q,host(q.url));l.append(', '+q.kind+(q.about==='hospital'?', about the hospital':'')+(q.opened===false?', search result only':''));l.title=q.quote})}
 })
}
const inView=(s,id)=>[s.radar.view,...s.view.map(m=>m.d?.agent?.view).reverse()].flatMap(v=>v?[...v.inside,...v.unsure]:[]).find(x=>x.id===id);
const BLOCK={
 profile(box,s,b){const c=el(box,'section','','a-card'),x=inView(s,b.id);if(x){el(c,'strong',x.name);el(c,'p',[x.specialties.join(', '),x.hospital,far(x)].filter(Boolean).join(' · '),'a-hint')}profile(el(c,'div'),s,b.id)},
 card(box,s,b){const x=inView(s,b.id);if(x)card(el(box,'ol','','r-cards'),s,x,0,'one-')},
 explain(box,s,b){const c=el(box,'section','','a-card'),p=el(c,'p','Loading…','a-hint');call(s,'doctor',{id:b.id}).then(({doctor:x})=>{p.remove();scoreOf(c,scoreName(x.match)+(x.reference?' with '+x.reference:''),x.factors);for(const [k,t] of [['purchase','Purchase potential'],['partnership','Partnership potential']])scoreOf(c,t+(x.potential[k].estimate?' (estimate)':''),x.potential[k]);el(c,'p','An unknown factor counts for a quarter of its points and lowers the confidence. The three scores are never added together.','a-hint')}).catch(err=>p.textContent=sayError(err))},
 compare(box,s,b){
 const t=el(el(box,'div','','tablewrap'),'table'),line=(name,get)=>{const r=el(t,'tr');el(r,'th',name);b.rows.forEach(q=>el(r,'td',get(q)||'Not known'))},score=q=>q?q.points===null?'Not enough evidence':q.points+' of 100, '+q.label.toLowerCase()+', confidence '+q.confidence.toLowerCase()+(q.estimate?', estimate':''):'Not known';
 line('Doctor',q=>q.name);line('Specialty',q=>q.specialties.join(', '));line('Hospital',q=>q.hospital);line('Distance',far);line('Experience',q=>q.experience&&q.experience+' years');line(scoreName(b.rows[0].match),q=>q.match.points===null?'Not enough evidence':q.match.points+'%, '+q.match.coverage+'% known');
 line('Activity found',q=>Object.entries(q.signals).filter(([,n])=>n).map(([k,n])=>ACTIVITY[k]+' ('+n+')').join(', ')||'None on the pages read');line('Evidence',q=>q.confidence);line('Purchase potential',q=>score(q.scores?.purchase));line('Partnership potential',q=>score(q.scores?.partnership));line('Approach as',q=>q.approach||(q.analysed?'Not clear yet':'Not researched yet'))
 },
 choices(box,s){if(!s.radar.view)return;const u=el(box,'div','','a-row');s.radar.view.choices.forEach(c=>btn(u,c.name+(c.about?' · '+c.about:''),()=>run(s,'I mean '+c.name+(c.about?', '+c.about:''),'reference',{choice:c.id}),'a-btn','doctor'));if(!s.radar.view.choices.length)el(box,'p','The reference is set.','a-hint')},
 ask_reference(box,s){askReference(box,s)}
};
async function copy(t){try{await navigator.clipboard.writeText(t);toast('Copied.')}catch{toast('Could not copy. Select the text instead.')}}
drawTop();
return {send}
})();
