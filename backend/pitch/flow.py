"""Pitches inside the conversation: what a message asks for, what is known about the doctor, and the reply."""
import re
from .. import leads, router, session
from ..discovery import evidence, taxonomy
from . import design, site, writer

DECK = r'\b(?:ppts?|pptx|power ?points?|presentations?|slides?|slide ?decks?|pitch ?decks?|decks?)\b'
MAIL = r'\be-?mails?\b|\bsubject(?: line)?\b'
NEW_MAIL = r'\b(?:draft|personali[sz]ed|pitch|introduct\w+|intro|cold|sales)\W+(?:\w+\W+){0,3}e-?mails?\b|\be-?mail pitch\b'
VERB = r'\b(?:creat\w*|mak\w*|generat\w*|prepar\w*|draft\w*|writ\w*|build\w*|design\w*|need|want|give|send|share|get|bana\w*|chahiye|tayy?ar)\b'
CHANGE = r'(?i:(?:please|now|also|ok|okay|and|can you|could you|i want you to|just)[ ,]+)*(?i:make|focus|reduce|shorten|cut|add|remove|drop|change|use|include|exclude|rewrite|rephrase|regenerate|redo|switch|turn|keep|mention|increase|expand|give|only|more|less|limit|replace|bring back|put|write|try|set|sign)\b'
PERSON = r'\b(?i:dr|doctor|prof)\b\.? *(?!(?i:in|near|who|with|from|and|for|or|is|has|to)\b)([A-Z][\w.\']*(?: +[A-Z][\w.\']*){0,4})'
COUNTS = dict(three=3,four=4,five=5,six=6,seven=7,eight=8,nine=9,ten=10,teen=3,char=4,chaar=4,paanch=5,panch=5,chhe=6,saat=7,aath=8,nau=9)
SLIDE_WORDS = dict(cover=r'cover|first',about=r'about dkai|introduc\w*|company',support=r'support|how dkai can',challenges=r'challenge\w*|problem\w*',solutions=r'solutions?|recommended|specialty',how=r'how it works|steps',case=r'use case\w*|example|situation|case',day=r'day|workflow\w*|before',platform=r'platform|dkai health',features=r'features?|capabilit\w*|recorder',models=r'models?|other (?:ai|specialt\w*)',imaging=r'imag\w+|scan\w*',clinic=r'clinic|hospital|management|front desk|billing',benefits=r'benefit\w*|roi|financial|time|savings?',why=r'why dkai|why',demo=r'demo\w*|invitation|contact|last|closing')
FILLER = set('please can could you the a an it this that to make into in reduce only just change use new different another some of and with for my our me ppt pptx powerpoint presentation presentations deck slide slides pages page total design theme style look layout template colour color colours colors give remove drop delete without add include bring back again but'.split())

STOP = set('for on and with about focusing focus from in at is has to who ke ka ki ko se liye ppt email presentation pitch slides deck please the a an his her their short new only using of or cardiologist neurosurgeon dentist'.split())
def person(text):
    m = re.search(PERSON,text)
    if not m and (low:=re.search(r"\bdr\b\.? *([a-z][a-z.']*(?: +[a-z][a-z.']*){0,3})",text.lower())):   # typed without capitals
        names = []
        for w in low[1].split():
            if w in STOP: break
            names.append(w)
        return ' '.join(names).title().strip(" .,'")
    return re.sub(r'\s+(?:Focus\w*|About|For|On|With|And|From|At|In)\b.*$','',m[1]).strip(" .,'") if m else ''
def same(a,b):
    x, y = set(evidence.name_words(a)), set(evidence.name_words(b)); return bool(x and y) and (x<=y or y<=x)

def wants(text,old=None,last=False):
    """'new', 'edit' or None. Fixed rules, so an ordinary question costs nothing extra."""
    text = str(text or '').strip(); low = text.lower(); deck, mail = re.search(DECK,low), re.search(MAIL,low)
    if not old: return 'new' if (deck and re.search(VERB,low) and not re.match(r'(?:what|how|why|which|when|who)\b',low)) or (re.search(NEW_MAIL,low) and not re.search(r'follow[- ]?up|reply',low)) else None
    who = person(text)
    if who and not same(who,old['doctor']['name']): return wants(text) and 'new'
    if re.match(CHANGE,text) and (last or deck or mail): return 'edit'
    if last and re.search(r'\b(?:shorter|longer|simpler|more (?:formal|professional|convincing|personal\w*)|too (?:long|short|formal|generic)|slides? (?:me|mein) |chhota|lamba)\b',low): return 'edit'
    return 'new' if wants(text) else None

