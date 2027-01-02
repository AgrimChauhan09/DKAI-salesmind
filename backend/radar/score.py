"""The three scores. The model or the pages give a level for each factor, and only this file turns levels into points.

The same evidence always gives the same score. What is not known counts a little, is shown as unknown and lowers the coverage. It is never treated as a mismatch."""
import re, time
from . import people, setup
from ..discovery import taxonomy

NAMES = dict(requirement='Requirement match',similarity='Reference similarity',combined='Combined match',default='Target profile match')
UNKNOWN = .25   # the share of points that an unknown factor gets
ENOUGH, SOME = setup.DATA['coverage']['enough'], setup.DATA['coverage']['some']
def band(points): return next(b['label'] for b in setup.BANDS if points>=b['min'])

def total(rows,least=SOME):
    """Points out of 100 from factor rows with a value between 0 and 1, or None for unknown. Less known than least percent gives no score at all."""
    whole = sum(r['weight'] for r in rows) or 1; known = sum(r['weight'] for r in rows if r['value'] is not None); got = sum(r['weight']*r['value'] for r in rows if r['value'] is not None)
    cover = round(100*known/whole); points, low, high = (round(100*(got+(whole-known)*u)/whole) for u in (UNKNOWN,0,1))
    enough = cover>=least
    return dict(points=points if enough else None,low=low,high=high,coverage=cover,provisional=enough and cover<ENOUGH,label=band(points) if enough else 'Insufficient evidence',
                confidence='High' if cover>=80 else 'Medium' if cover>=ENOUGH else 'Low' if enough else 'Insufficient evidence',factors=[dict(r,points=None if r['value'] is None else round(r['weight']*r['value'],1)) for r in rows])
def row(kind,key,value,reason,sources=()): return dict(key=key,label=setup.LABELS[kind][key],weight=setup.WEIGHTS[kind][key],value=value,reason=reason,sources=list(dict.fromkeys(sources))[:4])

def activity(p,kind):
    """How much a page says about one kind of activity: None, .5, .75 or 1."""
    n = len(people.acts(p,kind)); return None if not n else {1:.5,2:.75}.get(n,1)
def links(p,kind): return [u for _,u in people.acts(p,kind)]
def fact_links(p,field): return [i['source_url'] for e in p['facts'].get(field,[]) for i in e['items'] if i['checked']]

def product(p,target):
    """Product fit from the specialty and the cancer focus only. This is what the list shows when there is no reference doctor."""
    t = setup.TARGETS[target]; W = setup.WEIGHTS['similarity']; table = t['specialties']
    fits = [(max((v for n,v in table.items() if n in taxonomy.line(s)),default=0) if s not in table else table[s],s) for s in p['specialties']]
    best = max(fits,default=(None,''),key=lambda f: f[0]); rows = [dict(key='specialty',label='Medical specialty',weight=W['specialty'],value=best[0],reason=f"{best[1]}. {'A close match for' if best[0]>=.75 else 'Partly related to' if best[0] else 'Not related to'} {t['domain'].lower()} work." if fits else 'The specialty is not known.',sources=fact_links(p,'specialty')[:3])]
    if t['focus']:
        have = people.focus(p); hit = t['focus'] in have
        rows.append(dict(key='focus',label='Cancer sub-specialty',weight=W['focus'],value=1 if hit else .25 if have else None,reason=f"{t['focus'].capitalize()} cancer is a named focus." if hit else 'The pages name other areas: '+', '.join(sorted(have))+'.' if have else f"No page says whether {t['focus']} cancer is a focus.",sources=[s['url'] for s in p['signals'] if setup.FOCUS[t['focus']].search(s['quote'])][:3] or fact_links(p,'specialty')[:1] if hit else []))
    return total(rows)
def related(p,target): return any(n in taxonomy.line(s) for s in p['specialties'] for n in setup.TARGETS[target]['specialties'])

