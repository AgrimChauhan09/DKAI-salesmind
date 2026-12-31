"""The search specification: what the rep wants, checked and cleaned. Numbers are read by rules here, not left to a model."""
import re
from . import geo, taxonomy
from .. import leads

MODES = ('quick','verified','deep')
SORTS = dict(priority='DKAI business relevance',experience='Experience',distance='Distance',size='Facility size',contact='Contact availability',complete='Data completeness',name='Name')
ROLES = dict(owner='Owner',director='Director',head='Head of department',senior='Senior consultant',professor='Professor',visiting='Visiting consultant',administrator='Administrator')
ROLE_WORDS = dict(owner=r'owners?|owned|own(?:s|ing)?|proprietors?|properitor|founders?|khud k[aei]|apn[aei]|self[ -]?owned|independent|malik',
    director=r'medical directors?|managing directors?|directors?|chairman|chairperson|\bceo\b|\bcmd\b',head=r'\bhods?\b|heads? of (?:the )?department|department heads?|head',
    senior=r'senior|sr\.? consultant|chief consultant|chief',professor=r'(?:assistant |associate )?prof(?:essors?|\.)?',visiting=r'visiting',
    administrator=r'administrators?|admin|medical superintendent|superintendent|hospital managers?|manager')
OWNERSHIP = ('private','government','trust')
OWNER_WORDS = dict(private=r'private|pvt',government=r'government|govt\.?|sarkari|public sector',trust=r'trust|charitable|ngo|mission')
CONTACTS = dict(phone='Business phone',email='Professional email',website='Official website',booking='Appointment link',whatsapp='Business WhatsApp')
CONTACT_WORDS = dict(phone=r'phones?|numbers?|mobile|contacts?|contact details|call',email=r'e-?mails?(?: id)?',website=r'web ?sites?',booking=r'appointment (?:link|page)s?|online (?:booking|appointment)s?',whatsapp=r'whats ?app')
ACCREDITATION = ('NABH','NABL','JCI')
# Rules a rep can switch between "must" and "nice to have".
RULES = dict(place='Place',radius='Distance',specialty='Specialty',kind='Doctor or facility',role='Role',experience='Experience',facility='Facility type',ownership='Ownership',beds='Beds',branches='Branches',
             accreditation='Accreditation',qualification='Qualification',service='Services',contact='Contact',teleconsult='Online consultation',existing='Existing leads')
LIMIT = 100

def blank():
    return dict(text='',kinds=[],places=[],exclude_places=[],origin=None,radius_km=None,nearby=False,specialties=[],roles=[],facilities=[],ownership=[],exclude_ownership=[],
                experience=None,beds=None,branches=None,accreditation=[],qualifications=[],services=[],contacts=[],teleconsult=False,
                product=None,exclude_existing=True,exclude_statuses=[],prefer=[],limit=20,mode='verified',sort='priority')

# ---------- numbers ----------
NUM = r'(\d+(?:\.\d+)?)'
MORE = r'more than|greater than|above|over|upar|exceeding|>'
LEAST = r'at ?least|minimum(?: of)?|min\.?|not less than|no less than|kam se kam|>=|starting from'
LESS = r'less than|fewer than|under|below|<'
MOST = r'at ?most|maximum(?: of)?|max\.?|up ?to|not more than|no more than|zyada se zyada|<='
UNITS = dict(experience=r'(?:years?|yrs?|saa?l|varsh)\b',beds=r'(?:\w+ )?bed(?:s|ded)?\b',radius=r'(?:kms?|kilomet(?:er|re)s?)\b',branches=r'branch(?:es)?\b')

