"""The second way to a profile. When a page cannot be opened or facts are missing, Perplexity's Agent API searches and opens other public sources in several steps.
Its own words are never used as proof. Only the text of pages that it really opened counts, and the app checks that text like any other page."""
import json, re, time
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Literal
from urllib.error import HTTPError
from urllib.parse import unquote, urlsplit
from . import pages as web, people, setup, shape
from .. import router
from ..discovery import contacts, evidence, geo, prospects, research, sources, taxonomy

STATUS = 'Researching this profile across available professional and medical sources'
INCOMPLETE = 'Some information could not be verified. You can provide additional details or upload a profile screenshot.'
FIELDS = dict(specialty='medical specialty',hospital='current hospital',qualifications='medical qualifications',experience='years of experience',research='research publications',conference='conference participation',international='international experience',leadership='leadership positions',ai='AI and innovation work',collaboration='professional collaborations',contact='published hospital or practice contact')
CORE = ('specialty','hospital','qualifications')
class Reply(shape.Strict): identity: Literal['one','several','none']; pages: list[str]
FORM = research.obj(identity=research.one('one','several','none'),pages=research.arr(research.S))
FAILED = re.compile(r'^\s*\[?fetch_url: no content|no_result_returned|snapshot_unavailable',re.I)
WALL = re.compile(r'captcha|are you (?:a )?human|access denied|(?:sign|log) ?in to (?:view|continue|see|linkedin)|join linkedin|authwall|just a moment|enable (?:javascript|cookies)|checking your browser',re.I)
CLOSED = re.compile(r'asks programs not to read|answered (?:401|403|407|429|451|999)|not a public web address')   # the site said no. Nobody else is sent to the same address

def may_read(url):
    """Does the site let programs read this page? An unreachable rules file decides nothing here, because the API follows the rules of the site too."""
    try: return sources.allowed(url)
    except Exception: return True
def name_in(url):
    """What the address of a profile page says: dict(name, city, site). Empty when it names nobody."""
    parts = urlsplit(url); host = contacts.domain(url) or ''; segments = [re.sub(r'\.\w{2,5}$','',s).lower() for s in unquote(parts.path).split('/') if s]; known = sources.kind_of(url) in ('hospital','directory','profile') or 'linkedin.' in host
    for s in reversed(segments):
        words = [w for w in re.split(r'[^a-z0-9]+',s) if w]; at = next((i for i,w in enumerate(words) if w in ('dr','doctor','prof')),None)
        if at is None and not (known and 1<len(words)<9 and s not in STOP): continue
        name, rest = [], words[at+1 if at is not None else 0:]
        for w in rest:
            if name and (w in STOP or not w.isalpha() or taxonomy.specialties(w) or len(name)>1 and geo.city_of(w)) or len(name)==4: break
            if w.isalpha() and w not in STOP and w not in ('dr','prof'): name.append(w)
        if len(name)<2 or not any(len(w)>2 for w in name) or any(w in STOP for w in name): continue
        town = next((geo.city_of(w)['name'] for w in [*rest[len(name):],*(x for q in segments if q!=s for x in re.split(r'[^a-z]+',q))] if len(w)>3 and w not in STOP and geo.city_of(w)),'')
        return dict(name=' '.join(w.title() for w in name),city=town,site=host)
    return dict(name='',city='',site=host)
STOP = set('surgical medical radiation interventional senior chief general best top in at of and for the profile profiles doctor doctors consultant consultants specialist surgeon physician hospital hospitals clinic india find our team staff people person about view details detail info index home mbbs md ms mch dm dnb phd frcs mrcp news blog article department departments faculty breast cancer heart en html php aspx in-india'.split())

def gaps(p,text=''):
    """The important facts that are not known about a doctor. text holds more lines about this doctor that were read but not sorted yet."""
    out = [] if p['specialties'] else ['specialty']
    if not any(x['name'] for x in p['places']): out.append('hospital')
    if not p['qualifications'] and not people.DEGREE.search(text): out.append('qualifications')
    if not p['experience'] and not re.search(r'\d+\s*\+?\s*(?:years?|yrs)\b',text,re.I): out.append('experience')
    out += [k for k in ('research','conference','international','leadership','ai','collaboration') if not people.acts(p,k) and not setup.SIGNALS[k].search(text)]
    return out+([] if p['contacts'] else ['contact'])
def clue(p):
    """What is known about a doctor, for the request. No phone number, no email and never where the rep is."""
    return dict(name=p['name'],specialties=p['specialties'][:4],qualifications=p['qualifications'][:6],hospitals=[', '.join(v for v in (x['name'],x['city']) if v) for x in p['places']][:3],former=p['former'][:3])
def belongs(p,text):
    """Is this page about this doctor, and not about someone with the same name? The name must come with the hospital, or with the city and the specialty."""
    part = research.section(p['name'],text)
    if not part: return False
    if any(evidence.on_page('facility',n,text) for n in [*(x['name'] for x in p['places']),*p['former']] if n): return True
    return any(x['city'] and evidence.on_page('city',x['city'],text) for x in p['places']) and any(evidence.on_page('specialty',s,part) for s in p['specialties'])

