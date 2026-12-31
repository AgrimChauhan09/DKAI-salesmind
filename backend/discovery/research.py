"""Research with the Perplexity Search API and one OpenAI model: limits, prompts, and checking each answer against the pages it cites."""
import json, os, random, re, threading, time
from urllib.error import HTTPError, URLError
from .. import config, router
from . import contacts, evidence, geo, prospects, sources, spec as specs, taxonomy

PROMPTS = {n:t.strip() for n,t in re.findall(r'^=== (\w+)\n(.*?)(?=^=== |\Z)',(config.CONTENT/'discovery.txt').read_text(encoding='utf8'),re.M|re.S)}
def setting(name,default,low,high):
    try: return max(low,min(high,type(default)(os.getenv(name) or default)))
    except ValueError: return default
MAX_CALLS, MAX_COST = setting('LEAD_MAX_CALLS',60,1,200), setting('LEAD_MAX_COST',1.0,.01,50.0)
MAX_SECONDS, AT_ONCE = setting('LEAD_MAX_SECONDS',600,30,3600), setting('LEAD_CONCURRENCY',4,1,8)
MAX_CANDIDATES, MAX_CHECKED = setting('LEAD_MAX_CANDIDATES',300,10,2000), setting('LEAD_MAX_CHECKED',24,0,200)
MAX_PAGES, TIMEOUT, RETRIES = setting('LEAD_MAX_PAGES',200,0,300), setting('LEAD_CALL_SECONDS',180,20,600), setting('LEAD_RETRIES',2,0,5)
READ_MODEL = os.getenv('OPENAI_MODEL','').strip() or 'gpt-4.1-mini'

PAGE_SECONDS, CHECK_SECONDS = 15, 60

class Stop(Exception):
    """No more calls in this job. The text is shown to the rep."""

class Budget:
    """Counts calls, time and money for one job. The API reports the cost after each call, so calls already running can go a little over."""
    def __init__(self,calls=None,cost=None,seconds=None,cancelled=None):
        self.calls_left, self.max_cost, self.end = calls or MAX_CALLS, cost or MAX_COST, time.monotonic()+(seconds or MAX_SECONDS)
        self.used, self.cost, self.tokens, self.lock, self.cancelled = 0, 0.0, 0, threading.Lock(), cancelled or threading.Event()
    def take(self):
        with self.lock:
            if self.cancelled.is_set(): raise Stop('Stopped by you.')
            if time.monotonic()>self.end: raise Stop('The time limit for one search was reached.')
            if self.used>=self.calls_left: raise Stop('The call limit for one search was reached.')
            if self.cost>=self.max_cost: raise Stop('The cost limit for one search was reached.')
            self.used += 1
    def add(self,data):
        use = data.get('usage') or {}
        with self.lock:
            self.cost += float((use.get('cost') or {}).get('total_cost') or 0); self.tokens += int(use.get('total_tokens') or 0)
    def refund(self):
        with self.lock: self.used -= 1
    def left(self): return max(0,self.end-time.monotonic())

FATAL = {400:'The search service refused the request.',401:'Check PERPLEXITY_API_KEY in .env.',402:'Your Perplexity balance is empty.',403:'Your Perplexity key may not use the Search API. Check your Perplexity account.'}
OPENAI = {400:'OpenAI refused the request. Check OPENAI_MODEL in .env.',401:'Check OPENAI_API_KEY in .env. OpenAI did not accept it.',402:'Your OpenAI balance is empty. Add credit in your OpenAI account.',403:'Your OpenAI key may not use this model. Check OPENAI_MODEL in .env.',404:'Your OpenAI key cannot use this model. Check OPENAI_MODEL in .env.'}
def ask(call,body,budget,limit=None):
    """One API request with a few careful retries. Raises Stop when more calls are pointless."""
    turn = full = 0
    while True:
        budget.take()
        try:
            data = call(body,min(limit or TIMEOUT,max(10,budget.left()))); budget.add(data); return data
        except HTTPError as e:
            why = getattr(e,'openai',None)
            if why and (e.code in OPENAI or why=='insufficient_quota'): raise Stop(OPENAI[402 if why=='insufficient_quota' else e.code]) from None
            if e.code in FATAL: raise Stop(FATAL[e.code]) from None
            after = (e.headers or {}).get('Retry-After','') if e.headers else ''
            wait = float(after) if re.fullmatch(r'\d{1,3}',after or '') else 2**turn+random.random()
            # "Too many requests" is free and passes quickly, so it does not use up a try or a call.
            if e.code==429 and full<4: full += 1; budget.refund()
            elif turn>=RETRIES: raise
            else: turn += 1
        except (URLError,TimeoutError,OSError) as e:
            # A slow answer gets one more chance. Without it, one slow minute would lose a whole part of the search.
            slow = isinstance(e,TimeoutError) or isinstance(getattr(e,'reason',None),TimeoutError)
            if turn>=(min(1,RETRIES) if slow else RETRIES): raise
            wait = 2**turn+random.random(); turn += 1
        if budget.cancelled.wait(min(wait,60)): raise Stop('Stopped by you.')

