// Safe drawing. Reply text is always added as text, never as HTML.
function node(parent,tag,t='',cl=''){let n=document.createElement(tag);n.textContent=t;n.className=cl;parent.append(n);return n}
function icon(parent,name){
 const NS='http://www.w3.org/2000/svg',svg=document.createElementNS(NS,'svg'),use=document.createElementNS(NS,'use');
 svg.setAttribute('class','icon');svg.setAttribute('aria-hidden','true');use.setAttribute('href','#i-'+name);svg.append(use);parent.append(svg);return svg
}
function host(url){try{const u=new URL(url);return /^https?:$/.test(u.protocol)?u.hostname.replace(/^www\./,''):''}catch{return ''}}
function link(parent,s,label,cl=''){
 if(!host(s.url))return node(parent,'span',label);
 const a=node(parent,'a',label,cl);a.href=s.url;a.target='_blank';a.rel='noopener noreferrer';return a
}
function scoreCard(el,a){
 const box=node(el,'section','','score');node(box,'div','LEAD PRIORITY','eyebrow');
 const top=node(box,'div','','scoretop'),num=node(top,'b',String(a.score));node(num,'span','/100');
 const text=node(top,'div');node(text,'strong',a.verdict);
 node(text,'div','Doctor identity: '+a.identity_label+' · What we know: '+a.confidence);
 const more=node(box,'details');node(more,'summary','Why this score');
 if(a.low<a.high)node(more,'small','Could be '+a.low+' to '+a.high+' once the unknown points are clear.');
 for(const f of a.factors){
 const row=node(more,'div','','factor');node(row,'span',f.label);
 if(f.value===null)node(row,'em','Unknown');
 else{const m=node(row,'meter');m.min=0;m.max=1;m.value=f.value;m.ariaLabel=f.label+' '+Math.round(f.value*100)+' out of 100'}
 const why=node(row,'small',f.reason+' ');
 f.sources.forEach(url=>link(why,{url},'Source '))
 }
 if(a.products.length){
 const shown=node(box,'div','DKAI products to show: ','products');
 a.products.forEach((p,i)=>{if(i)shown.append(', ');link(shown,p,p.name)})
 }
}
function chip(parent,s){
 const dkai=s.id[0]==='D',a=link(parent,s,dkai?'DKAI':s.id.slice(1),dkai?'cite dkai':'cite');
 a.title=s.title+' — '+host(s.url);a.ariaLabel='Source: '+s.title
}
// Only pages the API returned become links. Any other link in a reply is shown as plain text.
function inline(parent,text,refs){
 for(const part of text.split(/(\*\*.+?\*\*|\[[^\]]+\]\(https?:\/\/(?:[^\s()]|\([^\s()]*\))+\)|\[[DW]\d+\])/)){
 const id=part.slice(1,-1),md=/^\[([^\]]+)\]\(/.exec(part);
 if(part.startsWith('**')&&part.length>4)inline(node(parent,'strong'),part.slice(2,-2),refs);
 else if(md)parent.append(md[1]);
 else if(/^\[[DW]\d+\]$/.test(part)&&refs.has(id))chip(parent,refs.get(id));
 else if(part)parent.append(part)
 }
}
function markdown(el,text,refs){
 let list=null,quote=null,table=null;
 for(const raw of text.split('\n')){
 const line=raw.trim();
 let m;
 if(!line){quote=table=null;continue}
 if(/^\|.*\|$/.test(line)){
 list=quote=null;
 if(/^[|\s:-]+$/.test(line))continue;
 const head=!table;
 if(head)table=node(node(el,'div','','tablewrap'),'table');
 const row=node(table,'tr');
 line.slice(1,-1).split('|').forEach(c=>inline(node(row,head?'th':'td'),c.trim().replace(/^>\s*/,'').replace(/(<br\s*\/?>)\s*>?\s*/gi,' '),refs));continue
 }
 table=null;
 if(m=/^(?:([-*•])|\d+[.)])\s+(.*)/.exec(line)){
 const tag=m[1]?'ul':'ol';quote=null;
 // Bullets under a numbered step belong to that step, so the numbers continue after them.
 if(tag==='ul'&&list?.tag==='ol'&&/^\s/.test(raw)){
 list.sub??=node(list.item,'ul');inline(node(list.sub,'li'),m[2],refs);continue
 }
 if(list?.tag!==tag){list={tag,el:node(el,tag)};if(tag==='ol')list.el.start=parseInt(line)}
 list.sub=null;list.item=node(list.el,'li');inline(list.item,m[2],refs);continue
 }
 if(m=/^>\s?(.*)/.exec(line)){
 const into=list&&/^\s/.test(raw)?list.item:el;
 if(!quote||quote.into!==into)quote={into,el:node(into,'blockquote')};
 if(m[1])inline(node(quote.el,'div'),m[1],refs);continue
 }
 quote=null;
 if(list&&/^\s/.test(raw)){inline(node(list.item,'div'),line,refs);continue}
 list=null;
 if(/^([-*_])\1{2,}$/.test(line))continue;
 if(m=/^(#{1,6})\s+(.*)/.exec(line))inline(node(el,m[1].length>2?'h4':'h3'),m[2],refs);
 else inline(node(el,'p'),line,refs)
 }
}
// One finished reply, without the buttons that act on the chat.
function reply(el,d){
 const refs=new Map(d.sources.map(s=>[s.id,s]));
 markdown(node(el,'div','','body'),d.answer,refs);
 if(d.partial)node(el,'div','Research stopped early. Ask about missing details.','note');
 if(d.researched&&!d.sources.some(s=>s.id[0]==='W'))node(el,'div','No web source is linked in this reply. Check the facts before your visit.','note');
 if(d.assessment)scoreCard(el,d.assessment);
 if(d.sources.length){
 const box=node(el,'details','','sources');node(box,'summary','Sources · '+d.sources.length);
 for(const s of d.sources){const row=node(box,'div','','source');chip(row,s);link(row,s,s.title,'source-title');node(row,'span',host(s.url))}
 }
}
function plain(d){
 return d.answer.replace(/\*\*|^\s*#+ |^\s*> ?/gm,'')+(d.sources.length?'\n\nSources\n'+d.sources.map(s=>'['+s.id+'] '+s.title+' '+s.url).join('\n'):'')
}
