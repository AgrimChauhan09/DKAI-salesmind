"""Doctors and facilities: building records from evidence, telling people apart, filtering and counting."""
import re, unicodedata
from . import contacts, evidence, geo, sources, spec as specs, taxonomy

IDENTITY = dict(high='High',medium='Medium',low='Low',conflict='Conflict')
DEGREES = re.compile(r'\b(?:MBBS|BDS|MDS|BAMS|BHMS|BUMS|BPT|MPT|BVSc|MVSc|MD|MS|DM|M\.?Ch|DNB|DrNB|FRCS|MRCP|MRCS|FACC|FICS|FNB|DGO|DCH|DA|DMRD|DMRE|DOMS|DLO|DVD|DVL|D\.?Ortho|PhD|FIAD|FACS)\b',re.I)

# ---------- names ----------
def plain_name(name):
    text = unicodedata.normalize('NFKD',str(name or '')).encode('ascii','ignore').decode() or str(name or '')
    return ' '.join(evidence.name_words(DEGREES.sub(' ',text.replace('.',' '))))
def sound(word):
    """Common Indian spelling variants look the same: Joshi/Josi, Shah/Sah, Chaudhary/Choudhury, Agarwal/Agrawal."""
    w = word.lower()
    for a,b in (('ph','f'),('sh','s'),('kh','k'),('gh','g'),('th','t'),('dh','d'),('bh','b'),('ch','c'),('w','v'),('z','j'),('ee','i'),('oo','u'),('au','o'),('ou','o'),('ai','e'),('y','i')): w = w.replace(a,b)
    w = re.sub(r'(.)\1+',r'\1',w)
    # The first vowel stays, because Kiran and Karan are different people.
    first = {'e':'i','o':'u'}.get(w[1:2],w[1:2]) if w[1:2] in tuple('aeiou') else ''
    return w[:1]+first+re.sub(r'[aeiouh]','',w[1:])
def names_match(a,b):
    """'same' for one name in two spellings, 'maybe' when initials or a missing surname leave room for another person, None otherwise."""
    x, y = plain_name(a).split(), plain_name(b).split()
    if not x or not y: return None
    if sorted(x)==sorted(y): return 'same' if len(x)>1 else 'maybe'
    short, long = sorted((x,y),key=len)
    left, weak = list(long), False
    for w in short:
        hit = next((v for v in left if v==w),None) or next((v for v in left if len(w)>2 and len(v)>2 and sound(v)==sound(w)),None)
        if not hit:
            hit = next((v for v in left if len(w)==1 and v[0]==w or len(v)==1 and w[0]==v),None); weak = True
        if not hit: return None
        left.remove(hit)
    full = sum(len(w)>1 for w in short)
    # An extra middle name is normal in Gujarat and Maharashtra. A single shared word is not enough to say it is one person.
    if weak or full<2: return 'maybe'
    return 'same'

FILLER = {'hospital','hospitals','clinic','clinics','centre','center','care','the','and','pvt','private','ltd','limited','dr','multispeciality','multispecialty','multi','speciality','specialty','super','superspeciality','nursing','home','medical','health','healthcare','research','institute','of','llp','unit','a'}
def place_key(name): return frozenset(w for w in geo.norm(name).split() if w not in FILLER)
def places_match(a,b):
    """Same facility name, ignoring words such as Hospital and Pvt Ltd."""
    x, y = place_key(a), place_key(b)
    if not x or not y: return geo.norm(a)==geo.norm(b) and bool(geo.norm(a))
    if len(x|y)==1:
        # One shared word is weak: Apollo Clinic and Apollo Hospital are two places.
        kinds = [{taxonomy.group(f) for f in taxonomy.facilities(n)} for n in (a,b)]
        if all(kinds) and not kinds[0]&kinds[1]: return False
    return x==y or (len(x&y)>=2 and (x<=y or y<=x)) or {sound(w) for w in x}=={sound(w) for w in y}

# ---------- building a record ----------
def text(value,size=200): return ' '.join(str(value).split())[:size] if isinstance(value,(str,int,float)) and not isinstance(value,bool) else ''
def texts(value,size=100,count=10): return list(dict.fromkeys(t for t in (text(v,size) for v in value) if t))[:count] if isinstance(value,list) else []
def number(value,top):
    try: n = float(value)
    except (TypeError,ValueError): return None
    return n if type(value)!=bool and 0<=n<=top else None