def bound(text,unit):
    """A numeric condition such as 'more than 15 years' or '10 saal se zyada'. Returns {min,max,min_in,max_in} or None."""
    u, text = UNITS[unit], ' '.join(text.lower().split())
    out = lambda lo=None,hi=None,lo_in=True,hi_in=True: dict(min=lo and float(lo) if lo is not None else None,max=float(hi) if hi is not None else None,min_in=lo_in,max_in=hi_in)
    gap = r'\s*[-+]?\s*'
    if m := re.search(rf'(?:between\s+)?{NUM}\s*(?:-|–|to|and|se)\s*{NUM}{gap}{u}',text):
        lo, hi = sorted((float(m[1]),float(m[2]))); return out(lo,hi)
    if m := re.search(rf'(?:{LEAST})\s*{NUM}{gap}{u}|{NUM}{gap}{u}\s*(?:or more|and above|or above|minimum|plus|and more)|{NUM}\s*\+\s*{u}|{NUM}\s*(?:or more|plus)\s*{u}',text): return out(next(g for g in m.groups() if g))
    if m := re.search(rf'(?:{MOST})\s*{NUM}{gap}{u}|{NUM}{gap}{u}\s*(?:or less|or fewer|maximum|tak)\b|within\s*{NUM}{gap}{u}',text): return out(hi=next(g for g in m.groups() if g))
    if m := re.search(rf'(?:{MORE})\s*{NUM}{gap}{u}|{NUM}{gap}{u}\s*(?:ke |ka |ki )?se (?:zyada|jyada|jada|upar|adhik)|{NUM}\s*se (?:zyada|jyada|jada|upar|adhik)\s*(?:ke |ka )?{u}',text): return out(next(g for g in m.groups() if g),lo_in=False)
    if m := re.search(rf'(?:{LESS})\s*{NUM}{gap}{u}|{NUM}{gap}{u}\s*(?:ke |ka |ki )?se (?:kam|niche|neeche)|{NUM}\s*se (?:kam|niche|neeche)\s*{u}',text): return out(hi=next(g for g in m.groups() if g),hi_in=False)
    if m := re.search(rf'(?:exactly|equal to|exact)\s*{NUM}{gap}{u}',text): return out(m[1],m[1])
    # "10 km mein", "with 15 years of experience": a radius is a maximum, everything else a minimum.
    if m := re.search(rf'{NUM}{gap}{u}',text): return out(hi=m[1]) if unit=='radius' else out(m[1])
    return None

def holds(rule,value):
    """Does a number meet the condition? None when the number is not known, so unknown never passes by itself."""
    if value is None: return None
    if rule['min'] is not None and (value<rule['min'] or (value==rule['min'] and not rule['min_in'])): return False
    if rule['max'] is not None and (value>rule['max'] or (value==rule['max'] and not rule['max_in'])): return False
    return True

def opposite(rule):
    """'Remove those with less than 10 years' means keep 10 or more. None for a closed range, which has no single opposite."""
    if rule['min'] is not None and rule['max'] is None: return dict(min=None,max=rule['min'],min_in=True,max_in=not rule['min_in'])
    if rule['max'] is not None and rule['min'] is None: return dict(min=rule['max'],max=None,min_in=not rule['max_in'],max_in=True)
    return None

def says(rule,unit):
    n = lambda v: f'{v:g}'
    if rule['min'] is not None and rule['max'] is not None: return f"exactly {n(rule['min'])} {unit}" if rule['min']==rule['max'] else f"{n(rule['min'])} to {n(rule['max'])} {unit}"
    if rule['min'] is not None: return f"{'at least' if rule['min_in'] else 'more than'} {n(rule['min'])} {unit}"
    return f"{'at most' if rule['max_in'] else 'less than'} {n(rule['max'])} {unit}"

WORD_NUMBERS = dict(ten=10,twenty=20,fifty=50,hundred=100,five=5,three=3,two=2,das=10,bees=20,pachas=50,sau=100,paanch=5,panch=5)
def limit_in(text):
    """How many leads were asked for. Numbers that belong to years, beds, distance, time or a PIN are skipped."""
    text = re.sub(r'\b('+'|'.join(WORD_NUMBERS)+r')\b(?= (?:more |naye |new |aur |top |best |\w+ )?(?:doctors?|leads?|hospitals?|clinics?|\w+ists?|prospects?|customers?))',lambda m: str(WORD_NUMBERS[m[1].lower()]),text,flags=re.I)
    for m in re.finditer(r'(?<![\d.])\d{1,4}(?![\d.]*\d)',text):
        after, before = text[m.end():m.end()+22].lower(), text[max(0,m.start()-22):m.start()].lower()
        if re.match(r'\s*(?:\+|-|–|to|and|or more|plus)?\s*\d*\s*(?:years?|yrs?|saa?l|varsh|\w* ?beds?|bedded|kms?\b|kilomet|hours?|hrs?|ghante|min|branch|%|am\b|pm\b|baje|lakh|rs|days?)',after): continue
        if re.search(r'(?:than|least|most|between|above|below|over|under|within|sector|block|ward|phase|pin|pin code|pincode|minimum|maximum|and|to)\s*$',before) and not re.search(r'find\s*$|top\s*$|give me\s*$',before): continue
        if re.match(r'\s*se (?:zyada|jyada|kam|upar)',after): continue
        n = int(m.group())
        if n: return min(n,LIMIT)
    return None

