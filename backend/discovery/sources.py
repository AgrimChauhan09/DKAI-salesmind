"""The source list, and safe reading of public pages. Web content is only ever treated as data."""
import functools, gzip, html, http.client, ipaddress, json, re, ssl, threading, time, urllib.robotparser, zlib
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from .. import config
from . import contacts

REGISTRY = json.loads((config.CONTENT/'sources.json').read_text(encoding='utf8'))
SOURCES = {s['id']:s for s in REGISTRY['sources']}
AGENT = 'Mozilla/5.0 (compatible; ProfessionalDirectoryCheck/1.0)'
MAX_PAGE = 3_000_000

@functools.lru_cache(1)
def domains():
    table = {contacts.domain('https://'+d):kind for kind,names in REGISTRY['domains'].items() for d in names}
    for s in SOURCES.values(): table.setdefault(contacts.domain(s['url']),s['category'])
    return table

def kind_of(url):
    """government, association, accreditation, hospital, directory, profile or website."""
    site = contacts.domain(url)
    host = (urlsplit(str(url)).hostname or '').lower() if '//' in str(url) else ''
    if re.search(r'(?:^|\.)(?:gov|nic)\.in$',host): return 'government'
    return domains().get(site,'website')

def for_state(state):
    """Every registered source that covers a state or UT, national ones included."""
    return [s for s in SOURCES.values() if s['coverage']=='India' or state in s['coverage']]

# ---------- safe reading ----------
class Refused(Exception):
    """The page must not or cannot be read. The text says why."""

def public(address):
    ip = ipaddress.ip_address(address)
    ip = getattr(ip,'ipv4_mapped',None) or ip
    return ip.is_global and not ip.is_multicast

def connect(parts,timeout):
    """Open a connection and check the address that was really reached, so a changing DNS answer cannot lead inside our network."""
    kind = http.client.HTTPSConnection if parts.scheme=='https' else http.client.HTTPConnection
    con = kind(parts.hostname,timeout=timeout,**(dict(context=ssl.create_default_context()) if parts.scheme=='https' else {}))
    con.connect()
    if not public(con.sock.getpeername()[0]): con.close(); raise Refused('address inside a private network')
    return con

last_visit, visit_lock, site_locks = {}, threading.Lock(), {}
def polite(host,gap=1.0):
    """One request at a time per site, at least a second apart."""
    with visit_lock: lock = site_locks.setdefault(host,threading.Lock())
    return lock, max(0,last_visit.get(host,0)+gap-time.monotonic())

def get(url,limit=MAX_PAGE,timeout=12,hops=3,types=('text/html','application/json','application/ld+json','text/plain','application/xhtml'),robots=True):
    """Read one public page: (final url, type, bytes). Follows a few redirects and checks each one again."""
    for _ in range(hops+1):
        if not contacts.web(url): raise Refused('not a public web address')
        parts = urlsplit(url)
        if robots and not allowed(url): raise Refused('the site asks programs not to read this page')
        lock, wait = polite(parts.hostname)
        with lock:
            time.sleep(wait); last_visit[parts.hostname] = time.monotonic()
            try:
                con = connect(parts,timeout)
                try:
                    con.request('GET',(parts.path or '/')+('?'+parts.query if parts.query else ''),headers={'User-Agent':AGENT,'Accept':'text/html,application/json;q=0.9,*/*;q=0.5','Accept-Encoding':'gzip, deflate'})
                    r = con.getresponse()
                    if r.status in (301,302,303,307,308) and r.getheader('Location'): url = urljoin(url,r.getheader('Location')); continue
                    if r.status!=200: raise Refused(f'the site answered {r.status}')
                    kind = (r.getheader('Content-Type') or '').split(';')[0].strip().lower()
                    if types and kind and not kind.startswith(types): raise Refused(f'unexpected file type {kind[:40]}')
                    if (r.getheader('Content-Length') or '0').isdigit() and int(r.getheader('Content-Length') or 0)>limit: raise Refused('the file is too large')
                    raw = r.read(limit+1)
                    if len(raw)>limit: raise Refused('the file is too large')
                    return url, kind, unpack(raw,r.getheader('Content-Encoding') or '',limit)
                finally: con.close()
            except (OSError,http.client.HTTPException) as e: raise Refused('could not connect: '+type(e).__name__) from None
    raise Refused('too many redirects')

def unpack(raw,how,limit):
    """Undo compression with a size cap, so a small file cannot fill the memory."""
    if how not in ('gzip','deflate'): return raw
    for bits in ((31,) if how=='gzip' else (15,-15)):
        try:
            d = zlib.decompressobj(bits); out = d.decompress(raw,limit+1)
            if len(out)>limit: raise Refused('the file is too large')
            return out
        except zlib.error: continue
    raise Refused('damaged file')

@functools.lru_cache(512)
def rules(root,hour):
    parser = urllib.robotparser.RobotFileParser()
    try: _,_,raw = get(root+'/robots.txt',200_000,8,robots=False,types=None)
    except Refused as e:
        # No robots file means no rules. A site that blocks even this file is left alone.
        parser.allow_all = 'answered 404' in str(e) or 'answered 410' in str(e); parser.disallow_all = not parser.allow_all; return parser
    parser.parse(raw.decode('utf8','replace').splitlines()); return parser