NONE = re.compile(r'^(?:null|none|n/?a|nil|unknown|not (?:available|known|found|specified|listed)|-+|\.)$',re.I)
def known(value,size=200):
    t = text(value,size); return '' if NONE.match(t) else t

def facility(value):
    """One place of work, cleaned."""
    v = value if isinstance(value,dict) else {}
    name = known(v.get('name'),160)
    state = geo.state_of(v.get('state')) if v.get('state') else None
    pin = re.sub(r'\D','',str(v.get('pin') or '')); pin = pin if geo.pin(pin) else ''
    kind = next(iter(taxonomy.facilities(known(v.get('type')) or '')),None) or next(iter(taxonomy.facilities(name)),None)
    town = geo.city_of(v.get('city'),state) if known(v.get('city')) else None
    own = known(v.get('ownership')).lower()
    return dict(name=name,type=kind,ownership=next((k for k,w in specs.OWNER_WORDS.items() if own and re.search(r'\b(?:'+w+r')\b',own)),None),
        address=known(v.get('address'),300),locality=known(v.get('locality'),80),city=(town or {}).get('name') or known(v.get('city'),80),district=known(v.get('district'),80) or (town or {}).get('district') or '',
        state=state or (town or {}).get('state') or (geo.pin(pin) or {}).get('state') or '',pin=pin,lat=number(v.get('lat'),90),lon=number(v.get('lon'),180),
        beds=number(v.get('beds'),10000) or None,branches=number(v.get('branches'),2000) or None,staff=number(v.get('staff'),100000) or None,services=texts(v.get('services'),80,20),
        accreditation=[a for a in specs.ACCREDITATION if any(a in str(x).upper() for x in (v.get('accreditation') or []))],website=contacts.web(v.get('website')),
        timings=known(v.get('timings'),160),software=known(v.get('software'),120),registration=known(v.get('registration'),80),owner=known(v.get('owner_name'),120),roles=[r for r in texts(v.get('roles')) if r in specs.ROLES],teleconsult=v.get('teleconsult') if isinstance(v.get('teleconsult'),bool) else None)

