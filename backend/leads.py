"""Lead filters, DKAI product matching and the lead priority score."""
import json, re, threading
from urllib.request import Request, urlopen
from . import config

CATALOG = json.loads((config.CONTENT/'catalog.json').read_text(encoding='utf8'))
# IDs follow the catalog order, so a citation means the same page for the whole chat.
PRODUCTS = {key:dict(p,id=f'D{i}') for i,(key,p) in enumerate(CATALOG['products'].items(),1)}
FIELDS = ('name','clinic','city','category','experience','facility','staff','status','notes')
LABELS = dict(product_fit='DKAI product fit',stage='Sales stage',buying_intent='Buying interest',need='Confirmed need',
              readiness='Ready to decide',ai_interest='Interest in AI or digital tools',facility='Facility type')
MISSING = dict(buying_intent='Not known yet. Note how the doctor reacts.',need='No need confirmed yet. Ask in the visit.',
               readiness='Decision-maker, budget and timing not confirmed.',ai_interest='No public sign found. Ask in the visit.')
IDENTITY = dict(strong='Strong match',probable='Probable match',multiple='More than one possible person',conflicting='Facts conflict',insufficient='Not enough public information')
BLOCK = re.compile(r'```dkai-(score|next|memory)\s*(.*?)(?:```|\Z)', re.S)
new_pages = []

def watch_site():
    """Look for official product pages that are not in catalog.json yet. Uses no API credits."""
    def run():
        try:
            with urlopen(Request('https://dkaitech.com/sitemap.xml',headers={'User-Agent':'Mozilla/5.0'}),timeout=15) as r:
                found = re.findall(r'<loc>\s*(https://dkaitech\.com/(?:model|product)/[\w-]+/?)\s*</loc>',r.read(2_000_000).decode('utf8','replace'))
        except (OSError,ValueError): return
        known = json.dumps(CATALOG['products'])
        new_pages[:] = [u for u in dict.fromkeys(found) if u.rstrip('/')+'/' not in known][:20]
        if new_pages: print('New DKAI pages not in catalog.json:',*new_pages,flush=True)
    threading.Thread(target=run,daemon=True).start()

def clean_lead(value):
    """Return only known text fields, or None when no lead was given."""
    if value is None: return None
    if not isinstance(value,dict): raise ValueError('Invalid lead details.')
    lead = {}
    for field in FIELDS:
        text = value.get(field) or ''
        if not isinstance(text,str) or len(text)>(4000 if field=='notes' else 200):
            raise ValueError(f'Lead {field} is too long or invalid.')
        lead[field] = text.strip()
    if not lead['name']: raise ValueError('Enter the doctor or facility name.')
    return lead

def rule(kind,text):
    return next((r for r in CATALOG[kind] if text and re.search(r['match'],text,re.I)),None)

def rejected(memory):
    """Catalog keys the doctor has already turned down."""
    said = ' | '.join((memory or {}).get('rejected_products',[])).lower()
    word = lambda p: 'platform' if 'platform' in p['name'] else p['name'].split()[0].lower()
    return {k for k,p in PRODUCTS.items() if word(p) in said}

def match(lead,memory=None):
    """Best products for this category, leaving out rejected ones."""
    found = rule('categories',lead['category']) or dict(fit=None,products=['platform'],why='Category missing. Ask what they practise.')
    no = rejected(memory)
    keep = [k for k in found['products'] if k not in no]
    fit, why = found['fit'], found['why']
    if len(keep)<len(found['products']) and found['products'][0] in no:
        fit = .5 if keep and keep!=['platform'] else .35 if keep else .1
        why = 'The best match was turned down. '+('Another product may still fit.' if keep else 'No other close match.')
    return dict(fit=fit,why=why,products=[PRODUCTS[k] for k in keep],keys=keep)

def flags(found,no=()):
    """Match flag lines for one category: how close each DKAI tool is to the specialty. Not a measured result."""
    def flag(name,value):
        percent = round(value*100)
        return f"{name}: {'🟢' if percent>=80 else '🟡' if percent>=50 else '🔴'} {percent}%"
    value = lambda k: CATALOG['platform_fit'] if k=='platform' else found.get('fits',{}).get(k,found['fit'])
    lines = [flag(f"{PRODUCTS[k]['name']} [{PRODUCTS[k]['id']}]",value(k)) for k in found['products'] if k not in no]
    if found['products']==['platform']: lines.insert(0,flag('Specialty AI tool (none for this category)',0))
    return lines

def match_flags(lead,no=()):
    """Flags for this lead, or for every category when the sheet does not give a usable one."""
    found = rule('categories',lead['category']) if lead else None
    if found and found['fit'] is not None: return ['Match flags for this doctor:',*flags(found,no)]
    return ['Match flags by category. The category is not confirmed, so use the line for the specialty your research confirms:',
            *[f"{'any other' if r['match']=='.' else r['match']} = {'; '.join(flags(r,no))}" for r in CATALOG['categories'] if r['fit'] is not None]]