# ---------- what is known about the doctor ----------
def doctor_of(value):
    """The doctor that Agent Mode handed over: details and facts with their pages."""
    if not isinstance(value,dict): return None, []
    one = lambda v,n=90: writer.short(v,n) if isinstance(v,str) else ''
    d = {k:one(value.get(k)) for k in ('name','specialty','facility','city')}
    rows = [dict(text=one(f.get('text'),400),url=f.get('url') if isinstance(f.get('url'),str) and re.match(r'https?://',f['url']) else '') for f in (value.get('facts') if isinstance(value.get('facts'),list) else [])[:24] if isinstance(f,dict)]
    return (d,[r for r in rows if r['text'] and not router.INJECTION.search(r['text'])]) if d['name'] else (None,[])

def from_chat(turns,known,name):
    """Facts that an earlier answer in this chat gave with a web source."""
    rows = []
    for t in turns:
        if t['role']!='assistant': continue
        for line in re.split(r'\n+|(?<=[.])\s+(?=[A-Z*])',t['content']):
            ids = [w for w in re.findall(r'\[(W\d{1,3})\]',line) if w in known]; text = ' '.join(re.sub(r'\[[A-Z]?\d+\]|[*#|>`]',' ',line).split())
            if ids and 20<len(text)<400 and not re.search(r'\bDKAI\b|not (?:known|found|confirmed)|unclear',text,re.I): rows.append(dict(text=text,url=known[ids[0]]['url']))
    return list({r['text']:r for r in rows}.values())[-20:]

def on_topic(pages,d):
    """Only pages that name this doctor, and the parts around the name."""
    rows, words = [], [w for w in evidence.name_words(d['name']) if len(w)>2] or evidence.name_words(d['name'])
    for p in pages:
        if 'dkaitech.com' in p['url'] or not words or not evidence.on_page('name',d['name'],p['title']+'\n'+p['text']): continue
        lines = [l.strip() for l in p['text'].split('\n') if l.strip()]; hit = {j for i,l in enumerate(lines) if words[-1] in l.lower() for j in range(i-1,i+7)}
        text = '\n'.join(l for i,l in enumerate(lines) if i in hit or not i)[:3200]
        # A page about someone with the same name in another town or specialty is left out when other details are known.
        whole = p['title']+'\n'+p['text']; ok = [evidence.on_page('city',d['city'],whole)] if d['city'] else []
        if d['specialty'] in taxonomy.SPECIALTIES: ok.append(evidence.on_page('specialty',d['specialty'],whole))
        if ok and not any(ok): continue
        rows.append(dict(text=text,url=p['url'],title=p['title']))
    return rows[:6]

def gather(d,rows,look,emit):
    """Enough facts from earlier research, or one new search."""
    if len([r for r in rows if r['url']])>=3: return rows, False
    spot = ' '.join(filter(None,(d['specialty'],d['city']))); name = d['name'] if re.match(r'(?i)dr\b|prof\b',d['name']) else 'Dr '+d['name']
    words = list(dict.fromkeys([f'{name} {spot}'.strip(),f"{name} {d['facility'] or d['city'] or 'hospital'}",f'{name} qualification experience profile',f"{name} {d['specialty'] or 'doctor'} expertise procedures"]))
    found = on_topic(look(words,emit),d); return rows+found, True

def complete(d,rows):
    """Fill in a missing specialty from the pages: the one that stands nearest to the name most often."""
    if d['specialty']: d['specialty'] = taxonomy.specialty(d['specialty']); return d
    count = {}
    for r in rows:
        for s in taxonomy.specialties(r['text'][:600])[:2]: count[s] = count.get(s,0)+1
    if count: d['specialty'] = max(count,key=count.get)
    return d