def similarity(p,ref):
    """The doctor beside the reference, factor by factor. Only factors that are known for the reference can be compared."""
    rows, left = [], []
    def add(key,mine,theirs,value,reason,sources=()):
        if theirs is None: left.append(setup.LABELS['similarity'][key]); return
        rows.append(row('similarity',key,None if mine is None else value,reason if mine is not None else 'Not found on the pages that were read.',sources))
    a, b = p['specialties'], ref['specialties']
    def close():
        if set(a)&set(b): return 1
        if any(taxonomy.covers(x,y) or taxonomy.covers(y,x) for x in a for y in b): return .75
        return .5 if {n for x in a for n in taxonomy.line(x)}&{n for y in b for n in taxonomy.line(y)} else 0
    add('specialty',a or None,b or None,close() if a and b else 0,(f"Same specialty: {', '.join(x for x in a if x in b)}." if set(a)&set(b) else f"{', '.join(a)} compared with {', '.join(b)}."),fact_links(p,'specialty'))
    x, y = people.focus(p), people.focus(ref)
    add('focus',x or None,y or None,len(x&y)/len(y) if y else 0,('Both work on '+', '.join(sorted(x&y)) if x&y else f"{', '.join(sorted(x))} compared with {', '.join(sorted(y))}")+'.',[s['url'] for s in p['signals']][:2])
    m, n = p['experience'], ref['experience']
    add('experience',m,n,max(0,1-abs(m-n)/max(m,n,10)) if m and n else 0,f'{m or 0:g} years compared with {n or 0:g} years.',fact_links(p,'experience'))
    for key in people.KINDS:
        m, n = activity(p,key), activity(ref,key); text = next((t for t,_ in people.acts(p,key)),'')
        add(key,m,n,min(1,(m or 0)/n) if n else 0,text,links(p,key))
    rows.sort(key=lambda r: list(setup.WEIGHTS['similarity']).index(r['key']))
    out = total(rows) if rows else dict(points=None,low=0,high=100,coverage=0,provisional=False,label='Insufficient evidence',confidence='Insufficient evidence',factors=[])
    # The reference itself may be thinly documented. Then the whole comparison is provisional.
    weight = sum(r['weight'] for r in rows)
    if weight<50 and out['points'] is not None: out['provisional'] = True
    return dict(out,not_compared=left,basis=weight)


# ---------- what the rep asked for ----------
def state(r): return r.get('state') or ('unverified' if r['value'] is None else 'matched' if r['value']>=.5 else 'unmatched')
def check(p,w,target):
    """One requirement against the proven facts of a doctor: (value or None, reason, sources, state). No evidence is never a "no"."""
    kind = w['kind']; t = setup.TARGETS[target]; places = [x['name'] for x in p['places'] if x['name']]
    if kind=='specialty':
        if p.get('role')=='researcher': return None, 'Medical researcher. No clinical specialty is shown.', [], 'unverified'
        if not p['specialties']: return None, 'The specialty is not known.', [], 'unverified'
        mine = ', '.join(p['specialties'])
        if not w['names']: r = product(p,target)['factors'][0]; return r['value'], mine+'.', r['sources'], None
        fit = max((1 if taxonomy.covers(n,s) else .6 if taxonomy.covers(s,n) or t['focus'] and t['specialties'].get(s,0)>=.75 else 0 for n in w['names'] for s in p['specialties']),default=0)
        return fit, mine+'.', fact_links(p,'specialty')[:3], None
    if kind=='focus':
        have = people.focus(p); said = people.told(p,setup.DATA['focus_words'][t['focus']])
        if t['focus'] in have or said: return 1, said[0] if said else f"{t['focus'].capitalize()} cancer is a named focus.", [said[1]] if said else fact_links(p,'specialty')[:1], 'matched'
        return (.25 if have else None), 'The pages name other areas: '+', '.join(sorted(have))+'.' if have else f"No page says whether this is a focus.", [], 'unverified'
    if kind=='experience':
        n = p['experience']
        if not n: return None, 'The years of experience are not known.', [], 'unverified'
        ok = (w['low'] is None or n>=w['low']) and (w['high'] is None or n<=w['high']); return (1 if ok else 0), f'{n:g} years of experience.', fact_links(p,'experience'), None
    if kind in people.KINDS:
        rows = people.acts(p,kind)
        if rows: return {1:.7,2:.85}.get(len(rows),1), rows[0][0], [u for _,u in rows], 'matched'
        said = people.told(p,w['words']) if kind=='leadership' else None
        if not said and (g := people.glimpse(p,kind)): return None, 'Seen only in a search result. The page itself was not opened, so it is not proven.', [g['url']], 'unverified'
        return (.7,said[0],[said[1]],'matched') if said else (None,'Not found on the pages that were read.',[],'unverified')
    if kind=='hospital' and places:
        hit = any(re.search(r'\b'+re.escape(x)+r'\b',n,re.I) for x in w['words'] for n in places); return (1 if hit else 0), ', '.join(places)+'.', fact_links(p,'facility')[:2], None
    if kind=='facility' and (hit := next((n for n in places for x in w['words'] if x.lower() in n.lower()),None)): return 1, hit+'.', fact_links(p,'facility')[:2], 'matched'
    if kind=='qualification' and (hit := next((q for q in p['qualifications'] for x in w['words'] if re.sub(r'\W','',x.lower()) in re.sub(r'\W','',q.lower())),None)): return 1, hit+'.', fact_links(p,'qualification')[:2], 'matched'
    said = people.told(p,w['words']); return (1,said[0],[said[1]],'matched') if said else (None,'Not found on the pages that were read.',[],'unverified')