def brief(lead=None,memory=None):
    """Trusted instructions: what DKAI offers, best matches first, and the goal for this sales stage."""
    found = match(lead,memory) if lead else dict(why='',keys=[])
    no = rejected(memory)
    line = lambda k: f"[{PRODUCTS[k]['id']}] {PRODUCTS[k]['name']} ({PRODUCTS[k]['url']}): {PRODUCTS[k]['facts']}"
    out = ['','DKAI products from the official site. Cite these IDs for DKAI claims.']
    if lead: out += ['Match note: '+found['why'],'Best matches:',*(map(line,found['keys']) if found['keys'] else ['none'])]
    out += ['Other products:',*[line(k) for k in PRODUCTS if k not in found['keys'] and k not in no]]
    out += match_flags(lead,no)
    if no: out.append('Turned down by this doctor: '+', '.join(PRODUCTS[k]['name'] for k in PRODUCTS if k in no))
    if new_pages: out.append('New official pages, details not known yet: '+', '.join(new_pages))
    out.append(CATALOG['limits'])
    stage = rule('stages',(memory or {}).get('stage') or lead['status']) if lead else None
    if stage: out.append('Goal for this sales stage: '+stage['goal'])
    return '\n'.join(out)

def split(answer):
    """Separate the visible answer from the hidden blocks."""
    found = {}
    for kind,text in BLOCK.findall(answer):
        try: found[kind] = json.loads(text)
        except ValueError: pass
    return BLOCK.sub('',answer).strip(), found

def rated(item):
    """A 0-4 rating as 0-1, or None if missing or invalid."""
    value = item.get('rating') if isinstance(item,dict) else None
    return value/4 if type(value) in (int,float) and 0<=value<=4 else None

def reason(item,default):
    text = item.get('reason') if isinstance(item,dict) else None
    return re.sub(r'\s*\[[DW]?\d+\]','',text)[:240] if isinstance(text,str) and text.strip() else default

def assess(lead,ratings,refs,previous=None,memory=None,reported=True):
    """Lead priority out of 100. It orders leads; it is not a measured chance of a sale.

    previous is the evidence of the last score, reused when a turn brings nothing new.
    reported is False when the rep has not told us anything about the doctor's reaction."""
    previous, memory = previous if isinstance(previous,dict) else {}, memory or {}
    identity = next((i for i in (ratings.get('identity'),previous.get('identity')) if isinstance(i,str) and i in IDENTITY),'insufficient')
    evidence, factors = dict(identity=identity), []
    def add(key,value,why,sources=()):
        factors.append(dict(key=key,label=LABELS[key],weight=CATALOG['weights'][key],value=value,reason=why,sources=list(sources)))

    found = match(lead,memory)
    add('product_fit',found['fit'],found['why'])
    stage = rule('stages',memory.get('stage') or lead['status'])
    add('stage',stage and stage['value'],stage['why'] if stage else 'Status missing.')
    for key in ('buying_intent','need','readiness'):
        options = [ratings.get(key)] if reported else []
        item = next((i for i in options+[previous.get(key)] if rated(i) is not None),None)
        if item: evidence[key] = dict(rating=item['rating'],reason=reason(item,'From your notes.'))
        add(key,rated(item),reason(item,'From your notes.') if item else MISSING[key])
    # Web evidence counts only for the right person and with a real source.
    item, old = ratings.get('ai_interest'), previous.get('ai_interest')
    ids = item.get('sources') if isinstance(item,dict) else None
    urls = [refs[str(i)]['url'] for i in ids if str(i) in refs] if isinstance(ids,list) else []
    if not urls or rated(item) is None:
        item, urls = old, [u for u in (old.get('urls') or []) if isinstance(u,str) and re.match(r'https?://',u)] if isinstance(old,dict) else []
    value = rated(item) if urls and identity=='strong' else None
    if value is not None: evidence['ai_interest'] = dict(rating=item['rating'],reason=reason(item,'Public evidence found.'),urls=urls)
    add('ai_interest',value,reason(item,'Public evidence found.') if value is not None else MISSING['ai_interest'] if identity=='strong' else 'Not counted until the doctor’s identity is clear.',urls if value is not None else ())
    place = rule('facilities',lead['facility'])
    add('facility',place and place['value'],place['why'] if place else 'Facility type missing.')

    total = sum(f['weight'] for f in factors)
    known = sum(f['weight'] for f in factors if f['value'] is not None)
    base = sum(f['weight']*f['value'] for f in factors if f['value'] is not None)
    stop = memory.get('do_not_contact') is True
    cap = 0 if stop else stage.get('cap',100) if stage else 100
    # Unknown factors count as half. The range shows them at worst and at best.
    score,low,high = (min(cap,round(100*(base+(total-known)*x)/total)) for x in (.5,0,1))
    confidence = 'Low' if known<.55*total else 'High' if known>=.8*total and identity=='strong' else 'Medium'
    verdict = 'Do not contact. The doctor asked you to stop.' if stop else next(v['label'] for v in CATALOG['verdicts'] if score>=v['min'])
    return dict(score=score,low=low,high=high,confidence=confidence,verdict=verdict,identity=identity,identity_label=IDENTITY[identity],
                factors=factors,products=[] if stop else [dict(name=p['name'],url=p['url']) for p in found['products']],evidence=evidence)