# ---------- reading a sentence by rules ----------
def has(words,text): return re.search(r'(?<!\w)(?:'+words+r')(?!\w)',text,re.I)
OUT = r'\b(?:excluding|exclude|except(?: for)?|without|other than|not (?:in|from)|but not|remove|avoid|leaving out)\b'
OUT_AFTER = r'\s*(?:ko\s*)?(?:chhod|chod|hata|nikal)\w*|\s*(?:ke alawa|ke siva)'

def places_in(text):
    """Places in the sentence, split into wanted and excluded."""
    want, no = [], []
    found = geo.spot(text)
    for i,(kind,name,start,end) in enumerate(found):
        before = text[:start]
        m = None
        for m in re.finditer(OUT,before,re.I): pass
        # "excluding" also covers the next place in "excluding Mumbai and Pune", until a word such as "with" or "in".
        out = bool(m) and not re.search(r'\b(?:with|in|from|near|who|having|including|but|for|and (?:have|with))\b',before[m.end():],re.I) or bool(re.match(OUT_AFTER,text[end:],re.I))
        (no if out else want).append((kind,name))
    return want, no

def resolve(kind,name,state=None):
    """Turn a named place into searchable areas. Returns (areas, question)."""
    name = ' '.join(str(name or '').split())
    if not name: return [], None
    if kind=='pin' or re.fullmatch(r'\d{6}',name):
        p = geo.pin(name)
        return ([dict(kind='pin',name=name,**p)],None) if p else ([],f'I do not know the PIN code {name}. Please check it.')
    key = geo.norm(name)
    if key in geo.REGIONS: return [resolve(k,n,s)[0][0] for k,n,s in geo.REGIONS[key]], None
    st = geo.state_of(name) if kind!='city' or geo.norm(name) in {geo.norm(s) for s in geo.ALL_STATES} else None
    if st: return [dict(kind='state',name=st,state=st)], None
    within = geo.state_of(state) if state else None
    found = geo.find(name,within) or (geo.find(name) if not within else [])
    if found:
        if not within and geo.unclear(found):
            return [], f"Which {found[0]['name']} do you mean: "+' or '.join(dict.fromkeys(p['state'] for p in found[:4]))+'?'
        p = found[0]
        if kind=='district' and p['kind']=='city' and p['district']: p = dict(kind='district',name=p['district'],state=p['state'],district=p['district'],lat=p['lat'],lon=p['lon'])
        return [{k:p.get(k) for k in ('kind','name','state','district','lat','lon')}], None
    return [], f'I could not find “{name}” in India. Check the spelling or add the state.'

