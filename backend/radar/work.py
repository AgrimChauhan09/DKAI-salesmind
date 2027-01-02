"""One Doctor Radar session: where the rep is, what was found, and the background work. The server forgets it after two hours or a restart.
The chat keeps a packed copy, so an old chat opens its session again."""
import base64, json, re, secrets, threading, time, zlib
from concurrent.futures import ThreadPoolExecutor, as_completed, wait
from urllib.parse import quote
from . import deep, pages as web, people, place, plan, recover, score, setup, talk
from .. import config, limits
from ..discovery import contacts, evidence, geo, jobs, prospects, research, sources, taxonomy

KEEP, MAX_OPEN, MAX_EACH, MAX_PEOPLE = 7200, 100, 4, 300
STAGES = dict(find=dict(understand='Understanding your requirements',refer='Checking the reference doctor',map='Finding nearby hospitals',search='Discovering relevant specialists',read='Reading hospital and profile pages',locate='Verifying practice locations',recover=recover.STATUS,compare='Matching the doctors with your requirements',done='Preparing recommendations'),
    reference=dict(search='Looking for the reference doctor',read='Reading profile pages',recover=recover.STATUS,compare='Building the reference profile',done='Done'),
    deep=dict(search='Collecting public information',recover=recover.STATUS,analyse='Analysing purchase and partnership potential',check='Checking every statement against its source',done='Preparing the profile'))
SORTS = dict(match='Best match',distance='Distance',product='DKAI product relevance',partnership='Partnership potential',purchase='Purchase potential')
replies = jobs.Cache(200,setup.CACHE_MINUTES*60)
each_day = limits.Limit(research.setting('LEAD_JOBS_PER_DAY',40,0,10000) if config.PUBLIC else None,86400)
AT_ONCE = 4 if config.PUBLIC else 2

class Closed(ValueError): pass
class Busy(ValueError): pass

