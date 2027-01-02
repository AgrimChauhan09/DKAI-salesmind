const $=id=>document.getElementById(id);
const FIELDS=['name','clinic','city','category','experience','facility','staff','status','notes'];
const narrow=matchMedia('(max-width: 820px)');
let ready=false,current=Store.blank(),find='',renaming=null;
// Requests, unread marks and unsent text are kept per chat id, so a late reply always lands in its own chat.
const pending=new Map(),unread=new Set(),drafts=new Map();

// ---------- small helpers ----------
let toastTimer;
function toast(text){$('toast').textContent=text;$('toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,4500)}
let answerAsk=()=>{};
function sure(title,text,label){
 $('sure-title').textContent=title;$('sure-text').textContent=text;$('sure-yes').textContent=label;$('sure').returnValue='';$('sure').showModal();
 return new Promise(done=>answerAsk=done)
}
$('sure-yes').onclick=()=>$('sure').close('yes');
$('sure').onclose=()=>answerAsk($('sure').returnValue==='yes');
for(const [button,dialog] of [['details-close','details'],['details-x','details'],['sure-no','sure'],['auth-close','auth'],['mine-close','mine']])$(button).onclick=()=>$(dialog).close();
function notReady(){toast('The app is not connected yet. Add the API key and restart it.')}
async function save(s){if(!await Store.save(s))toast('This chat could not be saved. The app may be closed, or this browser’s storage may be full.')}
// The same rule as the server: phone numbers and emails are taken out before a message is shown, saved or sent.
const GONE='[contact removed]';
function mask(t){
 return t.replace(/(?<![\w+-])(?:\+?91[ -]?|0)?[6-9]\d{4}[ -]?\d{5}(?!\w)/g,GONE)
 .replace(/[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}|(?<!\w)(?!\d{1,2}[-. ]\d{1,2}[-. ]\d{4}\b|\d{4}-\d\d-\d\d\b)\+?\d(?:[ .()-]{0,3}\d){9,12}(?!\w)/g,GONE)
}
const nameOf=s=>s.title||'New chat';
function autoTitle(s,text){
 if(s.renamed)return;
 s.title=s.lead?[s.lead.name,s.lead.city].filter(Boolean).join(', '):s.title||(text.length>46?text.slice(0,45).trimEnd()+'…':text)
}

// ---------- sidebar ----------
function sidebar(open){
 document.body.classList.toggle('side-closed',!open);
 $('side').inert=!open;$('side-open').hidden=open;$('shade').hidden=!(open&&narrow.matches)
}
$('side-open').onclick=()=>{sidebar(true);$('side-close').focus()};
$('side-close').onclick=()=>{sidebar(false);$('side-open').focus()};
$('shade').onclick=()=>sidebar(false);
narrow.onchange=()=>sidebar(!narrow.matches);
function drawList(){
 const box=$('chats'),items=Store.list(find);box.replaceChildren();
 if(!items.length)node(box,'p',find?'No chats found':'Your chats will appear here','empty-list');
 for(const s of items){
 const row=node(box,'div','',s.id===current.id?'chat active':'chat');
 if(renaming===s.id){
 const input=node(row,'input','','rename');input.value=nameOf(s);input.maxLength=80;input.ariaLabel='Chat name';
 const done=ok=>{if(renaming!==s.id)return;renaming=null;const t=input.value.trim();if(ok&&t){s.title=t;s.renamed=true;save(s)}drawList();drawTop()};
 input.onblur=()=>done(true);input.onkeydown=e=>{if(e.key==='Enter')done(true);if(e.key==='Escape'){e.stopPropagation();done(false)}};
 input.focus();input.select();continue
 }
 const open=node(row,'button','','chat-open');node(open,'span',nameOf(s),'chat-name');open.title=nameOf(s);
 if(s.id===current.id)open.setAttribute('aria-current','page');
 if(pending.has(s.id))node(open,'span','','dot busy').title='Working';
 else if(unread.has(s.id))node(open,'span','','dot').title='New reply';
 open.onclick=()=>openChat(s);
 const more=node(row,'button','','icon-button chat-more');icon(more,'more');more.ariaLabel='Options for '+nameOf(s);more.setAttribute('aria-haspopup','menu');
 more.onclick=e=>{e.stopPropagation();menu(more,[
 ['pencil','Rename',()=>{renaming=s.id;drawList()}],
 ['trash','Delete',()=>removeChat(s),'danger']])}
 }
}
let menuOwner=null;
function closeMenu(){$('menu').hidden=true;menuOwner?.focus?.();menuOwner=null}
function menu(owner,items){
 const m=$('menu'),same=menuOwner===owner;
 if(menuOwner)closeMenu();
 if(same)return;
 menuOwner=owner;m.replaceChildren();m.hidden=false;
 for(const [pic,label,run,cl=''] of items){const b=node(m,'button','',cl);b.setAttribute('role','menuitem');icon(b,pic);node(b,'span',label);b.onclick=()=>{menuOwner=null;m.hidden=true;run()}}
 const at=owner.getBoundingClientRect(),w=m.offsetWidth,h=m.offsetHeight;
 m.style.left=Math.max(8,Math.min(at.left,innerWidth-w-8))+'px';
 m.style.top=(at.bottom+h+8>innerHeight?Math.max(8,at.top-h-4):at.bottom+4)+'px';
 m.firstChild?.focus?.()
}
$('menu').onkeydown=e=>{
 if(e.key!=='ArrowDown'&&e.key!=='ArrowUp')return;
 e.preventDefault();const b=[...$('menu').children],i=b.indexOf(document.activeElement);b[(i+(e.key==='ArrowDown'?1:-1)+b.length)%b.length].focus()
};
document.addEventListener('click',e=>{if(menuOwner&&!$('menu').contains(e.target)&&!menuOwner.contains(e.target))closeMenu()});
async function removeChat(s){
 if(!await sure('Delete this chat?','“'+nameOf(s)+'” will be deleted. This cannot be undone.','Delete'))return;
 stop(s);if(!await Store.remove([s.id]))return toast('Could not delete the chat. Try again.');
 drafts.delete(s.id);unread.delete(s.id);
 if(s.id===current.id)newChat();else drawList()
}
$('search').onclick=()=>{
 const show=$('find-box').hidden;$('find-box').hidden=!show;$('search').setAttribute('aria-expanded',String(show));
 if(show)$('find').focus();else{find=$('find').value='';drawList()}
};
$('find').oninput=()=>{find=$('find').value;drawList()};
$('settings').onclick=$('guest-settings').onclick=e=>{e.stopPropagation();menu($(Api.user?'settings':'guest-settings'),[
 [Theme.dark()?'sun':'moon',Theme.dark()?'Light theme':'Dark theme',()=>Theme.toggle()],
 ...(Api.user?[['doctor','My details',()=>openMine()]]:[]),
 ['trash','Delete all chats',clearAll,'danger'],
 ...(Api.user?[['logout','Log out',logout]]:[])])};
async function logout(){
 if(!await leave())return;
 try{await Api.post('/logout')}catch{return toast('Could not log out. Try again.')}
 if(current.temp)current=Store.blank();
 Store.tabs.postMessage({reload:true});location.reload()
}
async function clearAll(){
 const items=Store.list();
 if(!items.length)return toast('There are no saved chats.');
 if(!await sure('Delete all chats?','All '+items.length+' saved chats will be deleted. This cannot be undone.','Delete all'))return;
 items.forEach(stop);if(!await Store.remove(items.map(s=>s.id)))return toast('Could not delete the chats. Try again.');
 drafts.clear();unread.clear();newChat()
}

// ---------- open and start chats ----------
async function leave(){
 if(!current.temp||!current.view.length)return true;
 if(!await sure('Leave this temporary chat?','It is not saved, so you will lose it.','Leave'))return false;
 stop(current);return true
}
// agent.js fills these in. Without it the page is the normal chat.
const hooks={top(){},reply(){},waiting:null,send:null,open(){},asked(){},stop:null,asking:()=>({}),has:()=>({}),pitch:null,offer:null};
function setCurrent(s){
 drafts.set(current.id,$('q').value);
 current=s;unread.delete(s.id);$('q').value=drafts.get(s.id)||'';
 if(narrow.matches)sidebar(false);
 draw();fit()
}
async function openChat(s){if(s.id!==current.id&&await leave()){setCurrent(s);toEnd();hooks.open(s)}}
async function newChat(temp=false){
 if(!Store.get(current.id)&&!current.view.length&&!current.lead&&current.temp===temp&&!current.radar){if(narrow.matches)sidebar(false);draw();$('q').focus();return true}
 if(!await leave())return false;
 setCurrent(Store.blank(temp));$('q').focus();return true
}
$('new').onclick=$('top-new').onclick=()=>newChat();
$('new-doctor').onclick=async()=>{if(await newChat())openLead()};
$('temp').onclick=()=>newChat(!current.temp);

// ---------- drawing ----------
function drawTop(){
 const empty=!current.view.length;
 document.body.classList.toggle('empty',empty);document.body.classList.toggle('is-temp',current.temp);
 $('title').textContent=empty?'':current.temp?'Temporary chat':nameOf(current);
 document.title=(empty||current.temp?'':nameOf(current)+' · ')+'DKAI Sales assistant';
 $('temp').hidden=!empty;$('temp').setAttribute('aria-pressed',String(current.temp));$('top-new').hidden=empty;
 $('hero-title').textContent=current.temp?'Temporary chat':'Who are you visiting today?';
 $('hero-text').textContent=current.temp?'This chat will not be saved in your recent chats.':'Research a doctor, find the right DKAI product and prepare what to say.';
 const l=current.lead;$('current').hidden=!l;
 if(l)$('who').textContent=[l.name,l.category,l.facility,l.experience&&(/^[\d.+ -]+$/.test(l.experience)?l.experience+' yrs':l.experience),l.city,l.status].filter(Boolean).join(' · ');
 const busy=pending.has(current.id);
 hooks.top(empty);
 $('send').replaceChildren();icon($('send'),busy?'stop':'up');$('send').ariaLabel=busy?'Stop waiting':'Send message';$('send').classList.toggle('busy',busy);ready4send()
}
function ready4send(){$('send').disabled=!pending.has(current.id)&&!$('q').value.trim()}
function draw(){
 const feed=$('feed'),view=current.view;feed.replaceChildren();
 view.forEach((m,i)=>{
 const last=i===view.length-1;
 if(m.role==='user'){
 hooks.asked(node(feed,'article',m.text,'me'),m);
 if(!last)return;
 if(pending.has(current.id))drawWaiting(feed);else drawRetry(feed,m)
 }else drawReply(feed,m.d,last)
 });
 drawTop();drawList();nearEnd()
}
function drawReply(feed,d,last){
 const el=node(feed,'article','','bot');reply(el,d);if(d.agent)hooks.reply(el,d);if(d.pitch&&hooks.pitch)hooks.pitch(el,d,current.view.findLast(m=>m.d?.pitch)?.d===d);
 const bar=node(el,'div','','actions');
 if(!d.refused){
 const copy=node(bar,'button','','icon-button');icon(copy,'copy');copy.ariaLabel=copy.title='Copy reply';
 copy.onclick=async()=>{try{await navigator.clipboard.writeText(plain(d));copy.replaceChildren();icon(copy,'check');setTimeout(()=>{copy.replaceChildren();icon(copy,'copy')},1600)}catch{toast('Could not copy. Select the text instead.')}}
 }
 if(!last)return;
 const next=node(el,'div','','next');
 if(d.agent_mode&&hooks.send)node(next,'button','Search with Agent Mode').onclick=()=>hooks.send(current,d.agent_mode);
 else if(d.new_lead)node(next,'button','Start new chat for '+d.new_lead.name).onclick=async()=>{if(await newChat()){current.lead=d.new_lead;ask(current,'Research '+d.new_lead.name+' and show how DKAI matches.','research')}};
 else if(d.new_doctor)node(next,'button','Start new chat for '+d.new_doctor).onclick=async()=>{if(await newChat())openLead({name:d.new_doctor})};
 else(d.suggestions||[]).forEach(t=>node(next,'button',t).onclick=()=>d.agent&&hooks.send?hooks.send(current,t):ask(current,t));
 if(hooks.offer&&current.lead&&!d.pitch&&!d.agent&&!d.refused&&!d.partial)hooks.offer(next,current)
}
function drawWaiting(feed){
 if(pending.get(current.id).agent)return hooks.waiting(feed,pending.get(current.id));
 const job=pending.get(current.id),live=node(feed,'article','','bot'),text=node(live,'div','','body');live.hidden=true;
 const el=node(feed,'article','','bot waiting');el.setAttribute('role','status');
 const dots=node(el,'span','','dots');for(let i=0;i<3;i++)node(dots,'i');
 const label=node(el,'span');
 // A real clock, so a long wait does not look frozen.
 const clock=node(el,'span','','clock');clock.ariaHidden='true';job.tick=()=>clock.textContent=Math.round((Date.now()-job.began)/1000)+'s';job.tick();
 job.show=()=>{
 // A table row is drawn once it is complete.
 const ready=job.text.replace(/(^|\n)\|[^\n]*$/,''),wait=job.text?'Writing the answer.':job.step?job.step+'.':job.action==='research'?'Researching the doctor. This can take a few minutes.':'Working on your answer.';
 if(label.textContent!==wait)label.textContent=wait;
 live.hidden=!ready;text.replaceChildren();markdown(text,ready,new Map())
 };
 job.show()
}
function drawRetry(feed,m){
 const el=node(feed,'article','','bot');node(el,'div',m.error||'This question has no saved reply.','note');
 const next=node(el,'div','','next'),b=node(next,'button');icon(b,'retry');node(b,'span','Try again');
 b.onclick=()=>{if(!ready)return notReady();current.view.pop();m.action==='agent'&&hooks.send?hooks.send(current,m.text):ask(current,m.text,m.action,m.doctor?{doctor:m.doctor}:{})}
}
setInterval(()=>pending.get(current.id)?.tick?.(),1000);
const behind=()=>$('scroll').scrollHeight-$('scroll').scrollTop-$('scroll').clientHeight;
function nearEnd(){$('down').hidden=!current.view.length||behind()<160}
function toEnd(){$('scroll').scrollTop=$('scroll').scrollHeight;nearEnd()}
$('scroll').onscroll=nearEnd;$('down').onclick=()=>$('scroll').scrollTo({top:$('scroll').scrollHeight,behavior:'smooth'});

// ---------- asking ----------
function stop(s){const job=pending.get(s.id);if(!job)return;pending.delete(s.id);job.control.abort()}
async function ask(s,text,action='chat',extra={}){
 if(pending.has(s.id))return;
 if(!ready)return notReady();
 // Everything sent comes from this chat's own record.
 const message={role:'user',text,action,...extra},job={control:new AbortController(),began:Date.now(),action,text:'',step:''};
 const body={messages:[...Store.turns(s),{role:'user',content:text}],lead:s.lead,previous:s.evidence,sources:s.known,memory:s.memory,profile:s.profile,action,stream:true,...hooks.asking(s),...extra};
 s.view.push(message);s.updated=Date.now();autoTitle(s,text);pending.set(s.id,job);save(s);
 if(s===current){draw();toEnd()}else drawList();
 try{
 const d=await Api.post('/chat',body,job.control.signal,piece=>{
 if(pending.get(s.id)!==job)return;
 if(piece.step)job.step=piece.step;
 job.text+=piece.text||'';
 if(s!==current)return;
 // Follow the text only while the reader is at the end. Scrolling up to read stops it.
 const follow=behind()<80;job.show();if(follow)toEnd();else nearEnd()
 });
 if(pending.get(s.id)!==job)return;
 // Another doctor's details were pasted here. Move the message to a chat of its own.
 if(d.new_lead&&!s.temp&&!s.radar){
 s.view.pop();pending.delete(s.id);save(s);
 const next=Store.blank();next.lead=d.new_lead;
 if(s===current)setCurrent(next);
 toast('Opened a separate chat for '+d.new_lead.name+'.');
 return ask(next,text,d.action)
 }
 const {known,memory,lead,...shown}=d;
 if(lead){s.lead=lead;autoTitle(s,text)}
 s.view.push({role:'bot',d:shown});
 if(d.assessment)s.evidence=d.assessment.evidence;
 if(!d.refused){s.known=known||s.known;s.memory=memory||s.memory}
 }catch(err){
 if(pending.get(s.id)!==job)return;
 message.error=err instanceof TypeError?'Could not reach the app. Check your internet and try again.':err.message;
 if(err.login){openAuth(false);authError(err.message)}
 }
 pending.delete(s.id);s.updated=Date.now();save(s);
 if(s===current){
 // Text that was already being read must not jump when the final reply replaces it.
 const at=$('scroll').scrollTop;draw();
 if(job.text)$('scroll').scrollTop=at;else{const el=$('feed').children;el[el.length-2]?.scrollIntoView({block:'start'})}
 nearEnd()
 }
 else{unread.add(s.id);drawList()}
}
function halt(){
 if(pending.get(current.id)?.run)return hooks.stop(current);
 const m=current.view.at(-1),text=pending.get(current.id)?.text.trim();stop(current);
 // Keep what was already written.
 if(text)current.view.push({role:'bot',d:{answer:text,partial:true,sources:[],suggestions:[]}});
 else if(m?.role==='user')m.error='Stopped waiting. The API may still finish and charge for this request.';
 save(current);draw()
}
$('form').onsubmit=e=>{
 e.preventDefault();if(pending.has(current.id))return halt();
 const t=mask($('q').value.trim());if(!t)return;
 if(!ready)return notReady();
 if(/pplx-[\w-]{10,}/i.test(t))return toast('Remove the API key from your message. Keep it in the .env file.');
 $('q').value='';drafts.delete(current.id);fit();return current.agent?.on&&hooks.send?hooks.send(current,t):ask(current,t)
};
function fit(){const q=$('q');q.style.height='auto';q.style.height=Math.min(q.scrollHeight,200)+'px';$('form').classList.toggle('tall',q.scrollHeight>52);ready4send()}
$('q').oninput=fit;
$('q').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();if(!pending.has(current.id))$('form').requestSubmit()}};
for(const [id,text] of [['p-demo','Give me a five-minute DKAI demo plan for '],['p-objection','How should I reply, and what if it does not work? The doctor said “'],['p-visit','Review these visit notes, find the blocker and write a short WhatsApp follow-up. Notes: ']])
 $(id).onclick=()=>{$('q').value=text;fit();$('q').focus()};

