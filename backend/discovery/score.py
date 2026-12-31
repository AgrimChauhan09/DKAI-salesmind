"""DKAI lead priority for a new prospect: fixed points for known facts. It orders leads. It is not a chance of a sale or a rating of the doctor."""
import json
from .. import config, leads
from . import prospects, taxonomy

SETTINGS = json.loads((config.CONTENT/'discovery.json').read_text(encoding='utf8'))
WEIGHTS = SETTINGS['weights']
LABELS = dict(product='DKAI product relevance',role='Ownership or decision role',facility='Facility type and services',need='Confirmed business need',contact='Checked business contact',experience='Professional experience',digital='Digital readiness')
ASK = dict(product='Which cases do you see most often?',role='Who decides on new software here?',facility='How many doctors and staff work here?',need='What takes most of your time after consultations?',contact='Ask the front desk for the right business number.',
           experience='How long has the practice been running?',digital='How do you manage appointments and records today?')

def product_for(p,wanted=None):
    """Products for this prospect: the one the rep is selling first, when it fits, then the catalog match."""
    places = p['places'][0]
    text = ' '.join(p['specialties']) or (' '.join(taxonomy.specialties(' '.join([p['name'],*places['services']]))))
    if not taxonomy.human(p['specialties']): return []
    rows = [leads.rule('categories',s) for s in (p['specialties'] or taxonomy.specialties(text))]
    # A hospital or clinic with no single specialty is matched on its workflow.
    if not rows and p['kind']=='facility': rows = [dict(fit=.6,products=['platform'],why='Works for a facility with bookings, records and several staff.')] if taxonomy.group(places['type'])!='diagnostic' else [leads.rule('categories','diagnostic lab')]
    out = {}
    for row in rows:
        if not row or row['fit'] is None: continue
        for k in row['products']:
            fit = leads.CATALOG['platform_fit'] if k=='platform' and len(row['products'])>1 else row.get('fits',{}).get(k,row['fit'])
            if any('owner' in x['roles'] or 'director' in x['roles'] for x in p['places']) and k=='platform': fit = max(fit,.75)
            if k not in out or out[k][0]<fit: out[k] = (fit,row['why'])
    order = sorted(out.items(),key=lambda x: (x[0]!=wanted,-x[1][0]))
    return [dict(key=k,name=leads.PRODUCTS[k]['name'],url=leads.PRODUCTS[k]['url'],fit=round(f,2),why=why,**taxonomy.availability(k)) for k,(f,why) in order]

def rate(p,wanted=None):
    """Points per factor. A factor with no evidence is Unknown: it adds nothing, and it is not counted against the prospect."""
    places, factors = p['places'], []
    def add(key,value,reason,sources=()): factors.append(dict(key=key,label=LABELS[key],weight=WEIGHTS[key],value=value,points=None if value is None else round(WEIGHTS[key]*value,1),reason=reason,sources=[s for s in sources if s][:3],ask=ASK[key] if value is None else ''))
    src = lambda field: [i['source_url'] for e in p['facts'].get(field,[]) for i in e['items'] if i['checked']]
    products = product_for(p,wanted); p['products'] = products
    if wanted:
        hit = next((x for x in products if x['key']==wanted),None)
        known = p['specialties'] or p['kind']=='facility'
        add('product',hit['fit'] if hit else 0 if known else None,(hit['name']+': '+hit['why']) if hit else 'The chosen product does not match this specialty.' if known else 'Specialty is not known.',src('specialty'))
    else: add('product',products[0]['fit'] if products else None,products[0]['name']+': '+products[0]['why'] if products else 'Specialty is not known.',src('specialty'))
    roles = {r for x in places for r in x['roles']}
    level = next(((v,t) for r,v,t in (('owner',1,'Owner in a public source'),('director',.8,'Director in a public source'),('administrator',.7,'Administrator in a public source'),('head',.6,'Department head'),('senior',.4,'Senior consultant'),('professor',.3,'Teaching role. Purchase is usually central'),('visiting',.15,'Visiting consultant. Probably does not decide')) if r in roles),None)
    if p['kind']=='facility' and places[0]['owner'] and not level: level = (.6,'Person in charge is named in the source')
    add('role',level and level[0],level[1] if level else 'Role and decision power are not known.',src('role'))
    row = leads.rule('facilities',places[0]['type'] or '') if places[0]['ownership']!='government' else leads.rule('facilities','government')
    add('facility',row and row['value'],row['why'] if row else 'Facility type is not known.',src('facility'))
    # Only the sales team can confirm a need. A new prospect has none yet, and the app never guesses one.
    need = (p.get('existing') or {}).get('need')
    add('need',need and 1,need or 'Not known before you talk to them.')
    known = {'high':1,'medium':.6}.get(p['contact_confidence'])
    add('contact',known,{'high':'Published on an official page','medium':'Seen in one source'}.get(p['contact_confidence'],'No checked business contact yet.'),[c['items'][0]['source_url'] for c in p['contacts'] if c['type'] in ('phone','email')][:2])
    y = p['experience']
    add('experience',None if y is None else 1 if y>=10 else .6 if y>=5 else .3,f'{y:g} years in the source' if y else 'Years of experience are not known.',src('experience'))
    signs = [w for w,v in (('own website',any(x['website'] for x in places)),('online appointments',any(c['type']=='booking' for c in p['contacts'])),('online consultation',any(x['teleconsult'] for x in places)),('software named: '+(places[0]['software'] or ''),places[0]['software'])) if v]
    add('digital',min(1,.5*len(signs)) if signs else None,', '.join(signs).capitalize() if signs else 'No public sign found.',[x['website'] for x in places])
    low = sum(f['points'] or 0 for f in factors); open_ = sum(f['weight'] for f in factors if f['value'] is None)
    covered = 100-open_
    level = 'High' if low>=SETTINGS['high'] and covered>=SETTINGS['high_coverage'] and p['identity'] in ('high','medium') else 'Medium' if low>=SETTINGS['medium'] else 'Low'
    if p['identity']=='conflict': level = 'Check first'
    p['score'] = dict(points=round(low),best=round(low+open_),coverage=covered,level=level,factors=factors)
    p['next'] = action(p); return p