# ---------- schemas ----------
S, N, B = dict(type='string'), dict(type=['number','null']), dict(type=['boolean','null'])
arr = lambda item: dict(type='array',items=item)
one = lambda *names: dict(type='string',enum=list(names))
def obj(**props): return dict(type='object',additionalProperties=False,required=list(props),properties=props)
RANGE = dict(obj(min=N,max=N,min_in=dict(type='boolean'),max_in=dict(type='boolean')),type=['object','null'])
PLACE = obj(kind=one('state','district','city','area','pin','region'),name=S,state=S)
FILTER = dict(kinds=arr(one('doctor','facility')),places=arr(PLACE),exclude_places=arr(PLACE),radius_km=N,specialties=arr(S),roles=arr(one(*specs.ROLES)),facilities=arr(one(*taxonomy.FACILITIES)),ownership=arr(one(*specs.OWNERSHIP)),exclude_ownership=arr(one(*specs.OWNERSHIP)),
    experience=RANGE,beds=RANGE,branches=RANGE,accreditation=arr(one(*specs.ACCREDITATION)),qualifications=arr(S),services=arr(S),contacts=arr(one(*specs.CONTACTS)),teleconsult=dict(type='boolean'),product=S,limit=N,prefer=arr(one(*specs.RULES)))
INTERPRET = obj(**FILTER,near_me=dict(type='boolean'),nearby=dict(type='boolean'),mode=one('','quick','verified','deep'))
ACTIONS = ('filter','search','more','sort','compare','explain','visit','show','select','research','pitch','products','plan','export','undo','reset','other')
COMMAND = obj(action=one(*ACTIONS),mode=one('keep','remove'),which=arr(dict(type='integer')),top=N,sort=one('',*specs.SORTS),**FILTER)
FIELDS = ('name','specialty','city','facility','experience','role','qualification','registration','designation','beds','ownership','accreditation','phone','email','website')
RECORD = obj(ref=S,kind=one('doctor','facility'),name=S,specialties=arr(S),qualifications=arr(S),expertise=arr(S),experience_years=N,experience_note=S,registration=S,council=S,designation=S,
    facility=obj(name=S,type=S,ownership=S,owner_name=S,roles=arr(one(*specs.ROLES)),address=S,locality=S,city=S,district=S,state=S,pin=S,beds=N,branches=N,staff=N,services=arr(S),accreditation=arr(S),website=S,timings=S,software=S,registration=S,teleconsult=B),
    contacts=arr(obj(type=one('phone','email','website','booking','whatsapp'),value=S,belongs_to=one(*[k for k in contacts.KINDS if k!='conflicting']),source=S)),evidence=arr(obj(field=one(*FIELDS),url=S,quote=S)))
RECORDS = obj(records=arr(RECORD))

def body(prompt,data,name,schema,size=2000):
    return dict(model=READ_MODEL,instructions=PROMPTS[prompt],input=[dict(role='user',content=json.dumps(data,ensure_ascii=False))],reasoning=dict(effort='low'),max_output_tokens=size,response_format=dict(type='json_schema',json_schema=dict(name=name,schema=schema)))

