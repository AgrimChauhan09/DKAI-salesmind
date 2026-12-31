// Page tests with a small stand-in for the browser. No network and no credits. Run: node tests/test_ui.js
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const files=['store.js','render.js','ui.js'].map(f=>fs.readFileSync(path.join(__dirname,'..','web',f),'utf8'));
class Element{
 constructor(tag){this.type='password';this.tag=tag;this.value='';this.hidden=false;this.style={};this.dataset={};this.attributes={};this.children=[];this.scrollHeight=40;this.scrollTop=0;this.clientHeight=0;const c=new Set();this.classList={toggle:(n,on)=>on?c.add(n):c.delete(n),add:n=>c.add(n),remove:n=>c.delete(n),contains:n=>c.has(n)}}
 append(...n){this.children.push(...n)} replaceChildren(...n){this.children=n}
 setAttribute(k,v){this.attributes[k]=v} addEventListener(){} contains(){return false} getBoundingClientRect(){return {left:0,top:0,bottom:0}}
 focus(){} select(){} scrollIntoView(){} scrollTo(){} showModal(){this.open=true} close(v=''){this.open=false;this.returnValue=v;this.onclose?.()}
 requestSubmit(){return this.onsubmit({preventDefault(){}})}
 get firstChild(){return this.children[0]}
 get text(){return (this.textContent||'')+this.children.map(c=>typeof c==='string'?c:c.text).join('')}
 all(test){return this.children.flatMap(c=>typeof c==='string'?[]:[...(test(c)?[c]:[]),...c.all(test)])}
}
const bot=(answer,more={})=>({answer,sources:[],suggestions:['What next?'],known:[],memory:{},...more});
// The stand-in server keeps chats per page. Pass earlier server chats and old browser records to start with.
function page({rules={},chats=[],local={},user={id:1,name:'Asha',email:'a@example.org'}}={}){
 const nodes={},calls=[],store=new Map(Object.entries(local)),server=new Map(chats.map(c=>[c.id,c])),posts=[],tab={postMessage(m){(this.sent??=[]).push(m)}},listeners={};let full=false,me=user,moved=0;
 const $=id=>nodes[id]??=new Element(id);
 const localStorage={get length(){return store.size},key:i=>[...store.keys()][i],getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)};
 const answer=(status,d)=>Promise.resolve({ok:status===200,status,json:async()=>JSON.parse(JSON.stringify(d))});
 const fetch=(url,o)=>{
 const body=o&&JSON.parse(o.body);if(o)posts.push([url,body]);
 if(url==='/me')return answer(200,{configured:true,user:me,...rules});
 if(url==='/chats')return answer(200,[...server.values()]);
 if(url==='/login'||url==='/signup')return body.password==='wrong-pass'?answer(403,{error:'Wrong email or password.'}):answer(200,{user:me={id:1,name:body.name||'Asha',email:body.email}});
 if(url==='/logout'){me=null;return answer(200,{})}
 if(url!=='/chat'&&((full===true||full==='save'&&url==='/chats/save')||body.user!==me?.id))return answer(full?500:401,{error:'No'});
 if(url==='/chats/save'){server.set(body.chat.id,body.chat);return answer(200,{})}
 if(url==='/chats/remove'){body.ids.forEach(i=>server.delete(i));return answer(200,{})}
 return ask(o)};
 const ask=o=>new Promise((yes,no)=>{
 calls.push({body:JSON.parse(o.body),reply:(d,ok=true)=>yes({ok,status:ok?200:502,json:async()=>d}),fail:no,
 stream(){let next;const queue=[],push=x=>{if(next){next(x);next=null}else queue.push(x)};
 yes({ok:true,status:200,headers:{get:()=>'text/event-stream; charset=utf-8'},body:{getReader:()=>({read:()=>new Promise((y,n)=>{o.signal.addEventListener('abort',()=>n(Error('x')));queue.length?y(queue.shift()):next=y})})}});
 return {raw:b=>push({value:b}),send:d=>push({value:Buffer.from('data: '+JSON.stringify(d)+'\n\n')}),end:()=>push({done:true})}}});
 o.signal.addEventListener('abort',()=>no(Object.assign(Error('x'),{name:'AbortError'})))});
 $('details').open=$('sure').open=$('auth').open=false;
 const context=vm.createContext({document:{getElementById:$,createElement:t=>new Element(t),createElementNS:(n,t)=>new Element(t),documentElement:new Element('html'),body:new Element('body'),addEventListener(){}},
 localStorage,fetch,BroadcastChannel:function(){return tab},location:{reload(){moved++}},URL,TextDecoder,AbortController,crypto,console,navigator:{},setInterval(){},setTimeout(){},clearTimeout(){},matchMedia:()=>({matches:false}),addEventListener:(n,f)=>listeners[n]=f,innerWidth:1000,innerHeight:800});
 files.forEach(f=>vm.runInContext(f,context));
 const saved=()=>[...server.values()];
 const rows=()=>$('chats').children.filter(c=>c.className?.startsWith('chat'));
 return {$,calls,store,server,posts,tab,body:context.document.body,reloads:()=>moved,saved,rows,listeners,fill:v=>full=v,settle:async()=>{for(let i=0;i<8;i++)await new Promise(r=>setImmediate(r))},
 async lead(v){$('plus').onclick();for(const [k,x] of Object.entries(v)){$(k).value=x;$(k).onchange?.()}$('lead-form').onsubmit({preventDefault(){}});await this.settle()},
 async say(t){$('q').value=t;$('form').onsubmit({preventDefault(){}});await this.settle()},
 async answer(i,d){calls[i].reply(d);await this.settle()},
 async open(name){rows().find(r=>r.children[0].text===name).children[0].onclick();await this.settle()},
 end(){me=null},async auth(v){for(const [k,x] of Object.entries(v))this.$('auth-'+k).value=x;this.$('auth-form').onsubmit({preventDefault(){}});await this.settle()},
 async yes(ok=true){$('sure').close(ok?'yes':'');await this.settle()}}
}
const strings=o=>JSON.stringify(o);
const tests={
 async 'sheet row import, private columns dropped, one lead only'(){
 const p=page();await p.settle();p.$('plus').onclick();
 p.$('row').value='date\trep\tDemo Doctor\tDentist\t2\tClinic\t4\t9999999999\temail@example.org\tLondon\tTrial\t01/01/2027\t"Busy,\nasked ""price"" today"';p.$('row').oninput();
 p.$('lead-form').onsubmit({preventDefault(){}});await p.settle();
 const {name,category,facility,experience,city,status,notes}=p.calls[0].body.lead;
 assert.deepEqual([name,category,facility,experience,city,status,notes],['Demo Doctor','Dentist','Clinic','2','London','Trial','Busy, asked "price" today']);
 assert.equal(p.calls[0].body.action,'research');assert.doesNotMatch(strings(p.calls[0].body)+strings(p.saved()),/99999|email@/)
 },
 async 'reply is drawn safely with score and sources'(){
 const p=page();await p.settle();await p.lead({name:'Dr A'});
 await p.answer(0,bot('## Example\n- **Check** [W3] <script>x</script> [bad](https://evil.example/a)',{sources:[{id:'W3',url:'https://good.example/',title:'Good'},{id:'W4',url:'javascript:alert(1)',title:'Bad'}],
 assessment:{score:71,low:50,high:80,confidence:'Medium',verdict:'High priority',identity:'strong',identity_label:'Strong match',factors:[{label:'Fit',value:1,reason:'Match',sources:[]},{label:'AI',value:null,reason:'None',sources:[]}],products:[],evidence:{identity:'strong'}}}));
 const links=p.$('feed').all(n=>n.href).map(n=>n.href);
 assert.deepEqual([...new Set(links)],['https://good.example/']);assert.match(p.$('feed').text,/<script>x<\/script>/);assert.match(p.$('feed').text,/LEAD PRIORITY71\/100/);assert.doesNotMatch(p.$('feed').text,/fixed rules/)
 },
 async 'follow-up uses only its own chat'(){
 const p=page();await p.settle();
 await p.lead({name:'Dr A',city:'Silvassa'});await p.answer(0,bot('Answer A',{known:[{id:'W1',url:'https://a.example',title:'A'}],memory:{stage:'Trial'}}));
 await p.lead({name:'Dr B',city:'Vadodara'});
 assert.deepEqual([p.calls[1].body.messages.length,p.calls[1].body.sources,p.calls[1].body.memory,p.calls[1].body.previous],[1,[],{},null]);
 await p.answer(1,bot('Answer B',{memory:{stage:'Demo'}}));
 await p.open('Dr A, Silvassa');await p.say('What next?');
 const b=p.calls[2].body;assert.equal(b.lead.name,'Dr A');assert.equal(b.memory.stage,'Trial');assert.equal(b.sources[0].id,'W1');assert.equal(b.messages.length,3);assert.doesNotMatch(strings(b),/Dr B|Answer B|Vadodara/)
 },
 async 'late replies land in their own chats'(){
 const p=page();await p.settle();
 await p.lead({name:'Dr A'});p.$('new').onclick();await p.settle();await p.lead({name:'Dr B'});
 await p.answer(0,bot('Late answer A'));
 assert.doesNotMatch(p.$('feed').text,/Late answer A/);
 assert.equal(p.saved().find(s=>s.title==='Dr A').view[1].d.answer,'Late answer A');assert.equal(p.saved().find(s=>s.title==='Dr B').view.length,1);
 assert.ok(p.rows().find(r=>r.children[0].text==='Dr A').all(n=>n.className==='dot').length);
 await p.open('Dr A');assert.match(p.$('feed').text,/Late answer A/);assert.equal(p.rows()[1].all(n=>n.className==='dot').length+p.rows()[0].all(n=>n.className==='dot').length,0)
 },
 async 'same name in another city is a new chat, a filled gap is not'(){
 const p=page();await p.settle();
 await p.lead({name:'Dr Sagar',city:'Silvassa'});await p.answer(0,bot('One'));
 await p.lead({clinic:'Main Road'});assert.equal(p.saved().length,1);assert.equal(p.calls[1].body.action,'research');await p.answer(1,bot('Two'));
 await p.lead({notes:'Wants a trial'});assert.equal(p.calls[2].body.action,'update');assert.equal(p.calls[2].body.messages.length,5);await p.answer(2,bot('Three'));
 await p.lead({city:'Vadodara'});assert.equal(p.saved().length,2);assert.equal(p.calls[3].body.messages.length,1)
 },
 async 'details of one doctor never carry over to the next'(){
 const p=page();await p.settle();await p.lead({name:'Dr A',city:'Surat',experience:'12',notes:'Private remark'});await p.answer(0,bot('One'));
 await p.lead({name:'Dr B'});assert.equal(Object.values(p.calls[1].body.lead).join(''),'Dr B');await p.answer(1,bot('Two'));
 await p.open('Dr A, Surat');await p.lead({city:'Pune'});assert.equal(p.calls[2].body.lead.notes,'')
 },
 async 'chats survive a refresh, damaged records are skipped'(){
 const p=page();await p.settle();await p.lead({name:'Dr A'});await p.answer(0,bot('Saved answer',{memory:{stage:'Trial'}}));
 const q=page({chats:[...p.saved(),{id:'x',view:5}]});await q.settle();
 assert.equal(q.rows().length,1);await q.open('Dr A');assert.match(q.$('feed').text,/Saved answer/);await q.say('Next');assert.equal(q.calls[0].body.memory.stage,'Trial')
 },
 async 'refused messages stay out of the context'(){
 const p=page();await p.settle();await p.lead({name:'Dr A'});await p.answer(0,bot('Fine'));await p.say('bad request');await p.answer(1,bot('I can’t',{refused:true,known:undefined,memory:undefined}));
 await p.say('Good question');assert.doesNotMatch(strings(p.calls[2].body.messages),/bad request/)
 },
 async 'errors keep the question and can be retried'(){
 const p=page();await p.settle();await p.lead({name:'Dr A'});p.calls[0].reply({error:'Rate limit reached.'},false);await p.settle();
 assert.match(p.$('feed').text,/Rate limit reached/);p.$('feed').all(n=>n.tag==='button'&&n.text==='Try again')[0].onclick();await p.settle();
 assert.equal(p.calls[1].body.action,'research');assert.equal(p.calls[1].body.messages.length,1);await p.answer(1,bot('Now fine'));assert.equal(p.saved()[0].view.length,2)
 },
 async 'live text is shown, then replaced by the final reply'(){
 const p=page();await p.settle();await p.lead({name:'Dr A'});assert.equal(p.calls[0].body.stream,true);
 const s=p.calls[0].stream();s.send({step:'Searching the web'});await p.settle();assert.match(p.$('feed').text,/Searching the web/);
 // One piece cut in the middle of a character.
 const b=Buffer.from('data: {"text":"## Hé\\n| x | y |\\n| half"}\n\n'),cut=b.indexOf(0xc3)+1;s.raw(b.subarray(0,cut));await p.settle();s.raw(b.subarray(cut));await p.settle();
 assert.equal(p.$('feed').all(n=>n.tag==='h3')[0].text,'Hé');assert.doesNotMatch(p.$('feed').text,/half/);assert.equal(p.saved()[0].view.length,1);
 p.$('new').onclick();await p.settle();s.send({text:' row |\n'});await p.settle();assert.doesNotMatch(p.$('feed').text,/half/);
 await p.open('Dr A');assert.match(p.$('feed').text,/half row/);
 s.send({done:bot('Final [W1]',{sources:[{id:'W1',url:'https://a.example',title:'A'}]})});await p.settle();
 assert.match(p.$('feed').text,/Final/);assert.doesNotMatch(p.$('feed').text,/half row/);assert.equal(p.saved()[0].view[1].d.answer,'Final [W1]')
 },
 async 'a live reply that breaks can be retried, and stop keeps its text'(){
 const p=page();await p.settle();await p.lead({name:'Dr A'});
 let s=p.calls[0].stream();s.send({text:'Some'});s.send({error:'Broken'});await p.settle();assert.match(p.$('feed').text,/Broken/);
 p.$('feed').all(n=>n.tag==='button'&&n.text==='Try again')[0].onclick();await p.settle();
 s=p.calls[1].stream();s.end();await p.settle();assert.match(p.$('feed').text,/stopped early/);
 p.$('feed').all(n=>n.tag==='button'&&n.text==='Try again')[0].onclick();await p.settle();
 s=p.calls[2].stream();s.send({text:'Useful start'});await p.settle();p.$('form').onsubmit({preventDefault(){}});await p.settle();
 assert.match(p.$('feed').text,/Useful start/);assert.equal(p.saved()[0].view[1].d.partial,true)
 },
 async 'stop ends the wait and ignores a late reply'(){
 const p=page();await p.settle();await p.lead({name:'Dr A'});p.$('form').onsubmit({preventDefault(){}});await p.settle();
 assert.match(p.$('feed').text,/Stopped waiting/);assert.equal(p.saved()[0].view.length,1);await p.say('Again');assert.equal(p.calls.length,2)
 },
 async 'rename and delete need the right confirmation'(){
 const p=page();await p.settle();await p.lead({name:'Dr A'});await p.answer(0,bot('One'));
 const act=label=>{p.rows()[0].children[1].onclick({stopPropagation(){}});p.$('menu').children.find(b=>b.text===label).onclick()};
 act('Rename');const input=p.rows()[0].children[0];input.value='Heart lead';input.onkeydown({key:'Enter'});await p.settle();assert.equal(p.saved()[0].title,'Heart lead');
 await p.lead({notes:'x'});assert.equal(p.saved()[0].title,'Heart lead');await p.answer(1,bot('Two'));
 act('Delete');await p.yes(false);assert.equal(p.saved().length,1);act('Delete');await p.yes();assert.equal(p.saved().length,0);assert.equal(p.$('feed').children.length,0)
 },
 async 'deleting a waiting chat never brings it back'(){
 const p=page();await p.settle();await p.lead({name:'Dr A'});p.rows()[0].children[1].onclick({stopPropagation(){}});p.$('menu').children[1].onclick();await p.yes();await p.answer(0,bot('Late'));assert.equal(p.saved().length,0)
 },
 async 'temporary chats are never saved'(){
 const p=page();await p.settle();p.$('temp').onclick();await p.settle();await p.lead({name:'Dr Secret'});await p.answer(0,bot('Hidden'));
 assert.equal(p.saved().length,0);assert.equal(p.rows().length,0);assert.match(p.$('feed').text,/Hidden/);
 p.$('new').onclick();await p.settle();await p.yes(false);assert.match(p.$('feed').text,/Hidden/);p.$('new').onclick();await p.settle();await p.yes();assert.equal(p.$('feed').children.length,0)
 },
 async 'search finds names and message text'(){
 const p=page();await p.settle();await p.lead({name:'Dr A'});await p.answer(0,bot('Uses an ECG tool'));await p.lead({name:'Dr B'});await p.answer(1,bot('Nothing'));
 p.$('find').value='ecg';p.$('find').oninput();assert.deepEqual(p.rows().map(r=>r.text),['Dr A']);p.$('find').value='zzz';p.$('find').oninput();assert.match(p.$('chats').text,/No chats found/)
 },
 async 'unsent text stays with its chat'(){
 const p=page();await p.settle();await p.lead({name:'Dr A'});await p.answer(0,bot('One'));p.$('q').value='half typed';p.$('new').onclick();await p.settle();assert.equal(p.$('q').value,'');await p.open('Dr A');assert.equal(p.$('q').value,'half typed')
 },
 async 'another tab can delete or change a chat'(){
 const p=page();await p.settle();await p.lead({name:'Dr A'});await p.answer(0,bot('One'));const id=p.saved()[0].id;
 p.tab.onmessage({data:{gone:[id],user:1}});assert.equal(p.rows().length,0);assert.equal(p.$('feed').children.length,0)
 },
 async 'a failed save warns and keeps the chat on screen'(){
 const p=page();await p.settle();p.fill(true);await p.lead({name:'Dr A'});await p.answer(0,bot('Still here'));assert.match(p.$('toast').textContent,/could not be saved/);assert.match(p.$('feed').text,/Still here/)
 },
 async 'new doctor offer opens a separate chat'(){
 const p=page();await p.settle();await p.lead({name:'Dr A'});await p.answer(0,bot('One'));await p.say('Now Dr B');await p.answer(1,bot('Separate',{refused:true,new_doctor:'Dr B',suggestions:[]}));
 p.$('feed').all(n=>n.tag==='button'&&/Start new chat/.test(n.text))[0].onclick();await p.settle();assert.equal(p.$('name').value,'Dr B');assert.equal(p.$('city').value,'');assert.equal(p.$('feed').children.length,0)
 },
 async 'keys are not sent'(){
 const p=page();await p.settle();await p.say('my key pplx-abcdefghijkl');assert.equal(p.calls.length,0)
 },
 async 'a pasted row goes straight to the bot, without the form'(){
 const row='07/12/2026    Himanshu Sharma    dr manoj parmar    consulting physician    23    Specialty Hospital    10-20    9824076807    dr manojparmar23@gmail.com    vadodara    Trial in Progress    10/12/2026';
 const p=page();await p.settle();await p.say(row);
 assert.equal(p.$('details').open,false);assert.equal(p.$('q').onpaste,undefined);
 const sent=p.calls[0].body.messages[0].content;assert.match(sent,/ 23 .*10-20 .*vadodara .*10\/12\/2026/);assert.doesNotMatch(strings([...p.posts,...p.saved()])+p.$('feed').text,/9824076807|gmail/);
 await p.answer(0,bot('Brief',{lead:{name:'Dr Manoj Parmar',city:'Vadodara',category:'Consulting Physician'}}));
 assert.equal(p.saved()[0].title,'Dr Manoj Parmar, Vadodara');assert.equal(p.$('current').hidden,false);await p.say('Next?');assert.equal(p.calls[1].body.lead.name,'Dr Manoj Parmar')
 },
 async 'a row for another doctor moves to its own chat'(){
 const p=page();await p.settle();await p.lead({name:'Dr A'});await p.answer(0,bot('One'));await p.say('dr b dentist surat');
 await p.answer(1,bot('Separate',{refused:true,new_doctor:'Dr B',new_lead:{name:'Dr B',city:'Surat'},action:'research'}));
 const b=p.calls[2].body;assert.deepEqual([b.lead.name,b.action,b.messages.length],['Dr B','research',1]);assert.equal(p.saved().find(s=>s.title==='Dr A').view.length,2);await p.answer(2,bot('Two'));assert.match(p.$('feed').text,/Two/);assert.doesNotMatch(p.$('feed').text,/One/)
 },
 async 'a guest can chat, and the chats stay in the browser'(){
 const p=page({user:null});await p.settle();assert.equal(p.$('guest').hidden,false);assert.equal(p.$('settings').hidden,true);assert.ok(!p.$('auth').open);
 await p.lead({name:'Dr A'});await p.answer(0,bot('Guest answer'));assert.equal(p.saved().length,0);assert.ok(!p.posts.some(x=>x[0].startsWith('/chats')));
 const q=page({user:null,local:Object.fromEntries(p.store)});await q.settle();await q.open('Dr A');assert.match(q.$('feed').text,/Guest answer/);
 q.rows()[0].children[1].onclick({stopPropagation(){}});q.$('menu').children[1].onclick();await q.yes();assert.equal(q.store.size,0)
 },
 async 'signing up moves guest chats by itself, even with a reply on its way'(){
 const p=page({user:null});await p.settle();await p.lead({name:'Dr A'});await p.answer(0,bot('One'));await p.lead({name:'Dr B'});
 p.$('guest-signup').onclick();await p.auth({name:'Ravi',email:'r@example.org',phone:'98765 43210',password:'example-pass'});
 assert.equal(p.$('auth').open,false);assert.equal(p.$('user-name').textContent,'Ravi');assert.equal(p.$('guest').hidden,true);
 assert.deepEqual(p.saved().map(s=>s.title).sort(),['Dr A','Dr B']);assert.equal([...p.store.keys()].filter(k=>k.startsWith('dkai.chat')).length,0);
 await p.answer(1,bot('Late'));assert.match(p.$('feed').text,/Late/);assert.equal(p.saved().find(s=>s.title==='Dr B').view[1].d.answer,'Late')
 },
 async 'logging in adds guest chats to the ones already in the account'(){
 const p=page({user:null,chats:[{id:'s1',title:'In account',updated:1,view:[]}]});await p.settle();assert.equal(p.rows().length,0);await p.lead({name:'Dr A'});await p.answer(0,bot('One'));
 p.$('guest-login').onclick();await p.auth({email:'a@example.org',password:'example-pass'});assert.deepEqual(p.rows().map(r=>r.text),['Dr A','In account'])
 },
 async 'chats that cannot be moved stay in the browser'(){
 const p=page({user:null});await p.settle();await p.lead({name:'Dr A'});await p.answer(0,bot('One'));p.fill('save');p.$('guest-login').onclick();await p.auth({email:'a@example.org',password:'example-pass'});
 assert.equal(p.saved().length,0);assert.equal([...p.store.keys()].length,1);assert.equal(p.rows().length,1)
 },
 async 'wrong password, short password and log out'(){
 const p=page({user:null});await p.settle();p.$('guest-login').onclick();await p.auth({email:'a@example.org',password:'wrong-pass'});assert.match(p.$('auth-error').textContent,/Wrong email/);assert.equal(p.$('auth').open,true);
 p.$('auth-switch').onclick();const n=p.posts.length;await p.auth({name:'Ravi',password:'example-pass'});assert.equal(p.posts.length,n);assert.match(p.$('auth-error').textContent,/phone number/);await p.auth({phone:'98765 43210',password:'short'});assert.equal(p.posts.length,n);await p.auth({password:'example-pass'});
 p.$('settings').onclick({stopPropagation(){}});p.$('menu').children.find(b=>b.text==='Log out').onclick();await p.settle();assert.equal(p.posts.at(-1)[0],'/logout');assert.equal(p.reloads(),1)
 },
 async 'an ended login never leaks account chats to the guest'(){
 const p=page();await p.settle();await p.lead({name:'Dr A'});await p.answer(0,bot('Private'));p.end();await p.say('Next question');
 assert.equal(p.$('auth').open,true);assert.equal(p.rows().length,0);assert.equal(p.$('feed').children.length,0);assert.equal(p.$('q').value,'Next question');assert.equal(p.store.size,0)
 },
 async 'online: guest limit asks for login, sign up needs the invite code'(){
 const p=page({user:null,rules:{invite:true,guest_messages:3}});await p.settle();assert.match(p.$('guest-text').textContent,/3 messages/);
 await p.say('Hello');p.calls[0].reply({error:'You have used the free guest messages.',login:true},false);await p.settle();assert.equal(p.$('auth').open,true);assert.match(p.$('auth-error').textContent,/free guest/);
 p.$('auth-switch').onclick();assert.equal(p.$('auth-code-row').hidden,false);const n=p.posts.length;await p.auth({name:'Ravi',email:'r@example.org',phone:'98765 43210',password:'example-pass'});assert.equal(p.posts.length,n);
 await p.auth({code:'team-code'});assert.equal(p.posts.find(x=>x[0]==='/signup')[1].code,'team-code');assert.equal(p.$('auth').open,false);
 p.$('feed').all(n=>n.tag==='button'&&n.text==='Try again')[0].onclick();await p.settle();assert.equal(p.calls[1].body.user,1)
 },
 async 'quote marks inside table cells are cleaned, years are shown once'(){
 const p=page();await p.settle();await p.lead({name:'Dr A',experience:'12 years'});await p.answer(0,bot('| Time | Say |\n|---|---|\n| 0:45 | > Hello, Doctor.<br>> Ready? |'));
 assert.equal(p.$('feed').all(n=>n.tag==='td')[1].text,'Hello, Doctor. Ready?');assert.match(p.$('who').textContent,/12 years$/);await p.lead({experience:'12'});assert.match(p.$('who').textContent,/12 yrs$/)
 },
 async 'every id used by the scripts exists once in the page'(){
 const html=fs.readFileSync(path.join(__dirname,'..','web','index.html'),'utf8'),ids=[...html.matchAll(/ id="([^"]+)"/g)].map(m=>m[1]),code=files.join('\n');
 assert.equal(new Set(ids).size,ids.length);
 for(const [,id] of code.matchAll(/\$\('([^']+)'\)/g))assert(ids.includes(id),id);
 for(const [,n] of code.matchAll(/icon\([^,()]+(?:\([^)]*\))?,'([a-z]+)'\)/g))assert(ids.includes('i-'+n),n);
 for(const [,n] of html.matchAll(/href="#([^"]+)"/g))assert(ids.includes(n),n)
 }
};
(async()=>{
 let bad=0;
 for(const [name,run] of Object.entries(tests))try{await run()}catch(e){bad++;console.error('FAIL',name,'\n',e.stack.split('\n').slice(0,6).join('\n'))}
 console.log(Object.keys(tests).length-bad+' of '+Object.keys(tests).length+' page tests passed');process.exit(bad?1:0)
})();
