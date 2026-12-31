// The presentation and email inside a reply: look at the slides, download them, edit, copy or send the email.
// The pitch is a small text saved with the chat. The server draws the files from it each time, so nothing is stored there.
const Pitch=(()=>{
const pictures=new Map(),open=new Set(),at=new Map();
const el=(p,tag,t='',cl='')=>node(p,tag,t,cl);
function btn(p,t,run,cl='a-btn',pic=''){const b=el(p,'button','',cl);b.type='button';if(pic)icon(b,pic);el(b,'span',t);b.onclick=run;return b}
const field=(p,label,tag='input')=>{const l=el(p,'label','','p-field');el(l,'span',label);return el(l,tag)};
const last=s=>s.view.findLast(m=>m.d?.pitch)?.d.pitch;
const key=p=>JSON.stringify([p.doctor,p.content,p.order,p.design,p.date,p.estimate,Api.user&&[Api.user.name,Api.user.email,Api.user.phone]]);
const sayError=err=>err instanceof TypeError?'Could not reach the app.':err.message;
hooks.asking=s=>{const p=last(s);return p?{pitch:p,pitch_last:!!s.view.at(-1)?.d?.pitch}:{}};
hooks.has=s=>{const p=last(s);return p?{pitch:p.doctor.name,pitch_last:!!s.view.at(-1)?.d?.pitch}:{}};

// ---------- slides ----------
async function load(p){
 const id=key(p);if(pictures.has(id))return pictures.get(id);
 const job=Api.post('/pitch/file',{pitch:p,kind:'pictures'}).then(d=>d.slides.map(t=>URL.createObjectURL(new Blob([Uint8Array.from(atob(t),c=>c.charCodeAt(0))],{type:'image/jpeg'}))));
 pictures.set(id,job);job.catch(()=>pictures.delete(id));
 // Pictures of older versions are let go. They are drawn again when someone opens them.
 if(pictures.size>6){const [old]=pictures.keys();pictures.get(old).then(u=>u.forEach(x=>URL.revokeObjectURL(x))).catch(()=>{});pictures.delete(old);open.delete(old)}
 return job
}
function viewer(box,p){
 const id=key(p),frame=el(box,'div','','p-frame'),note=el(frame,'p','Drawing the slides…','a-hint');
 load(p).then(urls=>{
 note.remove();const big=el(frame,'img','','p-big'),bar=el(frame,'div','','p-bar'),strip=el(frame,'div','','p-strip');
 const back=btn(bar,'Previous',()=>go(i-1),'a-btn'),where=el(bar,'span','','a-hint'),next=btn(bar,'Next',()=>go(i+1),'a-btn');where.setAttribute('aria-live','polite');
 const small=urls.map((u,j)=>{const b=el(strip,'button','','p-thumb'),im=el(b,'img');b.type='button';im.src=u;im.alt='';b.ariaLabel='Slide '+(j+1);b.onclick=()=>go(j);return b});
 let i=0;function go(j){i=Math.max(0,Math.min(urls.length-1,j));at.set(id,i);big.src=urls[i];big.alt='Slide '+(i+1)+': '+(p.content[p.order[i]]?.title||'');where.textContent='Slide '+(i+1)+' of '+urls.length;back.disabled=!i;next.disabled=i===urls.length-1;small.forEach((b,k)=>b.setAttribute('aria-current',String(k===i)))}
 frame.tabIndex=0;frame.onkeydown=e=>{if(e.key==='ArrowRight')go(i+1);if(e.key==='ArrowLeft')go(i-1)};go(at.get(id)||0)
 }).catch(err=>{note.textContent='The slides could not be drawn. '+sayError(err)});
}
async function download(b,p,kind){
 b.disabled=true;
 try{
 const r=await fetch('/pitch/file',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pitch:p,kind,user:Api.user?.id})});
 if(!r.ok)throw Error((await r.json()).error);
 const a=document.createElement('a'),u=URL.createObjectURL(await r.blob());a.href=u;a.download=fileName(p,kind);document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),5000)
 }catch(err){toast(sayError(err))}
 b.disabled=false
}
const fileName=(p,kind)=>'DKAI for '+(p.doctor.name.replace(/[^A-Za-z0-9 ]+/g,'').trim().slice(0,50)||'doctor')+'.'+kind;