def build(raw,checker,origin='web'):
    """A prospect from one researched or imported record. checker(field, value, claims) returns evidence items for a value.

    A contact is kept only when the app itself saw it in the source text. Anything else is listed as missing, never shown."""
    raw = raw if isinstance(raw,dict) else {}
    name = known(raw.get('name'),160)
    if len(plain_name(name))<3: return None
    place = facility(raw.get('facility'))
    kind = 'facility' if raw.get('kind')=='facility' else 'doctor'
    if kind=='facility' and not place['name']: place['name'] = name
    if kind=='facility' and not place['type']: place['type'] = next(iter(taxonomy.facilities(name)),None)
    claims = [e for e in raw.get('evidence') or [] if isinstance(e,dict)][:40]
    p = dict(id='',kind=kind,name=name if kind=='facility' or re.match(r'(?:dr|prof)\b',name,re.I) else 'Dr '+name,other_names=[],specialties=list(dict.fromkeys(taxonomy.specialty(s) for s in texts(raw.get('specialties')) if not NONE.match(s))),
        qualifications=texts(raw.get('qualifications'),60),expertise=texts(raw.get('expertise'),80),registration=known(raw.get('registration'),40),council=known(raw.get('council'),80),
        designation=known(raw.get('designation'),120),experience=None,experience_note=known(raw.get('experience_note'),120),places=[place],contacts=[],facts={},conflicts=[],notes=[],origin=origin,tags=[])
    # A page on a directory or a social network is not the clinic's own website, so it cannot confirm itself.
    if place['website'] and sources.kind_of(place['website']) in ('directory','profile'): place['website'] = None
    p['sites'] = [place['website']] if place['website'] else []
    def keep(field,value):
        items = checker(field,value,claims)
        if items: p['facts'].setdefault(field,[]).append(dict(value=value,items=items))
        return items
    def proven(field,value,label):
        """A value that strict filters may use: the app found it on the page. Otherwise it is only listed as cited."""
        if any(i['checked'] for i in keep(field,value)): return True
        p['notes'].append(f'{label} was suggested but not found on the source page'); return False
    keep('name',name)
    p['specialties'] = [s for s in p['specialties'] if keep('specialty',s)] if origin=='web' else p['specialties']
    if place['name']: keep('facility',place['name'])
    if place['city']: keep('city',place['city'])
    years = number(raw.get('experience_years'),75)
    if years and proven('experience',years,f'{years:g} years of experience'): p['experience'] = years
    if place['beds'] and not proven('beds',place['beds'],f"{place['beds']:g} beds"): place['beds'] = None
    for r in list(place['roles']):
        if not proven('role',r,specs.ROLES[r]+' role'): place['roles'].remove(r)
    for f,v in (('qualification',', '.join(p['qualifications'])),('registration',p['registration']),('designation',p['designation'])):
        if v: keep(f,v)
    for a in list(place['accreditation']):
        if not proven('accreditation',a,a+' accreditation'): place['accreditation'].remove(a)
    # Pages rarely print the word "private". A cited page is enough here, and the label shows that it was not confirmed.
    if place['ownership'] and not keep('ownership',place['ownership']): place['ownership'] = None
    unseen = 0
    for c in (raw.get('contacts') if isinstance(raw.get('contacts'),list) else [])[:12]:
        if not isinstance(c,dict): continue
        group = c.get('type')
        if group in ('phone','whatsapp'): found = [(n['value'],n) for n in contacts.phones(c.get('value'))]; field = 'phone'
        elif group=='email': found = [(v,None) for v in [contacts.email(c.get('value'))] if v]; field = 'email'
        elif group in ('website','booking'): found = [(v,None) for v in [contacts.web(c.get('value'))] if v]; field = 'website'
        else: continue
        for value,n in found:
            items = checker(field,value,claims+[dict(field=field,url=c.get('source'))])
            if field!='website' and not any(i['checked'] for i in items): unseen += 1; continue
            if field=='website' and not items: continue
            owner = c.get('belongs_to') if c.get('belongs_to') in contacts.KINDS else 'unknown'
            # A WhatsApp number counts only when the source says so. A mobile number alone does not prove it.
            p['contacts'].append(dict(type=group,value=value,show=n['show']+(f" ext {n['ext']}" if n['ext'] else '') if n else value,line=n and n['type'],owner='whatsapp' if group=='whatsapp' else owner,items=items))
    if unseen: p['notes'].append('A contact was suggested but not found on the source page, so it is not shown' if unseen==1 else f'{unseen} contacts were suggested but not found on the source page, so they are not shown')
    if place['website'] and not any(c['value']==place['website'] for c in p['contacts']):
        items = checker('website',place['website'],claims)
        if items: p['contacts'].append(dict(type='website',value=place['website'],show=place['website'],line=None,owner='unknown',items=items))
        else: place['website'] = None; p['sites'] = []
    return p

# ---------- same person or not ----------
def registration(p): return (re.sub(r'\W','',p['registration']).lower(),geo.norm(p['council'])[:12]) if len(re.sub(r'\D','',p['registration']))>=3 else None
def related(a,b):
    """Specialties that one person can have at the same time in different listings."""
    if not a or not b: return None
    fam = lambda names: {n for s in names for n in taxonomy.line(s)}
    if fam(a)&fam(b): return True
    near = [{'General Physician','Endocrinologist','Diabetologist','Cardiologist','Pulmonologist','Gastroenterologist','Nephrologist','Neurologist','Critical Care Specialist'},{'General Surgeon','Laparoscopic Surgeon','Urologist','Oncologist','Gastroenterologist','Plastic Surgeon'},{'Neurologist','Neurosurgeon','Psychiatrist'}]
    return any(fam(a)&g and fam(b)&g for g in near)
def cities(p): return {geo.norm(x['city']) for x in p['places'] if x['city']}
def shared(a,b,kind): return {c['value'] for c in a['contacts'] if c['type']==kind}&{c['value'] for c in b['contacts'] if c['type']==kind}

