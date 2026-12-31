// Agent Mode in the page, with a stand-in browser and server. No network. Run: node tests/test_agent_ui.js
const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const web=f=>fs.readFileSync(path.join(__dirname,'..','web',f),'utf8'),files=['store.js','render.js','ui.js','pitch.js','agent.js'].map(web);
class Element{
 constructor(tag){this.tag=tag;this.value='';this.hidden=false;this.style={};this.dataset={};this.attributes={};this.children=[];this.scrollHeight=40;this.scrollTop=0;this.clientHeight=0;const c=new Set();this.classList={toggle:(n,on)=>on?c.add(n):c.delete(n),add:n=>c.add(n),remove:n=>c.delete(n),contains:n=>c.has(n)}}
 append(...n){this.children.push(...n)} replaceChildren(...n){this.children=n} setAttribute(k,v){this.attributes[k]=v} addEventListener(){} contains(){return false} getBoundingClientRect(){return {left:0,top:0,bottom:0}}
 focus(){} select(){} scrollIntoView(){} scrollTo(){} remove(){} showModal(){this.open=true} close(v=''){this.open=false;this.returnValue=v;this.onclose?.()} click(){this.clicked=(this.clicked||0)+1;return this.onclick?.({stopPropagation(){}})}
 get firstChild(){return this.children[0]} get text(){return (this.textContent||'')+this.children.map(c=>typeof c==='string'?c:c.text).join('')}
 all(test){return this.children.flatMap(c=>typeof c==='string'?[]:[...(test(c)?[c]:[]),...c.all(test)])}
}
const lead=(n,more={})=>({id:'L'+n,name:'Dr Lead '+n,bucket:'qualified',why:[],specialties:['Cardiologist'],roles:['Owner'],experience:12,facility:'Clinic '+n,type:'Clinic',locality:'Alkapuri',city:'Vadodara',state:'Gujarat',contacts:[{type:'phone',show:'+91 98250 1000'+n%10,value:'x',label:'Clinic reception',doubt:false}],score:{points:70,level:'High'},product:'Cardiovascular model',distance:null,source:'https://clinic'+n+'.example.in/',...more});
const list=(id,leads,more={})=>({id,kind:'leads',leads,existing:[],counts:{found:leads.length,qualified:leads.length,verify:0,existing:0,excluded:0,joined:0,unusable:0},request:['Cardiologist'],filters:[],log:['Read 3 pages'],coverage:[],sources:[],notes:[],limits:[],...more});
const full=x=>({...x,places:[{name:x.facility}],contact_list:[],outreach:'',qualifications:[],expertise:[],product_list:[],conflict_list:[],similar:[],missing:['Beds'],notes:[],facts:[{field:'specialty',value:'Cardiologist',label:'Officially published',sources:['https://clinic1.example.in/']}],factors:[],score:{points:70,level:'High'},identity:'High',next:'Call',opener:'?',directions:null});
const job=(more={})=>({state:'running',steps:['Planning the search','Exploring sources','Reading source pages'],at:1,now:'Exploring sources',log:['Searching Vadodara'],found:3,qualified:2,contacts:2,pages:5,checked:0,...more});
const running={session:'s1',running:true,job:job(),answer:'',blocks:[]},done=(answer,blocks,more={})=>({session:'s1',answer,blocks,suggestions:['Show only owners'],...more});
function page(server={},{geo,local={}}={}){
 const nodes={},posts=[],store=new Map(Object.entries(local)),$=id=>nodes[id]??=new Element(id);
 const answer=(status,d)=>Promise.resolve({ok:status===200,status,headers:{get:()=>'application/json'},json:async()=>JSON.parse(JSON.stringify(d)),blob:async()=>({})});
 const fetch=async(url,o)=>{
 const body=o&&JSON.parse(o.body);if(o)posts.push([url,body]);
 if(url==='/me')return answer(200,{configured:true,user:null});
 const act=server[url],r=typeof act==='function'?await act(body,posts.filter(p=>p[0]===url).length):act;
 if(r===undefined)return answer(404,{error:'Unexpected '+url});return r?.error?answer(r.status||400,r):answer(200,r)};
 const localStorage={get length(){return store.size},key:i=>[...store.keys()][i],getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)};
 const url=Object.assign(function(u){return new URL(u)},{createObjectURL:()=>'blob:x',revokeObjectURL(){}});
 const context=vm.createContext({document:{getElementById:$,createElement:t=>new Element(t),createElementNS:(n,t)=>new Element(t),documentElement:new Element('html'),body:new Element('body'),addEventListener(){}},localStorage,fetch,BroadcastChannel:function(){return{postMessage(){}}},location:{reload(){}},URL:url,TextDecoder,AbortController,crypto,console,navigator:{geolocation:geo},setInterval(){},setTimeout:f=>setImmediate(f),clearTimeout(){},matchMedia:()=>({matches:false}),addEventListener(){},innerWidth:1000,innerHeight:800,FileReader:class{readAsDataURL(){this.result='data:x;base64,QUJD';this.onload()}}});
 context.setTimeout=(f,ms)=>ms===1300?setImmediate(f):0;
 files.forEach(f=>vm.runInContext(f,context));
 const settle=async(n=40)=>{for(let i=0;i<n;i++)await new Promise(r=>setImmediate(r))};
 return {$,posts,settle,body:context.document.body,store,run:code=>vm.runInContext(code,context),sent:u=>posts.filter(p=>p[0]===u).map(p=>p[1]),
 async say(t){$('q').value=t;$('form').onsubmit({preventDefault(){}});await settle()},button:t=>$('feed').all(c=>c.tag==='button'&&c.text===t).at(-1),rows:()=>$('feed').all(c=>c.className==='a-name')}
}
const tests={
 async 'the button switches Agent Mode on and off, for this chat only'(){
 const p=page();await p.settle();assert.equal(p.$('agent').attributes['aria-pressed'],'false');
 p.$('agent').onclick();assert.equal(p.$('agent').attributes['aria-pressed'],'true');assert.ok(p.body.classList.contains('agent-on'));assert.match(p.$('q').placeholder,/Describe/);
 p.$('agent').onclick();assert.ok(!p.body.classList.contains('agent-on'));assert.match(p.$('q').placeholder,/Ask DKAI/)
 },
 async 'without Agent Mode a message goes to the normal chat'(){
 const p=page({'/chat':{answer:'Hi',sources:[],suggestions:[]}});await p.settle();await p.say('What is DKAI?');assert.equal(p.sent('/chat').length,1);assert.equal(p.sent('/leads/agent').length,0)
 },
 async 'one message searches, shows real progress and ends in a table'(){
 let release;const gate=new Promise(r=>release=r);
 const p=page({'/leads/agent':running,'/leads/state':async(b,n)=>n<2?{job:job({found:8}),reply:null}:(await gate,{job:job({state:'done'}),reply:done('I found **2 qualified leads**.',[list('b1',[lead(1),lead(2)])])})});
 await p.settle();p.$('agent').onclick();await p.say('Find cardiologists in Vadodara');
 assert.match(p.$('feed').text,/Exploring sources/);assert.match(p.$('feed').text,/8 leads found · 2 qualified · 2 with a checked contact · 5 pages read/);assert.match(p.$('feed').text,/Searching Vadodara/);
 const more=()=>p.$('feed').all(c=>c.tag==='details'&&/a-progress/.test(c.className))[0];assert.ok(!more().open,'the steps are folded');assert.doesNotMatch(more().all(c=>c.tag==='summary')[0].text,/leads found|Searching Vadodara/);
 release();await p.settle();assert.equal(p.rows().length,2);assert.match(p.$('feed').text,/2 qualified leads/);assert.ok(p.button('Download Excel'));
 assert.equal(p.$('feed').all(c=>['select','input'].includes(c.tag)).length,0,'no filters or checkboxes in the chat')
 },
 async 'leads are visible while the search is still running'(){
 let n=0;const p=page({'/leads/agent':running,'/leads/state':()=>++n<30?{job:job({preview:[lead(1),lead(2)]}),reply:null}:new Promise(()=>{})});await p.settle();p.$('agent').onclick();await p.say('x');assert.equal(p.rows().length,2);assert.match(p.$('feed').text,/Found so far/);assert.doesNotMatch([...p.store.values()].join(''),/Dr Lead/)
 },
 async 'a list is saved with its chat as the packed text only'(){
 const p=page({'/leads/agent':done('I found 1 lead.',[list('b1',[lead(1)])],{saved:'PACKED'})});await p.settle();p.$('agent').onclick();await p.say('x');
 assert.deepEqual(JSON.parse([...p.store.values()].find(v=>v.includes('PACKED'))).lists,{s1:'PACKED'});
 const saved=[...p.store.values()].join('');assert.match(saved,/I found 1 lead/);assert.doesNotMatch(saved,/98250|Dr Lead 1|Clinic 1/)
 },
 async 'a name opens the full profile with sources and actions'(){
 const p=page({'/leads/agent':done('ok',[list('b1',[lead(1)])]),'/leads/lead':full(lead(1))});await p.settle();p.$('agent').onclick();await p.say('x');
 p.rows()[0].onclick();await p.settle();assert.equal(p.rows()[0].attributes['aria-expanded'],'true');assert.match(p.$('feed').text,/Not known: Beds/);
 assert.ok(p.$('feed').all(c=>c.tag==='a'&&c.href==='https://clinic1.example.in/').length>=2);
 p.button('Sales pitch').onclick();await p.settle();const last=p.sent('/leads/agent').at(-1);assert.deepEqual([last.text,last.ids[0]],['Write a sales pitch for Dr Lead 1','L1'])
 },
 async 'Google Maps details load on a click and only when the server has a key'(){
 for(const maps of [true,false]){
 const p=page({'/leads/agent':done('ok',[list('b1',[lead(1)])]),'/leads/lead':{...full(lead(1)),maps},'/leads/place':{place:{name:'Dr Lead 1',about:'doctor',address:'Vadodara',phone:'1',same:false,rating:4.9,ratings:12,hours:[],url:'https://maps.google.com/?cid=1'}}});await p.settle();p.$('agent').onclick();await p.say('x');p.rows()[0].onclick();await p.settle();
 const b=p.button('Show Google Maps details');assert.equal(!!b,maps);assert.equal(p.sent('/leads/place').length,0);if(!maps)continue;b.onclick();await p.settle();assert.match(p.$('feed').text,/4\.9 from 12 ratings.*Source: Google Maps/);assert.doesNotMatch([...p.store.values()].join(''),/maps\.google/)
 }
 },
 async 'long lists show ten rows first, and open questions are folded'(){
 const many=[...Array(14)].map((_,i)=>lead(i+1)),p=page({'/leads/agent':done('ok',[list('b1',[...many,lead(20,{bucket:'verify',why:['Role is not known']})])])});await p.settle();p.$('agent').onclick();await p.say('x');
 assert.equal(p.rows().length,11);p.button('Show all 14').onclick();assert.equal(p.rows().length,15);assert.match(p.$('feed').text,/Needs verification · 1/);assert.doesNotMatch(p.$('feed').text,/Role is not known/)
 },
 async 'the sources of a list are shown under it, each page once'(){
 const pages=[{url:'https://a.example.in/team/',names:['Dr Lead 1','Dr Lead 2','Dr Lead 3']},{url:'javascript:alert(1)',names:['x']}].slice(0,1);
 for(const more of [{pages},{}]){const p=page({'/leads/agent':done('ok',[list('b1',[lead(1),lead(2)],more)])});await p.settle();p.$('agent').onclick();await p.say('x');const box=p.$('feed').all(c=>String(c.className).includes('a-sources'))[0];assert.ok(box.open);assert.match(box.text,more.pages?/Sources · 1.*a\.example\.in\/team.*Dr Lead 1, Dr Lead 2 and 1 more/:/Sources · 2/)}
 },
 async 'a follow-up keeps the session'(){
 const p=page({'/leads/agent':(b,n)=>done(n===1?'one':'two',[list('b'+n,[lead(n)])])});await p.settle();p.$('agent').onclick();await p.say('x');await p.button('Show only owners').onclick();await p.settle();
 assert.deepEqual(p.sent('/leads/agent').map(b=>b.session),[undefined,'s1'])
 },
 async 'a sales question is answered by the copilot in the same chat'(){
 const p=page({'/leads/agent':{do:'chat',action:'leads',session:'s1',profile:'## Dr Lead 1',known:[{id:'W1',url:'https://a.example.in/',title:'A'}]},'/chat':{answer:'Pitch',sources:[],suggestions:[]}});await p.settle();p.$('agent').onclick();await p.say('Generate personalized pitches');
 const b=p.sent('/chat')[0];assert.deepEqual([b.action,b.profile,b.sources[0].id],['leads','## Dr Lead 1','W1']);assert.equal(p.$('feed').all(c=>c.className==='me').length,1);assert.match(p.$('feed').text,/Pitch/)
 },
 async 'near me asks the browser once, and a refusal is passed on'(){
 for(const ok of [true,false]){
 let asked=0;const p=page({'/leads/agent':b=>b.resume?done('ok',[]):{do:'locate',session:'s1'}},{geo:{getCurrentPosition(y,n){asked++;ok?y({coords:{latitude:22.3,longitude:73.1}}):n({code:1})}}});
 await p.settle();assert.equal(asked,0);p.$('agent').onclick();await p.say('dentists near me');const b=p.sent('/leads/agent')[1];assert.equal(asked,1);assert.equal(b.resume,true);assert.equal(b.origin?.lat??null,ok?22.3:null)}
 },
 async 'the send button stops a running search and keeps the results'(){
 let stopped=false;const p=page({'/leads/agent':running,'/leads/stop':()=>{stopped=true;return {}},'/leads/state':()=>stopped?{job:job({state:'cancelled'}),reply:done('I stopped the search and kept what was found.',[list('b1',[lead(1)])])}:{job:job(),reply:null}});
 await p.settle();p.$('agent').onclick();await p.say('x');assert.ok(p.$('send').classList.contains('busy'));p.$('form').onsubmit({preventDefault(){}});await p.settle();assert.equal(p.sent('/leads/stop').length,1);assert.equal(p.rows().length,1)
 },
 async 'an export downloads the file by itself'(){const p=page({'/leads/agent':done('ready',[{...list('b7',[lead(1)]),kind:'export'}]),'/leads/export':{}});await p.settle();p.$('agent').onclick();await p.say('Export these results');assert.deepEqual([p.sent('/leads/export')[0].session,p.sent('/leads/export')[0].block],['s1','b7'])},
 async 'plan, comparison, reasons and products are drawn'(){
 const x=lead(1),blocks=[{id:'b1',kind:'plan',plan:{stops:[{kind:'visit',id:'L1',name:'Dr Lead 1',facility:'Clinic 1',area:'Alkapuri',start:'10:00',end:'10:30',km:null,allow:0,phone:{show:'+91 1'},confirm:'Call first.',goal:'Learn',directions:'https://maps.example.org/'},{kind:'break',start:'11:00',end:'11:30',label:'Break'}],others:[],notes:['Not road time']}},{id:'b2',kind:'compare',compare:{people:[x,lead(2)],why:[{above:'A',below:'B',reasons:['Role']}]}},{id:'b3',kind:'explain',explain:{score:{points:70,factors:[{key:'x',label:'Role',weight:20,points:null,reason:'Not known.',sources:[],ask:'Who decides?'}]},reasons:[],below:null}},{id:'b4',kind:'visit',visit:[{...x,reasons:['Role: Owner'],opener:'Q?'}]},{id:'b5',kind:'products',products:[{id:'L1',name:'Dr Lead 1',products:[{name:'Cardio',url:'https://dkaitech.com/',why:'Match.',label:'Rollout'}]}]},{id:'b6',kind:'profile',lead:full(x)}];
 const p=page({'/leads/agent':done('ok',blocks)});await p.settle();p.$('agent').onclick();await p.say('x');for(const t of [/Not confirmed/,/Break/,/DKAI match/,/Who decides\?/,/Why: Role: Owner/,/Cardio: Match/,/Research in depth/])assert.match(p.$('feed').text,t)
 },
 async 'a saved chat loads its result again, or says that it is gone'(){
 const chat=id=>({['dkai.chat.c']:JSON.stringify({id:'c',title:'Old',view:[{role:'user',text:'x',action:'agent'},{role:'bot',d:{answer:'I found 1 lead.',sources:[],suggestions:[],agent:{session:'s1',blocks:[id]}}}],agent:{on:true,session:'s1'}})});
 for(const [reply,want] of [[list('b1',[lead(1)]),/Dr Lead 1/],[{status:410,error:'closed'},/was not saved with the chat/]]){const p=page({'/leads/block':reply},{local:chat('b1')});await p.settle();p.$('chats').all(c=>c.className==='chat-open')[0].onclick();await p.settle();assert.match(p.$('feed').text,want);assert.equal(p.sent('/leads/block').length,1)}
 },
 async 'after a server restart the chat opens its list again, once, and goes on'(){
 let open=false;const gone={status:410,error:'closed'},need=d=>()=>open?d:gone;
 const local={'dkai.chat.c':JSON.stringify({id:'c',title:'Old',lists:{s1:'PACKED'},view:[{role:'user',text:'x',action:'agent'},{role:'bot',d:{answer:'I found 1 lead.',sources:[],suggestions:[],agent:{session:'s1',blocks:['b1','b2']}}}],agent:{on:true,session:'s1'}})};
 const p=page({'/leads/block':b=>open?list(b.id,[lead(1)]):gone,'/leads/restore':()=>{open=true;return {}},'/leads/agent':b=>open?done('two',[]):gone,'/leads/export':need({}),'/leads/lead':need(full(lead(1)))},{local});
 await p.settle();p.$('chats').all(c=>c.className==='chat-open')[0].onclick();await p.settle();assert.equal(p.rows().length,2);assert.deepEqual(p.sent('/leads/restore').map(b=>[b.session,b.saved]),[['s1','PACKED']]);
 open=false;await p.say('Show only owners');assert.match(p.$('feed').text,/two/);assert.equal(p.sent('/leads/agent')[0].kept,true);assert.equal(p.sent('/leads/agent').length,2);
 open=false;p.button('Download Excel').onclick();await p.settle();assert.equal(p.sent('/leads/export').length,2);
 open=false;p.rows()[0].onclick();await p.settle();assert.match(p.$('feed').text,/Not known: Beds/)
 },
 async 'a damaged copy is reported and not used again'(){
 const local={'dkai.chat.c':JSON.stringify({id:'c',title:'Old',lists:{s1:'BAD'},view:[],agent:{on:true,session:'s1'}})},gone={status:410,error:'could not be opened'};
 const p=page({'/leads/restore':gone,'/leads/agent':b=>b.kept?gone:done('fresh',[])},{local});await p.settle();p.$('chats').all(c=>c.className==='chat-open')[0].onclick();await p.settle();await p.say('x');assert.match(p.$('feed').text,/could not be opened/);p.button('Try again').onclick();await p.settle();assert.match(p.$('feed').text,/fresh/)
 },
 async 'a search that was running before a refresh is picked up again'(){
 const local={'dkai.chat.c':JSON.stringify({id:'c',title:'Old',view:[{role:'user',text:'x',action:'agent',run:'s1'}],agent:{on:true,session:'s1'}})},p=page({'/leads/state':{job:job({state:'done'}),reply:done('Done.',[list('b1',[lead(1)])])}},{local});
 await p.settle();p.$('chats').all(c=>c.className==='chat-open')[0].onclick();await p.settle();assert.equal(p.rows().length,1)
 },
 async 'an error offers to try again with the agent'(){const p=page({'/leads/agent':(b,n)=>n===1?{status:429,error:'Another search is still running.'}:done('ok',[])});await p.settle();p.$('agent').onclick();await p.say('x');assert.match(p.$('feed').text,/still running/);p.button('Try again').onclick();await p.settle();assert.equal(p.sent('/leads/agent').length,2)},
 async 'a search in normal chat offers Agent Mode'(){const p=page({'/chat':{refused:true,agent_mode:'Find dentists in Pune',answer:'Use the agent.',sources:[],suggestions:[]},'/leads/agent':done('ok',[])});await p.settle();await p.say('Find dentists in Pune');p.button('Search with Agent Mode').onclick();await p.settle();assert.equal(p.sent('/leads/agent')[0].text,'Find dentists in Pune');assert.equal(p.$('agent').attributes['aria-pressed'],'true')},
 async 'a row shows the phone and the email'(){
 const c=(type,show,label)=>({type,show,value:show,label,doubt:false}),a={...lead(1),contacts:[c('phone','+91 98250 12345','Clinic reception'),c('email','info@clinic.in','Clinic reception')]},b={...lead(2),contacts:[c('phone','+91 98250 12346','Clinic reception')]},n={...lead(3),contacts:[]};
 const p=page({'/leads/agent':done('I found 3 leads.',[list('b1',[a,b,n])])});await p.settle();p.$('agent').onclick();await p.say('x');const t=p.$('feed').text;assert.match(t,/98250 12345[\s\S]*info@clinic\.in[\s\S]*98250 12346[\s\S]*Email not found[\s\S]*Phone and email not found/);assert.equal(t.match(/Clinic reception/g).length,2)
 },
 async 'the plus button opens the doctor details with Agent on and off'(){const p=page({});await p.settle();for(let i=0;i<2;i++){p.$('details').open=false;p.$('plus').onclick({stopPropagation(){}});assert.ok(p.$('details').open);p.$('agent').onclick()}assert.doesNotMatch(p.$('menu').text||'',/sales sheet/)},
 async 'text from the web is never read as HTML, and only web links open'(){const p=page({'/leads/agent':done('ok',[list('b1',[lead(1,{name:'<img src=x onerror=alert(1)>',source:'javascript:alert(1)'})])])});await p.settle();p.$('agent').onclick();await p.say('x');assert.equal(p.rows()[0].textContent,'<img src=x onerror=alert(1)>');assert.equal(p.$('feed').all(c=>c.tag==='img'||String(c.href||'').startsWith('javascript')).length,0);assert.doesNotMatch(web('agent.js'),/innerHTML/)},
 async 'a lead in the list becomes a presentation and an email in the same chat'(){
 const pitch={v:2,doctor:{name:'Dr Lead 1',sources:[]},content:{cover:{title:'Hello'},demo:{title:'Bye'}},order:['cover','demo'],design:'clinical',products:['cardio'],email:{subject:'Subject one',body:'Dear Dr. 1,\n\nText'},first:'deck'},made=(more={})=>({answer:'I prepared it.',sources:[],suggestions:['Reduce it to five slides'],pitch:{...pitch,...more}});
 const p=page({'/me':{},'/leads/agent':(b,n)=>n===1?done('ok',[list('b1',[lead(1)])]):b.pitch?{do:'chat',action:'pitch',edit:true,session:'s1',known:null}:{do:'chat',action:'pitch',session:'s1',known:null,doctor:{name:'Dr Lead 1',facts:[{text:'x',url:'https://a.example/'}]}},'/chat':(b,n)=>made(n>1?{email:{subject:'Subject two',body:'New'}}:{}),'/pitch/file':{slides:['','']}});await p.settle();p.$('agent').onclick();await p.say('x');
 p.button('Generate PPT').onclick();await p.settle();assert.deepEqual([p.sent('/leads/agent').at(-1).text,p.sent('/leads/agent').at(-1).ids[0]],['Create a personalised PPT for Dr Lead 1','L1']);
 let sent=p.sent('/chat').at(-1);assert.equal(sent.action,'pitch');assert.equal(sent.doctor.facts.length,1);assert.equal(sent.pitch,undefined);assert.match(p.$('feed').text,/Subject one/);
 for(const t of ['Download PPT','Download PDF','Edit email','Copy email','Regenerate','Open in email app'])assert.ok(p.button(t),t);
 p.button('Edit email').onclick();const [box]=p.$('feed').all(c=>c.tag==='textarea'),sub=p.$('feed').all(c=>c.tag==='input').at(-1);sub.value='My subject';box.value='My own text';p.button('Save').onclick();await p.settle();assert.match(p.$('feed').text,/My subject/);assert.match([...p.store.values()].join(''),/My own text/);
 await p.say('Reduce it to five slides');assert.deepEqual([p.sent('/leads/agent').at(-1).pitch,p.sent('/leads/agent').at(-1).pitch_last],['Dr Lead 1',true]);
 sent=p.sent('/chat').at(-1);assert.equal(sent.pitch.email.subject,'My subject');assert.equal(sent.pitch_last,true);assert.match(p.$('feed').text,/Subject two/);assert.ok(p.button('Show the 2 slides of this version'))
 },
 async 'a chat about one doctor offers a presentation and an email'(){
 const p=page({'/chat':{answer:'Hi',sources:[],suggestions:[],lead:{name:'Dr A',city:'Surat'}}});await p.settle();await p.say('Research Dr A');p.button('Draft email').onclick();await p.settle();const b=p.sent('/chat').at(-1);assert.deepEqual([b.action,b.messages.at(-1).content],['pitch','Draft a personalised email pitch for Dr A'])
 },
 async 'the old discovery pages are gone'(){const h=web('index.html');assert.doesNotMatch(h,/nav-discover|nav-buyers|id="leads"|lead-view/);assert.match(h,/id="agent"/)}
};
(async()=>{let bad=0;for(const [name,test] of Object.entries(tests))try{await test()}catch(e){bad++;console.log('FAILED:',name,'\n  ',e.message.split('\n').slice(0,12).join('\n   '))}console.log((Object.keys(tests).length-bad)+' of '+Object.keys(tests).length+' agent page tests passed');process.exit(bad?1:0)})();