def text_of(data):
    return '\n'.join(p['text'] for item in data.get('output') or [] if item.get('type')=='message' for p in item.get('content') or [] if p.get('type')=='output_text' and p.get('text')).strip() or data.get('output_text') or ''

def read_json(text):
    """The object in a reply. A reply cut off in the middle still gives its complete records."""
    text = re.sub(r'^\s*```(?:json)?|```\s*$','',text.strip())
    try: return json.loads(text)
    except ValueError: pass
    start = re.search(r'"records"\s*:\s*\[',text)
    if not start: raise ValueError('The research reply could not be read.')
    out, at, decoder = [], start.end(), json.JSONDecoder()
    while m := re.compile(r'[\s,]*(?=\{)').match(text,at):
        try: item, at = decoder.raw_decode(text,m.end())
        except ValueError: break
        out.append(item)
    if not out: raise ValueError('The research reply was cut off.')
    return dict(records=out)

# ---------- checking claims against pages ----------
def key(url): return re.sub(r'^https?://(?:www\.)?','',str(url or '').strip().lower()).split('#')[0].rstrip('/')
DOCTOR = re.compile(r'\b(?:dr|prof)\b\.?\s*((?:[a-z]\.?\s*){0,3}[a-z][\w.\'-]+(?:\s+[a-z][\w.\'-]+){0,3})',re.I)

def section(name,text):
    """The parts of a page about this person: from the name to the next doctor's name. On a page about one doctor, all of it."""
    found = [(m.start(),m.end(),prospects.names_match(name,m[1])) for m in DOCTOR.finditer(text)]
    mine = [i for i,f in enumerate(found) if f[2]]
    if not mine:
        # The page may write the name without "Dr".
        words = [w for w in evidence.name_words(name) if len(w)>2]
        spots = [m.start() for m in re.finditer(r'\W+'.join(map(re.escape,words)),text,re.I)] if words else []
        if not spots: return ''
        ends = [f[0] for f in found]
        return '\n'.join(text[s:min([e for e in ends if e>s],default=len(text))] for s in spots)
    if len(mine)==len(found): return text
    return '\n'.join(text[found[i][0]:next((f[0] for f in found[i+1:] if not f[2]),len(text))] for i in mine)

PERSONAL = {'phone','email','experience','role','registration','qualification','designation','specialty'}
def checker(record,pages):
    """Builds the function that prospects.build uses to check one value against the cited pages."""
    index = {key(u):(u,t) for u,t in pages.items()}
    f = record.get('facility') if isinstance(record.get('facility'),dict) else {}
    name, person = str(record.get('name') or ''), record.get('kind')!='facility'
    def test(field,value,claims):
        cited, told = {}, set()
        for c in claims:
            u = key(c.get('url'))
            if u in index: cited[u] = c.get('quote') or ''
            if u in index and c.get('field')==field: told.add(u)
        items = []
        for u,quote in cited.items():
            url, text = index[u]
            part = text
            if person and field in PERSONAL:
                part = section(name,text)
                # A front-desk number belongs to the facility, so the facility's own page is enough for it.
                front = field in ('phone','email') and any(isinstance(c,dict) and c.get('belongs_to') in ('clinic','hospital','appointment','department','admin') and contact_is(c,field,value) for c in record.get('contacts') or [])
                if front and f.get('name') and evidence.on_page('facility',f['name'],text) and (not DOCTOR.search(text) or part or u in told): part = text
            if field=='website': seen = contacts.domain(value)==contacts.domain(url) or contacts.domain(value) in text.lower()
            else: seen = evidence.on_page(field,value,part,quote if u in told and part else '')
            if seen or u in told: items.append(evidence.item(field,value,url,seen))
        return items
    return test
def contact_is(c,field,value): return value in ([p['value'] for p in contacts.phones(c.get('value'))] if field=='phone' else [contacts.email(c.get('value'))])

def records(data):
    """Records of one reply with their page texts. Broken items are dropped."""
    out = read_json(text_of(data))
    rows = out.get('records') if isinstance(out,dict) else None
    return [r for r in rows if isinstance(r,dict)] if isinstance(rows,list) else []

