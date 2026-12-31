"""Optional government datasets, kept as local files. Off unless GOV_DATASETS=1, because the ministry asks for permission before reuse.

python -m backend.discovery.datasets list                show the files that each state publishes
python -m backend.discovery.datasets import "Gujarat"    download and read one state (needs: pip install -r requirements-data.txt)
python -m backend.discovery.datasets status              show what is imported
python -m backend.discovery.datasets check               test every registered source again"""
import functools, gzip, hashlib, io, json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from urllib.parse import urljoin
from .. import config
from . import contacts, evidence, geo, prospects, sheet, sources, taxonomy

ON = os.getenv('GOV_DATASETS','').strip()=='1'
FOLDER = config.ROOT/'data'
INDEX = sources.SOURCES['mohfw-ce']['url']
MAX_FILE = 40_000_000

# ---------- the ministry's index ----------
def links(raw):
    """{state: [file or website links]} from the index page. Old links are left in the page with no text, so only links with words count."""
    out = {}
    for row in re.findall(r'<tr.*?</tr>',raw,re.S|re.I):
        cells = [' '.join(re.sub(r'<[^>]+>',' ',c).split()) for c in re.findall(r'<td.*?</td>',row,re.S|re.I)]
        state = geo.state_of(re.sub(r'\(.*?\)|&amp;',lambda m: ' and ' if m[0]=='&amp;' else ' ',cells[1])) if len(cells)>2 else None
        if not state: continue
        found = [urljoin(INDEX,h.replace('&amp;','&')) for h,words in re.findall(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>',row,re.S|re.I) if re.sub(r'<[^>]+>|\s','',words)]
        out[state] = list(dict.fromkeys(found))
    return out

# ---------- columns ----------
HEADS = dict(serial=r's(?:r|l)?\.? ?no|serial',facility=r'establishment ?name|name ?of ?clinical|facility ?name|^name$|name of (?:the )?(?:hospital|clinic|establishment)(?! ?in)',ownership=r'type ?of ?(?:establishment|medical ?/? ?insti?tu\w+)|govt|ownership',address=r'address',state=r'^state',district=r'dist',pin=r'pin',
    phone=r'phone|mobile|contact ?no',email=r'e-? ?mail',website=r'web',person=r'in-? ?charge|keeper|contact person',designation=r'designation|hospital ?in ?charge$',service=r'type ?of ?medical ?serv|specialty|service|facilities offered',type=r'establishment type|facility type',system=r'system|methed|method|ayush',beds=r'beds?',registration=r'regn|registration ?no|reference',lat=r'latitude',lon=r'longitude')
ORDER = ('serial','email','website','designation','pin','beds','lat','lon','registration','service','system','type','ownership','phone','person','state','district','address','facility')

def columns(rows):
    """{field: column}. Uses the header when it is readable, then the values, because some PDFs garble their headers."""
    found, width = {}, max(map(len,rows),default=0)
    # The header is the row with the most known titles. A second header line has no serial number and no digits.
    titles = lambda r: sum(any(re.search(w,c.lower()) for w in HEADS.values()) for c in r if c and len(c)<200 and not re.search(r'\d{5}|@',c))
    top = max(range(min(5,len(rows))),key=lambda i: titles(rows[i]),default=0)
    if not rows or titles(rows[top])<4: lines = []
    else: lines = [rows[top]]+([rows[top+1]] if top+1<len(rows) and not rows[top+1][0] and not re.search(r'\d{4}',' '.join(rows[top+1])) else [])
    head = [' '.join(' '.join(r[i] for r in lines if i<len(r)).lower().split()) for i in range(width)]
    for field in ORDER:
        for i,h in enumerate(head):
            if i in found.values() or not h: continue
            if field=='ownership' and re.search(r'medical serv|service',h): continue
            if field=='service' and re.search(r'system',h): continue
            if re.search(HEADS[field],h): found[field] = i; break
    body = rows[1:60]
    def share(i,test):
        values = [r[i] for r in body if i<len(r) and r[i]]
        return sum(bool(test(v)) for v in values)/len(values) if values else 0
    tests = dict(email=lambda v: '@' in v,pin=lambda v: bool(geo.pin(v)) and len(re.sub(r'\D','',v))==6,phone=lambda v: bool(contacts.phones(v)),ownership=lambda v: re.fullmatch(r'(?:private|government|govt\.?|public|p ?r ?i ?v ?a ?t ?e)',v.lower()),state=lambda v: geo.state_of(v))
    for field,test in tests.items():
        if field in found and share(found[field],test)>=.4: continue
        best = max((i for i in range(width) if i not in [c for f,c in found.items() if f!=field]),key=lambda i: share(i,test),default=None)
        if best is not None and share(best,test)>=.5: found[field] = best
        elif field in ('email','pin','phone') and field in found and share(found[field],test)<.1 and any(r[found[field]] for r in body if found[field]<len(r)): del found[field]
    return found

def tidy(rows):
    """Cells as one line of text. A row with no serial number continues the row above it."""
    out = []
    for r in rows:
        r = [' '.join(str(c or '').split('\n')) if i else str(c or '').strip() for i,c in enumerate(r)]
        # An email broken over two lines has no real space in it.
        r = [re.sub(r'\s+','',c) if '@' in c and len(contacts.emails(c))<2 and len(c.split())<5 else ' '.join(c.split()) for c in r]
        if out and not r[0] and any(r) and len(r)==len(out[-1]) and sum(bool(c) for c in r)<=3: out[-1] = [(a+(b if '@' in a else ' '+b)).strip() if b else a for a,b in zip(out[-1],r)]
        elif any(r): out.append(r)
    return out

def record(r,cols,state,url,page):
    """One dataset row as a plain dictionary, or None when it holds no establishment."""
    v = {f:(r[i] if i<len(r) else '') for f,i in cols.items()}
    name = prospects.known(v.get('facility'),160)
    if len(name)<3 or re.search(r'establishment|name of|estname',name.lower()) and not re.search(r'\d{6}|@',' '.join(r)): return None
    own = re.sub(r'\s','',v.get('ownership','')).lower()
    pin = re.search(r'(?<!\d)[1-9]\d{5}(?!\d)',v.get('pin','')+' '+v.get('address',''))
    district = prospects.known(v.get('district'),80)
    return dict(facility=name,address=prospects.known(v.get('address'),300),district=geo.district_of(district,state) or district,state=state,pin=pin[0] if pin and geo.pin(pin[0]) else '',phones=[p['value'] for p in contacts.phones(v.get('phone'))],emails=contacts.emails(v.get('email')),website=contacts.web(prospects.known(v.get('website'))) or '',
        person=prospects.known(v.get('person'),120),designation=prospects.known(v.get('designation'),80),service=prospects.known(v.get('service') or '',200),kind=prospects.known(v.get('type'),80),system=prospects.known(v.get('system'),60),
        ownership='government' if re.match(r'gov|public',own) else 'private' if own.startswith('priv') else '',beds=int(v['beds']) if re.fullmatch(r'[1-9]\d{0,3}',v.get('beds','')) else None,registration=prospects.known(v.get('registration'),40),lat=v.get('lat',''),lon=v.get('lon',''),url=url,page=page)

def from_rows(tables,state,url,carry=None):
    """Records from [(page number, rows)]. A later page without a header uses the columns of the page before it.

    carry keeps the columns from one part of a state's files to the next, because only part 1 has a header."""
    carry = {} if carry is None else carry
    out, cols, width = [], carry.get('cols'), carry.get('width',0)
    for page,rows in tables:
        rows = tidy(rows)
        if not rows: continue
        wide = max(map(len,rows))
        named = any(re.search(HEADS['facility'],c.lower()) for r in rows[:4] for c in r if not contacts.emails(c))
        if named or cols is None or wide!=width:
            new = columns(rows)
            # Part of a table that continues from another page and has no name column is skipped, not guessed.
            if 'facility' not in new: continue
            cols, width = new, wide; carry.update(cols=cols,width=wide)
        out += [x for r in rows if (x:=record(r,cols,state,url,page))]
    return out

def pdf_part(job):
    """Tables of some PDF pages. Runs in its own process, because large files take minutes."""
    import logging, pdfplumber
    logging.getLogger('pdfminer').setLevel(logging.ERROR)
    path, first, last = job
    out, scanned = [], 0
    with pdfplumber.open(path) as doc:
        for i in range(first,min(last,len(doc.pages))):
            page = doc.pages[i]
            found = page.extract_tables()
            if not found and len(page.extract_text() or '')<40: scanned += 1
            out += [(i+1,t) for t in found]; page.close()
    return out, scanned

def read_pdf(path,workers=None):
    """(tables, pages, pages without text). Scanned pages need OCR and are only counted here, never guessed."""
    import pdfplumber
    from concurrent.futures import ProcessPoolExecutor
    with pdfplumber.open(path) as doc: count = len(doc.pages)
    jobs = [(str(path),n,n+20) for n in range(0,count,20)]
    if len(jobs)==1: parts = [pdf_part(jobs[0])]
    else:
        with ProcessPoolExecutor(workers or max(1,min(6,(os.cpu_count() or 2)-1))) as pool: parts = list(pool.map(pdf_part,jobs))
    return [t for p,_ in parts for t in p], count, sum(s for _,s in parts)

def read_file(path,state,url,carry=None):
    """Records and a short report from a PDF, XLSX, CSV, HTML or JSON file."""
    raw = path.read_bytes() if path.stat().st_size<=MAX_FILE else b''
    if not raw: raise ValueError('The file is empty or larger than 40 MB.')
    pages = scanned = 0
    if raw[:4]==b'%PDF': tables, pages, scanned = read_pdf(path)
    elif raw.lstrip()[:1] in (b'[',b'{'):
        data = json.loads(raw); data = data if isinstance(data,list) else next((v for v in data.values() if isinstance(v,list) and v and isinstance(v[0],dict)),[])
        head = list(data[0]) if data and isinstance(data[0],dict) else []
        tables = [(1,[head]+[[str(d.get(k) or '') for k in head] for d in data if isinstance(d,dict)])]
    elif re.search(rb'<html|<table',raw[:5000],re.I): tables = list(enumerate(sources.parse(raw).tables,1))
    else: tables = [(n,rows) for n,(_,rows) in enumerate(sheet.tables(path.name,raw),1)]
    return from_rows(tables,state,url,carry), dict(pages=pages,scanned=scanned)

# ---------- local files ----------
def file_of(state): return FOLDER/(re.sub(r'\W+','-',state.lower())+'.jsonl.gz')
def bring(state):
    """Download and read all files of one state. The old copy stays until the new one is complete."""
    if not ON: raise SystemExit('Government datasets are off. Get permission from the ministry (the address is on its Copyright Policy page), then set GOV_DATASETS=1 in .env.')
    urls = [u for u in links(sources.get(INDEX,robots=False)[2].decode('utf8','replace')).get(state,[])]
    files = [u for u in urls if re.search(r'\.(?:pdf|xlsx?|csv)$',u,re.I)]
    if not files: raise SystemExit(f"{state} has no file on the index. "+('Its own website: '+urls[0] if urls else 'Nothing is published there.'))
    FOLDER.mkdir(exist_ok=True); rows, notes, carry = [], [], {}
    for n,url in enumerate(files,1):
        path = FOLDER/f"{file_of(state).name.split('.')[0]}-part{n}.tmp"
        try:
            path.write_bytes(sources.get(url,MAX_FILE,90,robots=False,types=None)[2])
            found, info = read_file(path,state,url,carry); rows += found
            notes.append(dict(url=url,rows=len(found),**info)); print(f"  part {n}: {len(found)} establishments, {info['pages']} pages"+(f", {info['scanned']} scanned pages need OCR and were not read" if info['scanned'] else ''),flush=True)
        finally: path.unlink(missing_ok=True)
    if not rows: raise SystemExit('No table could be read. The file may be a scan or only a summary.')
    head = dict(state=state,imported=date.today().isoformat(),source=INDEX,files=notes,count=len(rows),sha=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()[:16])
    done = file_of(state).with_suffix('.new'); done.write_bytes(gzip.compress('\n'.join(json.dumps(x,ensure_ascii=False) for x in [head]+rows).encode())); done.replace(file_of(state))
    load.cache_clear(); return head

@functools.lru_cache(4)
def load(state):
    """(header, rows) of an imported state, or (None, []) when it is off or not imported."""
    if not ON or not file_of(state).exists(): return None, []
    lines = [json.loads(l) for l in gzip.decompress(file_of(state).read_bytes()).decode('utf8').splitlines()]
    return lines[0], lines[1:]

def find(s,limit=150):
    """Candidates from imported files that match place and specialty. Returns (raw records, what was used)."""
    out, used = [], []
    for state in dict.fromkeys(p['state'] for p in s['places'] if p.get('state')):
        head, rows = load(state)
        if not head: continue
        hits = 0
        for r in rows:
            place = dict(address=r['address'],district=r['district'],state=state,pin=r['pin'],city='',locality='')
            if not any(geo.inside(place,z) or (z['kind']=='city' and geo.inside(place,z) is None and geo.norm(z['name']) in geo.norm(r['address']+' '+r['facility'])) for z in s['places'] if z['state']==state): continue
            words = ' '.join([r['facility'],r['designation'],r['service'],r['kind']])
            found = taxonomy.specialties(words)
            if s['specialties'] and not any(taxonomy.covers(w,f) for w in s['specialties'] for f in found): continue
            hits += 1
            if len(out)<limit: out.append(raw(r,found,s))
        used.append(dict(id='mohfw-ce',name=f'Government register, {state}',label=f"{hits} matching of {head['count']} records, imported {head['imported']}"))
    return out, used

def raw(r,found,s):
    """A dataset row in the same shape as a researched record, with its page in the file as the source."""
    role = [k for k,w in (('owner',r'owner|propri|properit'),('director',r'director|chairman|ceo'),('administrator',r'superintend|administrat|manager')) if re.search(w,r['designation'],re.I)]
    url, person = f"{r['url']}#page={r['page']}", bool(r['person']) and 'doctor' in s['kinds'] and not re.search(r'pvt|ltd|trust|samiti|society|hospital',r['person'],re.I)
    town = next((z['name'] for z in s['places'] if z['kind']=='city' and geo.norm(z['name']) in geo.norm(r['address'])),None) or geo.main_town(r['state'],r['district'])
    fields = ['name','facility','city','phone','email','role','ownership','beds','website','specialty','registration']
    return dict(kind='doctor' if person else 'facility',name=r['person'] if person else r['facility'],specialties=list(found),qualifications=[],designation=r['designation'],experience_years=None,registration='',
        facility=dict(name=r['facility'],type=r['kind'] or r['service'] or r['facility'],ownership=r['ownership'],owner_name=r['person'] if 'owner' in role else '',roles=role if person else [],address=r['address'],city=town,district=r['district'],state=r['state'],pin=r['pin'],beds=r['beds'],lat=r['lat'],lon=r['lon'],website=r['website'],registration=r['registration'],services=[r['service']] if r['service'] else []),
        contacts=[dict(type='phone',value=v,belongs_to='clinic',source=url) for v in r['phones']]+[dict(type='email',value=v,belongs_to='clinic',source=url) for v in r['emails']],evidence=[dict(field=f,url=url,quote='') for f in fields],_dataset=True)

def checker(record):
    """Every value comes from the same row of an official file, so it counts as officially published."""
    url = record['evidence'][0]['url']
    # A specialty guessed from the clinic's name is a hint, not a fact.
    return lambda field,value,claims: [evidence.item(field,value,url,field!='specialty','government')]

# ---------- command line ----------
def check():
    """Test every registered source. Prints a table and changes nothing."""
    def one(s):
        t = time.monotonic()
        try: sources.get(s['url'],timeout=15,robots=False,types=None); return s,'reachable',time.monotonic()-t
        except sources.Refused as e: return s,str(e),time.monotonic()-t
    with ThreadPoolExecutor(10) as pool:
        for s,result,took in pool.map(one,sources.SOURCES.values()): print(f"{s['id']:20} {s['method']:8} {result:45} {took:4.1f}s  {s['url']}")

def main(args):
    todo = args[0] if args else ''
    if todo=='list':
        for state,urls in links(sources.get(INDEX,robots=False)[2].decode('utf8','replace')).items(): print(state,*(urls or ['nothing published']),sep='\n   ')
    elif todo=='import' and len(args)>1:
        state = geo.state_of(' '.join(args[1:]))
        if not state: raise SystemExit('Unknown state or UT.')
        print('Reading',state); head = bring(state); print(f"{head['count']} establishments saved in {file_of(state)}")
    elif todo=='status':
        print('Government datasets are',('on' if ON else 'off')+'.')
        for state in geo.ALL_STATES:
            if file_of(state).exists(): h = json.loads(gzip.decompress(file_of(state).read_bytes()).split(b'\n',1)[0]); print(f"{state}: {h['count']} establishments, imported {h['imported']}")
    elif todo=='check': check()
    else: print(__doc__)

if __name__=='__main__': main(sys.argv[1:])