def compare(a,b):
    """('merge' | 'review' | 'different', reason). One shared detail alone never joins two records."""
    if a['kind']!=b['kind']: return 'different', ''
    if a['kind']=='facility':
        x, y = a['places'][0], b['places'][0]
        if not places_match(x['name'],y['name']): return 'different', ''
        if x['city'] and y['city'] and geo.norm(x['city'])!=geo.norm(y['city']): return 'different', 'Different branch of the same organisation'
        if x['pin'] and y['pin'] and x['pin']!=y['pin'] and not shared(a,b,'phone'): return 'review', 'Same name and city, different PIN code. It may be another branch'
        proof = bool(shared(a,b,'phone') or shared(a,b,'email') or (x['pin'] and x['pin']==y['pin']) or (a['sites'] and set(a['sites'])&set(b['sites'])))
        return ('merge','Same name, city and contact or PIN code') if proof else ('merge','Same full name and city') if len(place_key(x['name'])|place_key(y['name']))>1 and x['city'] and y['city'] else ('review','Same name, but nothing else confirms it')
    match = names_match(a['name'],b['name'])
    ra, rb = registration(a), registration(b)
    if ra and rb and ra[0]==rb[0] and (not ra[1] or not rb[1] or ra[1]==rb[1]): return ('merge','Same registration number') if match else ('review','Same registration number but different names')
    if not match: return 'different', ''
    if ra and rb and ra!=rb and ra[1]==rb[1]: return 'different', 'Different registration numbers'
    spec, town = related(a['specialties'],b['specialties']), bool(cities(a)&cities(b))
    place = any(places_match(x['name'],y['name']) for x in a['places'] for y in b['places'] if x['name'] and y['name'])
    contact = bool(shared(a,b,'phone') or shared(a,b,'email'))
    if spec is False:
        return ('review','Same name with a different specialty') if town else ('different','')
    if match=='same':
        if place and (town or spec): return 'merge', 'Same name and facility'+(', same specialty' if spec else '')
        if town and spec and (contact or same_school(a,b)): return 'merge', 'Same name, city and specialty, with '+('a shared contact' if contact else 'the same qualifications')
        if town and spec: return 'review', 'Same name, city and specialty at another facility. Probably one doctor with two places of work'
        return ('review','Same name and specialty in another city') if spec and (contact or same_school(a,b)) else ('different','')
    if place and spec and town: return 'merge' if contact else 'review', 'Short or partial name at the same facility'
    return ('review','Similar name in the same city') if town and spec else ('different','')
def same_school(a,b):
    x, y = ({q.lower().replace('.','') for q in p['qualifications']} for p in (a,b))
    exp = a['experience'] and b['experience'] and abs(a['experience']-b['experience'])<=1
    return bool(len(x&y)>=2 and (exp or len(x&y)>=3))

def merge(a,b,why):
    """Join b into a. Different values stay side by side as a conflict and are never overwritten."""
    if plain_name(b['name'])!=plain_name(a['name']):
        a['other_names'] = list(dict.fromkeys(a['other_names']+[b['name']]))
        if len(plain_name(b['name']))>len(plain_name(a['name'])): a['name'], a['other_names'] = b['name'], list(dict.fromkeys([n for n in a['other_names'] if n!=b['name']]+[a['name']]))
    for key in ('specialties','qualifications','expertise','notes','sites','tags'): a[key] = list(dict.fromkeys(a[key]+b[key]))
    for key in ('registration','council','designation','experience_note'): a[key] = a[key] or b[key]
    for y in b['places']:
        x = next((x for x in a['places'] if (places_match(x['name'],y['name']) and (not x['city'] or not y['city'] or geo.norm(x['city'])==geo.norm(y['city']))) or not x['name'] or not y['name']),None)
        if not x: a['places'].append(y); continue
        for k,v in y.items():
            if k in ('services','accreditation','roles'): x[k] = list(dict.fromkeys(x[k]+v))
            elif x[k] in (None,'') and v not in (None,''): x[k] = v
            elif k=='beds' and v and x[k] and abs(v-x[k])>.2*max(v,x[k]): conflict(a,'beds',[f'{x[k]:g}',f'{v:g}'],'Sources give different bed numbers')
            elif k=='ownership' and v and v!=x[k]: conflict(a,'ownership',[x[k],v],'Sources disagree on ownership')
    for field,entries in b['facts'].items():
        for e in entries:
            old = next((o for o in a['facts'].setdefault(field,[]) if str(o['value']).lower()==str(e['value']).lower()),None)
            if old: old['items'] += [i for i in e['items'] if i['source_url'] not in {j['source_url'] for j in old['items']}]
            else: a['facts'][field].append(e)
    for c in b['contacts']:
        old = next((o for o in a['contacts'] if (o['type'],o['value'])==(c['type'],c['value'])),None)
        if old: old['items'] += [i for i in c['items'] if i['source_url'] not in {j['source_url'] for j in old['items']}]; old['owner'] = c['owner'] if old['owner']=='unknown' else old['owner']
        else: a['contacts'].append(c)
    a['experience'] = a['experience'] or b['experience']
    a.setdefault('merged',[]).append(dict(name=b['name'],place=b['places'][0]['name'],why=why,sources=urls(b)[:3]))
    if a['origin']!=b['origin']: a['origin'] = 'both'
    return a