def by_rules(text):
    """Everything that fixed rules can read. Used alone when the small model is not available, and always for numbers."""
    s = blank(); s['text'] = text = ' '.join(str(text or '').split())
    low = text.lower()
    want, no = places_in(text)
    s['places'] = [dict(kind=k,name=n) for k,n in want]; s['exclude_places'] = [dict(kind=k,name=n) for k,n in no]
    s['places'] += [dict(kind='pin',name=c) for c in re.findall(r'(?<!\d)[1-9]\d{5}(?!\d)',text)]
    # An area comes after "near", after "km of", or before its city: "in Alkapuri, Vadodara".
    for m in re.finditer(r'(?:\bnear|\bk\w*m\w* (?:of|from|around)) (?!me\b|my\b|by\b)([A-Z][\w-]+(?: [A-Z][\w-]+)?)|\b(?:in|at|around) ([A-Z][\w-]+(?: [A-Z][\w-]+)?), ?(?=[A-Z])',text):
        name = m[1] or m[2]
        if not any(geo.norm(name).startswith(geo.norm(n)) for _,n in want) and name not in {p['name'] for p in s['places']}: s['places'].append(dict(kind='area',name=name))
    s['specialties'] = list(taxonomy.specialties(text)); s['product'] = product_in(text)
    # "clinic number" asks for a contact, not for clinics only.
    s['facilities'] = list(taxonomy.facilities(re.sub(r'\b(?:clinic|hospital|reception)s?(?=(?: ka| ke| ki)? (?:reception |business |published )?(?:contact|number|phone|e-?mail))','',text,flags=re.I)))
    for key,words in ROLE_WORDS.items():
        if has(words,low) and not (key=='head' and not has(r'\bhods?\b|heads? of|department heads?',low)): s['roles'].append(key)
    if has(r'administrators?',low) and 'director' not in s['roles'] and has('director',low): s['roles'].append('director')
    for key,words in OWNER_WORDS.items():
        if m := has(words,low):
            (s['exclude_ownership'] if re.search(OUT+r'[^,.]{0,20}$',low[:m.start()]) or re.match(r'[^,.]{0,20}'+OUT_AFTER,low[m.end():]) else s['ownership']).append(key)
    for key in ('experience','beds','branches'): s[key] = bound(text,key)
    near = bound(text,'radius'); s['radius_km'] = near and (near['max'] or near['min'])
    s['accreditation'] = [a for a in ACCREDITATION if has(a.lower(),low)]
    for key,words in CONTACT_WORDS.items():
        if has(words,low): s['contacts'].append(key)
    s['teleconsult'] = bool(has(r'tele ?consult\w*|online consult\w*|video consult\w*',low)) and s['product']!='platform'
    s['nearby'] = bool(has(r'nearby|surrounding|neighbou?ring|aas ?paas ke',low))
    s['near_me'] = bool(has(r'near me|near my|my (?:current )?location|around me|mere (?:aas ?paas|paas|nazdeek|najdik)|current location',low))
    s['kinds'] = kinds_in(low,s)
    s['limit'] = limit_in(text) or 20
    if has(r'deep research|complete research|full research',low): s['mode'] = 'deep'
    elif has(r'quick(?:ly)?|jaldi|fast',low): s['mode'] = 'quick'
    return s

def product_in(text):
    """A DKAI product counts only when the sentence is about selling something, so "cardiologist" alone is not a product."""
    if has(r'dkai\S*|products?|ai model|\bai\b|models?|recorder|documentation|software|sell|buyers?|bech\w*|customers? for|benefit from|solutions?',text): return taxonomy.product(re.sub(r'\w*(?:ologists?|icians?|surgeons?)\b',' ',text))
    return None

def kinds_in(low,s):
    people = bool(s['specialties']) or bool(has(r'doctors?|physicians?|surgeons?|consultants?|owners?|directors?|professors?|administrators?|\w+ologists?|dentists?',low))
    place = has(r'hospitals?|clinics?|cent(?:re|er)s?|lab\w*|nursing homes?|polyclinics?|facilit(?:y|ies)|institutions?',low)
    # "Hospitals with 100 beds" asks for places. "Doctors who own a hospital" asks for people.
    if people: return ['doctor']
    return ['facility'] if place else []

# ---------- validation ----------
def words_list(value,allowed=None,size=12):
    items = [' '.join(v.split())[:80] for v in value if isinstance(v,str) and v.strip()] if isinstance(value,list) else []
    return list(dict.fromkeys(v for v in items if allowed is None or v in allowed))[:size]

def number_rule(value,top):
    if not isinstance(value,dict): return None
    ok = lambda v: float(v) if type(v) in (int,float) and 0<=v<=top else None
    lo, hi = ok(value.get('min')), ok(value.get('max'))
    if lo is None and hi is None: return None
    if lo is not None and hi is not None and lo>hi: lo, hi = hi, lo
    return dict(min=lo,max=hi,min_in=value.get('min_in') is not False,max_in=value.get('max_in') is not False)