class Radar:
    def __init__(self,owner=None):
        self.id, self.owner, self.touched, self.lock = secrets.token_urlsafe(24), owner, time.monotonic(), threading.RLock()
        self.start, self.radius, self.target, self.reference, self.choices, self.sort = None, float(setup.DATA['default_radius']), 'oncology', None, [], 'match'
        # focus is the area chosen in the page. plan holds the requirements, later a message that waits for a reference or a position, question what was asked back.
        self.focus, self.plan, self.later, self.question, self.waves = 'auto', None, None, None, 0
        self.people, self.count, self.where, self.selected = [], 0, place.Where(), None
        self.filters = dict(verified=False,fresh=False,signals=[],specialties=[],roles=[],exclude=[],avoid=[],years=())
        self.asked, self.taken, self.listed, self.reached = set(), set(), set(), 0.0
        self.job, self.version, self.wait, self.stats = None, 0, None, self.blank()
        # What the wider research did, so it repeats nothing, and the pages it opened.
        self.memory, self.extra = recover.Desk.blank(), {}
    @staticmethod
    def blank(): return dict(searches=0,calls=0,cost=0.0,seconds=0,read=0,records=0,unusable=0,joined=0,sites={},refused={},lists=[])
    # ---------- settings ----------
    def move(self,start):
        """A new start point. Doctors stay, and their distances are measured again. A new area means new searches."""
        with self.lock:
            far = geo.km(self.start['lat'],self.start['lon'],start['lat'],start['lon']) if self.start else None
            self.start = start; self.reached = 0.0 if far is None or far>2 else self.reached; self.version += 1
            if far is None or far>2: self.selected = None
            self.measure()
    def aim(self,target):
        with self.lock:
            if target==self.target: return
            # Pages that were read for another field of medicine may still name the doctors that are wanted now.
            if not (setup.TARGETS[target]['cancer'] and setup.TARGETS[self.target]['cancer']): self.taken, self.listed = set(), set()
            self.target = target; self.reached = 0.0; self.filters['specialties'] = []; self.version += 1
    def wanted(self):
        """The specialties to look for, best fit first."""
        table = setup.TARGETS[self.target]['specialties']
        return self.filters['specialties'] or list(dict.fromkeys([*(self.plan['names'] if self.plan else []),*(setup.TARGETS[self.target].get('seek') or [n for n,v in sorted(table.items(),key=lambda x: -x[1]) if v>=.6][:5])]))[:7]
    def person(self,pid): return next((p for p in self.people if p['id']==pid),None)
    # ---------- the list ----------
    def measure(self):
        with self.lock:
            for p in self.people: self.locate(p,False)
    def locate(self,p,look=True):
        """Distance to every place of work. The nearest verified one is shown first."""
        far = [dict(place.distance(w,self.start,self.radius),i=i,spot=w['spots'][0][:2] if len(w['spots'])==1 and w['status']!='rough' else None) for i,x in enumerate(p['places']) for w in [self.where.find(x,look)]] if self.start else []
        order = dict(verified=0,branch=1,rough=2,unknown=3); p['far'] = sorted(far,key=lambda d: (order[d['status']],d['km'] if d['km'] is not None else 1e9))
    def side(self,p):
        """in, unsure or out for the radius as it is now."""
        if not self.start: return 'unsure'
        now = [d['inside'] for d in p.get('far') or []]
        return 'in' if 'in' in now else 'unsure' if 'unsure' in now or not now else 'out'
    def adopt(self,p,narrow=True):
        """Use the requirements of a plan for the list. A search that is already done stays."""
        with self.lock:
            to = p['target'] or (None if p['action']!='find' else self.focus if self.focus in setup.TARGETS else 'oncology')
            if to: self.aim(to)
            if self.focus not in ('auto',self.target) and not (self.focus=='other' and not setup.TARGETS[self.target]['cancer']): self.focus = 'auto'
            chosen = self.focus in setup.TARGETS; p['wants'] = plan.wants(self.target,p['stated'] or chosen,p['names'],p['years'],p['needs']); self.plan = p
            if narrow: self.filters = dict(self.filters,signals=[],roles=[],years=(),specialties=p['narrow'],exclude=p['exclude'],avoid=p['avoid'])
            self.version += 1
    def wants(self): return self.plan['wants'] if self.plan else plan.wants(self.target,True,[],(None,None),[]) if self.focus in setup.TARGETS else []
    def mode(self): return ('combined' if self.wants() else 'similarity') if self.reference else 'requirement' if self.wants() else 'default'
    def match(self,p):
        m = self.mode(); w = self.wants()
        return score.combined(p,w,self.reference,self.target) if m=='combined' else score.similarity(p,self.reference) if m=='similarity' else score.requirement(p,w,self.target) if m=='requirement' else score.standard(p,self.target)
    def fits(self,p):
        """The right field. Researchers are listed only when the rep asked for them."""
        if p.get('role')=='researcher': return bool(self.plan and self.plan['people']!='clinical' or setup.TARGETS[self.target]['people']!='clinical')
        return score.related(p,self.target)
    def hidden(self,p):
        """Why a filter hides this doctor, or None."""
        f = self.filters
        if f['fresh'] and p.get('reviewed'): return 'reviewed'
        if f['exclude']:
            # "Oncologist" beside "Radiation Oncologist" is only the wider word, so it does not save an excluded doctor.
            wide = {n for e in f['exclude'] for n in taxonomy.line(e)}-set(f['exclude']); left = [n for n in p['specialties'] if n not in wide and not any(taxonomy.covers(e,n) for e in f['exclude'])]
            # The first specialty is the main one.
            if p['specialties'] and (not left or any(taxonomy.covers(e,p['specialties'][0]) for e in f['exclude'])): return 'excluded'
        if f['avoid'] and all(any(geo.norm(a) in geo.norm(' '.join((x['name'],x['locality'],x['city']))) for a in f['avoid']) for x in p['places']): return 'excluded'
        if any(f['years'] or ()):
            low, high = f['years']; n = p['experience']
            if not n or low and n<low or high and n>high: return 'experience'
        if f['specialties'] and not any(taxonomy.covers(w,s) for w in f['specialties'] for s in p['specialties']): return 'specialty'
        have = {k for k in people.KINDS if people.acts(p,k)}
        # One of the wanted activities is enough. Doctors with more of them come first.
        if f['signals'] and not set(f['signals'])&have: return 'activity'
        if f['roles'] and not re.search(r'\b(?:'+'|'.join(f['roles'])+r')',p['designation']+' '+' '.join(s['quote'] for s in p['signals'] if s['kind']=='leadership'),re.I): return 'role'
    def groups(self):
        """Every doctor is in exactly one group: in the radius, distance not verified, outside, hidden by a filter, or another field."""
        out = {k:[] for k in ('inside','unsure','outside','hidden','other')}
        for p in self.people:
            if p['id']==(self.reference or {}).get('person'): continue
            p['match'] = self.match(p)
            if not self.fits(p): out['other'].append(p); continue
            if self.hidden(p): out['hidden'].append(p); continue
            out[{'in':'inside','unsure':'unsure','out':'outside'}[self.side(p)]].append(p)
        if self.filters['verified']: out['hidden'] += out['unsure']; out['unsure'] = []
        for k in ('inside','unsure','outside'): out[k].sort(key=self.order)
        return out
    def order(self,p):
        d = (p.get('far') or [{}])[0].get('km'); d = 1e9 if d is None else d; m = p['match']; both = score.potential(p,self.target) if self.sort in ('partnership','purchase') else {}
        best = lambda s: -(s['points'] if s and s['points'] is not None else -1)
        conf = {'High':0,'Medium':1,'Low':2}[people.confidence(p)]; seen = -len({s['kind'] for s in p['signals']})
        key = {'distance':(d,),'product':(best((score.dkai(p,1) or [None])[0]),),'partnership':(best(both.get('partnership')),),'purchase':(best(both.get('purchase')),)}.get(self.sort,())
        asked = -len(set(self.filters['signals'])&{s['kind'] for s in p['signals']})
        return (*key,m.get('miss',0),asked,best(m),m.get('open',0),conf,seen,d,p['name'])
    # ---------- for the page ----------
    def card(self,p):
        d = (p.get('far') or [None])[0]; x = p['places'][d['i'] if d else 0]; m = p.get('match') or self.match(p); a = p.get('deep'); both = score.potential(p,self.target)
        tel = people.phone(p); why = [f['reason'] for f in m['factors'] if f['value'] and f['value']>=.5][:3]+list(dict.fromkeys(s['text'] for s in p['signals'] if s['kind'] not in ('leadership',) and research.key(s['url']) not in p.get('unread',())))[:2]
        if p['designation'] and len(why)<4: why.append(p['designation'])
        return dict(id=p['id'],name=p['name'],specialties=p['specialties'],designation=p['designation'],experience=p['experience'],hospital=x['name'],area=', '.join(dict.fromkeys(v for v in (x['locality'],x['city']) if v)),more_places=len(p['places'])-1,
            distance=dict({k:d[k] for k in ('km','to','status','note','source')},at=place.offset(self.start,d['spot']) if d['spot'] and self.start else None) if d else None,
            match=dict(kind=self.mode(),**{k:m[k] for k in ('points','coverage','provisional','label')}),needs=score.needs(m),medical=people.medical(p),confidence=people.confidence(p),why=list(dict.fromkeys(w[:200] for w in why))[:4],sources=[dict(url=u,kind=sources.kind_of(u),opened=research.key(u) not in p.get('unread',())) for u in sorted(prospects.urls(p),key=lambda u: research.key(u) in p.get('unread',()))[:3]],
            phone=tel and dict(show=tel['show'],label=tel['label']),directions=self.directions(p),map=self.directions(p,'search/?api=1&query='),reviewed=bool(p.get('reviewed')),saved=bool(p.get('saved')),analysed=bool(a),scores={k:{f:v[f] for f in ('points','label','confidence','estimate')} for k,v in both.items()},
            check=[c['why'] for c in p['conflicts'] if c['field'] not in ('phone','email')][:2]+[f"Possible double: {s['name']}, {s['place'] or 'place not known'}" for s in p['similar'][:1]])
    def directions(self,p,to='dir/?api=1&destination='):
        """A link to the way, or to the place itself, with the hospital only. Where the rep is now is never part of it."""
        d = (p.get('far') or [None])[0]; x = p['places'][d['i'] if d else 0]; where = ', '.join(v for v in (x['name'],x['address'] or x['locality'],x['city'] or (setup.entry_of(x['name']) or {}).get('city',''),x['state'],x['pin']) if v)
        if not x['name'] or not where: return None
        # With an unclear branch the map must search by name, not jump to the wrong one.
        return 'https://www.google.com/maps/'+to+(f"{d['spot'][0]:.5f},{d['spot'][1]:.5f}" if d and d['spot'] and d['status']=='verified' else quote(where))
    def view(self):
        """Everything the page shows, drawn again after each change."""
        with self.lock:
            g = self.groups(); t = setup.TARGETS[self.target]; s = self.start; near = min((p for p in g['outside'] if p['far'] and p['far'][0]['km'] is not None),key=lambda p: p['far'][0]['km'],default=None)
            return dict(session=self.id,version=self.version,start=s and dict(label=s['label'],kind=s['kind'],rough=s['rough'],note=s['note'],accuracy=s['accuracy'],city=s['city']),radius=self.radius,radii=setup.DATA['radius'],focus=self.focus,focuses=setup.MEDICAL_FOCUS,area=t['name'],mode=self.mode(),wants=[dict(id=w['id'],text=w['text'],must=w['must']) for w in self.wants()],
                reference=self.reference and dict(name=self.reference['name'],about=self.reference['about'],person=self.reference.get('person'),sources=self.reference['sources']),choices=[dict(id=c['id'],name=c['name'],about=about(c)) for c in self.choices],sort=self.sort,sorts=SORTS,filters=self.filters,chips=self.chips(),
                inside=[self.card(p) for p in g['inside']],unsure=[self.card(p) for p in g['unsure']],counts={k:len(v) for k,v in g.items()},nearest=near and dict(name=near['name'],km=near['far'][0]['km']),map_ok=self.where.ok,searched=self.reached>=self.radius,job=self.job.view() if self.job else None,selected=self.selected,stats=self.report())
    def chips(self):
        f = self.filters; span = f['years'] or (None,None); names = dict(ai='AI evidence',research='Research evidence',conference='Conference evidence',international='International experience',leadership='Leadership role',collaboration='Collaboration evidence')
        return [dict(key='verified',text='Verified locations only')]*f['verified']+[dict(key='fresh',text='Without reviewed doctors')]*f['fresh']+[dict(key='signals',text=names[k]) for k in f['signals']]+[dict(key='specialties',text=' or '.join(f['specialties']))]*bool(f['specialties'])+[dict(key='roles',text='Directors and heads')]*bool(f['roles'])+[dict(key='exclude',text='Without '+', '.join(f['exclude']))]*bool(f['exclude'])+[dict(key='avoid',text='Not in '+', '.join(f['avoid']))]*bool(f['avoid'])+[dict(key='years',text=f'{span[0]:g}+ years only' if span[0] else f'up to {span[1]:g} years only' if span[1] else '')]*any(span)
    def report(self):
        """What was really done. Every number is counted."""
        st = self.stats; g = [p for p in self.people if self.fits(p)]; signal = lambda k: sum(any(s['kind']==k for s in p['signals']) for p in g)
        return dict(searches=st['searches'],calls=st['calls'],cost=round(st['cost'],4),seconds=st['seconds'],pages=st['read'],records=st['records'],unusable=st['unusable'],joined=st['joined'],unique=len(g),other=len(self.people)-len(g),located=sum(any(d['status']=='verified' for d in p.get('far') or []) for p in g),research=signal('research'),conference=signal('conference'),ai=signal('ai'),
            lists=st['lists'],sites=[dict(name=h,pages=n) for h,n in sorted(st['sites'].items(),key=lambda x: -x[1])[:30]],refused=[dict(name=h,why=w) for h,w in list(st['refused'].items())[:20]])
    def profile(self,p):
        """Everything known about one doctor."""
        places = [dict({k:v for k,v in p['places'][d['i']].items() if k in ('name','address','locality','city','state','pin')},**{k:d[k] for k in ('km','to','status','note','source','url')}) for d in p.get('far') or []]
        return dict(self.card(p),qualifications=p['qualifications'],expertise=p['expertise'],experience_note=p['experience_note'],former=p['former'],places=places or [{k:x[k] for k in ('name','address','locality','city','state','pin')} for x in p['places']],factors=(p.get('match') or self.match(p)),reference=self.reference and self.reference['name'],dkai=score.dkai(p),potential=score.potential(p,self.target),signals=p['signals'],
            facts=people.facts(p),contacts=[dict(type=c['type'],show=c['show'],value=c['value'],label=c['label'],doubt=c['owner']=='conflicting',source=c['items'][0]['source_url']) for c in p['contacts']],conflicts=[dict(field=c['field'],values=c['values'],why=c['why']) for c in p['conflicts']],notes=p['notes'],similar=p['similar'],missing=p['missing'],deep=p.get('deep'))
    # ---------- running ----------
    def run(self,call,kind,who='all',**more):
        if not call: raise ValueError('Add PERPLEXITY_API_KEY and OPENAI_API_KEY to .env and restart Python.')
        with self.lock:
            if self.job and self.job.state=='running': raise Busy('I am still working on the last request. Wait for it, or stop it first.')
            if (self.owner is not None and running(self.owner)) or running()>=AT_ONCE: raise Busy('Another search is still running. Wait for it, or stop it first.')
            if not each_day.take(who): raise Busy('You have used today’s searches. Try again tomorrow.')
            self.job = Job(self,call,kind,more); self.version += 1
        threading.Thread(target=self.job.work,daemon=True).start(); return self.job