def opened(reply):
    """What the tools really did: pages with text, failures with a reason, search hits, and the searches. "completed" says nothing about a single page."""
    good, failed, hits, asked = {}, [], {}, []
    for item in reply.get('output') or []:
        if item.get('type')=='search_results':
            asked += [q for q in item.get('queries') or [] if isinstance(q,str)]
            for r in item.get('results') or []:
                if (u := contacts.web(r.get('url'))): hits[u] = f"{r.get('title') or ''}\n{r.get('snippet') or ''}"
        for c in (item.get('contents') or []) if item.get('type')=='fetch_url_results' else []:
            u, text = contacts.web(c.get('url')), str(c.get('snippet') or '')
            if not u: continue
            if FAILED.search(text[:600]): failed.append((u,'the page could not be opened')); continue
            if len(text)<4000 and WALL.search(text): failed.append((u,'the page asks for a login or blocks programs')); continue
            if len(text.strip())<40: failed.append((u,'the page has no readable text')); continue
            good[u] = '\n'.join(filter(None,(str(c.get('title') or ''),good.get(u,''),'\n'.join(l for l in text.split('\n') if not router.INJECTION.search(l)))))[:60000]
    return good, [f for f in failed if f[0] not in good], hits, asked

def remember(memory,rows):
    """Pages that the site itself keeps closed. Nobody else is sent there."""
    for u,why in rows:
        if CLOSED.search(why): memory['closed'][research.key(u)] = contacts.domain(u) or ''

class Desk:
    """Recovery for one job: a few rounds, a cost limit, and a memory of the session, so nothing is searched or opened twice."""
    def __init__(self,call,budget,cancelled,say,memory):
        self.call, self.budget, self.cancelled, self.say, self.memory, self.rounds, self.cost, self.problem = call, budget, cancelled, say, memory, 0, 0.0, ''
    @staticmethod
    def blank(): return dict(asked=[],closed={},done={})
    def can(self,need=25): return bool(setup.MODEL) and setup.RECOVER_ROUNDS>0 and self.rounds<setup.RECOVER_ROUNDS and self.cost<setup.RECOVER_COST and not self.problem and not self.cancelled.is_set() and self.budget.left()>need
    def refused(self,rows): remember(self.memory,rows)
    def look(self,doctors,missing,task='person',verify=(),read=(),extra=None):
        """One round. Returns {url: text} with pages that were really opened, by the API or by the app itself."""
        m = self.memory; mark = json.dumps([task,sorted(d.get('name','') for d in doctors),sorted(missing),extra],ensure_ascii=False)
        if mark in m['done']: return m['done'][mark]
        self.rounds += 1; closed = list(m['closed'])
        data = dict(task=task,doctors=doctors,missing=[FIELDS.get(k,k) for k in missing],verify=list(verify)[:5],already_searched=m['asked'][-25:],already_read=list(read)[:25],do_not_open=closed[:25],**(extra or {}))
        sites = [d for d,n in {d:list(m['closed'].values()).count(d) for d in m['closed'].values() if d}.items() if n>1 or 'linkedin' in d][:20]
        body = dict(service='agent',model=setup.MODEL,reasoning=dict(effort='low'),max_steps=setup.RECOVER_STEPS,max_output_tokens=4000,instructions=setup.RECOVER,input=[dict(role='user',content=json.dumps(data,ensure_ascii=False))],
            tools=[dict(type='web_search',max_results=12,max_tokens=9000,max_tokens_per_page=900,**(dict(filters=dict(search_domain_filter=['-'+d for d in sites])) if sites else {})),dict(type='fetch_url',max_urls=5)],response_format=dict(type='json_schema',json_schema=dict(name='recover',schema=FORM)))
        before = self.budget.cost
        try:
            # One try only. A slow answer is not worth a second wait, because the normal search has results already.
            self.budget.take(); reply = self.call(body,max(10,min(setup.RECOVER_SECONDS,self.budget.left()-8))); self.budget.add(reply)
        except research.Stop: raise
        except Exception as e: self.problem = 'The wider research did not answer.'; print('Radar recovery failed:',type(e).__name__,e.code if isinstance(e,HTTPError) else '',flush=True); return {}
        finally: self.cost += self.budget.cost-before
        good, failed, hits, asked = opened(reply); m['asked'] += [q for q in asked if q not in m['asked']]; skip = set(m['closed'])|set(map(research.key,read))
        try: best = [u for v in Reply.model_validate_json(research.text_of(reply)).pages if (u := contacts.web(v))]
        except ValueError: best = []
        good = {u:t for u,t in good.items() if research.key(u) not in skip}
        names = [d['name'] for d in doctors if d.get('name')]; about = lambda t: not names or any(research.section(n,t) for n in names)
        # Hits that name the doctor but were not opened are opened here, under the same rules as every page.
        todo = [u for u in dict.fromkeys([*best,*hits]) if u not in good and research.key(u) not in skip and about(hits.get(u,'')) ][:8]
        with ThreadPoolExecutor(8) as pool:
            fine = {u:pool.submit(may_read,u) for u in good}; wait(fine.values(),timeout=9); good = {u:good[u] for u,f in fine.items() if f.done() and f.result()}
        got, no = web.read_all(todo,self.cancelled,10); self.refused(no); good.update({u:d['title']+'\n'+d['text'] for u,d in got.items()})
        good = {u:good[u] for u in sorted(good,key=lambda u: (u not in best,best.index(u) if u in best else 0)) if about(good[u])}
        self.say(f"Wider research: {len(asked)} searches, {len(good)} page{'' if len(good)==1 else 's'} opened, {len(failed)+len(no)} could not be opened")
        m['done'][mark] = good; return good
def names_of(urls):
    """Website names with links, for an answer."""
    seen = {}
    for u in urls:
        if contacts.web(u) and 'profile.invalid' not in u: seen.setdefault(contacts.domain(u) or u,u)
    return ', '.join(f'[{d}]({u})' for d,u in list(seen.items())[:6])
