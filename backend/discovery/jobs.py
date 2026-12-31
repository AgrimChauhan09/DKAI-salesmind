"""One search from start to finish. The work happens in memory. The finished list is packed into the chat, which can open it again later."""
import base64, json, re, secrets, threading, time, zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from . import contacts, datasets, evidence, geo, mails, plan, prospects, research, score, sheet, sources, spec as specs, taxonomy
from .. import leads

KEEP, MAX_OPEN, MAX_EACH, MAX_BLOCKS = 7200, 200, 10, 60
STAGES = dict(prepare='Planning the search',search='Exploring sources',read='Reading source pages',join='Checking contacts and duplicates',verify='Checking the best leads again',done='Preparing your results')
# How far each depth goes. The limits in .env still apply on top.
# Each part of a search is one web search and up to four readings by the model.
DEPTH = dict(quick=dict(calls=5,areas=2,angles=1,pages=20,check=0),verified=dict(calls=26,areas=5,angles=3,pages=90,check=12),deep=dict(calls=60,areas=10,angles=5,pages=200,check=24))
MODES = dict(quick='Quick',verified='Verified',deep='Deep')
LIMITS = ['Only public pages were used. Many small clinics have no page, so this list is not complete.','The app compares names and values with the page text. It does not phone anyone, so call before you visit.',
          'Distances are straight lines from an area or PIN code centre, not road distances.']

class Cache:
    """Answers and pages for one hour, so the same search again costs nothing."""
    def __init__(self,size,seconds=3600): self.size,self.seconds,self.rows,self.lock = size,seconds,{},threading.Lock()
    def get(self,k):
        with self.lock:
            v = self.rows.get(k); return v[1] if v and time.monotonic()-v[0]<self.seconds else None
    def put(self,k,v):
        with self.lock:
            self.rows.pop(k,None); self.rows[k] = (time.monotonic(),v)
            while len(self.rows)>self.size: del self.rows[next(iter(self.rows))]
replies, pages_seen = Cache(200), Cache(400)

def label(p): return ', '.join(dict.fromkeys(v for v in (p.get('name'),p.get('district') if p['kind'] in ('pin','area') else None,p.get('state')) if v))

