"""Agent Mode: one chat message in, the right work out. The rep never sees filters. They stay in here."""
import re
from . import commands, contacts, geo, jobs, plan, prospects, research, score, sheet, spec as specs, taxonomy
from .. import leads, router
try: from ..pitch import flow
except ImportError: flow = None   # the presentation packages are not installed

KIND = r'(?:doctors?|hospitals?|clinics?|labs?|leads?|prospects?|buyers?|owners?|\w+ologists?|dentists?|physicians?|surgeons?|p(?:a)?ediatricians?|gyna?ecologists?|specialists?|consultants?|customers?|nursing homes?|(?:diagnostic|ivf|dialysis|eye) cent(?:re|er)s?)\b'
MANY = KIND.replace('s?','s').replace('homes','homes?')
VERB = r'\b(?:find|search|discover|list|get|give|show|look for|need|want|identify|locate|dhund\w*|khoj\w*|chahiye|batao|dikhao)\b'
# Questions for the Sales Copilot, even when they name a kind of doctor or a city.
ADVICE = r'\b(?:objections?|how (?:do|should|can|to)|why (?:do|should|would)|what (?:is|are|does|should|if)|pitch|script|whats ?app message|price|pricing|roi|demo|explain|difference|approved?|accuracy|follow[ -]?up message)\b'
DAY = r'\b(?:plan|route)\b.{0,25}\b(?:day|visits?|route|tomorrow|today)\b|\bvisit plan\b'
PERSON = r'\b(?i:dr|doctor|prof)\b\.? *(?!in\b|near\b|who\b|with\b|from\b|and\b|for\b|or\b|list\b)([A-Z][\w.\']*(?: +[A-Z][\w.\']*)*)'
LIST_KEYS = ('places','exclude_places','origin','radius_km','specialties','roles','facilities','ownership','exclude_ownership','experience','beds','branches','accreditation','qualifications','services','contacts','teleconsult','product','kinds','prefer')

def wants_search(text,rules=None,strict=False):
    """Is this a request to find new leads? Fixed rules, so an ordinary question costs no extra call.

    strict is for the normal chat, where a doctor's details are often pasted without any verb."""
    text = prospects.text(text,2000); s = rules or specs.by_rules(text)
    if not strict and not re.search(ADVICE,text,re.I) and (s['near_me'] or re.search(r'\b(?:buyers?|customers?)\s+(?:for|of|in|near)\b',text,re.I)): return True
    if re.search(PERSON,text) and not re.search(MANY,text,re.I): return False
    if re.search(DAY,text,re.I) and (s['places'] or s['specialties']): return True
    if re.search(ADVICE,text,re.I): return False
    many, verb = bool(re.search(MANY,text,re.I)), bool(re.search(VERB,text,re.I))
    if strict: return many and verb and bool(s['places'])
    if s['places'] and (s['specialties'] or many):
        # "Cardiologist Vadodara" is a search. "Harish Bariya Vadodara Pediatrician" names a person.
        rest = [w for w in re.findall(r"[A-Za-z][\w']*",text) if w[0].isupper() and not taxonomy.specialties(w) and not taxonomy.facilities(w) and not re.fullmatch(KIND,w,re.I) and not specs.places_in(w)[0]]
        return many or verb or not rest
    return many and verb

def reply(answer,s=None,blocks=(),suggestions=None,**more):
    return dict(answer=answer,session=s and s.id,blocks=list(blocks),suggestions=suggestions if suggestions is not None else [],**more)

def next_for(s):
    """Useful next messages for the list on the screen."""
    r = s.rows()
    if not r: return ['Try again'] if s.failed else ['Find 10 more'] if s.queue else []
    out = ['Which five should I visit first?' if len(r)>5 else 'Compare these leads' if len(r)>1 else 'Research the first lead']
    if any(x['roles'] for p in r for x in p['places']) and not any('owner' in (f['data'].get('roles') or []) for f in s.filters) and 'owner' not in s.spec['roles']: out.append('Show only owners')
    if any(p['identity']!='high' or p['contact_confidence']!='high' or p['why'] for p in r[:5]): out.append('Check the top five again' if len(r)>5 else 'Check these leads again')
    out += ['Plan my day based on these leads','Generate personalized pitches for the top three']
    if s.queue: out.append('Find 10 more')
    return out[:5]