def conflict(p,field,values,why):
    row = next((c for c in p['conflicts'] if c['field']==field),None)
    values = [str(v) for v in values]
    if row: row['values'] = list(dict.fromkeys(row['values']+values))
    else: p['conflicts'].append(dict(field=field,values=list(dict.fromkeys(values)),why=why))

def settle(people):
    """Join certain duplicates. Returns (unique records, number joined). Uncertain pairs stay apart and are marked."""
    out, joined = [], 0
    for p in people:
        for q in out:
            verdict, why = compare(q,p)
            if verdict=='merge': merge(q,p,why); joined += 1; break
        else: out.append(p)
    for p in out: p['similar'] = []
    for i,p in enumerate(out):
        for q in out[i+1:]:
            verdict, why = compare(p,q)
            if verdict=='review':
                p['similar'].append(dict(name=q['name'],place=q['places'][0]['name'],why=why)); q['similar'].append(dict(name=p['name'],place=p['places'][0]['name'],why=why))
    share(out); return out, joined

def share(people):
    """A number listed for several people is a front desk or shared line, not a direct number. It never joins two people."""
    seen = {}
    for p in people:
        for c in p['contacts']:
            if c['type'] in ('phone','whatsapp','email'): seen.setdefault(c['value'],[]).append(p)
    for p in people:
        for c in p['contacts']:
            # One entry can hold the same number twice, so count people, not entries.
            others = list({id(o):o for o in seen.get(c['value'],[]) if o is not p}.values())
            if not others or p['kind']=='facility': continue
            # The front desk address from the hospital's own website is shared on purpose.
            if c.get('site') and c['owner']!='direct': c['shared'] = len(others)+1; continue
            together = any(places_match(x['name'],y['name']) for o in others for x in o['places'] for y in p['places'] if x['name'] and y['name'])
            c['shared'] = len(others)+1
            if together: c['owner'] = 'hospital' if any(taxonomy.group(x['type'])=='hospital' for x in p['places']) else 'shared'
            else: c['owner'] = 'conflicting'; conflict(p,'phone' if c['type']!='email' else 'email',[c['show']],'Also listed for '+', '.join(dict.fromkeys(o['name'] for o in others[:3])))

# ---------- judging a record ----------
def urls(p): return list(dict.fromkeys(i['source_url'] for es in p['facts'].values() for e in es for i in e['items'] if i.get('source_url')))
def best(p,field):
    """The value with the strongest support, and the others when they clash."""
    es = p['facts'].get(field) or []
    if not es: return None, []
    rank = {'official':4,'corroborated':3,'single':2,'sales':2,'probable':1,'unknown':0}
    order = sorted(es,key=lambda e: -rank.get(evidence.status(e['items'],next(iter(p['sites']),None)),0))
    return order[0], order[1:]