def clean(record):
    """Words that try to give orders to a model are removed before anything is shown or passed on."""
    def walk(v):
        if isinstance(v,str): return '' if router.INJECTION.search(v) else v
        if isinstance(v,list): return [walk(x) for x in v]
        return {k:walk(x) for k,x in v.items()} if isinstance(v,dict) else v
    return walk(record)

# ---------- requests ----------
def interpret(call,text,budget): return read_json(text_of(ask(call,body('interpret',dict(message=text[:2000]),'search',INTERPRET),budget)))
def command(call,text,shown,budget): return read_json(text_of(ask(call,body('command',dict(message=text[:1500],list=shown),'command',COMMAND),budget)))

ANGLES = ('independent clinics and practices with their own website','doctor pages of private hospitals and nursing homes','members and office holders of professional associations, and conference speakers','lists by area inside the city, and smaller clinics','diagnostic, day-care and specialty centres, and their directors')

# ---------- finding: Search API, own reading, then the model copies the facts ----------
QUERIES = (('{what} in {place}','best {what} {place} hospital','{what} {place} clinic contact number address','senior {what} {place} years of experience','{what} {place} hospital our doctors'),
           ('{what} {place} practo','{what} {place} director founder own hospital','{what} {place} private practice clinic timings','{what} {place} profile qualification fellowship','top 10 {what} {place}'),
           ('{what} {place} super speciality hospital consultant','{what} {place} justdial lybrate','{what} {place} association member','{what} {place} visiting consultant','{what} near {place} appointment'),
           ('{what} clinic areas of {place}','{what} {place} nursing home','{what} {place} professor medical college private practice','{what} {place} email website','list of {what} {place}'),
           ('{what} {place} centre director','{what} {place} day care centre','{what} {place} conference speaker','{what} {place} joins hospital','{what} {place} interview'))
BATCH, BATCHES, gate = 40_000, 4, threading.BoundedSemaphore(AT_ONCE)   # characters of page text in one model call, and calls for one search

def queries(task,s):
    """Up to five searches in one request. The price is the same for one or five."""
    names = task['specialties'] or s['facilities'] or ['hospital' if s['kinds']==['facility'] else 'doctor']
    if s['kinds']==['facility'] and task['specialties']: names = [f'{n} hospital' for n in names]
    forms = QUERIES[ANGLES.index(task['angle'])%len(QUERIES)]
    return [f.format(what=names[i%len(names)],place=task['place']['label']) for i,f in enumerate(forms)]
def web(call,words,budget):
    """The pages for up to five searches: {url: title and text the API returned}."""
    reply = ask(call,dict(query=words,max_results=20,max_tokens_per_page=4000,country='IN'),budget,30); pages = {}
    for r in reply.get('results') or []:
        url = contacts.web(r.get('url')) if isinstance(r,dict) else None
        if url: pages[url] = '\n'.join(filter(None,[pages.get(url),str(r.get('title') or ''),str(r.get('snippet') or '')]))[:200000]
    return pages

COMMON = {'surgeon','specialist','consultant','physician','doctor','hospital','clinic','centre','center'}
def stems(task): return {w[:6] for n in task['specialties'] for w in re.findall(r'[a-z]{5,}',n.lower().replace('ae','e')) if w not in COMMON}
def shorter(text,want):
    """The lines about doctors, the specialty, experience and contacts, with their neighbours. Menus and long articles cost money and say nothing."""
    lines = [' '.join(l.split()) for l in text.split('\n')]; lines = [l for i,l in enumerate(lines) if l and (not i or l!=lines[i-1])]
    doctors = len({m[1].lower() for m in DOCTOR.finditer(text)}); size = 12000 if doctors>3 else 6000
    whole = '\n'.join(lines)
    if len(whole)<=size: return whole
    hit = lambda l: DOCTOR.search(l) or any(w in l.lower().replace('ae','e') for w in want) or re.search(r'\byears?\b|\byrs?\b|@|\+?\d[\d -]{8,}\d',l)
    keep = set(range(5))
    for i,l in enumerate(lines):
        if hit(l): keep.update(range(max(0,i-2),i+4))
    return '\n'.join(l[:600] for i,l in enumerate(lines) if i in keep)[:size]
