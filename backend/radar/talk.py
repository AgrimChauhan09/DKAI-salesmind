"""What the rep writes to Doctor Radar, turned into one action. Fixed rules read it, so a follow-up costs nothing. Anything else goes to the Sales Copilot with the facts."""
import re
from . import people, place, score, setup, work
from .. import router
from ..discovery import contacts, evidence, geo, prospects, spec as specs, taxonomy

WHO = r'(?:doctors?|surgeons?|\w+olog(?:ist|y specialist)s?|\w+(?:et|at)ricians?|dentists?|psychiatrists?|physiotherapists?|oncologists?|specialists?|consultants?|radiologists?|physicians?|directors?|heads?|professors?|researchers?|experts?|kols?)\b'
FIND = r'\b(?:find|search|show|list|get|give|discover|look(?:ing)? for|need|want|identify|locate)\b'
ORDINAL = dict(first=1,second=2,third=3,fourth=4,fifth=5,sixth=6,seventh=7,eighth=8,ninth=9,tenth=10); WORDS = dict(one=1,two=2,three=3,four=4,five=5,six=6,seven=7,eight=8,nine=9,ten=10)
SIGNAL_WORDS = dict(ai=r'\bai\b|artificial intelligence|machine learning|innovat\w*|digital health',research=r'research|publish\w*|publication\w*|papers?|trials?|validat\w*|evaluat\w*',conference=r'conferences?|speakers?|seminars?',international=r'international|abroad|foreign',collaboration=r'collaborat\w*|partner\w*')
CUT = r'\s+(?:who|whom|whose|with|within|that|and|for|having|working|interested|instead|now|please|radius|area|because|to find|me)\b.*$|[.?!;].*$'
NEAR_ME = r'\b(?:near|around|of|from|close to) me\b|\bnear ?by\b|\bmy (?:current )?(?:location|area|position)\b|\bhere\b'
ME = r'^(?:me|my\b.*|here|this\b.*|these\b.*|the (?:list|radius|same|first|second|third)\b.*|it|them|(?:cardi|endocrin|neur|rheumat|dermat|gastroenter|pulmon|gyna?ec)olog(?:y|ical)\b.*|(?:neurosurgery|pa?ediatrics|orthopa?edics|medicine|diabetes|heart|skin)\b.*|oncology\b.*|cancer\b.*|breast\b.*|ai\b.*|healthcare\b.*|our\b.*|dkai\b.*|general|detail|depth|person|research\b.*|\d.*)$'

def number(text,default=None):
    """The positions in the list that a message names: "doctor number 3", "first three", "second result"."""
    low = text.lower(); top = re.search(r'\b(?:top|first|best)\s+(\d{1,2}|'+'|'.join(WORDS)+r')\b(?!\s*(?:km|kilomet))',low)
    if top: return list(range(1,min(12,int(WORDS.get(top[1]) or top[1]))+1))
    out = [int(m) for m in re.findall(r'(?:number|no\.?|nr\.?|#|doctor|result)\s*(\d{1,2})\b',low)]+[ORDINAL[m] for m in re.findall(r'\b('+'|'.join(ORDINAL)+r')\b',low)]
    return list(dict.fromkeys(out)) or default or []
def radius(text):
    m = re.search(r'(\d{1,4}(?:\.\d+)?)\s*(?:km|kms|kilomet\w+|k\.m)\b',text,re.I); m = m or re.search(r'\bradius\b\D{0,12}(\d{1,4})\b',text,re.I); return float(m[1]) if m else None
def years(text):
    """(at least, at most) years of experience that a message names."""
    m = re.search(r'(\d{1,2})\s*(?:-|to)\s*(\d{1,2})\s*(?:years?|yrs?)',text,re.I)
    if m: return float(m[1]), float(m[2])
    m = re.search(r'(\d{1,2})\s*\+?\s*(?:or more\s+|plus\s+)?(?:years?|yrs?)\b',text,re.I)
    return (None,None) if not m else (None,float(m[1])) if re.search(r'\b(?:less than|under|below|at most|up ?to)\b',text,re.I) else (float(m[1]),None)
OUT = r'\b(?:remove|exclude|hide|without|except|skip|not?)\b'
def excluded(text):
    """Specialties that a message does not want, as in "remove radiation oncologists"."""
    m = re.search(OUT+r'(.*)$',text,re.I); return list(taxonomy.specialties(m[1])) if m else []