def review(p):
    """Identity, contact and completeness, worked out from the evidence only. Also lists what is missing."""
    site = next(iter(p['sites']),None)
    p['notes'] = [n for n in p['notes'] if n!='Only one part of the name is known']
    # Years of experience: profiles written in different years differ a little. A wide gap is a real conflict.
    top, rest = best(p,'experience')
    if top:
        p['experience'] = top['value']
        far = [e['value'] for e in rest if abs(e['value']-top['value'])>3]
        if far: conflict(p,'experience',[f"{v:g}" for v in [top['value'],*far]],'Sources give different years of experience')
    if len(p['specialties'])>1 and any(related([a],[b]) is False for a in p['specialties'] for b in p['specialties']): conflict(p,'specialty',p['specialties'],'Sources give unrelated specialties')
    if p['kind']=='doctor' and not taxonomy.human(p['specialties']): conflict(p,'specialty',p['specialties'],'This may be a veterinary practice. Confirm before any human healthcare pitch')
    checked = lambda field: [i for e in p['facts'].get(field,[]) for i in e['items'] if i['checked']]
    name_urls = {i['source_url'] for i in checked('name')}
    need = ['specialty','city'] if p['kind']=='doctor' else ['city']
    # The page that names the person must also give the specialty and place. Facts from different pages are not added up.
    pages = [u for u in name_urls if all(u in {i['source_url'] for i in checked(f)} for f in need)]
    partial = [u for u in name_urls if any(u in {i['source_url'] for i in checked(f)} for f in need+['facility'])]
    items = [i for i in checked('name') if i['source_url'] in pages]
    label = evidence.status(items,site) if items else None
    hard = [c for c in p['conflicts'] if c['field'] in ('specialty','registration','name')]
    p['identity'] = 'conflict' if hard else 'high' if label in ('official','corroborated') else 'medium' if pages or len(partial)>1 else 'low'
    if len(plain_name(p['name']).split())<2 and p['kind']=='doctor' and p['identity'] in ('high','medium') and not p['registration']: p['identity'] = 'low'; p['notes'].append('Only one part of the name is known')
    if p['origin']=='dataset' and p['identity']=='low' and name_urls: p['identity'] = 'medium'
    for c in p['contacts']: c['status'] = evidence.status(c['items'],site); c['label'] = dict(website='Website',booking='Appointment page').get(c['type']) or contacts.KINDS[c['owner']]
    usable = [c for c in p['contacts'] if c['type'] in ('phone','whatsapp','email') and c['owner']!='conflicting']
    p['contact_confidence'] = 'conflict' if not usable and any(c['owner']=='conflicting' for c in p['contacts']) else 'high' if any(c['status'] in ('official','corroborated') for c in usable) else 'medium' if usable else 'low'
    place = p['places'][0]
    f, _ = best(p,'facility'); p['facility_confidence'] = evidence.CONFIDENCE[evidence.status(f['items'],site)] if f else 'low'
    wanted = [('Specialty',p['specialties'] or p['kind']=='facility'),('Facility',place['name']),('Address or area',place['address'] or place['locality'] or place['pin']),('Business phone',any(c['type'] in ('phone','whatsapp') for c in p['contacts'])),('Professional email',any(c['type']=='email' for c in p['contacts'])),
              ('Official website',place['website']),('Ownership',place['ownership']),('Facility type',place['type'])]
    if p['kind']=='doctor': wanted += [('Years of experience',p['experience']),('Qualifications',p['qualifications']),('Role at the facility',any(x['roles'] for x in p['places'])),('Registration number',p['registration'])]
    else: wanted += [('Bed capacity',place['beds'] or taxonomy.group(place['type'])!='hospital'),('Decision-maker',place['owner'])]
    p['missing'] = [n for n,v in wanted if not v]; p['complete'] = round(100*(len(wanted)-len(p['missing']))/len(wanted))
    return p