# ---------- follow-up changes ----------
def simple(spec,text):
    """Changes that need no model: number of slides, design, taking a slide out or back in. Returns (spec, what was done, words left)."""
    low, done, rest = text.lower(), [], text.lower(); order = list(spec['order'])
    have = writer.orders(spec['content'],spec['products'])
    if m:=re.search(r'\b(\d{1,2}|'+'|'.join(COUNTS)+r')[ -]*(?:slides?|pages?)\b',low):
        n = max(3,min(len(have),int(COUNTS.get(m[1]) or m[1]))); keep = set([k for k in design.KEEP if k in have][:n]); order = [k for k in have if k in keep]
        done.append(f'It now has {len(order)} slides'+(f', which is the most I can fill with checked content' if int(COUNTS.get(m[1]) or m[1])>len(have) else '')); rest = rest.replace(m[0],' ')
    elif m:=re.search(r'\b(remove|drop|delete|without|take out|add|include|bring back)\b(.{0,40}?)\bslides?\b',low):
        names = [k for k,w in SLIDE_WORDS.items() if re.search(r'\b(?:'+w+r')\b',m[2])]; num = re.search(r'\d+',m[2]) or re.match(r'\W*(\d+)',low[m.end():])
        if not names and num and 0<int(re.search(r'\d+',num[0])[0])<=len(order): names = [order[int(re.search(r'\d+',num[0])[0])-1]]
        back = m[1] in ('add','include','bring back'); names = [k for k in names if k in have and (k not in order if back else k in order)]
        if names and (back or len(order)-len(names)>=3): order = [k for k in have if (k in order or k in names if back else k in order and k not in names)]; done.append(('I added: ' if back else 'I removed: ')+', '.join(design.NAMES[k] for k in names)); rest = rest.replace(m[0],' ')
    look = spec['design']
    if m:=re.search(r'\b(?:design|theme|colou?rs?|style|template|look)\b',low):
        named = next((k for k,w in dict(midnight=r'dark|midnight|night|black background',editorial=r'editorial|classic|elegant|serif|gold|magazine|black and',clinical=r'teal|green|clinical|light|white|clean').items() if re.search(r'\b(?:'+w+r')\b',low)),None)
        if named or not re.search(r'\bwriting style\b|\bstyle of writing\b',low):
            keys = list(design.LOOKS); look = named or keys[(keys.index(look)+1)%len(keys)]; done.append(f'The design is now “{design.LOOKS[look]["label"]}”')
            rest = re.sub(r'\b(?:dark|midnight|night|background|editorial|classic|elegant|serif|gold|magazine|black|teal|green|clinical|light|white|clean|modern|corporate|better|nicer|other)\b',' ',rest)
    left = [w for w in re.findall(r'[a-z]+',rest) if w not in FILLER]
    return dict(spec,order=order,design=look), done, left if not done or len(left)>1 else []

def change(call,model,spec,text,emit,seller=None):
    """One follow-up request on the pitch. Returns (new pitch, what was done)."""
    fresh = bool(re.match(r'\W*(?:please )?(?:regenerate|redo|try again)\b',text,re.I)); low = text.lower(); spec = dict(spec)
    if not fresh:
        spec, done, left = simple(spec,text)
        if done and not left: return spec, done, 0
    else: done = []
    m, d = re.search(MAIL,low), re.search(DECK,low); mail = bool(m or not d); decks = bool(d or not m)
    products = writer.choose(text,spec['doctor'],None,spec['products']) if not fresh else tuple(spec['products'])
    moved = list(products)!=spec['products']; mail, decks = mail or moved, decks or moved
    parts = list(writer.ADAPT) if decks else []; ctx = context(spec['doctor'],spec['facts'],spec['told_us'],products,emit); letter = writer.unsigned(spec['email'])
    # With other products, the slides about them start again from the draft.
    kept = {k:v for k,v in spec['content'].items() if not (moved and k in ('cover','solutions','how','case','models','imaging','demo'))}
    content, new, gone = writer.write(call,model,ctx,parts,mail,emit,dict(content=kept,email=letter),current=dict({k:kept[k] for k in parts if k in kept},**(dict(email=letter) if mail else {})),change=text,fresh=fresh)
    if parts:
        full = {**ctx['base'],**kept,**content}; was, may = writer.orders(spec['content'],spec['products']), writer.orders(full,products); gone_by_hand = [k for k in was if k not in spec['order']]
        spec.update(content=full,products=list(products),order=[k for k in may if k not in gone_by_hand])
    if new: spec['email'] = writer.signed(new,spec['doctor'],seller)
    done.append('I wrote a new version' if fresh else 'I rewrote the '+(' and '.join(filter(None,('slides' if parts else '','email' if new else '')))))
    if moved: done.append('It is now about '+' and '.join('the '+leads.PRODUCTS[k]['name'] for k in products))
    return spec, done, gone