def n_of(n,word): return f'{n} {word}'+('' if n==1 else 's')

# ---------- finding ----------
def understand(call,text,budget=None):
    """The request as raw search data. Rules read numbers. The small model reads names and wording."""
    rules, model = specs.by_rules(text), None
    if call:
        try: model = research.interpret(call,text,budget or research.Budget(3,seconds=45))
        except Exception as e: print('Request check unavailable, using built-in rules only:',type(e).__name__,flush=True)
    raw = specs.combine(rules,model if isinstance(model,dict) else None)
    # More leads need a longer search. The rep does not have to choose a depth.
    if raw.get('mode') not in ('quick','deep'): raw['mode'] = 'deep' if (raw.get('limit') or 20)>30 else 'verified'
    return raw

def answered(raw,text):
    """Join the answer to a question with the earlier request. Returns True if it named a place."""
    new = specs.by_rules(text); spots = new['places']
    if not spots:
        found, _ = specs.resolve('',text.strip(' .!?'))
        spots = [dict(kind=f['kind'],name=f['name'],state=f['state']) for f in found] or ([dict(kind='area',name=text.strip(' .!?'))] if len(text.split())<=3 and any(p.get('kind')!='area' for p in raw.get('places') or []) else [])
    if not spots: return False
    old, states = raw.get('places') or [], [p for p in spots if geo.state_of(p['name'])]
    open_ = [p for p in old if not p.get('state')]
    if states and len(states)==len(spots) and open_:
        for p in open_: p['state'] = geo.state_of(states[0]['name'])
    else: raw['places'] = [p for p in old if p.get('kind')=='area' or specs.resolve(p.get('kind'),p.get('name'),p.get('state'))[0]]+spots
    for k in ('specialties','roles','experience','beds','ownership','contacts','facilities','radius_km','product'):
        if new.get(k) and not raw.get(k): raw[k] = new[k]
    return True

def launch(old,raw,text,start,owner,origin=None):
    """Start the search now, or ask the one thing that is missing."""
    s = old if old and not old.spec else jobs.new(owner)
    if old and s is not old: s.sheet = old.sheet
    if old and s is old: s.pending = None
    raw = dict(raw,text=raw.get('text') or text)
    if origin: raw['origin'], raw['near_me'] = origin, False
    if raw.get('near_me') and not raw.get('places'):
        s.pending = raw; return reply('',s,do='locate')
    if re.search(DAY,raw['text'],re.I): s.then = raw['text']
    if raw.get('product') and not raw.get('specialties') and not raw.get('facilities'): raw['kinds'] = ['doctor']
    ask = s.begin({k:v for k,v in raw.items() if k!='near_me'})
    if ask:
        s.spec, s.pending = None, raw
        if 'Which city, district' in ask[0]:
            what = ' or '.join(taxonomy.specialty(x) for x in raw.get('specialties') or [])
            ask[0] = f"Where should I look{' for a '+what if what else ''}? A city, district, state or PIN code is enough. You can also say “near me”."
        return reply(' '.join(ask[:2]),s)
    start(s,'search')
    return dict(reply('',s),running=True,job=s.job.view())

