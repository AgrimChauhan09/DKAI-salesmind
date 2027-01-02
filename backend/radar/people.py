"""From pages to doctors. Agent Mode's rules do the work: a value counts only when the app finds it on the page, and a name alone never joins two people."""
import re, threading
from concurrent.futures import ThreadPoolExecutor
from . import setup
from ..discovery import contacts, evidence, geo, jobs, prospects, research, sources, taxonomy

S, N, arr, one, obj = research.S, research.N, research.arr, research.one, research.obj
KINDS = ('research','conference','leadership','international','ai','collaboration')
PERSON = obj(name=S,specialties=arr(S),qualifications=arr(S),expertise=arr(S),experience_years=N,experience_note=S,designation=S,
    places=arr(obj(name=S,locality=S,address=S,city=S,state=S,pin=S)),former=arr(S),
    contacts=arr(obj(type=one('phone','email','website','booking'),value=S,belongs_to=one('direct','clinic','hospital','appointment','department','admin','unknown'),source=S)),
    signals=arr(obj(kind=one(*KINDS),text=S,quote=S,url=S)),evidence=arr(obj(field=one('name','specialty','city','facility','experience','designation','qualification'),url=S,quote=S)))
SCHEMA = obj(records=arr(PERSON))

ONE, MOST_PARTS, reading = 13_000, 10, threading.BoundedSemaphore(8)   # characters in one request, requests for one group of pages, and requests at once
def parts(pages,task):
    """Small requests side by side are read much sooner than one large one. Pages with the specialty and many doctors come first."""
    want, rows = research.stems(task), []
    for u,t in pages.items():
        right = not want or any(w in t.lower().replace('ae','e') for w in want); n = len({m[1].lower() for m in research.DOCTOR.finditer(t)})
        if not right and not n: continue
        t = research.shorter(t,want)
        while t: cut = t if len(t)<=ONE else t[:max(t.rfind('\n',0,ONE),ONE//2)]; rows.append((not right,-min(n,20),u,cut)); t = t[len(cut):].strip()
    out, size = [], ONE+1
    for _,_,u,t in sorted(rows,key=lambda r: r[:2]):
        if size+len(t)>ONE: out.append([]); size = 0
        out[-1].append(dict(url=u,text=t)); size += len(t)
    return out[:MOST_PARTS]

def extract(call,pages,heads,place,specialties,budget,only=None,topics=(),researchers=False):
    """Copy the matching doctors out of pages. heads holds what the app knows about a page, such as the hospital and department of an official list. Returns (records, cut off)."""
    task = dict(specialties=[] if only else specialties); texts = {u:(heads.get(u,'')+'\n'+t).strip() for u,t in pages.items()}
    if only: texts = {u:t for u,t in texts.items() if evidence.on_page('name',only,t)}
    def part(group):
        data = dict(place=place,specialties=specialties,only=only,topics=list(topics),researchers=researchers,pages=group)
        body = dict(model=research.READ_MODEL,instructions=setup.EXTRACT,input=[dict(role='user',content=research.json.dumps(data,ensure_ascii=False))],reasoning=dict(effort='low'),max_output_tokens=16000,response_format=dict(type='json_schema',json_schema=dict(name='doctors',schema=SCHEMA)))
        with reading: reply = research.ask(call,body,budget,40)
        return [research.clean(r) for r in research.records(reply)], reply.get('status')=='incomplete'
    groups = parts(texts,task)
    if not groups: return [], False
    rows, cut, wrong = [], False, None
    with ThreadPoolExecutor(MOST_PARTS) as pool:
        for f in [pool.submit(part,g) for g in groups]:
            try: r, c = f.result(); rows += r; cut = cut or c
            except Exception as e: wrong = e if wrong is None or isinstance(e,research.Stop) else wrong; cut = True
    if wrong and not rows: raise wrong
    return rows, cut

def on(quote,text):
    """The quote is on the page, apart from spaces and punctuation. Very short quotes prove nothing."""
    q = ' '.join(re.findall(r'\w+',str(quote or '').lower())); return len(q)>=12 and q in ' '.join(re.findall(r'\w+',text.lower()))

def signals_of(raw,name,texts):
    """Activities with a sentence that the app found in the part of the page about this doctor."""
    out = []
    for s in raw.get('signals') or []:
        u = research.key(s.get('url')) if isinstance(s,dict) else ''
        if u not in texts or s.get('kind') not in KINDS: continue
        url, text = texts[u]; part = research.section(name,text)
        if not on(s.get('quote'),part): continue
        quote = ' '.join(str(s['quote']).split())[:240]
        # The sentence itself must be about that kind of activity. "MS, FRCS" alone is not research.
        if not setup.SIGNALS[s['kind']].search(quote+' '+str(s.get('text') or '')) or s['kind']=='ai' and not setup.SIGNALS['ai'].search(quote): continue
        out.append(dict(kind=s['kind'],text=prospects.text(s.get('text'),220) or quote,quote=quote,url=url,source=sources.kind_of(url)))
    return out

NOT_A_NAME = re.compile(r'\b(?:specialist|hospitals?|clinic|cent(?:re|er)|oncolog\w*|surgeon|cancer|doctors?|department|team|unit)\b',re.I)
ADDRESS = re.compile(r'^\W*(?:\d|plot|premises|flat|near|opp)|\b(?:road|rd|street|lane|nagar|colony|ba[zs]a+r|sarani|sector|block|floor|market)\b',re.I)
def tidy(x):
    """A street or an area in the place of a hospital name is moved to the area. It is not a place of work."""
    x = dict(x); n = prospects.known(x.get('name'),160); area, town = prospects.known(x.get('locality'),80), prospects.known(x.get('city'),80)
    if area and town: x['locality'] = re.sub(r'(?:[\s,-]+|^)'+re.escape(town)+r'[\s.]*$','',area,flags=re.I)
    if n and not taxonomy.facilities(n) and not setup.CHAINS.search(n) and not setup.entry_of(n) and (ADDRESS.search(n) or geo.norm(n)==geo.norm(x.get('locality')) or len(n.split())<4 and geo.area(n,geo.city_of(x.get('city')) or {})): x['locality'] = prospects.known(x.get('locality')) or n; x['name'] = ''
    return x

# ---------- is this a medical person? ----------
DEGREE = re.compile(r'(?<!\w)(?:m\.? ?b\.? ?b\.? ?s|m\.? ?ch|d\.? ?n\.? ?b|d\.? ?m|d\.? ?r\.? ?n\.? ?b|frcs|mrcs|mrcp|frcp|frcr|facs|fcps|dmrt|dmrd|dgo|dch|b\.? ?d\.? ?s|m\.? ?d\.? ?s|bams|bhms|bums)(?!\w)|(?<!\w)m\.? ?[ds]\.?(?!\w)(?!\W{0,3}(?:in )?(?:comput|engineer|software|data|information|business|electr|mechan))',re.I)
PHD = re.compile(r'(?<!\w)(?:ph\.? ?d|d\.? ?phil|d\.? ?sc)(?!\w)',re.I)
TREATS = re.compile(r'\b(?:consultant|surgeon|physician|oncologist|\w+ologist|clinician)\b',re.I)
MEDICINE = re.compile(r'\b(?:medic\w*|health\w*|clinic\w*|cancer|oncolog\w*|tumou?r\w*|patholog\w*|genom\w*|biolog\w*|pharma\w*|disease\w*|patients?|radiolog\w*|epidemiolog\w*)\b',re.I)
def known(p): return [s for s in p['specialties'] if s in taxonomy.SPECIALTIES and taxonomy.human([s])]
def role_of(p):
    """doctor, researcher, or None for someone outside medicine. "Dr" before a name proves nothing."""
    degrees = ', '.join(p['qualifications']); text = text_of(p)+' | '+p['experience_note']
    if p['specialties'] and not taxonomy.human(p['specialties']): return None
    if DEGREE.search(degrees): return 'doctor'
    if PHD.search(degrees) and not TREATS.search(' '.join((p['designation'],*p['specialties']))): return 'researcher' if MEDICINE.search(text) else None
    if known(p): return 'doctor'
    return 'researcher' if MEDICINE.search(text) and any(s['kind'] in ('research','ai') for s in p['signals']) else None
def medical(p):
    """How well the medical identity is supported, in one line for the card."""
    if p.get('role')=='researcher': return dict(state='researcher',text='Medical researcher, not shown as a treating doctor')
    seen = [(f,sources.kind_of(i['source_url'])) for f in ('specialty','qualification','registration') for e in p['facts'].get(f,[]) for i in e['items'] if i['checked'] and research.key(i['source_url']) not in p.get('unread',())]
    if not seen and p.get('unread'): return dict(state='likely',text='Listed as a doctor in search results. The page itself was not opened')
    good = next((k for f,k in seen if k in ('hospital','government','association')),None); degree = any(f!='specialty' for f,_ in seen)
    if good: return dict(state='verified',text=f"Medical doctor, confirmed by a {good} page")
    return dict(state='verified',text='Medical doctor, with a medical degree on a source page') if degree and DEGREE.search(', '.join(p['qualifications'])) else dict(state='likely',text='Listed as a doctor, but only on a directory or profile page')

def build(raw,pages,heads,unread=()):
    """One record, or None when no page really names this person or the person does not work in medicine."""
    raw = raw if isinstance(raw,dict) else {}; name = prospects.known(raw.get('name'),160)
    if NOT_A_NAME.search(name): return None
    places = [x for x in (raw.get('places') if isinstance(raw.get('places'),list) else []) if isinstance(x,dict)][:6]; places = [tidy(x) for x in places]
    texts = {research.key(u):(u,(heads.get(u,'')+'\n'+t).strip()) for u,t in pages.items()}; tops = {research.key(u):h for u,h in heads.items()}
    record = dict(raw,kind='doctor',facility=dict(places[0]) if places else {},registration='',council='')
    base = research.checker(record,{u:t for u,t in texts.values()})
    def check(field,value,claims):
        items = base(field,value,claims)
        if field=='facility':
            # On a list of many doctors, the hospital must stand beside this doctor. Elsewhere on the page it may belong to another one.
            for i in items:
                u = i['source_url']; t = texts.get(research.key(u),('',''))[1]
                if i['checked'] and sources.kind_of(u)!='hospital' and len({prospects.plain_name(m[1]) for m in research.DOCTOR.finditer(t)})>1 and not evidence.on_page('facility',value,research.section(name,t)): i['checked'] = False
        if field in ('specialty','facility','city') and not any(i['checked'] for i in items):
            # On the page of one department, the heading gives the hospital and the specialty of everyone who is listed.
            for k in dict.fromkeys(research.key(c.get('url')) for c in claims):
                if tops.get(k) and evidence.on_page(field,value,tops[k]) and research.section(name,texts[k][1]): items = [i for i in items if i['source_url']!=texts[k][0]]+[evidence.item(field,value,texts[k][0],True)]
        return items
    p = prospects.build(record,check)
    if not p or not any(i['checked'] for e in p['facts'].get('name',[]) for i in e['items']): return None
    claims = [e for e in raw.get('evidence') or [] if isinstance(e,dict)][:40]; proven = lambda n: any(i['checked'] for i in check('facility',n,claims))
    first = p['places'][0]
    if first['name'] and not any(i['checked'] for e in p['facts'].get('facility',[]) for i in e['items']): p['notes'].append(f"{first['name']} was suggested as the place of work but not found on the source page"); first['name'] = ''; p['facts'].pop('facility',None)
    for x in places[1:]:
        f = prospects.facility(x)
        if f['name'] and proven(f['name']) and not any(prospects.places_match(f['name'],y['name']) and geo.norm(f['locality'])==geo.norm(y['locality']) for y in p['places']):
            p['places'].append(f); p['facts'].setdefault('facility',[]).append(dict(value=f['name'],items=check('facility',f['name'],claims)))
    if len(p['places'])>1 and not first['name']: p['places'].pop(0)
    # The lines about this doctor stay in memory, so a later wish can be checked without reading the page again.
    p['said'] = [(u,part[:3500]) for u,t in list(texts.values()) if (part := research.section(name,t))][:3]
    p['signals'] = signals_of(raw,name,texts); p['former'] = prospects.texts(raw.get('former'),120,6); p['deep'] = None
    if p['designation'] and any(i['checked'] for e in p['facts'].get('designation',[]) for i in e['items']) and setup.SIGNALS['leadership'].search(p['designation']):
        u = next(i['source_url'] for e in p['facts']['designation'] for i in e['items'] if i['checked'])
        p['signals'].append(dict(kind='leadership',text=p['designation'],quote=p['designation'],url=u,source=sources.kind_of(u)))
    # Text that came only from a search result, because the page was not opened. It may help to find a doctor, but it does not prove an activity.
    p['unread'] = {research.key(u) for u in unread}
    p['role'] = role_of(p); return p if p['role'] else None

def surely(a,b):
    """One doctor at two hospitals: the same full name, the same city and the same rare specialty (or two shared ones), and nothing that disagrees."""
    both = set(a['specialties'])&set(b['specialties']); x, y = a['experience'], b['experience']
    return len(prospects.plain_name(a['name']).split())>1 and prospects.plain_name(a['name'])==prospects.plain_name(b['name']) and bool(prospects.cities(a)&prospects.cities(b)) and (len(both)>1 or bool(both&setup.RARE)) and not (x and y and abs(x-y)>3)
def one_site(x,y):
    """The same hospital, also when one source writes the area into the name: "Sterling Hospitals, Bhayli" and "Sterling Hospitals" in Bhayli."""
    if not x['name'] or not y['name'] or geo.norm(x['city'])!=geo.norm(y['city']): return False
    if prospects.places_match(whole(x['name']),whole(y['name'])): return True
    area = set(geo.norm(' '.join((x['locality'],y['locality'],x['city'],y['city']))).split()); m, n = (prospects.place_key(v['name'])-area for v in (x,y)); return bool(m) and m==n
def same_place(x,y):
    """One address in the list. Two areas that are both named and differ are two branches."""
    a, b = geo.norm(x['locality']+' '+x['name']), geo.norm(y['locality']+' '+y['name']); return one_site(x,y) and (not x['locality'] or not y['locality'] or geo.norm(x['locality']) in b or geo.norm(y['locality']) in a)
def whole(name): return re.sub(r'\bims\b','institute of medical sciences',re.sub(r'\baiims\b','all india institute of medical sciences',str(name or ''),flags=re.I),flags=re.I)
def one_group(x,y):
    """Two names of one hospital group in the same city, such as "Heritage IMS" and "Heritage Hospitals"."""
    if x['name'] and y['name'] and (e := setup.entry_of(x['name'])) and e is setup.entry_of(y['name']): return True
    a, b = (setup.CHAINS.search(v['name'] or '') for v in (x,y)); return bool(a and b and a[0].lower()==b[0].lower() and geo.norm(x['city'])==geo.norm(y['city']))
def twin(a,b):
    """The same name again with the same hospital, or without any hospital, in the same city and specialty."""
    if prospects.plain_name(a['name'])!=prospects.plain_name(b['name']) or not prospects.cities(a)&prospects.cities(b) or not set(a['specialties'])&set(b['specialties']): return False
    there = [[x for x in p['places'] if x['name']] for p in (a,b)]
    return any(one_site(m,n) or one_group(m,n) and len(prospects.plain_name(a['name']).split())>1 for m in there[0] for n in there[1]) if all(there) else len(prospects.plain_name(a['name']).split())>1
def verdict_of(a,b):
    v, why = prospects.compare(a,b)
    if v=='review' and twin(a,b): return 'merge', 'Same name, city and specialty'
    return ('merge','Same full name, city and specialty at different hospitals. Confirm that it is one person') if v=='review' and surely(a,b) else (v,why)
def read_urls(*rows): return [u for p in rows for u in prospects.urls(p) if research.key(u) not in p.get('unread',())]
def add_signals(q,p):
    """Activities of p for q, each sentence once. One from an opened page replaces the same one from a search result."""
    for s in p['signals']:
        old = next((x for x in q['signals'] if x['quote'].lower()==s['quote'].lower()),None)
        if not old: q['signals'].append(s)
        elif research.key(old['url']) in q.get('unread',set())|p.get('unread',set()) and research.key(s['url']) not in p.get('unread',()): old.update(s)
def glimpse(p,kind): return next((s for s in p['signals'] if s['kind']==kind and research.key(s['url']) in p.get('unread',())),None)
def join(people,fresh):
    """Add new records to the list. A certain double is merged, an uncertain one stays apart and is marked. Returns (people, number joined)."""
    joined = 0
    for p in fresh:
        q = next((q for q in people if verdict_of(q,p)[0]=='merge'),None)
        if q:
            why = verdict_of(q,p)[1]; named = any(x['name'] for x in q['places'])
            # A record without a hospital must not give its area to the hospital of the other one.
            for x in p['places']:
                if named and not x['name']: x['locality'] = x['address'] = x['pin'] = ''
            prospects.merge(q,p,why); kept = []
            for x in q['places']:
                old = next((y for y in kept if same_place(x,y)),None)
                if old: old.update({k:v for k,v in x.items() if old.get(k) in (None,'') and v})
                else: kept.append(x)
            q['places'] = kept; q['said'] = (q['said']+p['said'])[:8]; q['unread'] = (q.get('unread',set())|p.get('unread',set()))-set(map(research.key,read_urls(q,p))); q['role'] = 'doctor' if 'doctor' in (q['role'],p['role']) else q['role']; add_signals(q,p); q['former'] = list(dict.fromkeys(q['former']+p['former'])); joined += 1
        else: people.append(p)
    for p in people: p['similar'] = []
    for i,p in enumerate(people):
        for q in people[i+1:]:
            verdict, why = prospects.compare(p,q)
            if verdict=='review': p['similar'].append(dict(id=q['id'],name=q['name'],place=q['places'][0]['name'],why=why)); q['similar'].append(dict(id=p['id'],name=p['name'],place=p['places'][0]['name'],why=why))
    prospects.share(people)
    for p in people: prospects.review(p); p['notes'] = list(dict.fromkeys(p['notes']))
    return people, joined

STATES = dict(official='Verified',corroborated='Corroborated',single='Single source',probable='Not confirmed',conflict='Conflicting',sales='From your team',unknown='Unknown')
def facts(p):
    """Every important value with its sources and how well it is supported."""
    site, out = next(iter(p['sites']),None), []
    for field,entries in p['facts'].items():
        clash = next((c for c in p['conflicts'] if c['field']==field),None)
        for e in entries:
            f = evidence.fact(field,e['value'],e['items'],site,clash and clash['values'])
            out.append(dict(field=field,value=f['value'],state=STATES.get(f['status'],'Unknown'),sources=f['sources'],kind=f['source_type'],seen=f['retrieved_at']))
    return out
def confidence(p):
    """How sure it is that this is a real doctor in this role: the person and the hospital both count."""
    if p['identity']=='conflict': return 'Low'
    if p.get('unread') and not any(research.key(i['source_url']) not in p['unread'] for e in p['facts'].get('name',[]) for i in e['items']): return 'Low'
    return 'High' if p['identity']=='high' and p['facility_confidence']=='high' else 'Medium' if p['identity'] in ('high','medium') and p['facility_confidence'] in ('high','medium') else 'Low'
def text_of(p): return ' | '.join([*p['specialties'],*p['expertise'],p['designation'],*(s['text'] for s in p['signals']),*(s['quote'] for s in p['signals'])])
DEEP = dict(ai=[('technology','ai_research')],research=[('background','publications'),('background','clinical_trials')],conference=[('background','conferences')],international=[('background','international')],leadership=[('background','leadership')],collaboration=[('network','collaborations')])
def acts(p,kind):
    """Proven activities of one kind: [(text, url)], from the list search and from the deep research."""
    d = p.get('deep'); out = [(s['text'],s['url']) for s in p['signals'] if s['kind']==kind and research.key(s['url']) not in p.get('unread',())]
    if d: out += [(c['text'],c['sources'][0]['url']) for a,b in DEEP[kind] for c in d[a][b] if c['sources'] and not c.get('weak')]+([(w['title'],w['url']) for w in d['papers'][:3] if w['url']] if kind=='research' else [])
    return out
def told(p,words):
    """The sentence about this doctor that contains one of the words, as (sentence, url), or None."""
    rows = [w for w in words if len(w.strip())>2]
    if not rows: return None
    find = re.compile(r'\b(?:'+'|'.join(re.escape(w.strip()).replace(r'\ ',r'[\s-]+') for w in rows)+r')',re.I); d = p.get('deep') or {}
    for u,t in [*p.get('said',[]),*((s['url'],s['quote']) for s in d.get('sources',[]) if s['about']=='doctor')]:
        for line in re.split(r'(?<=[.;])\s+|\n',t):
            if m:=find.search(line): at = max(0,m.start()-90); return ' '.join(line[at:at+200].split()), u
def focus(p): return {k for k,w in setup.FOCUS.items() if w.search(text_of(p))}
def phone(p): return next((c for c in p['contacts'] if c['type'] in ('phone','whatsapp') and c['owner']!='conflicting'),None)
def mail(p): return next((c for c in p['contacts'] if c['type']=='email' and c['owner']!='conflicting'),None)