class Search:
    def __init__(self,owner=None):
        self.id, self.owner, self.touched, self.lock = secrets.token_urlsafe(24), owner, time.monotonic(), threading.RLock()
        self.spec, self.sheet, self.people, self.count, self.version = None, None, [], 0, 0
        self.raw = self.joined = self.unusable = 0
        self.areas, self.queue, self.done_tasks, self.failed, self.notes, self.hosts, self.refused, self.used = [], [], set(), [], [], {}, {}, []
        self.filters, self.undo_steps, self.sort = [], [], None
        # What the chat shows: finished results, a question that waits for its answer, and work to do after the search.
        self.blocks, self.block_count, self.pending, self.then = {}, 0, None, None
        self.job, self.calls, self.cost = None, 0, 0.0
    # ---------- preparing ----------
    def begin(self,value):
        """Check the filters and divide the area. Returns the questions that must be answered first."""
        s, ask = specs.clean(value)
        if ask: return ask
        if s['product'] and not s['specialties'] and s['kinds']!=['facility']:
            s['specialties'] = taxonomy.buyers(s['product'])[:4]
        with self.lock:
            self.spec, self.people, self.raw, self.joined, self.unusable = s, [], 0, 0, 0
            self.filters, self.undo_steps, self.sort, self.notes, self.failed, self.used = [], [], s['sort'], [], [], []
            self.done_tasks, self.hosts, self.refused = set(), {}, {}
            self.areas = self.divide(s); self.queue = self.tasks(s); self.version += 1
        return []
    def divide(self,s):
        """The areas to search, larger towns first."""
        out = []
        def add(p,name=None): 
            a = dict(p,label=name or label(p),status='waiting',found=0)
            if a['label'] not in {x['label'] for x in out}: out.append(a)
        if s['origin'] and s['radius_km']:
            # Only names of areas leave this computer, never the exact position.
            o = s['origin']
            if s['radius_km']<=20:
                for a in geo.nearest(o['lat'],o['lon'],6,s['radius_km']): add(dict(kind='pin',name=a['pin'],state=a['state'],district=a['district'],city=geo.main_town(a['state'],a['district'])),f"{re.sub(r' [(].*?[)]| [HSB][.]?O[.]?$','',a['name'])}, {a['district']}, {a['state']}")
            town = geo.town_near(o['lat'],o['lon'])
            if town and (not out or s['radius_km']>5): add(dict(town,city=town['name']))
            if s['radius_km']>20:
                for a in geo.nearest(o['lat'],o['lon'],400,s['radius_km']):
                    t = geo.main_town(a['state'],a['district'])
                    if t: add(dict(kind='city',name=t,state=a['state'],city=t))
            return out
        groups = []
        def district(state,d):
            town, short = geo.main_town(state,d), re.sub(r' Division$','',d)
            name = short if not town else town if prospects.sound(town)==prospects.sound(short) else f'{short} ({town})'
            return dict(kind='district',name=d,state=state,district=d,city=town,label=f'{name} district, {state}')
        no = {geo.norm(v) for z in s['exclude_places'] if z['kind'] in ('district','city') for v in (z['name'],geo.district_of(z['name'],z['state'])) if v}
        for p in s['places']:
            if p['kind']=='state': groups.append([a for d in geo.segments(p['state']) if not {geo.norm(d),geo.norm((a:=district(p['state'],d))['city'])}&no])
            else: groups.append([dict(p,city=p['name'] if p['kind']=='city' else geo.main_town(p['state'],p.get('district')) if p.get('district') else None)])
        # Several states take turns, so the first one does not use the whole budget.
        for i in range(max(map(len,groups),default=0)):
            for g in groups:
                if i<len(g) and geo.norm(g[i]['name']) not in no: add(g[i],g[i].get('label'))
        return out
    def tasks(self,s):
        depth = DEPTH[s['mode']]; groups = [s['specialties'][i:i+3] for i in range(0,len(s['specialties']),3)] or [[]]
        each = max(5,min(15,round(1.6*s['limit']/max(1,min(len(self.areas),depth['areas'])))))
        return [dict(id=f'{a["label"]}|{n}|{g}',area=a,place=dict(label=a['label'],city=a.get('city')),specialties=sp,angle=angle,want=each,level=(i//depth['areas'],n)) for i,a in enumerate(self.areas) for n,angle in enumerate(research.ANGLES) for g,sp in enumerate(groups)]
    # ---------- people ----------
    def absorb(self,rows,pages,origin='web',area=None):
        """Add researched records: build, join doubles, compare with the sheet, sort into groups, score."""
        with self.lock:
            fresh = []
            for r in rows[:research.MAX_CANDIDATES]:
                self.raw += 1
                p = prospects.build(r,datasets.checker(r) if origin=='dataset' else research.checker(r,pages),origin)
                # A name that no returned page contains may be invented, so it is not a lead at all.
                if not p or not p['facts'].get('name') or not any(i['checked'] for e in p['facts']['name'] for i in e['items']): self.unusable += 1; continue
                self.count += 1; p['id'] = f'L{self.count}'; fresh.append(p)
            before = {p['id'] for p in self.people}
            self.people, joined = prospects.settle(self.people+fresh); self.joined += joined
            new = [p for p in self.people if p['id'] not in before]
            if area: area['found'] += len(new)
            for u in pages: h = contacts.domain(u); self.hosts[h] = self.hosts.get(h,0)+1
            self.refresh(); return new
    def refresh(self):
        with self.lock:
            for p in self.people:
                prospects.review(p); p['notes'] = list(dict.fromkeys(p['notes']))
                p['existing'] = sheet.match(p,self.sheet['rows']) if self.sheet else p.get('existing')
                prospects.sort_out(p,self.spec); score.rate(p,self.spec['product'])
                far = [d for x in p['places'] if (d:=prospects.distance(x,self.spec['origin']))] if self.spec['origin'] else []
                p['distance'] = min(far,key=lambda d: d['km']) if far else None
            self.version += 1
    def counts(self):
        """Every record found is in exactly one of these groups, so the numbers always add up."""
        c = {k:sum(p['bucket']==k for p in self.people) for k in prospects.BUCKETS}
        return dict(found=self.raw,unusable=self.unusable,joined=self.joined,unique=len(self.people),**c)
    def person(self,pid): return next((p for p in self.people if p['id']==pid),None)
    # ---------- the list on the screen ----------
    def shown(self,bucket=None):
        """Records after the follow-up filters, as copies with their current group and reason."""
        out = []
        for p in self.people:
            q = dict(p)
            for f in self.filters:
                hit, words = self.test(q,f)
                if f['mode']=='remove': hit = None if hit is None else not hit
                if hit is False: q = None; break
                if hit is None and q['bucket']=='qualified': q['bucket'], q['why'] = 'verify', [f'{words} is not known']
                elif hit is None and q['bucket']=='verify': q['why'] = list(dict.fromkeys(q['why']+[f'{words} is not known']))
            if q and (bucket is None or q['bucket'] in bucket): out.append(q)
        return score.sort(out,self.sort or 'priority',self.spec['origin'] if self.spec else None)
    def rows(self): r = self.shown(('qualified','verify')); return [p for p in r if p['bucket']=='qualified']+[p for p in r if p['bucket']=='verify']
    def test(self,p,f):
        d = f['data']
        if d.get('qualified'): return p['bucket']=='qualified', 'A detail'
        if d.get('checked'): return any(c['type'] in ('phone','whatsapp','email') and c['owner']!='conflicting' for c in p['contacts']), 'Contact'
        if d.get('existing'): return bool((p.get('existing') or {}).get('exact')), 'Sales sheet status'
        if d.get('level'): return p['score']['level']==d['level'], 'Priority'
        if d.get('identity'): return p['identity']=='high', 'Identity'
        if d.get('product'):
            hit = any(x['key']==d['product'] and x['fit']>=.5 for x in p['products']); return (hit if p['specialties'] or p['kind']=='facility' else None), 'Product match'
        got = prospects.check(p,f['spec'],set(f['rules']))
        words = ' and '.join(prospects.specs.RULES[k] for k,v in got.items() if v is None) or 'A detail'
        return (False if False in got.values() else None if None in got.values() else True), words
    def filter(self,data,mode='keep',text=''):
        """Add one filter to the list. Returns a problem as text, or None."""
        data = {k:v for k,v in (data or {}).items() if v}
        if not data: return 'I did not find a filter in that message.'
        f = dict(mode=mode,data=data,text=text[:120])
        if not any(data.get(k) for k in ('existing','level','identity','product','checked','qualified')):
            s, ask = specs.clean(dict(data,origin=data.get('origin') or self.spec['origin'] or None))
            if data.get('places') and not s['places']: return ask[0] if ask else 'I do not know that place.'
            if data.get('exclude_places') and not s['exclude_places']: return 'I do not know that place.'
            base, given = specs.blank(), set(data)
            for k in given:
                if k in base: base[k] = s[k]
            if data.get('radius_km'):
                base['origin'] = s['origin']
                if not base['origin'] or (not self.spec['origin'] and not data.get('places')): 
                    spot = next((z for z in self.spec['places'] if z.get('lat') is not None),None)
                    if not spot: return 'I need a start point for a distance. Say “near me”, or name an area.'
                    base['origin'] = dict(lat=spot['lat'],lon=spot['lon'],label=spot['name']+' (centre)')
            # "Remove those under 10 years" keeps 10 and more. A person with unknown experience goes to Needs verification.
            for k in ('experience','beds','branches'):
                if mode=='remove' and set(data)=={k} and base[k] and specs.opposite(base[k]): base[k], f['mode'] = specs.opposite(base[k]), 'keep'
            f['spec'] = base
            names = dict(places='place',exclude_places='place',radius_km='radius',specialties='specialty',kinds='kind',roles='role',facilities='facility',exclude_ownership='ownership',qualifications='qualification',services='service',contacts='contact')
            f['rules'] = sorted({names.get(k,k) for k in given if k in base})
            if not f['rules']: return 'I did not find a filter in that message.'
            f['label'] = ('Remove: ' if f['mode']=='remove' else '')+', '.join(c['text'] for c in specs.chips(base) if c['rule'])
        else: f['label'] = 'Phone or email found on a source page' if data.get('checked') else 'Only qualified leads' if data.get('qualified') else 'Without leads in your sales sheet' if data.get('existing') and mode=='remove' else 'Only leads in your sales sheet' if data.get('existing') else ('Remove: ' if mode=='remove' else '')+(data.get('level') and data['level']+' priority' or data.get('product') and 'For '+leads.PRODUCTS[data['product']]['name'] or 'Confirmed identity')
        with self.lock: self.remember(); self.filters = self.filters+[f]; self.version += 1
    def remember(self): self.undo_steps = (self.undo_steps+[(self.filters,self.sort)])[-30:]
    def undo(self):
        with self.lock:
            if not self.undo_steps: return False
            self.filters, self.sort = self.undo_steps.pop(); self.version += 1; return True
    def reset(self):
        with self.lock: self.remember(); self.filters = []; self.sort = self.spec['sort']; self.version += 1
    def order(self,by):
        with self.lock: self.remember(); self.sort = by if by in specs.SORTS else 'priority'; self.version += 1
    # ---------- running ----------
    def run(self,call,kind='search',extra=0,ids=None,budget=None):
        """Start the work in the background. One job at a time per search."""
        with self.lock:
            if self.job and self.job.state=='running': raise ValueError('A search is still running. Stop it or wait for it to finish.')
            self.job = Job(self,call,kind,extra,ids,budget)
        threading.Thread(target=self.job.work,daemon=True).start(); return self.job
    def coverage(self):
        out = [dict(name=a['label'],status=a['status'],label={'done':f"Searched, {a['found']} new leads",'part':f"Partly searched, {a['found']} new leads",'failed':'Search failed. You can try again','waiting':'Not searched'}[a['status']]) for a in self.areas]
        return sorted(out,key=lambda c: c['status']=='waiting')
    def source_notes(self):
        states = dict.fromkeys(p['state'] for p in self.areas if p.get('state')); out = [dict(name=u['name'],label=u['label']) for u in self.used]
        out += [dict(name=h,label=f'{n} page{"s" if n>1 else ""} used') for h,n in sorted(self.hosts.items(),key=lambda x: -x[1])[:40]]
        out += [dict(name=h,label='Could not be opened: '+why) for h,why in list(self.refused.items())[:20]]
        seen = set()
        for st in list(states)[:3]:
            for s in sources.for_state(st):
                if s['id'] in seen or s['method']=='search': continue
                seen.add(s['id'])
                if s['method']=='dataset' and self.used: continue
                out.append(dict(name=s['name'],label='Did not answer when last checked' if not s['available'] else 'Off. Needs permission and GOV_DATASETS=1' if s['method']=='dataset' and not datasets.ON else 'Not imported' if s['method']=='dataset' else 'Needs a licence or a login' if s['method']=='licensed' else 'Search it by hand to confirm a doctor'))
        return out[:90]
    # ---------- answers about the list ----------
    def block(self,kind,**data):
        """Keep one piece of a reply, so the chat can show it again."""
        with self.lock:
            self.block_count += 1; b = dict(id=f'b{self.block_count}',kind=kind,**data); self.blocks[b['id']] = b
            while len(self.blocks)>MAX_BLOCKS: del self.blocks[next(iter(self.blocks))]
            return b
    def leads_block(self):
        with self.lock:
            r = self.shown(); order = self.rows()
            return self.block('leads',leads=[card(p) for p in order],existing=[card(p) for p in r if p['bucket']=='existing'],counts=self.counts(),filters=[f['label'] for f in self.filters],request=[c['text']+('' if c['must'] else ' (nice to have)') for c in specs.chips(self.spec)],
                              coverage=self.coverage(),sources=self.source_notes(),pages=pages_used(order+[p for p in r if p['bucket']=='existing']),notes=self.notes[-6:],limits=LIMITS,log=self.job.log[-60:] if self.job else [])
    def compare(self,people): return dict(people=[card(p) for p in people[:6]],why=[dict(above=a['name'],below=b['name'],reasons=score.why_above(a,b)[:4]) for a,b in zip(people,people[1:6])])
    def explain(self,p):
        r = self.rows(); i = next((n for n,q in enumerate(r) if q['id']==p['id']),0); below = r[i+1] if i+1<len(r) else None
        return dict(name=p['name'],position=i+1,score=p['score'],below=below and below['name'],reasons=score.why_above(p,below)[:5] if below else [],sort=specs.SORTS[self.sort or 'priority'])
    def plan(self,options,origin=None,ids=None):
        r = [p for p in self.rows() if not ids or p['id'] in ids]
        out = plan.build(r,options,specs.origin_of(origin) or self.spec['origin'],specs.origin_of((options or {}).get('end') if isinstance(options,dict) else None))
        for v in out['stops']:
            if v['kind']=='visit': v['directions'] = directions(self.person(v['id']))
        return out
    def export(self,block=None,spoc=''):
        """The Excel file for one result in the chat, exactly as it was shown there. Without a block, everything found."""
        b = self.blocks.get(block) if block else None
        if block and not b: raise ValueError('This result is no longer in memory.')
        rows = b['leads']+b['existing'] if b else []
        people = [dict(p,bucket=c['bucket'],why=c['why']) for c in rows if (p:=self.person(c['id']))] if b else self.shown()
        if not people: raise ValueError('There are no leads to export here.')
        names = dict(found='Records found',unusable='Dropped: name not on any source page',joined='Joined duplicates',unique='Different leads',qualified='Qualified',verify='Needs verification',existing='Already in the sales sheet',excluded='Do not match the request')
        return sheet.export(people,dict(text=self.spec['text'],chips=[c['text']+('' if c['must'] else ' (nice to have)') for c in specs.chips(self.spec)],filters=b['filters'] if b else [],mode=MODES[self.spec['mode']],counts={names[k]:v for k,v in self.counts().items()},coverage=self.coverage(),sources=self.source_notes(),calls=self.calls,cost=round(self.cost,4),limits=LIMITS),'view' if b else 'all',prospects.text(spoc,80))

def pages_used(people):
    """The web pages behind a list, each once, with the leads it was used for."""
    out = {}
    for p in people:
        for u in prospects.urls(p)[:6]: out.setdefault(u,[]).append(p['name'])
    return [dict(url=u,names=n) for u,n in out.items()]

def card(p):
    """What the page needs for one row."""
    x = p['places'][0]
    return dict(id=p['id'],kind=p['kind'],name=p['name'],bucket=p['bucket'],why=p['why'],specialties=p['specialties'],experience=p['experience'],facility=x['name'],type=x['type'],ownership=x['ownership'],roles=[specs.ROLES[r] for r in dict.fromkeys(r for y in p['places'] for r in y['roles'])],locality=x['locality'],city=x['city'],state=x['state'],pin=x['pin'],beds=x['beds'],
                contacts=[dict(type=c['type'],show=c['show'],value=c['value'],label=c['label'],doubt=c['owner']=='conflicting') for c in p['contacts']],identity=prospects.IDENTITY[p['identity']],contact=p['contact_confidence'],complete=p['complete'],score={k:p['score'][k] for k in ('points','best','coverage','level')},product=p['products'][0]['name'] if p['products'] else None,products=len([x for x in p['products'] if x['fit']>=.5]),next=p['next'],distance=p.get('distance'),
                existing=p.get('existing'),conflicts=len(p['conflicts']),source=(prospects.urls(p) or [None])[0])

def directions(p):
    """A normal map link with the published address. Nothing is read from the map site."""
    from urllib.parse import quote
    x = p['places'][0]; where = ', '.join(v for v in (x['name'],x['address'] or x['locality'],x['city'],x['state'],x['pin']) if v)
    return 'https://www.google.com/maps/dir/?api=1&destination='+quote(where) if x['name'] and (x['city'] or x['pin']) else None

def profile(p):
    """Everything known about one lead, field by field with its sources."""
    return dict(card(p),qualifications=p['qualifications'],expertise=p['expertise'],registration=p['registration'],council=p['council'],designation=p['designation'],experience_note=p['experience_note'],other_names=p['other_names'],
                places=[{k:v for k,v in x.items() if k not in ('lat','lon')} for x in p['places']],factors=p['score']['factors'],product_list=p['products'],missing=p['missing'],conflict_list=p['conflicts'],notes=p['notes'],similar=p.get('similar',[]),merged=p.get('merged',[]),facts=sheet.facts(p),contact_list=[dict(type=c['type'],show=c['show'],value=c['value'],label=c['label'],status=evidence.STATUS[c['status']],doubt=c['owner']=='conflicting',source=c['items'][0]['source_url']) for c in p['contacts']],opener=score.opener(p),directions=directions(p),outreach=sheet.OUTREACH)

class Job:
    """One piece of background work with real progress. It can be stopped, and what was found stays."""
    def __init__(self,s,call,kind,extra,ids,budget):
        self.s, self.kind, self.ids, self.state, self.stage, self.message = s, kind, ids, 'running', 'prepare', ''
        self.cancelled = threading.Event()
        depth = DEPTH['deep' if kind=='research' else s.spec['mode']]; self.depth = depth
        self.taken = set()
        # Checking has its own share, so the search cannot use every call.
        self.budget = budget or research.Budget(min(research.MAX_CALLS,depth['calls']),cancelled=self.cancelled); self.budget.cancelled = self.cancelled
        self.call, self.started, self.ended = self.cached(call), time.monotonic(), None
        have = s.counts()['qualified'] if kind!='search' or extra else 0
        self.goal = have+extra if extra else s.spec['limit']; self.tasks_done = self.tasks_all = self.pages = self.checked = 0; self.stopped = ''
        self.at_start, self.known_at_start, self.far, self.log, self.extra, self.reply = have, len(s.people), 0, [], [], None
        self.closed, self.unchecked = False, 0
    def say(self,text):
        with self.s.lock: self.log = self.log+[text]; self.s.version += 1
    def cached(self,call):
        def ask(body,timeout):
            k = json.dumps(body,sort_keys=True); old = replies.get(k)
            if old: return dict(old,usage={})
            data = call(body,timeout)
            if data.get('status') in (None,'completed'): replies.put(k,data)
            return data
        return ask
    def view(self):
        """Real progress for the chat. Every number here is counted, none is estimated."""
        with self.s.lock:
            c = self.s.people
            return dict(kind=self.kind,state=self.state,steps=list(STAGES.values()),at=self.far,now=STAGES[self.stage],log=self.log[-5:],found=len(c),qualified=sum(p['bucket']=='qualified' for p in c),contacts=sum(any(x['type'] in ('phone','whatsapp','email') and x['owner']!='conflicting' for x in p['contacts']) for p in c),pages=self.pages,checked=self.checked,preview=[card(p) for p in self.s.rows()[:10]] if self.state=='running' and c and self.kind!='research' else [],seconds=round((self.ended or time.monotonic())-self.started))
    def cancel(self):
        """Stop now. Calls already on their way may still finish, but their answers are not used."""
        self.cancelled.set()
        with self.s.lock:
            if self.state=='running': self.finish('cancelled')
    def set(self,stage):
        with self.s.lock:
            if self.state=='running': self.stage = stage; self.far = max(self.far,list(STAGES).index(stage)); self.s.version += 1
    def finish(self,state):
        with self.s.lock:
            if self.state!='running': return
            self.state = state; self.ended = time.monotonic(); self.s.calls += self.budget.used; self.s.cost += self.budget.cost
            self.stage = 'done'; self.message = self.summary(); self.s.version += 1
    def work(self):
        s = self.s
        try:
            if self.kind=='research':
                self.verify([p for p in s.people if p['id'] in set(self.ids or [])],self.depth['check'])
                for i in self.ids or []:
                    if p:=s.person(i): p.pop('mail_tried',None)
                self.emails([p for i in self.ids or [] if (p:=s.person(i))])
            else:
                self.datasets(); self.search()
                room = min(research.MAX_CHECKED,self.depth['check'])
                if room and not self.cancelled.is_set(): self.verify(self.worth(),room)
                self.emails(s.rows())
            self.finish('partial' if self.stopped else 'done')
        except research.Stop as e: self.stopped = str(e); self.finish('partial')
        except Exception as e:
            print('Lead search failed:',type(e).__name__,flush=True); self.stopped = 'Something went wrong in this search, so I kept what was found.'; self.finish('failed')
    def emails(self,people):
        """An extra. When it fails, the list is still complete."""
        if self.cancelled.is_set() or not people: return
        self.set('join')
        try: mails.find(self,people)
        except Exception as e: print('Email step failed:',type(e).__name__,flush=True)
    def summary(self):
        """What the rep should know besides the numbers."""
        c, s = self.s.counts(), self.s
        out = [self.stopped] if self.stopped else ['I stopped the search and kept what was found.'] if self.state=='cancelled' else []
        if self.unchecked>0: out.append(f"The second check did not finish in time for {self.unchecked} lead{'s' if self.unchecked>1 else ''}. Say “research the first lead” to check one again.")
        if self.kind!='research':
            if c['qualified']<self.goal and self.state=='done': out.append(f"You asked for {self.goal}. "+('No more areas are left to search for this request. A wider area or one condition less would find more.' if not s.queue else 'Say “find more” and I will continue with the next areas and sources.'))
            gone = sum(a['status']=='waiting' for a in s.areas)
            if gone: out.append(f"I searched {len(s.areas)-gone} of {len(s.areas)} areas so far.")
            if s.failed: out.append(f"{len(s.failed)} part{'s' if len(s.failed)>1 else ''} of the search failed. Say “try again” to repeat only {'those' if len(s.failed)>1 else 'that one'}.")
        self.extra = out; return ' '.join(out)
    def datasets(self):
        if self.s.used or self.s.raw: return
        rows, used = datasets.find(self.s.spec)
        self.s.used = used
        if rows: self.s.absorb(rows,{},'dataset'); self.say(f'Read {len(rows)} matching records from the government register')
    def next_tasks(self,n):
        """The next searches: every area once with the first angle, then again with the next angle."""
        s = self.s; order = sorted(s.queue,key=lambda t: t['level'])
        limit = self.depth['areas']*(1+(self.kind=='more'))
        opened = {a['label'] for a in s.areas if a['status']!='waiting'}
        out = []
        for t in order:
            if len(out)>=n: break
            if t['level'][1]>=self.depth['angles'] and self.kind!='more': continue
            if t['area']['label'] not in opened and len(opened)>=limit and self.kind!='more': continue
            opened.add(t['area']['label']); out.append(t)
        for t in out: s.queue.remove(t)
        return out
    def enough(self): return self.s.counts()['qualified']>=self.goal or len(self.s.people)>=research.MAX_CANDIDATES
    def search(self):
        s = self.s; self.set('search')
        with s.lock: s.queue = s.failed+s.queue; s.failed = []
        reserve = max(1,min(research.MAX_CHECKED,self.depth['check'])//4)*2 if self.depth['check'] else 0
        while not self.enough() and not self.cancelled.is_set():
            room = self.budget.calls_left-self.budget.used-reserve
            # In one town, two searches are often enough. The next two run only when leads are still missing.
            room = min(2 if len(s.areas)==1 else research.AT_ONCE,(room+3)//5)
            batch = self.next_tasks(min(research.AT_ONCE,room)) if room>0 else []
            if not batch:
                if room<=0 and s.queue and not self.enough(): self.stopped = 'The call limit for this depth was reached.'
                break
            self.tasks_all += len(batch); skip = [p['name'] for p in s.people]
            stop = None
            with ThreadPoolExecutor(research.AT_ONCE) as pool:
                jobs = {pool.submit(self.one,t,skip):t for t in batch}
                for f in as_completed(jobs):
                    t = jobs[f]
                    try: f.result(); self.tasks_done += 1; s.done_tasks.add(t['id']); self.mark(t)
                    except research.Stop as e: stop = stop or e; s.failed.append(t); self.mark(t,True)
                    except Exception as e:
                        print('Lead search part failed:',type(e).__name__,getattr(e,'code','') or getattr(e,'reason',''),flush=True); s.failed.append(t); self.mark(t,True)
            if stop: raise stop
            if s.failed and len(s.failed)>=len(batch) and not self.tasks_done: self.stopped = 'The research service did not answer.'; break
    def mark(self,t,failed=False):
        a = t['area']; left = any(q['area'] is a and q['level'][1]<self.depth['angles'] for q in self.s.queue)
        if failed: a['status'] = 'part' if a['status'] in ('done','part') else 'failed'
        else: a['status'] = 'part' if left else 'done'
    def one(self,t,skip):
        self.say(f"Searching {t['place']['label']}: {t['angle']}")
        pages = research.web(self.call,research.queries(t,self.s.spec),self.budget)
        if self.cancelled.is_set(): return
        # Two searches often find the same page. It is read and paid for once.
        with self.s.lock: pages = {u:x for u,x in pages.items() if research.key(u) not in self.taken}; self.taken |= set(map(research.key,pages))
        self.set('read'); pages = self.open(pages)
        if self.cancelled.is_set(): return
        rows, cut = research.extract(self.call,t,self.s.spec,skip,pages,self.budget)
        if self.cancelled.is_set(): return
        if cut: self.s.notes.append(f"{t['place']['label']}: the reply was cut off, so some leads may be missing.")
        self.set('join'); new = self.s.absorb(rows,pages,'web',t['area'])
        with_contact = sum(any(c['type'] in ('phone','whatsapp','email') for c in p['contacts']) for p in new)
        self.say(f"{t['place']['label']}: {len(rows)} names found, {len(new)} new leads confirmed on their pages, {with_contact} with a checked contact")
        if self.state=='running': self.set('search')
    def open(self,pages):
        """Read the found pages directly, so values are compared with the full page and not only a search snippet."""
        want = list(pages)[:max(0,min(research.MAX_PAGES,self.depth['pages'])-self.pages)]
        new = [u for u in want if pages_seen.get(u) is None]
        got, refused = research.read_pages(new,self.cancelled,len(new)) if new else ({},[])
        for u,t in got.items(): pages_seen.put(u,t)
        with self.s.lock:
            self.pages += len(want)-len(refused)
            for u,why in refused: self.s.refused.setdefault(contacts.domain(u) or u,why)
        read = list(dict.fromkeys(contacts.domain(u) or u for u in want if u not in {r[0] for r in refused}))
        if read: self.say(f"Read {len(want)-len(refused)} page{'s' if len(want)-len(refused)!=1 else ''}: {', '.join(read[:4])}"+(f' and {len(read)-4} more sites' if len(read)>4 else ''))
        return {u:(t+'\n'+(pages_seen.get(u) or '')) for u,t in pages.items()}
    def worth(self):
        """Leads that need a paid second look, strongest first.

        Without being asked, only a real doubt counts: it is not clear who this is, or sources disagree.
        A detail that is only missing is shown as not known. It is looked up when the rep asks for it."""
        full = specs.by_rules(self.s.spec['text'])['mode']=='deep'
        doubt = lambda p: p['identity'] in ('low','conflict') or p['contact_confidence']=='conflict' or p['conflicts']
        r = [p for p in self.s.shown(('qualified','verify')) if doubt(p) or full and (p['identity']!='high' or p['why'] or p['contact_confidence']!='high')]
        return r[:min(self.depth['check'],max(4,self.goal))]
    def verify(self,people,most):
        s = self.s; people = [s.person(p['id']) for p in people[:most]]; people = [p for p in people if p]
        if not people: return
        self.set('verify'); groups = [people[i:i+4] for i in range(0,len(people),4)]; stop = None
        # The second check improves a list that is already useful, so it gets a fixed time and never holds up the reply.
        pool, limit = ThreadPoolExecutor(research.AT_ONCE), research.CHECK_SECONDS*(2 if self.kind=='research' else 1)
        try:
            for f in as_completed([pool.submit(self.check,g) for g in groups],timeout=limit):
                try: self.checked += f.result()
                except research.Stop as e: stop = stop or e
                except Exception as e: print('Lead check failed:',type(e).__name__,getattr(e,'code',''),flush=True)
        except TimeoutError: print('Lead check: some calls were too slow and are not used.',flush=True)
        with s.lock: self.closed = True
        pool.shutdown(wait=False,cancel_futures=True); self.unchecked = len(people)-self.checked
        if stop: raise stop
    def check(self,group):
        self.say('Checking again: '+', '.join(p['name'] for p in group))
        s = self.s; pages = self.open(research.web(self.call,research.about(group),self.budget)); rows = research.again(self.call,group,pages,self.budget)
        with s.lock:
            if self.cancelled.is_set() or self.closed: return 0
            for r in rows:
                p = next((p for p in group if p['id']==str(r.get('ref'))),None); p = p and s.person(p['id'])
                q = p and prospects.build(dict(r,kind=p['kind']),research.checker(r,pages))
                if not q or not q['facts'].get('name'): continue
                same = prospects.names_match(p['name'],q['name']) if p['kind']=='doctor' else prospects.places_match(p['places'][0]['name'],q['places'][0]['name'])
                # A page about somebody else must not change this lead.
                town = {geo.norm(x['city']) for x in q['places'] if x['city']}
                if not same or (town and prospects.cities(p) and not town&prospects.cities(p) and prospects.compare(p,q)[0]!='merge'): p['notes'].append('A page about someone with a similar name was found and left out'); continue
                prospects.merge(p,q,'Second check'); p['merged'] = [m for m in p['merged'] if m['why']!='Second check']
            prospects.share(s.people); s.refresh()
        return len(group)

# ---------- a list inside a saved chat ----------
SAVED = ('spec','people','count','version','raw','joined','unusable','areas','queue','failed','done_tasks','notes','hosts','refused','used','filters','undo_steps','sort','blocks','block_count','pending','then','calls','cost')
MOST, MOST_OPEN = 1_500_000, 30_000_000   # characters packed, and bytes after unpacking
def rough(x):
    """A copy for saving. A start point from the browser is rounded to about a kilometre, so no exact position is stored."""
    if isinstance(x,dict): return {k:dict(v,lat=round(v['lat'],2),lon=round(v['lon'],2)) if k=='origin' and isinstance(v,dict) and v.get('lat') is not None else rough(v) for k,v in x.items()}
    return [rough(v) for v in x] if isinstance(x,(list,tuple)) else sorted(x) if isinstance(x,set) else x
def pack(s):
    """The list as one short text. The sales sheet itself is never part of it. None when there is nothing to keep."""
    with s.lock:
        if not s.spec and not s.pending: return None
        d = rough({k:getattr(s,k) for k in SAVED})
        # A task points to its area. In the saved copy that is a number.
        for k in ('queue','failed'):
            for t,old in zip(d[k],getattr(s,k)): t['area'] = next((i for i,a in enumerate(s.areas) if a is old['area']),None)
            d[k] = [t for t in d[k] if t['area'] is not None]
    out = base64.b64encode(zlib.compress(json.dumps(dict(d,v=1),ensure_ascii=False,separators=(',',':')).encode(),9)).decode()
    return out if len(out)<=MOST else None
def restore(sid,owner,saved):
    """Open a list again from its chat, for example after a restart. A list that is still open is left as it is."""
    try: return get(sid,owner)
    except Closed: pass
    try:
        if not re.fullmatch(r'[A-Za-z0-9_-]{20,64}',sid) or len(saved)>MOST: raise ValueError
        z = zlib.decompressobj(); raw = z.decompress(base64.b64decode(saved,validate=True),MOST_OPEN)
        d = json.loads(raw) if z.eof else None
        if d['v']!=1: raise ValueError
        s = Search(owner); s.id = sid
        for k in SAVED:
            old = getattr(s,k)
            if old is not None and not isinstance(d[k],list if isinstance(old,set) else (int,float) if isinstance(old,(int,float)) else type(old)): raise ValueError
            setattr(s,k,d[k])
        for t in s.queue+s.failed: t['area'], t['level'] = s.areas[t['area']], tuple(t['level'])
        s.done_tasks, s.undo_steps = set(s.done_tasks), [tuple(x) for x in s.undo_steps]
        if s.spec: s.rows(); s.counts()
    except Exception as e:
        print('A saved list could not be opened:',type(e).__name__,flush=True); raise Closed('This saved list could not be opened. Send your request again to find the leads.') from None
    return add(s)

# ---------- all open searches ----------
class Closed(ValueError): pass
_open, _lock = {}, threading.Lock()
def add(s):
    owner = s.owner
    with _lock:
        now = time.monotonic()
        for k in [k for k,s in _open.items() if now-s.touched>KEEP]: drop(k)
        mine = [s for s in _open.values() if s.owner==owner and owner is not None]
        for old in sorted(mine,key=lambda s: s.touched)[:max(0,len(mine)-MAX_EACH+1)]: drop((owner,old.id))
        if len(_open)>=MAX_OPEN: drop(min(_open,key=lambda k: _open[k].touched))
        _open[(owner,s.id)] = s; return s
def new(owner=None): return add(Search(owner))
def drop(key):
    s = _open.pop(key,None)
    if s and s.job: s.job.cancel()
def get(sid,owner=None):
    """A search belongs to one account. Another account gets the same answer as for a search that does not exist."""
    with _lock: s = _open.get((owner,sid)) if isinstance(sid,str) else None
    if not s or time.monotonic()-s.touched>KEEP: raise Closed('This search is closed. Start a new one.')
    s.touched = time.monotonic(); return s
def close(sid,owner=None):
    get(sid,owner)
    with _lock: drop((owner,sid))
def running(owner=None): return sum(bool(s.job and s.job.state=='running') for s in list(_open.values()) if owner is None or s.owner==owner)