def finished(s):
    """The reply after background work. Built once, then repeated for every later request."""
    j = s.job
    with s.lock:
        if j.reply: return j.reply
        c, r = s.counts(), s.rows()
        if j.kind=='research':
            people = [p for i in j.ids if (p:=s.person(i))]
            names = ' and '.join([p['name'] for p in people[:3]]) if len(people)<4 else n_of(len(people),'lead')
            answer = f"I checked {names} again."+(' '+' '.join(j.extra) if j.extra else '')
            if len(people)==1: answer += ' '+about(people[0])
            blocks = [s.block('profile',lead=jobs.profile(p)) for p in people[:3]] if len(people)<4 else [s.leads_block()]
        else:
            good, open_ = sum(p['bucket']=='qualified' for p in r), sum(p['bucket']=='verify' for p in r)
            wanted = ', '.join(x['text'] for x in specs.chips(s.spec))
            if j.kind in ('more','retry') and j.known_at_start: head = f"I added **{n_of(max(0,c['qualified']-j.at_start),'qualified lead')}**. The list now has {good} qualified"+(f" and {open_} that need verification." if open_ else '.')
            elif good: head = f"I found **{n_of(good,'qualified lead')}**"+(f" and {open_} more that need{'s' if open_==1 else ''} verification." if open_ else '.')
            elif open_: head = f"I found **{n_of(open_,'possible lead')}**."
            # A search that broke says nothing about the doctors in that place.
            elif s.failed and not j.tasks_done: head = 'The search could not finish. This does not mean that there are no matching leads.'
            else: head = 'I did not find a matching lead on public pages.'
            parts = [head,'I searched for: '+wanted+'.']
            if c['existing']: parts.append(f"{n_of(c['existing'],'lead')} {'is' if c['existing']==1 else 'are'} already in your sales sheet, so I left {'it' if c['existing']==1 else 'them'} out.")
            answer = parts[0]+'\n\n'+' '.join(parts[1:]+j.extra)
            blocks = [s.leads_block()] if c['found'] else []
            if s.then and r:
                blocks.append(s.block('plan',plan=s.plan(plan.options_in(s.then)))); s.then = None
                answer += '\n\nBelow the list is a visit plan made from it.'
        j.reply = reply(answer,s,blocks,next_for(s)); return j.reply

def about(p):
    known = {'high':'Two independent sources or an official page confirm the identity.','medium':'One source confirms the identity.','low':'The identity is still not confirmed.','conflict':'Sources disagree, so confirm who this is first.'}[p['identity']]
    return known+(' Still not known: '+', '.join(p['missing'][:4]).lower()+'.' if p['missing'] else '')

# ---------- follow-ups ----------
def named(s,text):
    """Leads that the message names. Returns (leads, True when a person was named at all)."""
    words, r = set(prospects.plain_name(text).split()), s.rows()
    full = [p for p in r if (w:=set(prospects.plain_name(p['name']).split())) and w<=words]
    if full: return full, True
    m = re.search(PERSON,text)
    if not m: return [], False
    part = {w for w in prospects.plain_name(m[1]).split() if len(w)>2}
    return [p for p in r if part and part<=set(prospects.plain_name(p['name']).split())], True

def pick(s,c,ids,default):
    r = s.rows()
    if ids: return [p for p in r+s.shown(('existing',)) if p['id'] in ids]
    if c['which']: return [r[i-1] for i in c['which'] if 0<i<=len(r)]
    return r[:c['top'] or default]

def briefing(people,known=()):
    """Public facts for the Sales Copilot, without phone numbers and emails. Source numbers continue those of the chat."""
    known = {k['url']:k for k in known if isinstance(k,dict) and re.fullmatch(r'W\d{1,3}',str(k.get('id'))) and contacts.web(k.get('url'))}
    top = max([int(k['id'][1:]) for k in known.values()],default=0); out = []; size = 14000//max(1,len(people))
    for p in people:
        x, lines = p['places'][0], [f"## {p['name']}"]
        for u in prospects.urls(p)[:8]:
            if u not in known and top<999: top += 1; known[u] = dict(id=f'W{top}',url=u,title=contacts.domain(u) or u)
        for f in sheet.facts(p):
            if f['field'] in ('phone','email','whatsapp','website','booking','name') or not f['sources']: continue
            value = f"{f['value']:g}" if isinstance(f['value'],float) else f['value']
            lines.append(f"{f['field'].replace('_',' ')}: {value} ({f['label']}) "+''.join(f"[{known[u]['id']}]" for u in f['sources'] if u in known))
        lines += [f"Conflict in {c['field']}: {' or '.join(c['values'])}. {c['why']}" for c in p['conflicts'] if c['field'] not in ('phone','email')]
        lines += ['Possible DKAI products: '+', '.join(q['name'] for q in p['products'][:3]),'Identity: '+prospects.IDENTITY[p['identity']],f"Lead priority: {p['score']['level']}, {p['score']['points']} of 100",'Not known: '+', '.join(p['missing'])]
        out.append('\n'.join(lines)[:size])
    return dict(profile='\n\n'.join(out),known=list(known.values()))