// ---------- email ----------
function letter(box,s,p){
 const card=el(box,'section','','a-card p-mail');
 const show=()=>{
 card.replaceChildren();const top=el(card,'p','','p-subject');el(top,'span','Subject ');el(top,'strong',p.email.subject);el(card,'div',p.email.body,'p-body');
 const row=el(card,'div','','a-row');btn(row,'Edit email',edit,'a-btn','pencil');
 btn(row,'Copy email',async()=>{try{await navigator.clipboard.writeText('Subject: '+p.email.subject+'\n\n'+p.email.body);toast('Email copied.')}catch{toast('Could not copy. Select the text instead.')}},'a-btn','copy');
 btn(row,Api.mail?'Send email':'Open in email app',()=>Api.mail?send(s,p,show):app(p),'a-btn','up');
 if(p.sent)el(card,'p',p.sent,'a-hint')
 };
 const edit=()=>{
 card.replaceChildren();const a=field(card,'Subject'),b=field(card,'Email','textarea');a.value=p.email.subject;b.value=p.email.body;a.maxLength=150;b.maxLength=6000;b.rows=14;
 const row=el(card,'div','','a-row');btn(row,'Save',()=>{if(!a.value.trim()||!b.value.trim())return toast('The email needs a subject and a text.');p.email={subject:a.value.trim(),body:b.value.trim()};save(s);show()},'a-btn a-main','check');btn(row,'Cancel',show);a.focus()
 };
 show()
}
function app(p){
 toast('Download the presentation and attach it in your email app.');
 const a=document.createElement('a');a.href='mailto:?subject='+encodeURIComponent(p.email.subject)+'&body='+encodeURIComponent(p.email.body.replace(/\n/g,'\r\n'));a.click()
}
// Two steps. The server signs the exact preview, and sends only that, once, after the address was typed twice.
function send(s,p,done){
 const d=el(document.body,'dialog','','p-send');d.setAttribute('aria-label','Send email');d.onclose=()=>d.remove();
 const first=()=>{
 d.replaceChildren();el(d,'h2','Send this email');el(d,'p','You see the full email before anything is sent.','a-hint');
 const to=field(d,'Email address of '+p.doctor.name),kind=field(d,'Attach','select');to.type='email';to.autocomplete='off';
 for(const [v,t] of [['pdf','PDF'],['pptx','PowerPoint']]){const o=el(kind,'option',t);o.value=v}kind.value='pdf';
 const bad=el(d,'p','','a-warn');bad.setAttribute('role','alert');const row=el(d,'div','','a-row');btn(row,'Cancel',()=>d.close());
 const go=btn(row,'Preview',async()=>{go.disabled=true;bad.textContent='';try{second(await Api.post('/pitch/preview',{pitch:p,to:to.value,kind:kind.value}),kind.value)}catch(err){bad.textContent=sayError(err);go.disabled=false;if(err.login){d.close();openAuth(false)}}},'a-btn a-main')
 };
 const second=(r,kind)=>{
 d.replaceChildren();el(d,'h2','Check before sending');const list=el(d,'div','','p-check');for(const [k,v] of [['From',r.sender],['To',r.to],['Subject',r.subject],['Attached',r.file]]){const l=el(list,'p');el(l,'span',k);el(l,'strong',v)}
 el(d,'div',r.body,'p-body');
 const again=field(d,'Type the address again');again.type='email';again.autocomplete='off';again.onpaste=e=>e.preventDefault();
 const l=el(d,'label','','p-ok'),ok=el(l,'input');ok.type='checkbox';el(l,'span','I checked the address, the text and the slides.');
 const bad=el(d,'p','','a-warn');bad.setAttribute('role','alert');const row=el(d,'div','','a-row');btn(row,'Back',first);btn(row,'Cancel',()=>d.close());
 const go=btn(row,'Send now',async()=>{
 go.disabled=true;bad.textContent='';
 try{await Api.post('/pitch/send',{pitch:p,to:r.to,again:again.value,confirmed:ok.checked,ticket:r.ticket,kind});p.sent='Sent on '+new Date().toLocaleString('en-IN',{dateStyle:'medium',timeStyle:'short'})+' with the '+(kind==='pdf'?'PDF':'PowerPoint')+' attached.';save(s);d.close();toast('Email sent.');done()}
 catch(err){bad.textContent=err instanceof TypeError?'The connection broke. Check your Sent folder before you try again.':err.message;check()}
 },'a-btn a-main','up');
 const check=()=>{go.disabled=!ok.checked||again.value.trim().toLowerCase()!==r.to};ok.onchange=again.oninput=check;check()
 };
 first();d.showModal()
}

// ---------- the reply ----------
hooks.pitch=(box,d,newest)=>{
 const s=current,p=d.pitch,id=key(p),wrap=el(box,'div','','a-block p-pitch');
 const slides=()=>{
 const part=el(wrap,'section'),row=()=>{const r=el(part,'div','','a-row');const a=btn(r,'Download PPT',()=>download(a,p,'pptx'),'a-btn a-main','down'),b=btn(r,'Download PDF',()=>download(b,p,'pdf'),'a-btn','down');if(newest)btn(r,'Regenerate',()=>ask(s,'Regenerate the presentation and the email'),'a-btn','retry')};
 if(newest||open.has(id)){viewer(part,p);row()}else{const b=btn(part,p.v===2?'Show the '+p.order.length+' slides of this version':'Show the slides of this version',()=>{open.add(id);b.remove();const r=part.children;part.replaceChildren();viewer(part,p);row()},'a-btn','file');row()}
 },text=()=>letter(wrap,s,p);
 p.first==='email'?(text(),slides()):(slides(),text())
};
// One tap from a lead in the list, or from a normal chat about one doctor.
const words=(name,mail)=>mail?'Draft a personalised email pitch for '+name:'Create a personalised PPT for '+name;
hooks.offer=(box,s)=>{btn(box,'Generate PPT',()=>ask(s,words(s.lead.name,false),'pitch'),'','file');btn(box,'Draft email',()=>ask(s,words(s.lead.name,true),'pitch'),'','talk')};
return {words}
})();