def requirement(p,wants,target):
    """Points for the requirements of the rep. A must-have counts double, and a must-have that is clearly not met keeps the score low."""
    base = setup.DATA['needs']; weight = [(base.get(w['kind']) or base['other'])*(2 if w['must'] else 1) for w in wants]; whole = sum(weight) or 1; rows = []
    for w,n in zip(wants,weight):
        value, why, src, st = check(p,w,target); rows.append(dict(key=w['id'],label=w['text'],weight=round(100*n/whole,1),value=value,reason=str(why)[:260],sources=list(dict.fromkeys(src))[:3],must=w['must'],**(dict(state=st) if st else {})))
    return capped(total(rows))
def capped(out):
    """Mandatory conditions come before wishes."""
    out['miss'] = sum(bool(r.get('must')) and state(r)=='unmatched' for r in out['factors']); out['open'] = sum(bool(r.get('must')) and state(r)=='unverified' for r in out['factors'])
    # Not met: at most "low fit". Not proven yet: at most "explore further", until a source confirms it.
    most = 39 if out['miss'] else 59 if out['open'] else 100
    if most<100 and out['points'] is not None: out['points'] = min(out['points'],most); out['high'] = min(out['high'],39) if out['miss'] else out['high']; out['low'] = min(out['low'],out['points']); out['label'] = band(out['points'])
    return out
def combined(p,wants,ref,target):
    """Requirements and a reference doctor together. What the rep said wins over what the reference is like."""
    share = setup.DATA['needs']['combined']; told = {w['kind'] for w in wants}; a, b = requirement(p,wants,target), similarity(p,ref)
    rows = [r for r in b['factors'] if r['key'] not in told]; whole = sum(r['weight'] for r in rows)
    if not rows: return a
    part = lambda r,n,f: dict(r,weight=round(r['weight']*n/f,1))
    return dict(capped(total([part(r,share['requirement'],100) for r in a['factors']]+[part(dict(r,label='Like the reference: '+r['label'].lower()),share['similarity'],whole) for r in rows])),not_compared=b.get('not_compared',[]))
def standard(p,target):
    """The default business profile, used when the rep gives only a place."""
    W = setup.WEIGHTS['default']; r = product(p,target)['factors'][0]; rows = [row('default','specialty',r['value'],r['reason'],r['sources'])]
    for k in W:
        if k!='specialty': got = people.acts(p,k); rows.append(row('default',k,{1:.7,2:.85}.get(len(got),1) if got else None,got[0][0] if got else 'Not found on the pages that were read.',links(p,k)))
    return total(rows)
def needs(m):
    """Matched, unmatched and unverified points of one score, for the card."""
    out = dict(matched=[],unmatched=[],unverified=[])
    for r in m['factors']: out[state(r)].append(dict(text=r['label'],must=bool(r.get('must'))))
    return out