def doctor(p):
    """One lead for a presentation: details, and facts that the app found on a page. Unconfirmed and conflicting ones stay out."""
    x = p['places'][0]; rows = []
    for f in sheet.facts(p):
        if f['field'] in ('phone','email','whatsapp','website','booking','name') or not f['sources'] or f['status'] in ('probable','conflict','inferred','unknown'): continue
        value = f"{f['value']:g}" if isinstance(f['value'],float) else ', '.join(map(str,f['value'])) if isinstance(f['value'],list) else f['value']
        rows.append(dict(text=f"{f['field'].replace('_',' ').capitalize()}: {value}"+(' years' if f['field']=='experience' else ''),url=f['sources'][0]))
    return dict(name=p['name'],specialty=(p['specialties'] or [''])[0],facility=x['name'] or '',city=x['city'] or '',facts=rows)

def to_pitch(s,people,text):
    if not people: return reply('Which doctor from the list is this for? Name one, or say “the first one”.',s)
    if people[0]['identity']=='conflict': return reply(f"Sources disagree about who {people[0]['name']} is, so I will not write to them yet. Say “research {people[0]['name']} in depth” first.",s)
    return dict(do='chat',action='pitch',session=s.id,doctor=doctor(people[0]),known=None,profile=briefing(people[:1])['profile'])

def to_copilot(s,people,known,**more): return dict(do='chat',action='leads',session=s.id,**briefing(people,known),**more)

def refine(s,c,text,call,start,owner):
    """A new search that builds on the current one: another city, another specialty, or buyers for a product."""
    f = {k:v for k,v in (c['filter'] or {}).items() if v not in (None,[],'',False)}
    given = set(f)&set(LIST_KEYS); old = {k:s.spec[k] for k in LIST_KEYS}
    # "Change the city to Surat" needs no model. A new kind of request is read in full.
    if given-{'places','exclude_places'} or not given:
        raw = understand(call,text)
        given = {k for k in LIST_KEYS if raw.get(k)}
        if raw.get('product') and not raw.get('specialties'): given.discard('kinds')
    else: raw = dict(f,limit=s.spec['limit'],mode=s.spec['mode'])
    fresh = given&{'specialties','product','facilities','roles'}
    base = {k:old[k] for k in (('places','exclude_places','origin','radius_km') if fresh else LIST_KEYS)}
    if raw.get('places') or raw.get('near_me'): base.pop('origin',None); base.pop('radius_km',None); base['places'] = []; base['exclude_places'] = []
    return launch(s,{**base,**{k:v for k,v in raw.items() if v not in (None,[],'',False)}},text,start,owner)