def spot(text):
    """A place name in a message, or ''. "In oncology" is not a place."""
    for m in re.finditer(r'\b(near|around|in|of|at|to|from)\s+(?:the\s+)?(?=\w)',text,re.I):
        name = re.sub(CUT,'',text[m.end():],flags=re.I).strip(' ,.'); name = re.sub(r'\s+(?:pincode|pin code)$','',name,flags=re.I)
        if not name or len(name)>70 or re.match(ME,name,re.I): 
            if not re.match(r'\d{6}$',name or ''): continue
        sure = name[:1].isupper() or bool(geo.spot(name)) or m[1].lower() in ('near','around') or re.fullmatch(r'\d{6}',name)
        if sure and not re.search(r'\bdr\b|'+WHO,name,re.I) and (m[1].lower()!='to' or re.search(r'location|city|centre|center|move|go|switch|area',text[:m.start()],re.I)): return name
    found = geo.spot(text); return ', '.join(dict.fromkeys(f[1] for f in found if f[0]=='city')) if found and re.search(FIND,text,re.I) else ''

def read(text,s):
    """One message as dict(do, ...). do is None when it is a question for the Sales Copilot."""
    low = text.lower(); has = lambda w: bool(re.search(w,low)); km, where = radius(text), spot(text); listed = bool(s.people); nums = number(text); name = named(s,text)
    this = [name['id']] if name else []
    if listed and has(r'\b(?:this|that|the same|him|her|them|current) ?(?:doctor|one|person)?\b') and s.selected and not nums and not name: this = [s.selected]
    pick = dict(ids=this,which=nums)
    if re.search(r'\b(?:ppts?|powerpoint|presentations?|slides?|decks?|pdf)\b',low) or has(r'\b(?:draft|write|prepare|create|generate|make)\b.{0,40}\b(?:e-?mail|pitch)\b'): return dict(do='pitch',**pick)
    if has(r'\bstop\b') and len(low.split())<4: return dict(do='stop')
    if has(r'\b(?:compare|versus|vs)\b'): return dict(do='compare',**dict(pick,which=nums or [1,2,3]))
    if has(r'\bwhy\b.*\b(?:score|number|rank|above|points|percent|recommend\w*|match)|\bexplain\b.*\b(?:score|rank|match|points)'): return dict(do='explain',**pick)
    if has(r'\b(?:which|who|whom)\b.*\b(?:first|visit|meet|approach|start with)\b') and not has(r'\bsay\b'): return dict(do='first')
    if has(r'^\W*(?:who|which)\b.*\bpartner\w*|\b(?:highest|best|most|strongest)\b.*\bpartner\w*|\bsort\b.*\bpartner\w*'): return dict(do='rank',by='partnership')
    if has(r'\b(?:who|which|highest|best|more suitable|most)\b.*\b(?:demo\w*|demonstration|purchas\w*|buy\w*|buyers?)\b|\bsort\b.*\b(?:purchas\w*|buy\w*)'): return dict(do='rank',by='purchase')
    if has(r'\b(?:sort|order|arrange)\b'): return dict(do='sort',by='distance' if has('distance|near|close') else 'product' if has('product') else 'match')
    if has(r'\b(?:exclude|hide|remove|without|skip)\b.*\breviewed\b|\bnot reviewed\b'): return dict(do='filter',change=dict(fresh=True))
    if has(r'\b(?:clear|reset|remove)\b.*\bfilters?\b|\bshow (?:all|everyone|everybody)\b'): return dict(do='clear')
    if has(r'\bverified\b.*\b(?:locations?|distances?|address\w*|places?)\b|\b(?:locations?|distances?|address\w*)\b.*\bverified\b'): return dict(do='filter',change=dict(verified=True))
    if has(r'\b(?:mark|set)\b.*\breviewed\b'): return dict(do='mark',key='reviewed',**pick)
    if has(r'\bsave\b.*\b(?:doctor|session|him|her|this|number|first|second|third)\b'): return dict(do='mark',key='saved',**pick)
    gone = excluded(text)
    if listed and gone and not where and not km and not has(r'\b(?:find|search)\b'): return dict(do='filter',change=dict(exclude=gone))
    if listed and any(years(text)) and has(r'\bonly\b|\bfilter\b') and not where and not km: return dict(do='filter',change=dict(years=years(text)))
    alike = has(r'\b(?:similar to|similar|like|same as)\b') and not has(r'\b(?:would|i|you) like\b')
    who = re.search(r'\b(?:similar to|like|same as)\s+(?:the\s+)?(dr\.?\s+.+?|prof\.?\s+.+?)(?='+r'\s+(?:near|within|around|in my|who|with)\b|[.?!]|$)',text,re.I)
    if alike and (nums or this) and not (who and not this): return dict(do='alike',**pick)
    if alike and who: return dict(do='reference',text=who[1],km=km,where=where)
    if alike and has(r'reference|selected|ideal|profile') and has(WHO): return dict(do='find',km=km,where=where,near=has(NEAR_ME),alike=True,**wishes(text,low,s.target))
    if has(r'\breference\b') and has(r'\b(?:set|use|make|change|take)\b') and (this or nums): return dict(do='alike',**pick)
    if has(r'\b(?:research|deep dive|analy[sz]e|study|tell me (?:more )?about|background|look into|investigate|profile of|open)\b') and (this or nums or has(r'\bthis doctor\b')) and not has(FIND): return dict(do='deep',**pick)
    wanted = wishes(text,low,s.target)
    if has(r'\b(?:change|set|switch|move|update|use)\b.*\b(?:location|city|centre|center|area|place)\b') and where and not has(WHO): return dict(do='place',where=where,km=km)
    search = has(WHO) and (has(FIND) or km or where or has(NEAR_ME)) and not has(r'\b(?:what|how)\b.*\b(?:say|reply|answer|handle|convince|approach)\b')
    if has(r'\bonly\b') and listed and (wanted['signals'] or wanted['roles'] or wanted['specialties']) and not where and not km: return dict(do='filter',change=dict({k:v for k,v in wanted.items() if k!='target' and v}))
    if search: return dict(do='find',km=km,where=where,near=has(NEAR_ME),alike=False,**wanted)
    if km and (has(r'radius|increase|expand|widen|reduce|decrease|change|only|within|make|set|up ?to') or len(low.split())<5): return dict(do='radius',km=km)
    if has(r'\b(?:find|show|search|get|load)\b.*\bmore\b|^more\b|\btry again\b|\bretry\b|\bsearch (?:again|now)\b|^(?:start|search|go)$'): return dict(do='more')
    if where and len(low.split())<7 and not has(r'\?') and has(r'\b(?:near|around|in)\b'): return dict(do='place',where=where,km=km)
    return dict(do=None,**pick)