def context(doctor,rows,told,products,emit):
    emit(dict(step='Reading the DKAI website')); site.refresh(12)
    return dict(doctor=doctor,facts=[dict(id=f'F{i+1}',text=r['text'],url=r['url']) for i,r in enumerate(rows[:16])],told_us=told,products=list(products),tools={k:site.lines(k) for k in products},base=writer.base(doctor,products))

def passages(facts):
    """What is saved with the chat for later changes: the first lines of each source, not the whole page."""
    return list({r['text']:r for r in (dict(text=writer.short(f['text'],420),url=f['url']) for f in facts)}.values())[:16]

# ---------- the reply ----------
def count(n,word): return f"{n} {word}{'' if n==1 else 's'}"
def reply(text,data,turns,lead,memory,known,tools,emit=None):
    """A finished chat reply with a pitch, or a plain reply with a question."""
    emit = emit or (lambda x: None); say = lambda answer,**kw: dict(dict(answer=answer,sources=[],suggestions=[],lead=lead),**kw)
    if (memory or {}).get('do_not_contact'): return say('This doctor asked not to be contacted, so I will not prepare a pitch or an email. Tell me if that has changed.')
    old = writer.clean(data.get('pitch')); kind = wants(text,old,data.get('pitch_last') is True)
    given, rows = doctor_of(data.get('doctor'))
    if given: kind = 'new'
    if old and kind!='new':
        spec, done, gone = change(tools['call'],tools['model'],old,text,emit,data.get('seller'))
        return finished(spec,'. '.join(done)+'.',known,lead,memory,gone,text,True,data.get('seller'))
    if given: d = given
    else:
        who = person(text); d = None
        if lead and (not who or same(who,lead['name'])): d = dict(name=lead['name'],specialty=lead['category'],facility=lead['clinic'],city=lead['city'])
        elif old and (not who or same(who,old['doctor']['name'])): d = {k:old['doctor'][k] for k in ('name','specialty','facility','city')}; rows = list(old['facts'])
        else:
            route = tools['understand'](turns,lead,None); found = route['lead']
            if route['safety']!='ok': return dict(router.REFUSALS and say(router.REFUSALS[route['safety']]),refused=True)
            if route['several']: return say('Name one doctor at a time, so each one gets their own presentation and email.')
            name = (found or {}).get('name') or route['new_doctor'] or who
            if not name: return say('Which doctor is this for? Give me the name, and if you can the specialty and city. For example: “Create a PPT and email pitch for Dr. Asha Shah, cardiologist, Vadodara”.')
            found = found or dict(name=name,category='',clinic='',city='')
            # This chat belongs to another doctor. The page opens a new one, so facts stay separate.
            if lead: return dict(refused=True,new_lead=dict(dict.fromkeys(leads.FIELDS,''),**{k:found.get(k,'') for k in leads.FIELDS}),new_doctor=name,action='pitch',sources=[],suggestions=[],answer=f"This chat is about {lead['name']}. I will open a separate chat for {name}.")
            lead = dict(dict.fromkeys(leads.FIELDS,''),**{k:found.get(k) or '' for k in leads.FIELDS}); d = dict(name=lead['name'],specialty=lead['category'],facility=lead['clinic'],city=lead['city'])
        rows += from_chat(turns,known,d['name'])
        if lead and lead['experience']: rows.append(dict(text=f"Experience: {lead['experience']} years, from our own records",url=''))
    if not re.match(r'(?i)(?:dr|prof)\b',d['name']): d['name'] = 'Dr. '+d['name']
    d['name'] = re.sub(r'(?i)^dr\.?\s+','Dr. ',d['name'])
    if (memory or {}).get('requirements') and given: memory = dict(memory,requirements=[])   # needs in this chat may belong to someone else
    site.refresh()   # the website is read while we search for the doctor
    rows, searched = gather(d,rows,tools['look'],emit); d = complete(d,rows); told = (memory or {}).get('requirements') or []
    rows += [dict(text='The doctor told our team: '+t,url='') for t in told]
    products = writer.choose(text,d,memory); ctx = context(d,rows,told,products,emit)
    content, mail, gone = writer.write(tools['call'],tools['model'],ctx,writer.adapted(products),True,emit); content = {**ctx['base'],**content}
    urls = list(dict.fromkeys(f['url'] for f in ctx['facts'] if f['url']))[:5]
    spec = dict(v=2,doctor=dict(d,sources=urls),products=list(products),content=content,order=writer.orders(content,products),design='clinical',art=writer.picture_for(d['specialty']),date=writer.month(),estimate=writer.estimate(memory),told_us=told,facts=passages(ctx['facts']),email=writer.signed(mail,d,data.get('seller')))
    if n:=re.search(r'\b(\d{1,2}|'+'|'.join(COUNTS)+r')[ -]*(?:slides?|pages?)\b',text.lower()): spec = simple(spec,n[0])[0]
    head = f"I prepared a presentation and an email for **{d['name']}**."
    return finished(spec,head,known,lead,memory,gone,text,False,data.get('seller'))