def action(p):
    """The next useful step, from the facts that are known."""
    phone = next((c for c in p['contacts'] if c['type'] in ('phone','whatsapp') and c['owner']!='conflicting'),None)
    if p['identity']=='conflict': return 'Do not pitch yet. Confirm '+' and '.join(dict.fromkeys(c['field'].replace('_',' ') for c in p['conflicts']))+' with the clinic first.'
    if p['identity']=='low': return 'Confirm the name, specialty and clinic before you visit.'
    if not phone: return 'Find the business number on the official page, or visit the front desk.'
    if not any(x['roles'] for x in p['places']): return 'Call the front desk, ask for a short appointment and find out who decides on software.'
    return 'Call to ask for a 10-minute appointment. Start with one question about daily work.'

def opener(p):
    """One honest opening question for the visit. It names no problem as a fact."""
    top = p['products'][0] if p.get('products') else None
    who = 'your clinic' if taxonomy.group(p['places'][0]['type'])!='hospital' else 'your hospital'
    if not top or top['key']=='platform': return f'Which part of the day takes the most time at {who}: appointments, records or follow-ups?'
    return f'You see many patients as {article(p["specialties"][0])}. Which cases take the most time to review or write up?'
def article(word): return ('an ' if word[0].lower() in 'aeiou' else 'a ')+word.lower().replace('ent specialist','ENT specialist')

ORDER = dict(high=3,medium=2,low=1,conflict=0)
def sort(people,by='priority',origin=None):
    """A stable order: equal leads keep the same place every time."""
    far = lambda p: min([d['km'] for x in p['places'] if (d:=prospects.distance(x,origin))],default=9e9) if origin else 9e9
    keys = dict(priority=lambda p: (-p['score']['points'],-p['score']['coverage'],-ORDER[p['identity']]),experience=lambda p: (-(p['experience'] or -1),),distance=lambda p: (far(p),),size=lambda p: (-(max([x['beds'] or 0 for x in p['places']])),),
                contact=lambda p: (-ORDER[p['contact_confidence']],-len(p['contacts'])),complete=lambda p: (-p['complete'],),name=lambda p: (prospects.plain_name(p['name']),))
    return sorted(people,key=lambda p: (*keys.get(by,keys['priority'])(p),-p['score']['points'],prospects.plain_name(p['name']),p['id']))

def why_above(a,b):
    """Why one prospect is ranked above another, factor by factor."""
    pairs = {f['key']:f for f in b['score']['factors']}
    gaps = [(round((f['points'] or 0)-(pairs[f['key']]['points'] or 0),1),f,pairs[f['key']]) for f in a['score']['factors']]
    say = lambda f: 'unknown' if f['points'] is None else f"{f['points']:g} of {f['weight']}"
    return [f"{f['label']}: {say(f)} against {say(g)}" for gap,f,g in sorted(gaps,key=lambda x: -abs(x[0])) if gap]