def wishes(text,low,current='oncology'):
    """The product, specialties, roles and activities that a request names."""
    found = [n for n in taxonomy.specialties(text)]; target = setup.target_in(text) or setup.target_for(found,current); t = setup.TARGETS[target or current]; table = t['specialties']
    named_ = [n for n in found if n in table and n not in ('Oncologist',*t['base'][:1])]
    # "Breast cancer surgeon" is the product area itself. "Surgical oncologist" is a real narrowing.
    signals = [k for k,w in SIGNAL_WORDS.items() if re.search(r'(?:'+w+r')',low)]
    if re.search(r'partners?\b|validat|evaluat',low) and 'research' in signals: signals = ['research']
    if re.search(r'healthcare ai products?|interested in',low): signals = [k for k in signals if k!='ai'] or ['ai']
    return dict(target=target,specialties=named_ if named_ and named_!=['Breast Surgeon'] else ['Breast Surgeon'] if re.search(r'surgeons?',low) and target=='breast' else [],roles=['director','head','chair','superintendent','chief'] if re.search(r'directors?|heads? of|\bhods?\b|administrators?',low) else [],signals=signals)

def named(s,text):
    """The one doctor in the list that a message names."""
    words = set(prospects.plain_name(text).split()); full = [p for p in s.people if (w:=set(prospects.plain_name(p['name']).split())) and len(w)>1 and w<=words]
    if len(full)==1: return full[0]
    m = re.search(r'\b(?:dr|prof)\b\.?\s*([a-z][\w.\']+(?:\s+[a-z][\w.\']+)?)',text,re.I); part = {w for w in prospects.plain_name(m[1]).split() if len(w)>2} if m else set()
    hits = [p for p in s.people if part and part&set(prospects.plain_name(p['name']).split())==part]; return hits[0] if len(hits)==1 else None

def reference_of(text):
    """A typed reference: dict(name, hospital, city, url, bio), or a question when it is not clear who is meant."""
    text = str(text or '').strip()[:8000]; url = re.search(r'https?://\S+',text)
    if url:
        clean = contacts.web(url[0].rstrip('.,)')); return (dict(url=clean,name=''),None) if clean else (None,'That link does not work. Give the address of a public profile page.')
    if len(text)>220: return dict(bio=text,name=''), None
    parts = [v.strip() for v in re.split(r',|\bat\b|\bfrom\b|\bin\b',re.sub(r'^\W*(?:dr|prof)\b\.?\s*','',text,flags=re.I)) if v.strip()]; name = (parts or [''])[0]; words = prospects.plain_name(name).split()
    rest = parts[1:]; town = next((v for v in rest if geo.city_of(v)),''); hospital = next((v for v in rest if v!=town),'')
    if not words: return None, 'Give the full name of the reference doctor.'
    if len(words)<2 and not hospital: return None, f"There are many doctors called Dr {name.title()}. Who exactly do you mean? Give the full name with the hospital and city, or a link to the official profile. You can also leave the reference out and describe the doctor."
    return dict(name=name,hospital=hospital,city=town), None