def origin_of(value):
    """A start point: browser coordinates inside India, or nothing."""
    if not isinstance(value,dict) or not all(type(value.get(k)) in (int,float) for k in ('lat','lon')): return None
    lat, lon = float(value['lat']), float(value['lon'])
    if not (6<=lat<=37.6 and 68<=lon<=97.5): return None
    return dict(lat=lat,lon=lon,label=str(value.get('label') or 'your location')[:80])

def clean(value):
    """A safe, complete specification plus questions the rep must answer first. Unknown keys and wrong types are dropped."""
    value, s, ask = value if isinstance(value,dict) else {}, blank(), []
    s['text'] = str(value.get('text') or '')[:2000]
    for target,exclude in (('places',False),('exclude_places',True)):
        waiting = []
        items = [p for p in value.get(target,[]) if isinstance(p,dict)][:40] if isinstance(value.get(target),list) else []
        # In "Hamirpur, Himachal Pradesh" the state says which Hamirpur is meant.
        states = {st for p in items if (st:=geo.state_of(p.get('name')))}
        hint = next(iter(states)) if len(states)==1 else None
        for p in items:
            if p.get('kind')=='area' : waiting.append(p); continue
            found, question = resolve(p.get('kind'),p.get('name'),p.get('state') or hint)
            if not found and hint and not p.get('state'): found, question = resolve(p.get('kind'),p.get('name'))
            s[target] += [f for f in found if f not in s[target]]
            if question: waiting.append(dict(p,question=question))
        for p in waiting:
            # An area such as Alkapuri needs its town, or a single match in India.
            towns = [t for t in s['places'] if t['kind']=='city']
            found = next((a for a in (geo.area(p.get('name'),t) for t in towns) if a),None)
            if not found:
                spots = {(geo.pin(c)['state'],geo.pin(c)['district']) for c in geo.index()['areas'].get(geo.norm(p.get('name')),[])}
                if len(spots)==1: found = geo.area(p['name'])
                elif len(spots)>1 and 'question' not in p: ask.append(f"“{p['name']}” is an area in {len(spots)} districts. Which city is it in?"); continue
            if found:
                s[target].append(found)
                if not exclude: s['places'] = [t for t in s['places'] if not (t['kind']=='city' and t in towns and geo.area(p['name'],t))]
            elif not exclude: ask.append(p.get('question') or f"I could not find the area “{p.get('name')}”. Add its city or PIN code.")
    # "Vadodara, Gujarat" means Vadodara. The state on its own would search everywhere in it.
    s['places'] = [p for p in s['places'] if p['kind']!='state' or not any(q['kind']!='state' and q['state']==p['state'] for q in s['places'])]
    s['origin'] = origin_of(value.get('origin'))
    r = value.get('radius_km'); s['radius_km'] = float(r) if type(r) in (int,float) and .5<=r<=300 else None
    s['specialties'] = list(dict.fromkeys(taxonomy.specialty(x) for x in words_list(value.get('specialties'))))
    s['facilities'] = words_list(value.get('facilities'),taxonomy.FACILITIES)
    s['kinds'] = words_list(value.get('kinds'),('doctor','facility'))
    s['roles'], s['contacts'] = words_list(value.get('roles'),ROLES), words_list(value.get('contacts'),CONTACTS)
    s['ownership'], s['exclude_ownership'] = words_list(value.get('ownership'),OWNERSHIP), words_list(value.get('exclude_ownership'),OWNERSHIP)
    s['ownership'] = [o for o in s['ownership'] if o not in s['exclude_ownership']]
    s['accreditation'] = words_list(value.get('accreditation'),ACCREDITATION)
    s['qualifications'], s['services'] = words_list(value.get('qualifications')), words_list(value.get('services'))
    s['experience'], s['beds'], s['branches'] = number_rule(value.get('experience'),80), number_rule(value.get('beds'),10000), number_rule(value.get('branches'),2000)
    s['product'] = taxonomy.product(value['product']) if isinstance(value.get('product'),str) else None
    for key in ('teleconsult','nearby'): s[key] = value.get(key) is True
    s['exclude_existing'] = value.get('exclude_existing') is not False
    s['exclude_statuses'] = words_list(value.get('exclude_statuses'))
    s['prefer'] = words_list(value.get('prefer'),RULES,20)
    n = value.get('limit'); s['limit'] = max(1,min(LIMIT,int(n))) if type(n) in (int,float) else 20
    s['mode'] = value.get('mode') if value.get('mode') in MODES else 'verified'
    s['sort'] = value.get('sort') if value.get('sort') in SORTS else 'priority'
    # "Vadodara and nearby" becomes a distance that the rep can see and change.
    if s['nearby'] and not s['radius_km'] and len(s['places'])==1 and s['places'][0].get('lat') is not None: s['radius_km'] = 30.0 if s['places'][0]['kind']=='city' else 10.0
    if s['radius_km'] and not s['origin']:
        # "Within 5 km of Alkapuri": measure from the centre of the named place.
        spot = next((p for p in s['places'] if p.get('lat') is not None),None)
        if spot and len(s['places'])==1: s['origin'] = dict(lat=spot['lat'],lon=spot['lon'],label=spot['name']+' (centre)')
    if s['origin'] and not s['places']:
        town = geo.town_near(s['origin']['lat'],s['origin']['lon'])
        if town: s['places'] = [{k:town.get(k) for k in ('kind','name','state','district','lat','lon')}]
        s['radius_km'] = s['radius_km'] or 10.0
    if not s['places'] and not ask: ask.append('Which city, district, state or PIN code should I search?')
    if not s['kinds']: s['kinds'] = ['doctor'] if s['specialties'] or s['roles'] or s['experience'] or not s['facilities'] else ['facility']
    return s, list(dict.fromkeys(ask))