# ---------- filters ----------
def check(p,s,only=None):
    """Every active rule for one prospect: True, False, or None when the facts do not say. None never passes a strict rule."""
    out, places = {}, p['places']
    any_of = lambda values: True if True in values else None if None in values or not values else False
    if s['places'] or s['exclude_places']:
        # With a distance limit, the distance decides. A clinic 3 km from Alkapuri is not in Alkapuri itself.
        hit = any_of([geo.inside(x,z) for x in places for z in s['places']]) if s['places'] and not (s['radius_km'] and s['origin']) else True
        bad = [x for x in places if any(geo.inside(x,z) for z in s['exclude_places'])]
        out['place'] = False if len(bad)==len(places) else hit
    if s['radius_km'] and s['origin']:
        far = [distance(x,s['origin']) for x in places]; far = [d for d in far if d]
        out['radius'] = any(d['km']<=s['radius_km'] for d in far) if far else None
        # A town centre says nothing about being within a few kilometres.
        if far and all(d['accuracy']=='city' for d in far) and s['radius_km']<25 and min(d['km'] for d in far)<=s['radius_km']+25: out['radius'] = None
    if s['specialties']:
        own = p['specialties'] or ([] if p['kind']=='doctor' else list(taxonomy.specialties(' '.join([p['name'],*places[0]['services']]))))
        out['specialty'] = any(taxonomy.covers(w,a) for w in s['specialties'] for a in own) if own else None
        # A plain "Dermatologist" may or may not do cosmetic work, so a narrower request stays open.
        if out['specialty'] is False and any(taxonomy.covers(a,w) for w in s['specialties'] for a in own): out['specialty'] = None
    if s['kinds']: out['kind'] = p['kind'] in s['kinds']
    if s['roles']: out['role'] = True if any(r in s['roles'] for x in places for r in x['roles']) else None
    if s['experience']: out['experience'] = specs.holds(s['experience'],p['experience'])
    if s['facilities']:
        def fits(x):
            if not x['type']: return None
            wide = [w for w in s['facilities'] if w in ('Hospital','Clinic')]
            return x['type'] in s['facilities'] or any(taxonomy.group(x['type'])==w.lower() for w in wide) or (None if x['type'] in ('Hospital','Clinic') and any(taxonomy.group(w)==x['type'].lower() for w in s['facilities']) else False)
        out['facility'] = any_of([fits(x) for x in places])
    if s['ownership'] or s['exclude_ownership']:
        def owned(x):
            o = x['ownership']
            return None if not o else o not in s['exclude_ownership'] and (not s['ownership'] or o in s['ownership'])
        out['ownership'] = any_of([owned(x) for x in places])
    for key in ('beds','branches'):
        if s[key]: out[key] = any_of([specs.holds(s[key],x[key]) for x in places])
    if s['accreditation']: out['accreditation'] = True if any(set(s['accreditation'])<=set(x['accreditation']) for x in places) else None
    if s['qualifications']: out['qualification'] = any(geo.norm(q) in geo.norm(' '.join(p['qualifications'])) for q in s['qualifications']) if p['qualifications'] else None
    if s['services']:
        have = geo.norm(' '.join(p['expertise']+p['specialties']+[v for x in places for v in x['services']]))
        out['service'] = True if any(all(w[:6] in have for w in geo.norm(v).split()) for v in s['services']) else None
    if s['contacts']:
        # Only contacts that are published, checked and not in doubt count here.
        have = {c['type'] for c in p['contacts'] if c['owner']!='conflicting'}|({'phone'} if any(c['type']=='whatsapp' and c['owner']!='conflicting' for c in p['contacts']) else set())
        out['contact'] = True if set(s['contacts'])<=have else None
    if s['teleconsult']: out['teleconsult'] = any_of([x['teleconsult'] for x in places])
    return {k:v for k,v in out.items() if only is None or k in only}

def distance(place,origin):
    """Straight-line distance with its accuracy, or None. An area centre is never shown as the clinic's own position."""
    at = geo.locate(place)
    return dict(km=round(geo.km(origin['lat'],origin['lon'],at['lat'],at['lon']),1),accuracy=at['accuracy']) if at else None

BUCKETS = dict(qualified='Qualified',verify='Needs verification',existing='Already in the sales sheet',excluded='Does not match')
def sort_out(p,s):
    """Put one prospect in exactly one group, with the reason. Order matters: sheet, failed rule, open question, qualified."""
    result = check(p,s); p['checks'] = result
    must = {k:v for k,v in result.items() if k not in s['prefer']}
    failed, unsure = [k for k,v in must.items() if v is False], [k for k,v in must.items() if v is None]
    why = []
    old = p.get('existing') or {}
    if old.get('class')=='stop': return put(p,'existing',['Marked do not contact in your sheet'])
    if old.get('exact') and (s['exclude_existing'] or old.get('class') in s['exclude_statuses']): return put(p,'existing',[old['label']])
    if failed: return put(p,'excluded',[specs.RULES[k]+' does not match' for k in failed])
    why += [specs.RULES[k]+' is not known' for k in unsure]
    if p['identity']=='conflict': why.append('Sources disagree on who this is')
    elif p['identity']=='low': why.append('Identity is not confirmed')
    if old and not old.get('exact'): why.append(old['label'])
    if p.get('similar'): why.append('Possible double: '+p['similar'][0]['why'])
    return put(p,'verify' if why else 'qualified',why)
def put(p,bucket,why): p['bucket'], p['why'] = bucket, why; return bucket