# ---------- facts for the Sales Copilot, the presentation and the email ----------
def lines(p,s):
    """The checked facts of one doctor: [(text, url)]. No phone number and no email."""
    out = []
    for f in people.facts(p):
        if f['field'] in ('name','phone','email','whatsapp','website','booking') or f['state'] not in ('Verified','Corroborated','Single source') or not f['sources']: continue
        v = f"{f['value']:g} years" if f['field']=='experience' else ', '.join(map(str,f['value'])) if isinstance(f['value'],list) else str(f['value']); out.append((f"{f['field'].replace('_',' ').capitalize()}: {v}",f['sources'][0]))
    d = p.get('deep')
    if d:
        for part in (d['technology']['ai_research'],*(d['background'][k] for k in ('clinical_interests','leadership','clinical_trials','publications','conferences','international','memberships','summary')),d['network']['collaborations'],d['technology']['digital_initiatives'],d['technology']['existing_technology']): out += [(c['text'],c['sources'][0]['url']) for c in part]
        out += [(f"Author of “{w['title']}”"+(f", {w['year']}" if w['year'] else ''),w['url']) for w in d['papers'][:4] if w['url']]
    else: out += [(x['text'],x['url']) for x in p['signals']]
    return list({t:(t,u) for t,u in out if contacts.web(u)}.values())
def doctor(p,s):
    """One doctor for a presentation and an email. The writer there checks each sentence again."""
    x = p['places'][(p.get('far') or [dict(i=0)])[0]['i']]; return dict(name=p['name'],specialty=(p['specialties'] or [''])[0],facility=x['name'] or '',city=x['city'] or '',facts=[dict(text=t,url=u) for t,u in lines(p,s)][:24])
def brief(chosen,s,known=()):
    """What the Sales Copilot needs to answer about these doctors, with numbered sources."""
    known = {k['url']:k for k in known if isinstance(k,dict) and re.fullmatch(r'W\d{1,3}',str(k.get('id'))) and contacts.web(k.get('url'))}; top = max([int(k['id'][1:]) for k in known.values()],default=0); out, size = [], 13000//max(1,len(chosen)); best = score.dkai(chosen[0],1) if chosen else []; t = setup.TARGETS[best[0]['key'] if best else 'platform']
    for p in chosen:
        rows = [f"## {p['name']}"]
        for text,u in lines(p,s)[:26]:
            if u not in known and top<999: top += 1; known[u] = dict(id=f'W{top}',url=u,title=contacts.domain(u) or u)
            rows.append(f"{text} [{known[u]['id']}]" if u in known else text)
        m = s.match(p); rows += [f"{score.NAMES[s.mode()]}: {m['points']}%, {m['coverage']}% of the factors known" if m['points'] is not None else 'Match: not enough evidence',f"Evidence confidence: {people.confidence(p)}",f"Medical identity: {people.medical(p)['text']}"]; n = score.needs(m); rows += [f"{k.capitalize()} requirements: {', '.join(x['text'] for x in n[k])}" for k in n if n[k]]
        both = score.potential(p,s.target); rows += [f"{k.capitalize()} potential{' (estimate from the search pages)' if v['estimate'] else ''}: {v['points'] if v['points'] is not None else 'not enough evidence'} of 100, {v['label']}, confidence {v['confidence']}. It is not a chance of a sale." for k,v in both.items()]
        if d:=p.get('deep'):
            rows += ['Suggested approach: '+d['strategy']['approach_as']+'. '+d['strategy']['approach'],'Prepared honest replies to objections: '+' '.join(f"{o['label']} {o['reply']}" for o in d['objections']),'Not known: '+'; '.join(d['unknowns'][:5])]
        else: rows.append('Not researched in depth yet.')
        out.append('\n'.join(rows)[:size])
    return dict(profile=f"DKAI product that fits best: {t['product']}. {t['note']}"+('' if t['listed'] else ' There are no facts about what this model does, so describe only the official DKAI Health platform.')+(f" Official facts: {t['facts']}" if t['listed'] else '')+'\n\n'+'\n\n'.join(out),known=list(known.values()))