# ---------- purchase and partnership potential for every doctor ----------
CHARGE = re.compile(r'\b(?:director|head|hod|chair(?:man|person|woman)?|chief|superintendent|founder|co-founder|owner|ceo|dean|in-?charge)\b',re.I)
TRIALS, INDUSTRY = ['clinical trial','principal investigator','co-investigator','clinical research','validation study'], ['advisory board','start-up','startup','co-founder','industry collaboration','medical advisor']
def full_fit(p,target):
    """How well the doctor suits the field, from checked facts only. The deep research uses the same value."""
    f = product(p,target); a = f['factors'][0]['value'] if f['points'] is not None else None; b = f['factors'][1]['value'] if len(f['factors'])>1 else None
    return (None if a is None else a if b is None else round(.5*a+.5*b,2)), ' '.join(x['reason'] for x in f['factors']), [u for x in f['factors'] for u in x['sources']]
def estimate(p,kind,target):
    """The score from what the search already read about this doctor: the same factors and weights as the deep research, with fixed rules and no model.
    What nobody can know from a page, such as a need or an interest in buying, stays unknown."""
    fit = full_fit(p,target); t = setup.TARGETS[target]; known = {}
    def act(key,of):
        rows = people.acts(p,of)
        if rows: known[key] = (activity(p,of),rows[0][0],[u for _,u in rows])
    def text(key,words):
        said = people.told(p,words)
        if said: known[key] = (.5,said[0],[said[1]])
    if kind=='purchase':
        known['product'] = fit; act('digital','ai'); lead = next(((w,u) for w,u in people.acts(p,'leadership') if CHARGE.search(w)),None)
        if CHARGE.search(p['designation']): known['authority'] = (.75,p['designation']+'. Ask who approves a purchase.',fact_links(p,'designation'))
        elif lead: known['authority'] = (.5,lead[0]+'. Ask who approves a purchase.',[lead[1]])
        place = next((x['name'] for x in p['places'] if x['name']),'')
        if place: known['facility'] = (.75 if setup.entry_of(place) or re.search(t['clinics'],place,re.I) else .5,f'Works at {place}.',fact_links(p,'facility')[:2])
    else:
        known['domain'] = fit; act('research','research'); act('ai','ai'); act('network','collaboration'); act('leadership','leadership'); text('clinical',TRIALS); text('industry',INDUSTRY)
        year = int(time.strftime('%Y')); new = next(((w,u) for k in people.KINDS for w,u in people.acts(p,k) if any(year-2<=int(y)<=year for y in re.findall(r'\b20\d\d\b',w))),None)
        if new: known['activity'] = (.75,new[0],[new[1]])
    return dict(total([row(kind,k,*(known.get(k) or (None,'Not found on the pages that were read.',[]))) for k in setup.WEIGHTS[kind]],1),provisional=True,estimate=True)
def potential(p,target):
    """Both scores. The deep research counts when it found enough, otherwise the estimate does, so no doctor is without them."""
    deep = p.get('deep') or {}
    return {k:dict(deep[k],estimate=False) if (deep.get(k) or {}).get('points') is not None else estimate(p,k,target) for k in ('purchase','partnership')}

# ---------- which DKAI product fits this doctor ----------
def dkai(p,most=3):
    """DKAI products for this doctor, the best first. The rep never has to choose one."""
    out = []; ai = people.acts(p,'ai'); text = people.text_of(p)+' '+' '.join(t for k in people.KINDS for t,_ in people.acts(p,k)); wide = {n for s in p['specialties'] for n in taxonomy.line(s)}
    for key,t in setup.TARGETS.items():
        if not t['product'] or key=='breast' and not ('breast' in people.focus(p) or wide&{'Breast Surgeon','Breast Radiologist'}): continue
        fit = max((t['specialties'].get(n,0) for n in wide),default=0) or (.5 if key=='platform' else 0)
        if not fit: continue
        hit = key!='platform' and t['find'].search(text)
        rows = [row('dkai','specialty',fit,(', '.join(p['specialties']) or 'Works in medicine')+'.',fact_links(p,'specialty')[:2]),row('dkai','topic',1 if hit else None,f"{t['domain']} is named in their work." if hit else 'Not found on the pages that were read.'),row('dkai','digital',activity(p,'ai'),ai[0][0] if ai else 'Not found on the pages that were read.',links(p,'ai'))]
        out.append(dict(total(rows),key=key,name=t['product'],listed=t['listed'],note=t['note'],url=t.get('url')))
    return sorted(out,key=lambda x: -(x['points'] or 0))[:most]
def best_product(p): return next((x['key'] for x in dkai(p,1)),'platform')