def about(p):
    x = p['places'][0]; return ', '.join(dict.fromkeys(v for v in ((p['specialties'] or [''])[0],x['name'],x['city']) if v))

class Job:
    """One piece of background work with real progress. What was found stays when it is stopped."""
    def __init__(self,s,call,kind,more):
        self.s, self.kind, self.more, self.state, self.stage, self.problem = s, kind, more, 'running', '', ''
        # Only the steps that this job really takes are shown.
        self.steps = {k:v for k,v in STAGES[kind].items() if k!='understand' or more.get('text')}; self.outcome = None
        if kind=='find' and not more.get('ref'): self.steps.pop('refer')
        self.steps.pop('recover')
        self.stage = next(iter(self.steps))
        self.cancelled = threading.Event(); wide = bool(setup.MODEL)*(len(more.get('ids') or []) or bool(kind=='reference' or more.get('ref')))
        self.budget = research.Budget(setup.MAX_CALLS,setup.MAX_COST+wide*setup.RECOVER_COST,min(900,setup.MAX_SECONDS+wide*setup.RECOVER_ROUNDS*setup.RECOVER_SECONDS),self.cancelled); self.unread = set()
        self.raw, self.began, self.ended, self.log, self.far, self.new, self.looked = call, time.monotonic(), None, [], 0, [], False
        self.base, self.light, self.rounds = len(s.people), False, 0
    def call(self,body,timeout=180):
        """The same question twice costs nothing the second time."""
        key = json.dumps(body,sort_keys=True); old = replies.get(key)
        if old: return dict(old,usage={})
        data = self.raw(body,timeout)
        if data.get('status') in (None,'completed'): replies.put(key,data)
        return data
    def say(self,text):
        with self.s.lock: self.log = self.log+[text]; self.s.version += 1
    def desk(self): return recover.Desk(self.call,self.budget,self.cancelled,self.say,self.s.memory)
    def enrich(self,p,texts):
        """Add facts from pages that are certainly about this doctor. A record that does not fit stays out."""
        s = self.s; texts = {u:t for u,t in texts.items() if recover.belongs(p,t)}
        if not texts: return 0
        rows, _ = people.extract(self.call,texts,{},self.spot() if s.start else 'India',['any medical specialty'],self.budget,p['name']); built = [q for r in rows if (q:=people.build(r,texts,{})) and prospects.names_match(p['name'],q['name'])]; n = 0
        with s.lock:
            for q in built:
                # The page passed the identity check above. The record must not disagree with the specialty.
                if people.verdict_of(p,q)[0]!='merge' and not (q['specialties'] and set(q['specialties'])&set(p['specialties'])): continue
                near = p['similar']; prospects.merge(p,q,'Same name, hospital or city, and specialty'); people.add_signals(p,q); p['said'] = (q['said']+p['said'])[:8]; p['former'] = list(dict.fromkeys(p['former']+q['former'])); p['unread'] = p.get('unread',set())-set(map(research.key,texts)); prospects.review(p); p['similar'] = near; n += 1
            s.version += 1
        return n
    def set(self,stage):
        with self.s.lock:
            if self.state!='running': return
            if stage not in self.steps: self.steps = {k:v for k,v in STAGES[self.kind].items() if k in self.steps or k==stage}
            self.stage = stage; self.far = max(self.far,list(self.steps).index(stage)); self.s.version += 1
    def view(self):
        steps = dict(self.steps,done=STAGES[self.kind]['done'])
        return dict(kind=self.kind,state=self.state,steps=list(steps.values()),at=self.far,now=steps[self.stage],log=self.log[-5:],found=len(self.s.people),pages=self.s.stats['read'],seconds=round((self.ended or time.monotonic())-self.began),problem=self.problem,ids=self.more.get('ids'))
    def cancel(self): self.cancelled.set(); self.finish('cancelled')
    def finish(self,state):
        with self.s.lock:
            if self.state!='running': return
            self.state, self.ended = state, time.monotonic(); self.stage = 'done'; st = self.s.stats; st['calls'] += self.budget.used; st['cost'] += self.budget.cost; st['seconds'] += round(self.ended-self.began); self.s.version += 1
    def work(self):
        try:
            dict(find=self.ask,reference=self.find_reference,deep=self.look_deep)[self.kind](); self.finish('partial' if self.problem else 'done')
        except research.Stop as e: self.problem = str(e); self.finish('partial')
        except ValueError as e: self.problem = str(e)[:600]; self.finish('failed')
        except Exception as e: print('Doctor Radar job failed:',self.kind,type(e).__name__,flush=True); self.problem = 'Something went wrong, so I kept what was found.'; self.finish('failed')
    # ---------- pages and records ----------
    def open(self,urls,seconds=15):
        got, refused = web.read_all(urls,self.cancelled,seconds)
        recover.remember(self.s.memory,refused)
        with self.s.lock:
            st = self.s.stats; st['read'] += len(got)
            for u in got: h = contacts.domain(u); st['sites'][h] = st['sites'].get(h,0)+1
            for u,why in refused: st['refused'].setdefault(contacts.domain(u) or u,why)
            for u,d in got.items():
                for name,lat,lon in d['points']:
                    # A map link without a name belongs to the hospital only on a page of our own list of official sites.
                    entry = setup.entry_of(name) if name else None
                    if name: self.s.where.page(u,entry['name'] if entry else name,lat,lon)
        return got
    def absorb(self,rows,texts,heads,unread=()):
        """Records become doctors: proven on a page, doubles joined, and their hospitals found on the map."""
        s = self.s; fresh = [p for r in rows[:MAX_PEOPLE] if (p:=people.build(r,texts,heads,unread))]
        with s.lock:
            if self.state!='running': return 0
            s.stats['records'] += len(rows); s.stats['unusable'] += len(rows)-len(fresh)
            for p in fresh: s.count += 1; p['id'] = f'R{s.count}'; p['far'] = []
            ids = {p['id'] for p in fresh}; todo = list(s.people); s.people, joined = people.join(todo,fresh[:max(0,MAX_PEOPLE-len(todo))]); s.stats['joined'] += joined
            new = [p for p in s.people if p['id'] in ids]; s.version += 1
        self.set('locate')
        for p in list(s.people):
            # Slow map lookups run outside the lock, so the page keeps getting its progress.
            if self.cancelled.is_set(): break
            if p['id'] in ids or len(p['far'])!=len(p['places']): s.locate(p,s.fits(p))
        with s.lock: s.version += 1
        return len(new)
    def read_out(self,texts,heads,spot,only=None,names=None):
        """Let the model copy the doctors out of pages that were not read before."""
        with self.s.lock:
            # The same page is paid for once. A search for one named person may read it again.
            if not only: texts = {u:t for u,t in texts.items() if research.key(u) not in self.s.taken}; self.s.taken |= set(map(research.key,texts))
        if not texts or self.cancelled.is_set(): return []
        need = self.s.plan['needs'] if self.s.plan and not only else []; rows, cut = people.extract(self.call,texts,heads,spot,names or self.s.wanted(),self.budget,only,[w for n in need if n['kind']=='expertise' for w in n['words']][:12],bool(self.s.plan and self.s.plan['people']!='clinical'))
        if cut: self.say('One reply was cut off, so some names may be missing.')
        return rows
    # ---------- finding ----------
    def town(self): return self.s.start['city'] or self.s.start['label']
    def spot(self): return ', '.join(dict.fromkeys(v for v in (self.town(),self.s.start['state']) if v))
    def lists(self):
        """Official doctor lists of hospitals that may be inside the radius. Clearly distant ones are not opened."""
        s, out = self.s, []
        for e in setup.PLACES:
            if e['name'] in s.listed or not e['pages'] or not setup.TARGETS[s.target]['cancer'] and 'all' not in e['domains']: continue
            town = geo.city_of(e['city'],e['state'])
            if not town or geo.km(s.start['lat'],s.start['lon'],town['lat'],town['lon'])>s.radius+35: continue
            x = prospects.facility(dict(name=e['name'],city=e['city'],state=e['state'])); d = place.distance(s.where.find(x,False),s.start,s.radius)
            if d['status']=='verified' and d['inside']=='out': continue
            out.append(e)
        return out
    def one_list(self,e):
        """Read one official list, and one step further into its cancer departments."""
        got, heads = {}, {}
        first = self.open([p['url'] for p in e['pages']],18); more = []
        for p in e['pages']:
            d = first.get(p['url'])
            if not d: continue
            heads[p['url']] = f"{e['name']}, {e['city']}, {e['state']}."+(f" Department: {p['department']}." if p.get('department') else ''); got[p['url']] = d['title']+'\n'+d['text']
            if p.get('follow'): more += web.follow(d,p['follow'])
        for u,d in self.open(more[:5],15).items(): heads[u] = f"{e['name']}, {e['city']}, {e['state']}."; got[u] = d['title']+'\n'+d['text']
        names = self.s.wanted(); rows = self.read_out(got,heads,f"{e['city']}, {e['state']}",names=names); n = self.absorb(rows,got,heads)
        with self.s.lock: self.s.listed.add(e['name']); self.s.stats['lists'].append(dict(name=e['name'],pages=len(got),found=len(rows)))
        self.say(f"{e['name']}: {len(got)} official page{'s' if len(got)!=1 else ''} read, {n} doctor{'s' if n!=1 else ''} added" if got else f"{e['name']}: the official list could not be opened"); return 'list' if got else ''
    def queries(self):
        """Groups of up to five searches, most useful first. One group costs the same as one search."""
        s = self.s; t = setup.TARGETS[s.target]; city = self.town(); f = s.filters
        terms = [n.lower() for n in f['specialties']] or t['terms']; term = lambda i: terms[i%len(terms)]
        local = s.start['label'].split(',')[0].strip(); alias = next(iter(setup.DATA['other_names'].get(city,[])),city)
        kinds = list(dict.fromkeys([*f['signals'],*(w['kind'] for w in s.wants() if w['kind'] in people.KINDS)])); mine = [re.sub(r'\bCITY\b',city,q) if 'CITY' in q else q+' '+city for q in (s.plan or {}).get('queries',[])]
        out = [('doctors in '+city,[f'{term(0)} in {local if s.start["kind"]=="manual" and local!=city and not local.startswith("PIN") else city} {city}' if local!=city else f'{term(0)} in {city}',f'{term(1)} {city} hospital doctor profile',f'{term(2)} {alias}',f'{term(4)} {city} consultant experience',f'{term(3)} {city}'])]
        who, field = t['person'], t['field']
        special = {'ai':[f"{t['study']} artificial intelligence research doctor {city}",f"{who} AI machine learning {'radiomics ' if t['cancer'] else ''}{city} hospital"],'research':[f"{t['study']} research publications {'surgeon' if t['cancer'] else who} {city} hospital",f"principal investigator clinical trial {t['study']} {city}"],'conference':[f"{t['study']} conference {city} faculty speaker",f"{t['study']} conference India organising secretary {city}"],
            'international':[f"{t['study']} {'surgeon' if t['cancer'] else who} {city} {'FRCS ' if t['cancer'] else ''}fellowship UK trained",f'{who} {city} international fellowship'],'collaboration':[f"{t['study']} multicentre collaboration {city} hospital {who}",f'{who} {city} advisory board industry collaboration'],'leadership':[f'director {field} {city} hospital',f'head of department {field} {city}']}
        asked = [q for k in kinds for q in special[k]]+(special['leadership']+[f"medical director {'cancer ' if t['cancer'] else ''}hospital {city}"] if f['roles'] else [])
        if asked: out.append(('doctors with the activity you asked for',asked[:5]))
        if mine: out.insert(1,('pages for your requirements',mine))
        hospitals = [h for h in s.where.rows if geo.km(s.start['lat'],s.start['lon'],h['lat'],h['lon'])<=s.radius and not place.SMALL.search(h['name'])]
        size = lambda h: (geo.km(s.start['lat'],s.start['lon'],h['lat'],h['lon'])<=s.reached,not re.search(t['clinics'],' '.join(h['names']),re.I),not setup.CHAINS.search(h['name']),not re.search(r'medical college|institute|general|multi|super',h['name'],re.I),geo.km(s.start['lat'],s.start['lon'],h['lat'],h['lon']))
        names = list(dict.fromkeys(h['name'] for h in sorted(hospitals,key=size) if not setup.entry_of(h['name']) or not setup.entry_of(h['name'])['pages']))[:20]
        for i in range(0,len(names),5): out.append(('hospitals near you',[f"{n} {city if city.lower() not in n.lower() else ''} {term(i//5)} doctors".replace('  ',' ') for n in names[i:i+5]]))
        towns = [a['name'] for a in sorted(s.where.areas,key=lambda a: geo.km(s.start['lat'],s.start['lon'],a['lat'],a['lon'])) if a['kind'] in ('suburb','town') and s.radius<=30 and geo.km(s.start['lat'],s.start['lon'],a['lat'],a['lon'])<=s.radius]
        if s.radius>20:
            rows = [(r[6],r[0],r[2]) for r in geo.data()['cities'] if r[6]>=(40000 if s.radius<=100 else 200000) and abs(r[4]-s.start['lat'])<=s.radius/110 and geo.km(s.start['lat'],s.start['lon'],r[4],r[5])<=s.radius and r[0]!=city]
            wide = [f'{n}, {st}' for _,n,st in sorted(rows,reverse=True)[:25]]
            for i in range(0,len(wide),5): out.insert(min(len(out),2+i//5*2),('towns further away',[f'{term(j)} {w}' for j,w in enumerate(wide[i:i+5])]))
        if towns: step = max(1,len(towns)//5); out.append(('areas near you',[f'{term(j)} {a} {city}' for j,a in enumerate(towns[::step][:5])]))
        out.insert(min(len(out),2+bool(asked)+bool(mine)),('research and conferences',[special['research'][0],special['conference'][0],special['ai'][0],f'association of breast surgeons {city} member' if s.target=='breast' else f'association of {who}s {city}',special['research'][1]]))
        return [(n,[q for q in qs if q.lower() not in s.asked]) for n,qs in out if any(q.lower() not in s.asked for q in qs)]
    def one_search(self,name,words):
        with self.s.lock: self.s.asked |= {w.lower() for w in words}; self.s.stats['searches'] += 1
        found = research.web(self.call,words,self.budget)
        if self.cancelled.is_set(): return
        # Pages that were read already, and pages that name nobody, are not opened.
        fresh = [u for u in found if research.key(u) not in self.s.taken]; self.set('read')
        rank = lambda u: (sources.kind_of(u) not in ('hospital','government','association'),sources.kind_of(u)=='directory')
        got = self.open(sorted(fresh,key=rank)[:16],14); texts = {u:'\n'.join(filter(None,(got.get(u,{}).get('title',''),found[u],got.get(u,{}).get('text','')))) for u in fresh}
        rows = self.read_out(texts,{},self.spot()); n = self.absorb(rows,texts,{},[u for u in texts if u not in got])
        self.say(f"Searched {name}: {len(fresh)} new page{'s' if len(fresh)!=1 else ''}, {n} doctor{'s' if n!=1 else ''} added"); return 'web'
    def enough(self):
        with self.s.lock:
            rows = self.s.groups()['inside']; good = sum(not p['match'].get('miss') and not p['match'].get('open') for p in rows); slow = time.monotonic()-self.began>70
            # Enough doctors, and some of them with every must-have. After a minute a shorter list is better than a longer wait.
            return len(rows)>=(8 if slow and 'goal' not in self.more else self.more.get('goal',setup.RESULTS)) and (good>=3 or slow or self.rounds>0)
    # ---------- understanding ----------
    def end(self,kind='say',**more): self.outcome = dict(more,kind=kind)
    def ask(self):
        """A request from the message to the list: understand it, check the reference doctor, search."""
        s, m = self.s, self.more; text = m.get('text')
        if text and not self.understand(text): return
        if m.get('ref'):
            try: self.find_reference()
            except ValueError as e: return self.end(answer=str(e),blocks=['ask_reference'])
            if s.choices or self.outcome or self.cancelled.is_set(): return
            # The reference decides the field only when the rep did not name one.
            if not (s.plan and s.plan['stated']) and s.focus=='auto': s.aim(field_of(s.reference,s.target))
        if not s.start: return self.end('locate')
        s.later = None; self.find()
    def understand(self,text):
        """Returns True when a search should follow."""
        s, m = self.s, self.more; self.set('understand'); late = s.later if s.later and s.later['text']==text and s.later.get('plan') else None; p = late['plan'] if late else plan.read(self.call,text,s,self.budget)
        if self.cancelled.is_set(): raise research.Stop('Stopped by you.')
        act = p['action']; s.question = None
        if act=='not_medical': self.end(answer=plan.NOT_MEDICAL); return False
        if act=='question': self.end('chat'); return False
        if s.focus=='other' and not p['target'] and not p['names'] and not p['reference'] and not s.reference: act, p['question'] = 'clarify', plan.WHICH
        if act=='clarify' and p['question']: s.question = dict(message=text,question=p['question']); self.end(answer=p['question']); return False
        if act=='filter':
            s.adopt(p)
            with s.lock: s.filters = dict(s.filters,years=p['years'] if any(p['years']) else (),signals=[n['kind'] for n in p['needs'] if n['must'] and n['kind'] in people.KINDS]); s.version += 1
            self.end('list'); return False
        # The position comes first, so nothing is searched in the wrong place.
        if p['near'] and not p['where'] and (s.start or {}).get('kind')!='gps' or not s.start and not p['where']:
            if m.get('located'): s.later = None; self.end(answer='I could not get your location. Type a city, area, PIN code or landmark in the filters beside the send button, and send the request again.'); return False
            s.later = dict(text=text,plan=p); self.end('locate'); return False
        if p['where']:
            at, problem = place.manual(p['where'],s.start)
            if problem: self.end(answer=problem); return False
            s.move(at)
        if p['km'] and 1<=p['km']<=500:
            with s.lock: s.radius = float(p['km']); s.version += 1
            s.measure()
        old = s.plan; s.adopt(p); self.light = act=='refine' and bool(s.people) and not p['where']
        if p['purpose'] and not old: self.say('I will show the '+p['purpose']+' potential after you choose doctors to research')
        if p['number'] and not m.get('ref'):
            g = s.groups(); rows = g['inside']+g['unsure']
            if 0<p['number']<=len(rows): s.reference, s.choices = refer(rows[p['number']-1]), []
        elif p['reference'] and not m.get('ref') and not (m.get('kept') and s.reference):
            who, question = talk.reference_of(p['reference'])
            if question: s.later = dict(text=text); self.end(answer=question,blocks=['ask_reference']); return False
            m['ref'] = who; s.later = dict(text=text)
        return True
    def find(self):
        s = self.s; self.set('map')
        s.where.looks = 0; found = place.around(s.start['lat'],s.start['lon'],s.radius,setup.TARGETS[s.target]['clinics']); s.where.add(found); s.measure()
        inside = sum(geo.km(s.start['lat'],s.start['lon'],h['lat'],h['lon'])<=s.radius for h in s.where.rows)
        self.say(f'The map shows {inside} hospitals within {s.radius:g} km' if found['ok'] else 'The map service did not answer. Distances will be unverified where a hospital does not publish its position.')
        if self.cancelled.is_set(): return
        self.set('search'); lists = self.lists(); asks = self.queries(); wrong, done = None, set()
        # Official lists and the first searches run side by side. More searches follow only while doctors are missing.
        if self.light: asks = asks[:3]
        first = 3+bool(s.plan and s.plan['queries'])+any(w['kind'] in people.KINDS for w in s.wants()); wave = [(self.one_list,(e,)) for e in lists]+[(self.one_search,a) for a in asks[:first]]; rest = asks[first:]
        while wave and not self.cancelled.is_set():
            with ThreadPoolExecutor(7) as pool:
                for f in as_completed([pool.submit(run,*a) for run,a in wave]):
                    try: done.add(f.result() or '')
                    except research.Stop as e: wrong = e
                    except Exception as e: print('Doctor Radar part failed:',type(e).__name__,getattr(e,'code','') or getattr(e,'reason',''),flush=True); self.say('One part of the search did not work.')
            if wrong: break
            room = self.budget.calls_left-self.budget.used-3
            if self.enough() or not rest or room<=0 or self.budget.left()<35: break
            self.rounds += 1; self.set('search'); wave, rest = [(self.one_search,a) for a in rest[:2]], rest[2:]
        done.discard('')
        if 'list' in done and 'web' not in done and not wrong: self.problem = 'The web search did not answer, so I could read only the official hospital lists.'
        if not done and not self.cancelled.is_set(): self.problem = str(wrong) if wrong else 'The search service did not answer. This does not mean that there are no doctors.'; return
        if wrong: self.problem = str(wrong)
        self.set('compare'); s.measure(); self.papers(); self.rescue()
        with s.lock: s.reached = max(s.reached,s.radius); s.groups(); s.version += 1
        self.looked = bool(rest)
    def papers(self):
        """Hospital pages rarely mention research or AI. When the rep asks for it, the free research database is asked about the best doctors."""
        s = self.s; kinds = {w['kind'] for w in s.wants()}&{'ai','research'}
        if not kinds or self.cancelled.is_set() or self.budget.left()<15: return
        with s.lock: g = s.groups(); todo = [p for p in g['inside']+g['unsure'] if not p.get('looked') and any(not people.acts(p,k) for k in kinds)][:12]
        if not todo: return
        self.say(f'Checking the research papers of {len(todo)} doctors'); pool = ThreadPoolExecutor(6); jobs_ = {pool.submit(deep.research_papers,p):p for p in todo}; n = 0
        for f in wait(jobs_,timeout=14)[0]:
            try: works = f.result()[0]
            except Exception: continue
            p = jobs_[f]
            with s.lock:
                p['looked'] = True; rows = [w for w in works if w['url']]; n += bool(rows)
                for kind,some in (('ai',[w for w in rows if w['ai']][:3]),('research',rows[:3])):
                    p['signals'] += [dict(kind=kind,text=f"Author of “{w['title'][:150]}”"+(f", {w['year']}" if w['year'] else ''),quote=w['title'][:240],url=w['url'],source='research paper') for w in some]
        pool.shutdown(wait=False,cancel_futures=True); self.say(f'{n} of them have research papers that are certainly theirs')
    def rescue(self):
        """Requirements that no opened page proves, or an almost empty list, get one round of wider research."""
        s = self.s; desk = self.desk(); must = [w for w in s.wants() if w['must']]
        if self.problem or not desk.can(45): return
        with s.lock:
            g = s.groups(); rows = g['inside']+g['unsure']; full = any(not p['match'].get('miss') and not p['match'].get('open') for p in g['inside'])
            todo = [p for p in rows if p['match'].get('open') and not p['match'].get('miss') and not p.get('rescued')][:4]
        field = setup.TARGETS[s.target]
        if len(rows)<3:
            self.set('recover'); self.say('Looking for doctors in other public medical sources')
            got = desk.look([],[w['text'] for w in must] or [field['domain']],'list',extra=dict(place=self.spot(),need=field['domain'],radius_km=s.radius))
            if got: self.absorb(self.read_out(got,{},self.spot()),got,{}); s.measure()
        elif todo and not full:
            open_ = [w['text'] for w in must if any(f['key']==w['id'] and f['value'] is None for p in todo for f in p['match']['factors'])]
            if not open_: return
            self.set('recover'); self.say(recover.STATUS); got = desk.look([recover.clue(p) for p in todo],open_)
            for p in todo: p['rescued'] = True
            if got:
                s.extra.update(got)
                with ThreadPoolExecutor(4) as pool:
                    for f in [pool.submit(self.enrich,p,got) for p in todo]:
                        try: f.result()
                        except Exception as e: print('Radar enrich failed:',type(e).__name__,flush=True)
        else: return
        self.set('compare')
    # ---------- the reference doctor ----------
    def find_reference(self):
        """Who is meant? One clear person is used. With several, the rep chooses. Nobody is guessed."""
        s, m = self.s, dict(self.more.get('ref') or self.more); t_ = setup.TARGETS[s.target]; name = m.get('name') or ''; texts, heads = {}, {}; stage = self.set if self.kind=='reference' else lambda x: self.set('refer'); stage('search')
        if m.get('image'): m['bio'] = plan.see(self.call,m['image'],self.budget)
        closed, unread, desk, guess = '', [], self.desk(), {}
        # Somebody that the rep confirmed. Only the missing facts are looked up.
        picked = m.get('person')
        if picked: name = picked['name']; closed = picked.get('closed','')
        elif m.get('bio'): texts = {'https://profile.invalid/given-by-you':m['bio']}
        elif m.get('url'):
            stage('read'); got = self.open([m['url']],20)
            texts = {u:d['title']+'\n'+d['text'] for u,d in got.items()}
            # The address itself often names the doctor. That is a clue for other sources, never a proof.
            if not got or not research.DOCTOR.search('\n'.join(texts.values())):
                guess = recover.name_in(m['url']); name = guess['name']; closed = '' if got else guess['site'] or 'this website'
                if not name and not got: raise ValueError(f"I could not open the page on {closed}, and its address does not name a doctor. {recover.INCOMPLETE} The full name with the hospital and city helps most.")
        if name and not m.get('bio') and not picked:
            spot = ' '.join(filter(None,(m.get('hospital'),m.get('city') or guess.get('city')))); found = research.web(self.call,[f"Dr {name} {spot} {t_['person']}",f'"Dr {name}" {spot} profile',f"Dr {name} {spot} {'cancer surgeon ' if t_['cancer'] else ''}hospital",f'Dr {name} {spot} research conference'],self.budget); s.stats['searches'] += 1
            stage('read'); got = self.open(list(found)[:12],14); unread = [u for u in found if u not in got]; texts |= {u:'\n'.join(filter(None,(got.get(u,{}).get('title',''),t,got.get(u,{}).get('text','')))) for u,t in found.items()}
        town = geo.norm((geo.city_of(m['city']) or dict(name=m['city']))['name']) if m.get('city') else ''
        def those(texts,unread=()):
            rows = self.read_out(texts,heads,m.get('city') or 'India',only=name or None,names=['any medical specialty']); return [p for r in rows if (p:=people.build(r,texts,heads,unread)) and (not name or prospects.names_match(name,p['name']))]
        def sort(built):
            for i,p in enumerate(built): p['id'] = f'C{i+1}'; p['far'] = []
            found, _ = people.join([],built)
            # With a hospital or city from the rep, somebody of the same name elsewhere is not meant.
            if town: found = [p for p in found if not prospects.cities(p) or town in prospects.cities(p)]
            if m.get('hospital') and (at := [p for p in found if any(prospects.places_match(m['hospital'],x['name']) for x in [*p['places'],*(dict(name=n) for n in p['former'])] if x['name'])]): found = at
            return found
        built = [] if picked else those(texts,unread); found = [picked] if picked else sort(built); stage('compare')
        # Nobody found, or too little known about the only one: other public sources are searched, and then once more only for what is still missing.
        given = dict(name=name,hospitals=[', '.join(v for v in (m.get('hospital'),m.get('city') or guess.get('city')) if v)],site=closed); before = None
        while (name or found) and len(found)<2 and desk.can(30):
            p = found[0] if found else None; need = recover.gaps(p) if p else ['specialty','hospital','qualifications','experience']
            if p and (p['role']!='doctor' or not set(need)&set(recover.CORE) and len([k for k in people.KINDS if people.acts(p,k)])>1) or need==before: break
            before = need; stage('recover'); self.say(recover.STATUS); got = desk.look([recover.clue(p) if p else given],need,read=[u for u in texts if u not in unread and 'profile.invalid' not in u])
            if not got: break
            s.extra.update(got); texts.update(got); unread = [u for u in unread if u not in got]
            if p: self.enrich(p,got)
            else: built += those(got); found = sort(built)
        stage('compare')
        if not any(p['role']=='doctor' for p in found):
            # "Dr" proves nothing. Somebody from another field is never used silently.
            j = plan.judge(self.call,name,texts,self.budget)
            if j and j.kind=='not medical': answer, next_ = plan.refusal(j); s.later = None; return self.end(answer=answer,suggestions=next_)
            if j and j.kind in ('medical researcher','medical AI specialist') and (not name or not found or len(found)==1):
                with s.lock: s.reference, s.choices = plan.researcher(j), []; s.version += 1
                return
        found.sort(key=lambda p: ({'High':0,'Medium':1,'Low':2}[people.confidence(p)],-len(p['signals'])))
        with s.lock:
            if self.state!='running': return
            # A name from a closed address is only a guess. Without a hospital or city to compare, the rep confirms the person.
            sure = picked or not closed or any(prospects.cities(p)&{geo.norm(guess.get('city') or '-')} for p in found[:1])
            # On a page with several doctors, the one in its title is meant. A plain list names nobody in particular.
            if m.get('url') and not name and len(found)>1 and (main := [p for p in found if any(research.section(p['name'],t.split('\n')[0]) for t in texts.values())][:2]) and len(main)==1: found = main
            if len(found)==1 and sure or len(found)>1 and m.get('bio') and not name: s.reference, s.choices = refer(found[0],'given by you' if m.get('bio') else ''), []; s.reference['note'] = self.origin(found[0],closed)
            else:
                s.choices = found[:6]
                for p in s.choices: p['closed'] = closed
            s.version += 1
        if s.choices: self.end('choices')
        if not found: raise ValueError((f'I could not open the page on {closed}, and other public sources do not show clearly who this is. ' if closed else 'I could not confirm who this is on a public page. ')+recover.INCOMPLETE+' The hospital, city and speciality help most.')
    def origin(self,p,closed=''):
        """Says honestly where a reference profile comes from, and what stays open."""
        seen = recover.names_of(u for u in people.read_urls(p) if u); need = recover.gaps(p); thin = bool(set(need)&set(recover.CORE)) or len([k for k in people.KINDS if people.acts(p,k)])<2
        return ((f'I could not open the page on {closed}. This profile comes from other public sources: {seen}.' if closed and seen else f'Sources: {seen}.' if seen else '')+(f" Not found: {', '.join(recover.FIELDS[k] for k in need[:5])}. {recover.INCOMPLETE}" if thin and need else '')).strip()
    # ---------- the deep look ----------
    def look_deep(self):
        s = self.s; ids = self.more['ids']; wrong = None
        for i in ids:
            p = s.person(i)
            if not p or self.cancelled.is_set(): continue
            try: self.one_deep(p); self.new.append(p['id'])
            except research.Stop as e: wrong = e; break
            except ValueError as e: wrong = e
        if wrong and not self.new: raise wrong
        if wrong: self.problem = str(wrong)
    def one_deep(self,p):
        s = self.s; self.set('search'); self.say(f"Collecting public information about {p['name']}")
        target = score.best_product(p); ev = deep.collect(self.call,p,s.target if s.fits(p) else target,self.budget,self.cancelled,self.say,self.desk(),self.set,s.extra); s.extra.update(ev['rescued'])
        if ev['rescued'] and not self.cancelled.is_set():
            try: self.enrich(p,ev['rescued'])
            except (ValueError,OSError,research.Stop) as e: print('Radar enrich failed:',type(e).__name__,flush=True)
        with s.lock: s.stats['searches'] += 2; s.stats['read'] += ev['read']
        if self.cancelled.is_set(): raise research.Stop('Stopped by you.')
        if not ev['items']: raise ValueError(f"I found no public page that is certainly about {p['name']}, so there is nothing to analyse.")
        self.set('analyse'); self.say(f"Judging {len(ev['items'])} pieces of evidence")
        ref = s.reference and dict(name=s.reference['name'],specialties=s.reference['specialties'],experience_years=s.reference['experience'],activities=[x['text'] for x in s.reference['signals']][:10])
        spot = dict(place=s.start and ', '.join(filter(None,(s.start['city'],s.start['state']))),radius_km=s.radius)   # never the exact position
        a, by = deep.analyse(self.call,p,ev,target,ref,spot,self.budget); self.set('check'); out = deep.check(a,p,ev,target,None)
        with s.lock:
            if self.state=='running': p['deep'] = dict(out,by=by,target=target,when=evidence.now()); s.version += 1

def field_of(ref,now):
    """The area of a reference doctor: the cancer type that the pages name, otherwise the specialty."""
    text = ' | '.join([*ref['specialties'],*ref['expertise'],*(x['text'] for x in ref['signals'])])
    return setup.target_in(text) or setup.target_for(ref['specialties'],now) or now
def refer(p,origin=''):
    """A doctor as the reference for comparisons. It stays with this chat only."""
    return dict(name=p['name'],about=about(p) or origin,person=p['id'] if p['id'].startswith('R') else None,specialties=p['specialties'],expertise=p['expertise'],designation=p['designation'],experience=p['experience'],signals=p['signals'],sources=prospects.urls(p)[:3] if origin=='' else [])
def ideal(target='breast'):
    """A target profile instead of a person, from radar.json."""
    d, t = setup.DATA['ideal'], setup.TARGETS[target]
    if target!='breast': d = dict(d,name=f"Ideal profile for {t['domain'].lower()}",specialties=[max(t['specialties'],key=t['specialties'].get)],expertise=[t['study']])
    signals = [dict(kind=k,text=f"{setup.LABELS['similarity'][k]} wanted",quote='',url='',source='') for k,n in d['signals'].items() for _ in range(n)]
    return dict(name=d['name'],about=f"{', '.join(d['specialties'])}, about {d['experience']} years, active in research, teaching and AI",person=None,specialties=d['specialties'],expertise=d['expertise'],designation='',experience=d['experience'],signals=signals,sources=[])

# ---------- a session inside its saved chat ----------
SAVED = ('start','radius','target','reference','choices','sort','focus','plan','later','question','waves','people','count','selected','filters','asked','taken','listed','reached','stats','memory')
MAP, MOST, MOST_OPEN = ('rows','areas','pages','known','ok'), 1_200_000, 30_000_000   # characters packed, and bytes after unpacking
def flat(x):
    """Plain JSON. Sets and tuples are marked, so they come back as they were."""
    if isinstance(x,dict): return {k:flat(v) for k,v in x.items()}
    if isinstance(x,(set,frozenset)): return {'~set':sorted(flat(v) for v in x)}
    return {'~tuple':[flat(v) for v in x]} if isinstance(x,tuple) else [flat(v) for v in x] if isinstance(x,list) else x
def deepen(x):
    if isinstance(x,list): return [deepen(v) for v in x]
    if not isinstance(x,dict): return x
    return set(deepen(x['~set'])) if '~set' in x else tuple(deepen(x['~tuple'])) if '~tuple' in x else {k:deepen(v) for k,v in x.items()}
def pack(s):
    """The session as one short text for its chat, or None when there is nothing to keep. The GPS position of the rep is never in it, nor a distance from it: only the name of the area."""
    with s.lock:
        if not s.start and not s.people and not s.reference and not s.choices: return None
        d = {k:getattr(s,k) for k in SAVED}
        if s.start and s.start['kind']=='gps': d['start'] = {k:v for k,v in s.start.items() if k not in ('lat','lon','accuracy')}
        # Distances and matches are worked out again when the chat is opened.
        d['people'] = [{k:v for k,v in p.items() if k not in ('far','match')} for p in s.people]; d = flat(d); where = flat({k:getattr(s.where,k) for k in MAP})
    for m in (where,dict(where,rows=[],areas=[])):   # a very large map is left out, the next search loads it again
        out = base64.b64encode(zlib.compress(json.dumps(dict(d,where=m,v=1),ensure_ascii=False,separators=(',',':')).encode(),9)).decode()
        if len(out)<=MOST: return out
def restore(sid,owner,saved):
    """Open a session again from its chat. One that is still open is left as it is."""
    try: return get(sid,owner)
    except Closed: pass
    try:
        if not re.fullmatch(r'[A-Za-z0-9_-]{20,64}',sid) or len(saved)>MOST: raise ValueError
        z = zlib.decompressobj(); raw = z.decompress(base64.b64decode(saved,validate=True),MOST_OPEN); d = deepen(json.loads(raw)) if z.eof else None
        if d['v']!=1 or d['target'] not in setup.TARGETS or d['sort'] not in SORTS or len(d['people'])>MAX_PEOPLE: raise ValueError
        s = Radar(owner); s.id = sid
        for o,names,rows in ((s,SAVED,d),(s.where,MAP,d['where'])):
            for k in names:
                old = getattr(o,k)
                if old is not None and not isinstance(rows[k],(int,float) if isinstance(old,(int,float)) else type(old)): raise ValueError
                setattr(o,k,rows[k])
        s.filters['roles'] = [r for r in s.filters['roles'] if re.fullmatch(r'[a-z ]{1,30}',r)]
        if s.start and s.start['kind']=='gps':
            # The exact position was not kept. The middle of the same area takes its place.
            at, _ = place.manual(s.start['label']); s.start = at and dict(at,note='Your exact position is not saved, so distances are measured from the middle of this area. Use my location sets it again.')
        s.measure(); s.view()
    except Exception as e:
        print('A saved Doctor Radar chat could not be opened:',type(e).__name__,flush=True); raise Closed('The doctors of this chat could not be opened again. Send your request again.') from None
    return add(s)

# ---------- all open sessions ----------
_open, _lock = {}, threading.Lock()
def drop(key):
    s = _open.pop(key,None)
    if s and s.job: s.job.cancel()
def new(owner=None): return add(Radar(owner))
def add(s):
    owner = s.owner
    with _lock:
        now = time.monotonic()
        for k in [k for k,v in _open.items() if now-v.touched>KEEP]: drop(k)
        mine = [v for v in _open.values() if v.owner==owner and owner is not None]
        for old in sorted(mine,key=lambda v: v.touched)[:max(0,len(mine)-MAX_EACH+1)]: drop((owner,old.id))
        if len(_open)>=MAX_OPEN: drop(min(_open,key=lambda k: _open[k].touched))
        _open[(owner,s.id)] = s
    return s
def get(sid,owner=None):
    """A session belongs to one account. For anyone else it does not exist."""
    with _lock: s = _open.get((owner,sid)) if isinstance(sid,str) else None
    if not s or time.monotonic()-s.touched>KEEP: raise Closed('This Doctor Radar session has ended. Send your request again to start a new one.')
    s.touched = time.monotonic(); return s
def close(sid,owner=None):
    with _lock: drop((owner,sid))
def running(owner=None): return sum(bool(s.job and s.job.state=='running') for s in list(_open.values()) if owner is None or s.owner==owner)