def combine(rules,model):
    """Join the two readings. Rules decide every number. The model decides names and lists, and rules fill what it left out."""
    if not model: return rules
    s = {**rules,**{k:v for k,v in model.items() if v not in (None,[],'')}}
    for key in ('experience','beds','branches','radius_km','text','limit'):
        s[key] = rules[key] if rules.get(key) else model.get(key)
    s['near_me'] = bool(rules.get('near_me') or model.get('near_me'))
    s['prefer'] = model.get('prefer') or []
    return s

def chips(s):
    """The specification in words, for the rep to check. Each one names the rule behind it."""
    name = lambda p: p['name']+(f", {p['state']}" if p['kind'] in ('city','district','area') and p.get('state') and p['state']!=p['name'] else '')
    out = []
    def add(rule,text):
        if text: out.append(dict(rule=rule,text=text,must=rule not in s['prefer']))
    add('place',' + '.join(name(p) for p in s['places'][:4])+(f" + {len(s['places'])-4} more" if len(s['places'])>4 else ''))
    if s['exclude_places']: add('place','Not in '+', '.join(p['name'] for p in s['exclude_places']))
    if s['radius_km'] and s['origin']: add('radius',f"Within {s['radius_km']:g} km of {s['origin']['label']}")
    add('specialty',' or '.join(s['specialties']))
    if s['kinds']==['facility']: add('kind','Hospitals, clinics and centres')
    add('role',' or '.join(ROLES[r] for r in s['roles'])); add('facility',' or '.join(s['facilities']))
    add('ownership',' or '.join(o.title() for o in s['ownership'])); add('ownership','Not '+', '.join(s['exclude_ownership']) if s['exclude_ownership'] else '')
    for key,unit in (('experience','years of experience'),('beds','beds'),('branches','branches')):
        if s[key]: add(key,says(s[key],unit).capitalize())
    add('accreditation',' and '.join(s['accreditation'])); add('qualification',' or '.join(s['qualifications'])); add('service',' or '.join(s['services']))
    add('contact',' and '.join(CONTACTS[c] for c in s['contacts'])); add('teleconsult','Online consultation' if s['teleconsult'] else '')
    if s['product']: out.append(dict(rule=None,text='For '+leads.PRODUCTS[s['product']]['name'],must=True))
    return out