def follow(s,text,ids,known,call,start,owner):
    """One message about the list that is already there."""
    c = commands.read(text); hits, person = ([], False) if ids else named(s,text); pitch = flow and flow.wants(text)
    if hits and len(hits)>1 and not re.search(r'\b(?:and|compare|vs|aur)\b',text,re.I): return reply('I have more than one lead with that name: '+', '.join(f"{p['name']} ({p['places'][0]['name'] or p['places'][0]['city']})" for p in hits[:5])+'. Which one do you mean?',s)
    if hits: ids = [p['id'] for p in hits]
    if pitch and (hits or ids or not person):
        spots, top = commands.which(text.lower()); r = [p for p in s.rows()+s.shown(('existing',)) if p['id'] in ids] if ids else [s.rows()[i-1] for i in spots if 0<i<=len(s.rows())] or (s.rows()[:1] if top or len(s.rows())==1 else [])
        return to_pitch(s,r,text)
    if pitch: return dict(do='chat',action='pitch',session=s.id,profile='',known=None)
    if ids and not c: c = dict(action='show',mode='keep',which=[],top=None,sort='',limit=None,filter=None) if len(text.split())<8 and not re.search(ADVICE+'|\\?',text,re.I) else dict(action='pitch',mode='keep',which=[],top=None,sort='',limit=None,filter=None)
    # Someone who is not in the list: the Sales Copilot researches a named doctor.
    if person and not hits and (not c or c['action'] in ('research','pitch','show','explain')): return dict(do='chat',action='agent',session=s.id,profile='',known=None)
    if not c and wants_search(text): c = dict(action='search',mode='keep',which=[],top=None,sort='',limit=None,filter=None)
    advice = re.search(ADVICE,text,re.I) and not re.search(r'\b(?:leads?|list|these|those|them|him|her|first|second|third|top)\b',text,re.I)
    if not c and not advice and call:
        r = s.rows()
        try: c = commands.from_model(research.command(call,text,dict(shown=len(r),specialties=s.spec['specialties'],places=[p['name'] for p in s.spec['places']]),research.Budget(3,seconds=45)),text)
        except Exception as e: print('Follow-up check unavailable:',type(e).__name__,flush=True)
    if not c or c['action'] in ('other','select') or (advice and c['action']=='pitch' and not ids): return to_copilot(s,s.rows()[:8],known)
    a = c['action']; before = s.rows()
    if a=='filter':
        f = c['filter'] or {}; spots = set(k for k,v in f.items() if v)
        if s.spec['radius_km'] and spots=={'radius_km'} and f['radius_km']>s.spec['radius_km']: return launch(s,dict({k:s.spec[k] for k in LIST_KEYS},radius_km=f['radius_km'],limit=s.spec['limit'],mode=s.spec['mode']),text,start,owner)
        if f.get('existing') and not s.sheet: return reply('I do not have a list of your existing leads, so I cannot tell which ones you already have.',s)
        problem = s.filter(f,c['mode'],text)
        if problem: return reply(problem,s)
        r = s.rows()
        # "Same for Surat" after a Vadodara search: the list cannot hold Surat, so search there.
        if not r and spots=={'places'} and c['mode']=='keep': s.undo(); return refine(s,c,text,call,start,owner)
        good = sum(p['bucket']=='qualified' for p in r); extra = len(r)-good; label = s.filters[-1]['label']
        if not r: s.undo(); return reply(f'None of the {len(before)} leads in the list meets that ({label}), so I kept the list as it was.',s,suggestions=next_for(s))
        answer = f"**{len(r)} of {len(before)} leads** stay. Applied: {label}."+(f" {n_of(extra,'lead')} of these still need{'s' if extra==1 else ''} verification because a detail is not known." if extra else '')
        return reply(answer,s,[s.leads_block()],['Undo that']+next_for(s)[:3])
    if a in ('undo','reset'):
        if a=='undo' and not s.undo(): return reply('There is nothing to undo.',s)
        if a=='reset': s.reset()
        return reply(f"Done. The list has {n_of(len(s.rows()),'lead')} again.",s,[s.leads_block()],next_for(s))
    if a=='sort':
        if c['sort']=='distance' and not s.spec['origin']: return reply('I need a start point to sort by distance. Say “near me”, or name an area, such as “within 5 km of Alkapuri”.',s)
        s.order(c['sort']); return reply('Sorted by '+specs.SORTS[s.sort].lower()+'.',s,[s.leads_block()],next_for(s))
    if a=='search': return refine(s,c,text,call,start,owner)
    if a in ('more','retry'):
        if a=='more' and not s.queue and not s.failed: return reply('I have searched every area and source for this request. A wider area or one condition less would find more. For example, name a nearby city.',s)
        if a=='retry' and not s.failed: a = 'more'
        start(s,a,extra=max(1,min(50,c['limit'] or 10)) if a=='more' else 0); return dict(reply('',s),running=True,job=s.job.view())
    if a=='plan':
        found = pick(s,c,ids,0) if (ids or c['which'] or c['top']) else []
        options = plan.options_in(text)
        if not options.get('visits') and c['top']: options['visits'] = c['top']
        p = s.plan(options,None,[x['id'] for x in found] or None)
        if not p['visits']: return reply('I cannot make a plan from this list yet. '+p['notes'][0],s)
        hours = (options.get('minutes') or 360)/60
        return reply(f"Here is a plan with **{n_of(p['visits'],'visit')}** in {hours:g} hours, starting at {p['stops'][0]['start']}. No visit is confirmed yet, so call first. "+('' if options.get('minutes') else 'Tell me your hours or start time to change it.'),s,[s.block('plan',plan=p)],['Generate personalized pitches for the top three','Export these results'])
    if not before and a!='export': return reply('The list is empty now. Say “reset” to bring the leads back.',s)
    if a=='export':
        if not s.shown(): return reply('There are no leads to export yet.',s)
        chosen = pick(s,c,ids,0) if (ids or c['which'] or c['top']) else None
        b = s.leads_block()
        if chosen is not None: keep = {p['id'] for p in chosen}; b['leads'], b['existing'] = [x for x in b['leads'] if x['id'] in keep], []
        b['kind'] = 'export'
        return reply(f"Your Excel file with {n_of(len(b['leads']),'lead')} is ready. The first sheet has the same columns as your sales sheet.",s,[b])
    r = pick(s,c,ids,5 if a in ('visit','compare') else 3)
    if not r: return reply(f'The list has {n_of(len(before),"lead")}, so there is no lead at that position.',s)
    if a=='compare':
        if len(r)<2: return reply('Name at least two leads to compare, such as “compare the first and the third”.',s)
        return reply(f'Here are {len(r[:6])} leads side by side.',s,[s.block('compare',compare=s.compare(r))],next_for(s)[1:])
    if a=='explain': return reply(f"{r[0]['name']} is number {s.explain(r[0])['position']}. The order uses known facts only. It is not a chance of a sale.",s,[s.block('explain',explain=s.explain(r[0]))])
    if a=='visit':
        good = [p for p in before if p['bucket']=='qualified' and p['identity']!='conflict'] or before
        r = sorted(good,key=lambda p: -p['score']['points'])[:c['top'] or 5]
        return reply(f"Visit {'this lead' if len(r)==1 else f'these {len(r)}'} first. The order uses known facts, such as product match, role and a checked contact. It does not predict a sale.",s,[s.block('visit',visit=[dict(jobs.card(p),reasons=[f"{f['label']}: {f['reason']}" for f in sorted((f for f in p['score']['factors'] if f['points']),key=lambda f: -f['points'])[:3]],opener=score.opener(p)) for p in r])],['Plan my day based on these leads',f'Generate personalized pitches for the top {min(3,len(r))}'])
    if a=='products':
        want = (c['filter'] or {}).get('product')
        if want:
            s.filter(dict(product=want),'keep',text); left = s.rows()
            if not left: s.undo(); return reply(f"None of these leads is a clear match for {leads.PRODUCTS[want]['name']}. Shall I search for buyers? Say “find buyers for {leads.PRODUCTS[want]['name']}”.",s)
            return reply(f"**{n_of(len(left),'lead')}** may suit {leads.PRODUCTS[want]['name']}. This is a starting guess from the specialty. Confirm it in the visit.",s,[s.leads_block()],['Undo that']+next_for(s)[:2])
        many = sorted(pick(s,c,ids,10),key=lambda p: -len([x for x in p['products'] if x['fit']>=.5]))
        return reply('These DKAI products may fit each lead, judged from the specialty and facility. No need is confirmed yet.',s,[s.block('products',products=[dict(id=p['id'],name=p['name'],products=[dict(name=x['name'],url=x['url'],why=x['why'],label=x['label']) for x in p['products'] if x['fit']>=.5]) for p in many])])
    if a=='show': return reply(about(r[0]),s,[s.block('profile',lead=jobs.profile(r[0]))],[f"Research {r[0]['name']} in depth",f"Write a pitch for {r[0]['name']}"])
    if a=='research': start(s,'research',ids=[p['id'] for p in r[:12]]); return dict(reply('',s),running=True,job=s.job.view())
    # Pitches, meeting plans and other advice are written by the Sales Copilot, with the facts found here.
    return to_copilot(s,r[:5],known)

