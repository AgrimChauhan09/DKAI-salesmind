// Agent Mode: the rep writes what they need, the server does the work, and results appear in the chat.
// Every finished list comes back packed as one text in s.lists. It is saved with the chat, so an old chat can open its list again.
const Agent=(()=>{
const WAIT=1300,EXAMPLES=['Find 20 private cardiologists in Vadodara with 10+ years of experience','Find buyers for our Cardiovascular AI in Surat','Dentists near me who own a clinic','Plan my day with orthopedic surgeons in Pune'];
const blocks=new Map(),loading=new Set(),open=new Set();
const el=(p,tag,t='',cl='')=>node(p,tag,t,cl),plural=(n,w)=>n+' '+w+(n===1?'':'s');
const on=()=>!!current.agent?.on;
function btn(p,t,run,cl='a-btn',pic=''){const b=el(p,'button','',cl);b.type='button';if(pic)icon(b,pic);el(b,'span',t);b.onclick=run;return b}
const post=(action,body,signal)=>Api.post('/leads/'+action,body,signal);
const ROOM=2e6,opening=new Map(),kept=id=>[current,...Store.list()].find(s=>s.lists?.[id]);
function keepList(s,r){
 if(!r.session||!r.saved)return;
 const {[r.session]:old,...rest}=s.lists||{};s.lists={...rest,[r.session]:r.saved};
 // A very long chat keeps its newest lists.
 for(const id of Object.keys(s.lists)){if(id===r.session||Object.values(s.lists).join('').length<=ROOM)break;delete s.lists[id]}
}
// The server forgets a list after a restart or two hours. Then the copy in the chat opens it again, and the request is repeated.
async function reach(id,run){
 try{return await run()}catch(err){
 const s=kept(id);if(err.status!==410||!s)throw err;
 if(!opening.has(id))opening.set(id,post('restore',{session:id,saved:s.lists[id]}).catch(e=>{if(e.status===410)delete s.lists[id];throw e}).finally(()=>opening.delete(id)));
 await opening.get(id);return run()
 }
}

// ---------- the switch in the message box ----------
function toggle(value=!on()){current.agent={...current.agent,on:value};if(current.view.length)save(current);drawTop();$('q').focus()}
$('agent').onclick=()=>toggle();
hooks.top=empty=>{
 const live=on();document.body.classList.toggle('agent-on',live);
 $('agent').setAttribute('aria-pressed',String(live));$('agent').ariaLabel=live?'Agent Mode is on':'Agent Mode is off';
 $('q').placeholder=live?'Describe the doctors or hospitals you want':'Ask DKAI or paste doctor details';
 if(!live||!empty)return;
 $('hero-title').textContent='Whom should I find for you?';
 $('hero-text').textContent='Describe the leads you need. I search public sources, check each one and bring back a list you can use.';
 const box=$('examples');box.replaceChildren();EXAMPLES.forEach(t=>btn(box,t,()=>{if(!pending.has(current.id))send(current,t)},'','search'))
};

// ---------- sending ----------
// The browser asks for permission here, and only after the rep wrote "near me".
const where=()=>new Promise(done=>navigator.geolocation?navigator.geolocation.getCurrentPosition(p=>done({lat:p.coords.latitude,lon:p.coords.longitude,label:'your location'}),()=>done(null),{timeout:15000,maximumAge:300000}):done(null));
function send(s,text,extra={}){
 const shown=hooks.has(s);
 if(!s.agent?.on)s.agent={...s.agent,on:true};
 return work(s,text,async job=>{
 const signal=job.control.signal;
 const id=s.agent.session;let r=await reach(id,()=>post('agent',{session:id,kept:!!s.lists?.[id],text,known:s.known,...shown,...extra},signal));
 if(r.do==='locate'){
 s.agent.session=r.session;job.step='Waiting for your location';job.show?.();
 r=await post('agent',{session:r.session,resume:true,origin:await where()},signal)
 }
 return r
 })
}
// Sends one message and brings its reply into the chat it came from, also when another chat is open by then.
async function work(s,text,run){
 if(pending.has(s.id))return;
 if(!ready)return notReady();
 const message={role:'user',text,action:'agent'},job={control:new AbortController(),began:Date.now(),agent:true,step:''};
 s.view.push(message);s.updated=Date.now();autoTitle(s,text);pending.set(s.id,job);save(s);
 if(s===current){draw();toEnd()}else drawList();
 try{
 let r=await run(job);
 if(pending.get(s.id)!==job){if(r.running)post('stop',{session:r.session}).catch(()=>{});return}
 if(r.session)s.agent={...s.agent,session:r.session};
 keepList(s,r);
 if(r.do==='chat'){
 // A sales question. The normal chat answers it, with the facts of the leads it is about.
 s.view.pop();pending.delete(s.id);if(!r.edit)s.profile=r.profile||'';if(r.known)s.known=r.known;
 return ask(s,text,r.action,r.doctor?{doctor:r.doctor}:{})
 }
 if(r.running){job.run=message.run=r.session;job.state=r.job;save(s);r=await watch(s,job);if(!r)return}
 finish(s,job,r)
 }catch(err){failed(s,job,message,err)}
}
async function watch(s,job){
 let misses=0;job.control.signal.addEventListener?.('abort',()=>post('stop',{session:job.run}).catch(()=>{}));
 for(;;){
 if(s===current)job.show?.();
 await new Promise(r=>setTimeout(r,WAIT));
 if(pending.get(s.id)!==job)return null;
 try{
 const d=await post('state',{session:job.run},job.control.signal);misses=0;
 if(pending.get(s.id)!==job)return null;
 job.state=d.job;if(d.reply)return d.reply
 }catch(err){if(!(err instanceof TypeError)||++misses>5)throw err}
 }
}
function finish(s,job,r){
 keepList(s,r);const list=r.blocks||[];list.forEach(b=>blocks.set(r.session+'/'+b.id,b));
 delete s.view.at(-1).run;
 const {answer,suggestions=[],refused}=r;
 s.view.push({role:'bot',d:{answer,sources:[],suggestions,...(refused?{refused}:{}),agent:{session:r.session,blocks:list.map(b=>b.id)}}});settle(s,job);
 const file=list.find(b=>b.kind==='export');if(file)download(r.session,file.id)
}
function failed(s,job,message,err){
 if(pending.get(s.id)!==job)return;
 delete message.run;message.error=err instanceof TypeError?'Could not reach the app. Check your internet and try again.':err.message;
 if(err.login){openAuth(false);authError(err.message)}
 settle(s,job)
}
function settle(s,job){
 pending.delete(s.id);s.updated=Date.now();save(s);
 if(s!==current){unread.add(s.id);return drawList()}
 draw();const f=$('feed').children;f[f.length-2]?.scrollIntoView({block:'start'});nearEnd()
}
hooks.stop=s=>{const job=pending.get(s.id);if(job.stopping)return;job.stopping=true;job.show?.();post('stop',{session:job.run}).catch(()=>{job.stopping=false;toast('Could not stop the search. Try again.')})};
// After a page refresh the search is still running on the server, so its chat picks it up again.
hooks.open=async s=>{
 const m=s.view.at(-1);if(m?.role!=='user'||!m.run||pending.has(s.id)||!ready)return;
 const job={control:new AbortController(),began:Date.now(),agent:true,run:m.run,step:''};pending.set(s.id,job);if(s===current)draw();
 try{const r=await watch(s,job);if(r)finish(s,job,r)}catch(err){failed(s,job,m,err)}
};

// ---------- progress ----------
hooks.waiting=(feed,job)=>{
 const box=el(feed,'article','','bot a-work');box.setAttribute('role','status');
 // One line shows the current step. The arrow opens all steps, and stays open when the chat is drawn again.
 const more=el(box,'details','','a-progress');more.open=!!job.open;more.ontoggle=()=>job.open=more.open;
 const top=el(more,'summary','','waiting'),dots=el(top,'span','','dots');for(let i=0;i<3;i++)el(dots,'i');
 const label=el(top,'span'),clock=el(top,'span','','clock');clock.ariaHidden='true';job.tick=()=>clock.textContent=Math.round((Date.now()-job.began)/1000)+'s';job.tick();
 const steps=el(more,'ol','','a-steps'),facts=el(more,'p','','a-hint'),log=el(more,'ul','','a-log'),early=el(box,'div','','a-block');log.ariaHidden='true';let drawn='';
 job.show=()=>{
 const j=job.state;label.textContent=job.stopping?'Stopping and keeping what was found…':j?j.now+'…':job.step?job.step+'…':'Understanding your request…';
 steps.replaceChildren();log.replaceChildren();steps.hidden=facts.hidden=log.hidden=!j;if(!j)return;
 el(steps,'li','Understanding your request','done');j.steps.forEach((t,i)=>el(steps,'li',t,i<j.at?'done':i===j.at?'now':''));
 facts.textContent=[plural(j.found,'lead')+' found',j.qualified+' qualified',j.contacts+' with a checked contact',plural(j.pages,'page')+' read',j.checked?j.checked+' checked again':''].filter(Boolean).join(' · ');
 j.log.forEach(t=>el(log,'li',t));
 // Leads appear as soon as they are found. Drawn again only when they change, so an open profile stays open.
 const rows=j.preview||[],mark=JSON.stringify(rows);if(mark===drawn)return;drawn=mark;early.replaceChildren();
 if(rows.length){el(early,'p','Found so far. The list may still change.','a-hint');table(early,rows,job.run,'early')}
 };
 job.show()
};

// ---------- results ----------
hooks.reply=(box,d)=>{for(const id of d.agent.blocks||[])result(el(box,'div','','a-block'),d.agent.session,id)};
async function result(box,session,id){
 const key=session+'/'+id,have=blocks.get(key);if(have)return DRAW[have.kind](box,have,session);
 const p=el(box,'p','Loading…','a-hint');if(loading.has(key))return;loading.add(key);
 try{blocks.set(key,await reach(session,()=>post('block',{session,id})));loading.delete(key);if(current.view.some(m=>m.d?.agent?.session===session))draw()}
 catch(err){loading.delete(key);p.textContent=err instanceof TypeError?'Could not load this result. Refresh the page.':'This list was not saved with the chat. Send your request again to find the leads.'}
}
const area=x=>[x.locality,x.city||x.state].filter(Boolean).join(', '),phone=x=>x.contacts.find(c=>(c.type==='phone'||c.type==='whatsapp')&&!c.doubt),mail=x=>x.contacts.find(c=>c.type==='email'&&!c.doubt),far=x=>x.distance?'about '+x.distance.km+' km away':'';
const badge=(p,x)=>el(p,'span',x.score.level+' · '+x.score.points,'a-badge '+x.score.level.toLowerCase().replace(' ','-'));
// One table for every list. The name opens the full profile under its row.
function table(box,rows,session,name,from=1){
 const wrap=el(box,'div','','tablewrap'),t=el(wrap,'table','','a-table'),h=el(t,'tr');['#','Lead','Facility','Contact','DKAI match','Priority'].forEach(x=>el(h,'th',x));
 let shown=Math.min(10,rows.length);const line=i=>{
 const x=rows[i],r=el(t,'tr'),cell=(label,text='')=>{const c=el(r,'td',text);c.dataset.label=label;return c},key=session+name+x.id;
 cell('#',String(from+i)).className='a-num';
 const n=cell('Lead'),b=el(n,'button',x.name,'a-name');b.type='button';el(n,'small',[...x.specialties,...x.roles,x.experience?x.experience+' years':''].filter(Boolean).join(' · ')||'Specialty not known');
 const f=cell('Facility',x.facility||'Not known');el(f,'small',[x.type,area(x),far(x)].filter(Boolean).join(' · '));
 const c=phone(x),m=mail(x),k=cell('Contact');if(c){el(k,'span',c.show,'a-line1');el(k,'small',c.label)}m?el(k,'span',m.show,'a-mail'):el(k,'small',c?'Email not found':'Phone and email not found');if(m&&m.label!==c?.label)el(k,'small',m.label);if(x.source)link(k,{url:x.source},'Source','a-src');
 const g=cell('DKAI match');el(g,'span',x.product||'Not known','a-line1');if(hooks.pitch){const q=el(g,'div','','a-quick');for(const [t,mail] of [['Generate PPT',false],['Draft email',true]]){const e=el(q,'button',t);e.type='button';e.ariaLabel=t+' for '+x.name;e.onclick=()=>send(current,Pitch.words(x.name,mail),{ids:[x.id]})}}badge(cell('Priority'),x);
 const more=el(t,'tr','','a-more'),td=el(more,'td');td.colSpan=6;more.hidden=true;b.setAttribute('aria-expanded','false');
 const show=async want=>{more.hidden=!want;b.setAttribute('aria-expanded',String(want));want?open.add(key):open.delete(key);if(!want||td.children.length)return;
 const p=el(td,'p','Loading…','a-hint');try{const d=await reach(session,()=>post('lead',{session,id:x.id}));d.session=session;td.replaceChildren();profile(td,d)}catch(err){p.textContent=err instanceof TypeError?'Could not reach the app.':err.message}};
 b.onclick=()=>show(more.hidden);if(open.has(key))show(true)
 };
 for(let i=0;i<shown;i++)line(i);
 if(rows.length>shown){const b=btn(box,'Show all '+rows.length,()=>{for(let i=shown;i<rows.length;i++)line(i);b.remove?.();b.hidden=true})}
}
function fold(box,title,make){const d=el(box,'details','','a-fold');el(d,'summary',title);make(d);return d}
// The pages behind the list. A result made before the server sent them has one page for each lead.
function sources(box,b){
 const pages=new Map();if(b.pages)b.pages.forEach(p=>pages.set(p.url,p.names));else [...b.leads,...b.existing].forEach(x=>{if(x.source)pages.set(x.source,[...(pages.get(x.source)||[]),x.name])});
 if(!pages.size)return;
 const d=el(box,'details','','sources a-sources');d.open=true;el(d,'summary','Sources · '+pages.size);let row=0;const all=[...pages],line=([url,names])=>{const r=el(d,'div','','source');el(r,'span',String(++row),'a-num');link(r,{url},host(url)+new URL(url).pathname.replace(/\/$/,''),'source-title');el(r,'span',names.slice(0,2).join(', ')+(names.length>2?' and '+(names.length-2)+' more':''),'a-for')};
 all.slice(0,12).forEach(line);if(all.length>12){const more=btn(d,'Show all '+all.length,()=>{more.hidden=true;all.slice(12).forEach(line)})}
}
const items=(p,title,rows)=>{if(!rows?.length)return;el(p,'h4',title);const u=el(p,'ul');rows.forEach(x=>el(u,'li',typeof x==='string'?x:x.name+': '+x.label))};
const DRAW={
 leads(box,b,session){
 const good=b.leads.filter(x=>x.bucket==='qualified'),open_=b.leads.filter(x=>x.bucket!=='qualified');
 if(good.length)table(box,good,session,b.id);
 if(open_.length){if(good.length)fold(box,'Needs verification · '+open_.length,d=>table(d,open_,session,b.id,good.length+1));else table(box,open_,session,b.id)}
 if(b.existing.length)fold(box,'Already in your sales sheet · '+b.existing.length,d=>table(d,b.existing,session,b.id+'e'));
 if(b.leads.length||b.existing.length)btn(box,'Download Excel',()=>download(session,b.id),'a-btn a-main','down');
 sources(box,b);
 fold(box,'How I searched',d=>{
 const c=b.counts;el(d,'p',c.found+' records found: '+[c.qualified+' qualified',c.verify+' need verification',c.existing+' in your sheet',c.excluded+' did not match',c.joined+' duplicates joined',c.unusable+' dropped because no page names them'].join(', ')+'.');
 items(d,'Your request',b.request);items(d,'Applied afterwards',b.filters);items(d,'What I did',b.log);items(d,'Areas',b.coverage);items(d,'Sources',b.sources);items(d,'Notes',b.notes);items(d,'Limits',b.limits)
 })
 },
 profile(box,b){profile(el(box,'section','','a-card'),b.lead,true)},
 export(box,b,session){btn(box,'Download Excel',()=>download(session,b.id),'a-btn a-main','down')},
 compare(box,b){
 const p=b.compare.people,t=el(el(box,'div','','tablewrap'),'table'),line=(name,get)=>{const r=el(t,'tr');el(r,'th',name);p.forEach(q=>el(r,'td',get(q)||'Not known'))};
 line('Lead',q=>q.name);line('Specialty',q=>q.specialties.join(', '));line('Role',q=>q.roles.join(', '));line('Facility',q=>[q.facility,q.city].filter(Boolean).join(', '));line('Experience',q=>q.experience&&q.experience+' years');line('Beds',q=>q.beds&&String(q.beds));line('Contact',q=>(phone(q)||mail(q))?.show);line('Identity',q=>q.identity);line('Priority',q=>q.score.level+', '+q.score.points+' of 100');line('DKAI match',q=>q.product);
 b.compare.why.forEach(w=>{if(w.reasons.length)el(box,'p',w.above+' is above '+w.below+'. '+w.reasons.join('; '),'a-hint')})
 },
 explain(box,b){const e=b.explain,c=el(box,'section','','a-card');el(c,'strong',e.score.points+' of 100 points');factors(c,e.score.factors);if(e.reasons.length)el(c,'p','Compared with '+e.below+': '+e.reasons.join('; '),'a-hint')},
 visit(box,b){const o=el(box,'ol','','a-list');b.visit.forEach(p=>{const l=el(o,'li');el(l,'strong',p.name+' ');badge(l,p);el(l,'p',[p.facility,area(p),phone(p)?.show].filter(Boolean).join(' · '));el(l,'p','Why: '+p.reasons.join('. '),'a-hint');el(l,'p','Ask: '+p.opener,'a-hint')})},
 products(box,b){const u=el(box,'ul','','a-list');b.products.forEach(p=>{const l=el(u,'li');el(l,'strong',p.name);if(!p.products.length)el(l,'p','No clear match yet.','a-hint');p.products.forEach(q=>{const r=el(l,'p');link(r,q,q.name);r.append(': '+q.why+' '+q.label)})})},
 plan(box,b){
 const p=b.plan,o=el(box,'ol','','a-plan');
 for(const s of p.stops){const r=el(o,'li');el(r,'b',s.start+' to '+s.end);const v=el(r,'div');if(s.kind!=='visit'){el(v,'strong',s.label);continue}
 el(v,'strong',s.name+' ');el(v,'span','Not confirmed','a-badge check-first');el(v,'p',[s.facility,s.area,s.km!==null?s.km+' km, allow '+s.allow+' min':s.allow?'distance not known, allow '+s.allow+' min':''].filter(Boolean).join(' · '),'a-hint');
 el(v,'p',s.confirm+(s.phone?' '+s.phone.show:''));el(v,'p','Goal: '+s.goal,'a-hint');if(s.timings)el(v,'p','Published hours: '+s.timings,'a-hint');if(s.directions)link(v,{url:s.directions},'Directions')}
 if(p.others.length)el(box,'p','If a visit falls through: '+p.others.map(x=>x.name+(x.area?' ('+x.area+')':'')).join('; '),'a-hint');
 btn(box,'Copy plan',()=>copy(p.stops.map(s=>s.start+' '+(s.name?[s.name,s.facility,s.area,s.phone?.show].filter(Boolean).join(', ')+' (not confirmed)':s.label)).join('\n')),'a-btn','copy');
 fold(box,'About this plan',d=>items(d,'',p.notes))
 }
};
function factors(p,rows){for(const f of rows){const r=el(p,'div','','factor');el(r,'span',f.label);if(f.points===null)el(r,'em','Unknown');else{const m=el(r,'meter');m.min=0;m.max=f.weight;m.value=f.points;m.ariaLabel=f.label+' '+f.points+' of '+f.weight}const w=el(r,'small',f.reason+(f.ask?' Ask: '+f.ask:'')+' ');f.sources.forEach(url=>link(w,{url},'Source '))}}
function profile(box,p,named=false){
 const say=text=>()=>send(current,text,{ids:[p.id]}),line=(s,k,v)=>{if(v===null||v===undefined||v===''||Array.isArray(v)&&!v.length)return;const r=el(s,'div','','a-line');el(r,'span',k);return el(r,'span',Array.isArray(v)?v.join(', '):String(v))};
 if(named){el(box,'strong',p.name+' ');badge(box,p);el(box,'p',[...p.specialties,...p.roles,p.experience?p.experience+' years':'',p.facility,area(p)].filter(Boolean).join(' · '),'a-hint')}
 const a=el(box,'div','','a-row');btn(a,'Research in depth',say('Research '+p.name+' in depth'),'a-btn','search');if(hooks.pitch){btn(a,'Generate PPT',()=>send(current,Pitch.words(p.name,false),{ids:[p.id]}),'a-btn','file');btn(a,'Draft email',()=>send(current,Pitch.words(p.name,true),{ids:[p.id]}),'a-btn','talk')}btn(a,'Sales pitch',say('Write a sales pitch for '+p.name),'a-btn','talk');btn(a,'Prepare meeting',say('Prepare a meeting plan for '+p.name),'a-btn','visit');btn(a,'Copy',()=>copy([p.name,[...p.specialties,...p.roles].join(', '),p.facility,[p.places[0].address||p.locality,p.city,p.state,p.pin].filter(Boolean).join(', '),...p.contact_list.filter(c=>!c.doubt).map(c=>c.label+': '+c.show),'Next step: '+p.next].filter(Boolean).join('\n')),'a-btn','copy');if(p.directions)link(a,{url:p.directions},'Directions','a-btn');
 const part=t=>{const s=el(box,'section','','a-part');el(s,'h4',t);return s};
 let s=part('Contact');if(!p.contact_list.length)el(s,'p','No business contact was found on a source page.','a-hint');
 p.contact_list.forEach(c=>{const v=line(s,c.label,' ');v.textContent='';c.type==='website'||c.type==='booking'?link(v,{url:c.value},host(c.value)):el(v,'span',c.show);el(v,'small',c.doubt?'Conflicting. Check before use. ':c.status+' ');link(v,{url:c.source},'Source','a-src')});if(p.contact_list.length)el(s,'p',p.outreach,'a-hint');
 if(p.maps){s=part('Google Maps');const box=el(s,'div'),b=btn(box,'Show Google Maps details',async()=>{
 b.disabled=true;try{google(box,(await reach(p.session,()=>post('place',{session:p.session,id:p.id}))).place)}catch(err){b.disabled=false;toast(err instanceof TypeError?'Could not reach the app.':err.message)}
 },'a-btn','search')}
 s=part('Professional details');line(s,'Qualifications',p.qualifications);line(s,'Expertise',p.expertise);line(s,'Designation',p.designation);line(s,'Registration',[p.registration,p.council].filter(Boolean).join(', '));line(s,'Experience note',p.experience_note);line(s,'Identity',p.identity);
 p.places.forEach((y,i)=>{line(s,i?'Also works at':'Facility',[y.name,y.type,y.ownership].filter(Boolean).join(', '));line(s,'Address',[y.address||y.locality,y.city,y.state,y.pin].filter(Boolean).join(', '));line(s,'Beds',y.beds);line(s,'Services',y.services);line(s,'Accreditation',y.accreditation);line(s,'Timings',y.timings)});
 s=part('DKAI match');if(!p.product_list.length)el(s,'p','No product match yet.','a-hint');p.product_list.slice(0,3).forEach(q=>{const r=el(s,'p');link(r,q,q.name);r.append(': '+q.why+' '+q.label)});line(s,'Opening question',p.opener);line(s,'Next step',p.next);
 const check=[...p.why.filter(w=>!w.startsWith('Possible double')),...p.conflict_list.map(c=>c.field+': '+c.values.join(' or ')+'. '+c.why),...p.similar.map(q=>'Possible double: '+q.name+', '+(q.place||'place not known')+'. '+q.why),...(p.existing?[p.existing.label+' ('+p.existing.sheet+', row '+p.existing.row+')']:[]),...(p.missing.length?['Not known: '+p.missing.join(', ')]:[]),...p.notes];
 if(check.length){s=part('To check');const u=el(s,'ul');check.forEach(t=>el(u,'li',t))}
 fold(box,'Why this priority: '+p.score.points+' of 100',d=>{el(d,'p','Points order leads by known facts. They are not a chance of a sale.','a-hint');factors(d,p.factors)});
 fold(box,'Evidence · '+p.facts.length,d=>p.facts.forEach(f=>{const v=line(d,f.field.replace(/_/g,' '),f.value);if(!v)return;el(v,'small',f.label+' ');f.sources.slice(0,3).forEach(url=>link(v,{url},'Source ','a-src'))}))
}
// Shown only while the page is open. Google does not allow its data to be saved.
function google(box,g){
 box.replaceChildren();if(!g){el(box,'p','No Google Maps entry with this name and town.','a-hint');return}
 const line=(k,v)=>{if(!v)return;const r=el(box,'div','','a-line');el(r,'span',k);return el(r,'span',v)};
 line(g.about==='doctor'?'Doctor':'Facility',g.name);if(g.closed)el(box,'p',g.closed,'a-warn');line('Address',g.address);
 const v=line('Phone',g.phone);if(v&&g.same!==null)el(v,'small',g.same?'Same number as in this profile':'Not the same number as in this profile. Check before use.');
 line('Rating',g.rating?g.rating+' from '+(g.ratings||0)+' ratings':'');line('Hours',g.hours.join('; '));
 if(g.website)link(line('Website',' '),{url:g.website},host(g.website));if(g.url)link(el(box,'p'),{url:g.url},'Open on Google Maps');
 el(box,'p','Source: Google Maps. This part is not saved.','a-hint')
}
async function copy(t){try{await navigator.clipboard.writeText(t);toast('Copied.')}catch{toast('Could not copy. Select the text instead.')}}
async function download(session,block){
 try{
 const r=await reach(session,async()=>{
 const f=await fetch('/leads/export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({session,block,spoc:Api.user?.name||'',user:Api.user?.id})});
 if(!f.ok)throw Object.assign(Error((await f.json()).error),{status:f.status});return f
 });
 const a=document.createElement('a'),u=URL.createObjectURL(await r.blob());a.href=u;a.download='DKAI-leads.xlsx';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),5000)
 }catch(err){toast(err instanceof TypeError?'Could not reach the app.':err.message)}
}
hooks.send=send;drawTop();
return {send,toggle}
})();