def allowed(url):
    p = urlsplit(url)
    return rules(f'{p.scheme}://{p.netloc}',int(time.time()//3600)).can_fetch(AGENT,url)

# ---------- HTML ----------
class Page(HTMLParser):
    """Text, tables, links and structured data of a page. Tolerates broken markup and never runs anything."""
    SKIP, BLOCK = {'script','style','noscript','template','svg'}, {'p','div','li','br','tr','h1','h2','h3','h4','h5','section','article','td','th','dt','dd','address','table'}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.links, self.data, self.tables, self.title = [], [], [], [], ''
        self.anchors, self.frames, self.label = [], [], None   # (address, link text), and embedded pages such as a map
        self.skip, self.script, self.cell, self.rows, self.where = 0, None, None, [], ''
    def handle_starttag(self,tag,attrs):
        a = dict(attrs)
        if tag=='script': self.script = [] if 'ld+json' in (a.get('type') or '') else None
        if tag in self.SKIP: self.skip += 1; return
        if tag in self.BLOCK: self.out.append('\n')
        if tag=='title': self.where = 'title'
        if tag=='iframe' and (a.get('src') or a.get('data-src')): self.frames.append(a.get('src') or a['data-src'])
        if tag=='a' and a.get('href'):
            self.links.append(a['href']); self.label = []; self.anchors.append((a['href'],self.label))
            # A tel: or mailto: link is a contact the site publishes on purpose.
            if a['href'].lower().startswith(('tel:','mailto:')): self.out.append(' '+html.unescape(a['href'].split(':',1)[1]).split('?')[0]+' ')
        if tag=='table': self.rows = []
        if tag=='tr': self.close_cell(); self.rows.append([])
        if tag in ('td','th'):
            self.close_cell()
            if not self.rows: self.rows.append([])
            self.cell = []
    def handle_endtag(self,tag):
        if tag=='script' and self.script is not None:
            try: self.data += flatten(json.loads(''.join(self.script)))
            except ValueError: pass
            self.script = None
        if tag in self.SKIP: self.skip = max(0,self.skip-1); return
        if tag=='title': self.where = ''
        if tag=='a': self.label = None
        if tag in ('td','th','tr'): self.close_cell()
        if tag=='table': self.end_table()
        if tag in self.BLOCK: self.out.append('\n')
    def close_cell(self):
        if self.cell is not None and self.rows: self.rows[-1].append(' '.join(''.join(self.cell).split()))
        self.cell = None
    def end_table(self):
        rows = [r for r in self.rows if any(r)]
        if rows: self.tables.append(rows)
        self.rows = []
    def handle_data(self,text):
        if self.script is not None: self.script.append(text)
        if self.skip: return
        if self.where=='title': self.title += text
        if self.cell is not None: self.cell.append(text)
        if self.label is not None: self.label.append(text)
        self.out.append(text)
    @property
    def text(self): return re.sub(r'\s*\n\s*','\n',re.sub(r'[ \t\xa0]+',' ',''.join(self.out))).strip()

def flatten(value):
    """Every typed object inside JSON-LD, however it is nested."""
    if isinstance(value,list): return [x for v in value[:200] for x in flatten(v)]
    if not isinstance(value,dict): return []
    return ([value] if '@type' in value else [])+[x for v in value.values() if isinstance(v,(dict,list)) for x in flatten(v)]

def parse(raw):
    page = Page(); page.feed(raw.decode('utf8','replace') if isinstance(raw,bytes) else raw)
    page.close(); page.close_cell(); page.end_table(); return page

MEDICAL = {'Physician','Dentist','Hospital','MedicalClinic','MedicalBusiness','MedicalOrganization','DiagnosticLab','IndividualPhysician','PhysiciansOffice'}
def structured(page):
    """Doctors and facilities a site describes in schema.org data."""
    out = []
    first = lambda v: first(v[0]) if isinstance(v,list) and v else v.get('name') if isinstance(v,dict) else v
    for d in page.data:
        kinds = set(d['@type'] if isinstance(d['@type'],list) else [d['@type']])
        if not kinds&MEDICAL and not ('Person' in kinds and re.search(r'doctor|physician|surgeon|consultant|\w+ologist',str(d.get('jobTitle')),re.I)): continue
        a = d.get('address') if isinstance(d.get('address'),dict) else {}
        g = d.get('geo') if isinstance(d.get('geo'),dict) else {}
        point = lambda k: float(g[k]) if re.fullmatch(r'-?\d+(?:\.\d+)?',str(g.get(k,''))) else None
        out.append(dict(kind='doctor' if kinds&{'Physician','Dentist','Person','IndividualPhysician'} else 'facility',name=str(first(d.get('name')) or '')[:160],specialty=str(first(d.get('medicalSpecialty')) or d.get('jobTitle') or '')[:120],
            phone=str(first(d.get('telephone')) or ''),email=str(first(d.get('email')) or ''),address=str(a.get('streetAddress') or (d.get('address') if isinstance(d.get('address'),str) else '') or '')[:300],
            city=str(a.get('addressLocality') or ''),state=str(a.get('addressRegion') or ''),pin=str(a.get('postalCode') or ''),lat=point('latitude'),lon=point('longitude'),website=contacts.web(first(d.get('url')) or '')))
    return [o for o in out if o['name']]

def read(url):
    """The text of a public page, ready for checking values. Raises Refused."""
    final, kind, raw = get(url)
    if 'json' in kind: return dict(url=final,title='',text=raw.decode('utf8','replace')[:400000],items=[],tables=[],links=[])
    page = parse(raw)
    items = structured(page)
    extra = '\n'.join(' '.join(str(v) for v in i.values() if v) for i in items)
    return dict(url=final,title=page.title.strip()[:200],text=(page.text+'\n'+extra)[:400000],items=items,tables=page.tables,links=page.links,anchors=[(h,' '.join(''.join(l).split())) for h,l in page.anchors],frames=page.frames)