# ---------- one message ----------
def turn(data,owner,call,start):
    """Decide what a message needs. start(search, kind, extra, ids) begins the background work."""
    text = prospects.text(data.get('text'),2000); known = data.get('known') if isinstance(data.get('known'),list) else []
    kind = router.screen(text)
    if kind: return dict(reply(router.REFUSALS[kind]),refused=True)
    s, lost = None, False
    if data.get('session'):
        try: s = jobs.get(data['session'],owner)
        except jobs.Closed:
            # The chat has a saved copy. The page sends it first and then repeats this message.
            if data.get('kept'): raise
            lost = True
    if s and s.job and s.job.state=='running': raise ValueError('I am still working on the last request. Wait for it, or stop it first.')
    if data.get('resume') and s and s.pending:
        origin = specs.origin_of(data.get('origin'))
        if origin: return launch(s,s.pending,s.pending.get('text',''),start,owner,origin)
        s.pending['near_me'] = False
        return reply('I could not get your location. Which area, city or PIN code should I search around?',s)
    if not text: raise ValueError('Write what you are looking for.')
    # A change to the presentation on the screen, or a new one for a doctor who is named here.
    old = data.get('pitch') if isinstance(data.get('pitch'),str) else ''
    if flow and old and not data.get('ids') and flow.wants(text,dict(doctor=dict(name=old[:120])),data.get('pitch_last') is True)=='edit': return dict(do='chat',action='pitch',session=s.id if s else None,edit=True,known=None)
    if flow and not (s and s.spec) and flow.wants(text): return dict(do='chat',action='pitch',session=s.id if s else None,profile='',known=None)
    ids = [str(v)[:12] for v in data['ids'][:12]] if isinstance(data.get('ids'),list) else []
    if s and s.pending:
        raw = s.pending
        if not (wants_search(text) and specs.by_rules(text)['places']):
            if specs.by_rules(text)['near_me']: raw['near_me'], raw['places'] = True, []; return launch(s,raw,text,start,owner)
            if answered(raw,text): return launch(s,raw,text,start,owner)
            if len(text.split())>3 and not wants_search(text): s.pending = None; return dict(do='chat',action='agent',session=s.id,profile='',known=None)
            if not wants_search(text): return reply(f'I do not know the place “{text}”. Please check the spelling, or give the city, state or PIN code.',s)
            raw = understand(call,text); raw['places'] = raw.get('places') or s.pending.get('places') or []
            return launch(s,raw,text,start,owner)
        s.pending = None
    elif s and s.spec: return follow(s,text,ids,known,call,start,owner)
    c, rules = commands.read(text), specs.by_rules(text)
    # After a lost list, "show only owners" is about that list and not a new search.
    about_list = lost and c and c['action'] not in ('search','pitch') and not rules['places'] and not rules['specialties']
    if wants_search(text,rules) and not about_list: return launch(s,understand(call,text),text,start,owner)
    if c and c['action'] in ('plan','export','more','compare','visit','undo','reset','sort','retry','filter') and not re.search(ADVICE,text,re.I) and not re.search(PERSON,text):
        return reply(('That list was not saved with this chat. ' if lost else 'There is no lead list in this chat yet. ')+'Tell me whom to find and where, for example “20 private cardiologists in Vadodara with 10+ years of experience”.',s)
    # Everything else is a normal question for the Sales Copilot.
    return dict(do='chat',action='agent',session=s.id if s else None,profile='',known=None)

def sheet_reply(s,found):
    n = len(found['rows']); extra = f" I could not read: {', '.join(found['skipped'])}." if found['skipped'] else ''
    tail = ' Points to check in your sheet: '+' '.join(found['problems'][:3]) if found['problems'] else ''
    if not s.people: return reply(f"I read **{n_of(n,'lead')}** from {found['name']}. I will leave them out of new results. Your file is not changed or stored, and nothing from it goes to Perplexity or OpenAI.{extra}{tail}",s,suggestions=[])
    c = s.counts(); return reply(f"I read **{n_of(n,'lead')}** from {found['name']} and compared them. {n_of(c['existing'],'lead')} in this list {'was' if c['existing']==1 else 'were'} already in your sheet. Nothing from the file goes to Perplexity or OpenAI.{extra}{tail}",s,[s.leads_block()],next_for(s))