// ---------- doctor details ----------
function openLead(fill){
 const l=fill||current.lead||{};$('row').value='';$('lead-error').hidden=true;
 FIELDS.forEach(id=>$(id).value=l[id]||'');
 $('add').textContent=current.lead&&Store.turns(current).length?'Update':'Research doctor';
 $('details').showModal()
}
// A new name means a new doctor, so details that still belong to the earlier one are cleared.
$('name').onchange=()=>{
 const old=current.lead,name=$('name').value.trim();
 if(!old||!name||name.toLowerCase()===old.name.toLowerCase())return;
 const kept=FIELDS.filter(id=>id!=='name'&&old[id]&&$(id).value===old[id]);
 kept.forEach(id=>$(id).value='');$('add').textContent='Research doctor';
 if(kept.length)formNote('New doctor: the details of '+old.name+' were cleared.')
};
function formNote(t){$('lead-error').textContent=t;$('lead-error').hidden=false}
$('plus').onclick=$('start').onclick=$('edit').onclick=()=>openLead();
// Sheets quotes a cell that contains line breaks. Flatten it so the row stays on one line.
function flat(s){return s.trimEnd().replace(/(^|\t)"((?:[^"]|"")*)"(?=\t|$)/g,(all,tab,cell)=>tab+cell.replace(/""/g,'"').replace(/\s+/g,' '))}
$('row').oninput=()=>{
 const row=flat($('row').value),c=row.split('\t').map(x=>x.trim());
 if(c.length<10||row.includes('\n'))return;
 // Date, SPOC, Name, Category, Experience, Facility, Staff, Phone, Email, City, Status, Next action, Remarks
 const cells={name:c[2],category:c[3],experience:c[4],facility:c[5],staff:c[6],city:c[9],status:c[10],notes:c[12]};
 FIELDS.forEach(id=>$(id).value=cells[id]||'');$('row').value=''
};
$('lead-form').onsubmit=async e=>{
 e.preventDefault();
 const problem=formNote;
 if(!ready){$('details').close();return notReady()}
 if(pending.has(current.id))return problem('Wait for the current reply first.');
 const next={};FIELDS.forEach(id=>next[id]=mask($(id).value.trim()));
 if(!next.name)return problem('Enter the doctor or facility name.');
 // The same name in another place or specialty may be another person. Filling an empty field is only a correction.
 const old=current.lead,differs=id=>old[id].toLowerCase()!==next[id].toLowerCase(),place=['clinic','city','category'];
 const same=old&&!differs('name')&&!place.some(id=>old[id]&&differs(id));
 $('details').close();
 // Notes written about the earlier person must not follow a changed city, clinic or specialty.
 if(old&&!same&&next.notes===old.notes)next.notes='';
 // A different doctor always gets a separate chat. The old chat stays in the list.
 if(current.view.length&&!same&&!await newChat(current.temp))return;
 const update=same&&Store.turns(current).length&&!place.some(differs);
 if(!update)current.evidence=null;
 current.lead=next;
 return ask(current,update?'I updated the status or visit notes for '+next.name+'. Use the notes, update the lead priority and tell me what to do next.'
 :'Research '+next.name+' and show how DKAI matches.',update?'update':'research')
};