def finished(spec,head,known,lead,memory,gone,text,again=False,seller=None):
    spec = writer.clean(spec); d = spec['doctor']; names = ' and '.join('the '+leads.PRODUCTS[k]['name'] for k in spec['products'])
    check = []
    if not d['sources']: check.append('I found no public page that I could tie to this doctor with certainty, so the slides use only the specialty. Check the name and the hospital on the first slide.')
    else: check.append(f"The hospital and specialty come from {count(len(d['sources']),'public page')}, listed below. Check that they are about the right person."+(f" The first slide names **{d['facility']}**." if d['facility'] else ''))
    if not writer.person(seller): check.append('The last slide and the email show the contact details of DKAI Technologies. Log in to show your own name, phone and email.')
    elif seller and not seller.get('phone'): check.append('Your account has no phone number, so the last slide shows the number of DKAI Technologies. Add yours under Settings, My details.')
    if not d['specialty']: check.append('I do not know the specialty, so the content is general. Tell me the specialty for a better match.')
    for k in spec['products']:
        a = taxonomy.availability(k)
        if a['state']!='available': check.append(f"{leads.PRODUCTS[k]['name']}: {a['label']}")
    if again: check = []   # said once, with the first version
    if gone: check.append(f"{count(gone,'sentence')} did not pass my checks, so I used the standard wording there.")
    top = max([int(k[1:]) for k in known],default=0); known = dict(known); sources = []
    for u in d['sources']:
        s = next((s for s in known.values() if s['url']==u),None)
        if not s and top<999: top += 1; s = known[f'W{top}'] = dict(id=f'W{top}',url=u,title=re.sub(r'^www\.','',u.split('/')[2]))
        if s: sources.append(s)
    sources += [dict(id=leads.PRODUCTS[k]['id'],url=leads.PRODUCTS[k]['url'],title=leads.PRODUCTS[k]['name']) for k in spec['products']]
    answer = head if again else f"{head} It has {count(len(spec['order']),'slide')} and is built around {names}."
    if check: answer += '\n\n**Check before you send**\n'+'\n'.join('- '+c for c in check)
    first = re.search(MAIL,text.lower()) and not re.search(DECK,text.lower())
    ideas = ['Make the email shorter and more convincing','Reduce it to eight slides','Change the presentation design'] if len(spec['order'])>8 else ['Make it more professional','Add more business benefits','Change the presentation design']
    return dict(answer=answer,sources=sources,suggestions=ideas,pitch=dict(spec,first='email' if first else 'deck'),lead=lead,memory=memory,known=list(known.values()))