def batches(pages,task):
    """Pages that can name a match, packed into as few model calls as possible. Pages with the specialty and several doctors come first."""
    want, rows = stems(task), []
    for url,text in pages.items():
        low = text.lower().replace('ae','e'); right = not want or any(w in low for w in want); people = len({m[1].lower() for m in DOCTOR.finditer(text)})
        if right or people: rows.append((not right,-min(people,20),url,shorter(text,want)))
    out, size = [], BATCH+1
    for _,_,url,text in sorted(rows,key=lambda r: r[:2]):
        if size+len(text)>BATCH: out.append([]); size = 0
        out[-1].append(dict(url=url,text=text)); size += len(text)
    return out[:BATCHES]
def to_check(p): return dict(ref=p['id'],kind=p['kind'],name=p['name'],specialties=p['specialties'],facility=p['places'][0]['name'],city=p['places'][0]['city'],state=p['places'][0]['state'],missing=p['missing'][:8],conflicts=[f"{c['field']}: {' or '.join(c['values'])}" for c in p['conflicts'] if c['field'] not in ('phone','email')])
def about(people):
    """One search for each person, by name."""
    return [' '.join(dict.fromkeys(v for v in (p['name'],(p['specialties'] or [''])[0],p['places'][0]['name'],p['places'][0]['city']) if v))[:300] for p in people][:5]
def again(call,people,pages,budget):
    """The second look at a few leads, from pages found by their names. Pages that name none of them are left out."""
    names = [w[:6] for p in people for w in evidence.name_words(p['name']) if len(w)>2]; rows, size = [], 0
    for url,text in pages.items():
        if not any(section(p['name'],text) if p['kind']=='doctor' else evidence.on_page('facility',p['name'],text) for p in people): continue
        part = shorter(text,{w.lower() for w in names})
        if size+len(part)>2*BATCH: break
        rows.append(dict(url=url,text=part)); size += len(part)
    if not rows: return []
    with gate: reply = ask(call,body('recheck',dict(check=[to_check(p) for p in people],pages=rows),'records',RECORDS,12000),budget,55)
    return [clean(r) for r in records(reply)]
def extract(call,task,s,skip,pages,budget):
    """Copy the matching people out of pages that were already read. No tools, so only the text costs money. Returns (records, cut_off)."""
    from concurrent.futures import ThreadPoolExecutor
    data = dict(place=task['place']['label'],kind=' or '.join(s['kinds']),specialties=task['specialties'] or ['any medical specialty'],rules=[c['text'] for c in specs.chips(s) if c['rule'] not in (None,'place','radius','existing','specialty')],skip=skip[-80:])
    def part(group):
        with gate: reply = ask(call,body('extract',dict(data,pages=group),'records',RECORDS,16000),budget,75)
        return [clean(r) for r in records(reply)], reply.get('status')=='incomplete'
    groups = batches(pages,task)
    if not groups: return [], False
    rows, cut, wrong = [], False, None
    with ThreadPoolExecutor(BATCHES) as pool:
        for f in [pool.submit(part,g) for g in groups]:
            try: r, c = f.result(); rows += r; cut = cut or c
            except Exception as e: wrong = e if wrong is None or isinstance(e,Stop) else wrong; cut = True
    # What one part found is kept when another part failed.
    if wrong and not rows: raise wrong
    return rows, cut

def read_pages(urls,cancelled,limit):
    """The app opens cited pages itself, so a phone number is checked against the real page. Returns {url: text}, [refused]."""
    from concurrent.futures import ThreadPoolExecutor, wait
    done, refused = {}, []
    def one_page(url):
        if cancelled.is_set(): return
        try: page = sources.read(url); done[url] = page['title']+'\n'+page['text']
        except sources.Refused as e: refused.append((url,str(e)))
        except Exception as e: refused.append((url,type(e).__name__))
    # A few slow sites must not hold up the whole search.
    pool = ThreadPoolExecutor(8); jobs = {pool.submit(one_page,u):u for u in urls[:limit]}; late = wait(jobs,timeout=PAGE_SECONDS)[1]
    pool.shutdown(wait=False,cancel_futures=True)
    return dict(done), list(refused)+[(jobs[f],'too slow') for f in late]