// ---------- start ----------
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'){if(menuOwner)closeMenu();else if(narrow.matches&&!$('shade').hidden)sidebar(false)}
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();sidebar(true);if($('find-box').hidden)$('search').onclick();else $('find').focus()}
 if((e.ctrlKey||e.metaKey)&&e.shiftKey&&e.key.toLowerCase()==='o'){e.preventDefault();newChat()}
});
addEventListener('storage',e=>{if(e.key==='dkai.theme')Theme.apply()});
Store.tabs.onmessage=({data})=>{
 if(data.reload)return location.reload();
 const mine=Store.sync(data).includes(current.id),s=Store.get(current.id);
 // Keep this tab's copy while it is waiting for a reply.
 if(mine&&pending.has(current.id))Store.save(current);
 else if(mine){current=s||Store.blank();return draw()}
 drawList()
};
addEventListener('beforeunload',e=>{if(current.temp&&current.view.length)e.preventDefault()});

// ---------- log in and sign up ----------
let joining=false,invite=false;
function authMode(join){
 joining=join;$('auth-title').textContent=join?'Create your account':'Welcome back';
 $('auth-text').textContent=join?'The chats you have now will move into your account.':'Your chats on this browser will move into your account.';
 $('auth-name-row').hidden=$('auth-phone-row').hidden=!join;$('auth-code-row').hidden=!join||!invite;$('auth-send').textContent=join?'Sign up':'Log in';
 $('auth-password').setAttribute('autocomplete',join?'new-password':'current-password');$('auth-hint').hidden=!join;
 $('auth-other').textContent=join?'Already have an account?':'New here?';$('auth-switch').textContent=join?'Log in':'Sign up';$('auth-error').hidden=true
}
function authError(t){$('auth-error').textContent=t;$('auth-error').hidden=false}
function openAuth(join){authMode(join);$('auth-password').value='';if(!$('auth').open)$('auth').showModal();$(join?'auth-name':'auth-email').focus()}
$('guest-login').onclick=()=>openAuth(false);$('guest-signup').onclick=()=>openAuth(true);
$('auth-switch').onclick=()=>{authMode(!joining);$(joining?'auth-name':'auth-email').focus()};
$('auth-show').onclick=()=>{const show=$('auth-password').type==='password';$('auth-password').type=show?'text':'password';$('auth-show').textContent=show?'Hide':'Show';$('auth-show').setAttribute('aria-pressed',String(show))};
$('auth-form').onsubmit=async e=>{
 e.preventDefault();if($('auth-send').disabled)return;
 const name=$('auth-name').value.trim(),email=$('auth-email').value.trim(),phone=$('auth-phone').value.trim(),password=$('auth-password').value;
 if(joining&&!name)return authError('Enter your name.');
 if(!email||!password)return authError('Enter your email and password.');
 if(joining&&phone.replace(/\D/g,'').length<8)return authError('Enter your phone number.');
 if(joining&&password.length<8)return authError('Use a password with at least 8 characters.');
 if(joining&&invite&&!$('auth-code').value.trim())return authError('Enter your invite code.');
 $('auth-send').disabled=true;$('auth-error').hidden=true;
 try{
 const d=await Api.post(joining?'/signup':'/login',joining?{name,email,phone,password,code:$('auth-code').value.trim()}:{email,password});
 await enter(d.user);$('auth-password').value='';$('auth').close();$('q').focus();Store.tabs.postMessage({reload:true})
 }catch(err){authError(err instanceof TypeError?'Could not reach the app. Check your internet and try again.':err.message)}
 $('auth-send').disabled=false
};
// The bottom left corner shows the login card to a guest, and the account to everyone else.
function drawAccount(){
 const u=Api.user;$('guest').hidden=!!u;$('settings').hidden=!u;
 if(u){$('user-name').textContent=u.name;$('avatar').textContent=[...u.name][0].toUpperCase();$('settings').title=u.email}
}
Api.expired=()=>{
 // The account's chats leave the page, so they can never end up in another account. The unsent question is kept.
 const last=pending.has(current.id)&&current.view.at(-1);
 Api.user=null;pending.forEach(job=>job.control.abort());pending.clear();drafts.clear();unread.clear();
 Store.loadLocal();current=Store.blank();$('q').value=last?.text||'';drawAccount();draw();fit();
 openAuth(false);authError('You were logged out. Log in again to continue.')
};
// The open chat, and any reply still on its way, carry on inside the account.
async function enter(user){
 const {moved,left}=await Store.join(user);
 drawAccount();drawTop();drawList();
 if(left)toast('Some chats could not be moved yet. They are safe in this browser and will be tried again next time.');
 else if(moved)toast(moved===1?'Your chat is now in your account.':'Your '+moved+' chats are now in your account.');
 // Accounts made before the phone number was needed are asked for it once in each browser session.
 if(user.phone==='')setTimeout(()=>{try{if(sessionStorage.getItem('dkai.asked'))return;sessionStorage.setItem('dkai.asked','1')}catch{}openMine()})
}
// Name and phone number of the account, shown at the end of a presentation.
function openMine(){
 const u=Api.user;if(!u)return;$('mine-name').value=u.name;$('mine-phone').value=u.phone||'';$('mine-email').value=u.email;$('mine-error').hidden=true;$('mine-save').disabled=false;
 $('mine-close').textContent=u.phone?'Cancel':'Later';if(!$('mine').open)$('mine').showModal();$(u.phone?'mine-name':'mine-phone').focus()
}
$('mine-form').onsubmit=async e=>{
 e.preventDefault();if($('mine-save').disabled)return;$('mine-save').disabled=true;$('mine-error').hidden=true;
 try{Api.user=(await Api.post('/profile',{name:$('mine-name').value,phone:$('mine-phone').value})).user;$('mine').close();drawAccount();draw();toast('Your details are saved.')}
 catch(err){$('mine-error').textContent=err instanceof TypeError?'Could not reach the app. Check your internet and try again.':err.message;$('mine-error').hidden=false}
 $('mine-save').disabled=false
};

sidebar(!narrow.matches);authMode(false);Store.loadLocal();
(async()=>{
 try{
 const d=await (await fetch('/me')).json();
 ready=d.configured;invite=!!d.invite;Api.mail=!!d.mail;
 if(d.guest_messages!=null)$('guest-text').textContent='Guests can send '+d.guest_messages+' messages a day. Log in to continue without this limit. The chats you have now will move with you.';
 $('state').textContent=ready?'Connected':'API key needed';$('state-dot').classList.toggle('off',!ready);
 if(d.user)await enter(d.user);
 else if(d.offline)toast('Accounts are not available right now. You can chat as a guest. Refresh later to see your saved chats.')
 }catch{toast('Could not reach the app. Start it again and refresh this page.')}
 document.body.classList.remove('starting');drawAccount();draw();fit();$('q').focus()
})();
