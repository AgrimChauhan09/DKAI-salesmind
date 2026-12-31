"""Published emails of leads. Directories rarely show one, so the app looks on the website and contact page of the clinic or hospital.

An address is used only when it is printed on a page. It is never built from a name, and hidden or protected addresses are left alone."""
import re
from concurrent.futures import ThreadPoolExecutor, wait
from urllib.parse import urljoin, urlsplit
from . import contacts, evidence, geo, prospects, research, sources, taxonomy

MOST, SEARCHES, SECONDS = 20, 2, 12   # leads for one list, paid searches ($0.005 each, five clinics in one), and seconds for one round of reading
ROLE = re.compile(r'^(?:info|contact(?:us)?|care|help(?:desk)?|support|appointments?|enquir(?:y|ies)|inquir(?:y|ies)|reception|hospital|clinic|mail|hello|connect|office|admin|customercare)')
# Departments that have nothing to do with a sales contact.
OTHER = re.compile(r'career|jobs?\b|recruit|resume|^hr\b|tender|purchase|vendor|press|media|market|invest|complian|grievance|privacy|legal|workshop|dean|international|webmaster|design|develop|account|billing|donat|student|admission|complain|secretar|academ|research|feedback')
# Words in so many names that they do not point to one clinic.
PLAIN = set('hospital hospitals clinic clinics centre center care health healthcare medical multi speciality specialty multispeciality multispecialty super superspeciality nursing home institute foundation trust private limited city women children heart brain spine neuro dental skin bone joint cancer kidney diabetes surgical general india research advanced modern life global national doctor doctors family'.split())
PAGES = re.compile(r'contact|reach-?us|get-in-touch',re.I)

def words(name): return [w for w in re.findall(r'[a-z]+',geo.norm(name)) if len(w)>3 and w not in PLAIN]
def facility(p): return p['places'][0]['name'] or ''
def has_mail(p): return any(c['type']=='email' and c['owner']!='conflicting' for c in p['contacts'])
def own(url,p):
    """Is this the website of the clinic or of the doctor? The site name must carry a telling part of one of the two names."""
    if sources.kind_of(url) in ('directory','government','association','accreditation','profile'): return False
    site = re.sub(r'[^a-z]','',contacts.domain(url).split('.')[0]); whole = re.sub(r'[^a-z]','',geo.norm(facility(p)))
    person = [w for w in evidence.name_words(p['name']) if len(w)>3] if p['kind']=='doctor' else []
    return any(w in site for w in words(facility(p))) or (len(site)>8 and (site in whole or whole[:14] in site and len(whole)>8)) or (len(person)>1 and all(w in site for w in person)) or bool(person and site.startswith(('dr','doctor')) and person[-1] in site)

def rank(value,p,site):
    """How well an address on the clinic's own site fits this lead. Lower is better, None means it does not belong here."""
    local, _, host = value.partition('@'); name = re.sub(r'[^a-z]','',local); words_here = words(facility(p)); own_host = contacts.domain('https://'+host)
    if OTHER.search(local): return None
    ours = own_host==site or any(w in own_host for w in words_here); free = host in contacts.PUBLIC_MAIL
    # The address of the web agency at the bottom of the page.
    if not ours and not free: return None
    if p['kind']=='doctor' and any(len(w)>3 and w in name for w in evidence.name_words(p['name'])): return 0
    if m:=ROLE.match(local):
        rest = re.sub(r'[^a-z]','',local[m.end():]); city = re.sub(r'[^a-z]','',geo.norm(p['places'][0]['city'] or ''))
        if not rest or any(w in rest for w in words_here): return 2
        # infovad@ is the branch in Vadodara. infoahd@ is another branch.
        return 1 if city and (city.startswith(rest[:3]) or rest.startswith(city[:4])) else None
    if any(w in name for w in words_here) or name==''.join(w[0] for w in re.findall(r'[a-z]+',geo.norm(facility(p)))): return 2
    return None

def add(p,value,url,direct=False):
    big = any(taxonomy.group(x['type'])=='hospital' for x in p['places']) or 'hospital' in facility(p).lower()
    p['contacts'].append(dict(type='email',value=value,show=value,line=None,owner='direct' if direct else 'hospital' if big else 'clinic',items=[evidence.item('email',value,url,True)],site=True))
def from_site(p,url,text):
    """The best address on the clinic's own page, or None."""
    site = contacts.domain(url); good = sorted((r,i,v) for i,v in enumerate(contacts.emails(text)) if (r:=rank(v,p,site)) is not None)
    return (good[0][2],good[0][0]==0) if good else None
def beside(p,text):
    """An address on any other page counts only in the part about this doctor, and only when it carries the doctor's name."""
    if p['kind']!='doctor': return None
    return next((v for v in contacts.emails(research.section(p['name'],text)) if any(len(w)>3 and w in v.partition('@')[0] for w in evidence.name_words(p['name'])) and not OTHER.search(v.partition('@')[0])),None)
def about(p,text):
    """A page from a new search must name the clinic or doctor and the city, because clinics in two cities can share a name."""
    x = p['places'][0]; named = (x['name'] and evidence.on_page('facility',x['name'],text)) or evidence.on_page('name',p['name'],text)
    return bool(named and (not x['city'] or evidence.on_page('city',x['city'],text)))

def open_sites(urls,cancelled):
    """Read a few public pages at the same time: {url: page}. Pages that a site closes to programs are skipped."""
    done = {}
    def one(url):
        if cancelled.is_set(): return
        try: done[url] = sources.read(url)
        except Exception: pass   # a closed, slow or broken site only means that no email was found there
    pool = ThreadPoolExecutor(8); wait([pool.submit(one,u) for u in urls],timeout=SECONDS); pool.shutdown(wait=False,cancel_futures=True); return dict(done)

def find(job,people):
    """Add a published email to leads that have none. Returns how many got one."""
    s = job.s; todo = [p for p in people if not has_mail(p) and not p.get('mail_tried')][:MOST]
    if not todo or job.cancelled.is_set(): return 0
    job.say(f"Looking for published emails of {len(todo)} lead{'s' if len(todo)>1 else ''}"); got = {}; sites = {}
    def take(p,url,text,ours):
        if p['id'] in got: return
        hit = from_site(p,url,text) if ours else None
        if not hit and (v:=beside(p,text)): hit = (v,True)
        if hit: got[p['id']] = (hit[0],url,hit[1])
    for p in todo:
        for u in [p['places'][0].get('website')]+[c['value'] for c in p['contacts'] if c['type']=='website']+prospects.urls(p):
            if u and own(u,p): sites.setdefault(p['id'],u); break
    # One search finds the websites of five clinics. Doctors in the same hospital share one question.
    asks = {}
    for p in todo:
        if p['id'] not in sites: x = p['places'][0]; asks.setdefault(' '.join(v for v in (x['name'] or p['name']+' '+(p['specialties'] or [''])[0]+' clinic',x['city'],'official website contact email') if v),[]).append(p)
    names = list(asks)
    for i in range(0,min(len(names),5*SEARCHES),5):
        if job.cancelled.is_set() or job.budget.used>=job.budget.calls_left: break
        try: found = research.web(job.call,[n[:300] for n in names[i:i+5]],job.budget)
        except research.Stop: break
        except Exception as e: print('Email search failed:',type(e).__name__,flush=True); break
        for p in [p for n in names[i:i+5] for p in asks[n]]:
            for u,text in found.items():
                if not about(p,text): continue
                ours = own(u,p); take(p,u,text,ours)
                if ours: sites.setdefault(p['id'],u)
    # First the page that was found and the front page, then the contact page they link to.
    left = lambda: [p for p in todo if p['id'] in sites and p['id'] not in got]; seen = {}
    front = lambda u: '{0.scheme}://{0.netloc}/'.format(urlsplit(u))
    for step in (0,1):
        want = {}
        for p in left():
            u = sites[p['id']]
            if not step: want[p['id']] = [front(u)]
            else: want[p['id']] = list(dict.fromkeys(l for l in (urljoin(page['url'],h).split('#')[0] for page in [seen.get(front(u))] if page for h in page['links'] if PAGES.search(h)) if contacts.domain(l)==contacts.domain(u) and contacts.web(l)))[:2]
        new = list(dict.fromkeys(u for us in want.values() for u in us if u not in seen))
        if not new or job.cancelled.is_set(): break
        seen.update(open_sites(new,job.cancelled))
        for p in left():
            for u in want.get(p['id'],[]):
                if u in seen: take(p,seen[u]['url'],seen[u]['title']+'\n'+seen[u]['text'],contacts.domain(seen[u]['url'])==contacts.domain(sites[p['id']]))
    with s.lock:
        if job.cancelled.is_set(): return 0
        for p in todo:
            p = s.person(p['id'])
            if not p: continue
            p['mail_tried'] = True
            if p['id'] in got and not has_mail(p): add(p,*got[p['id']])
        prospects.share(s.people); s.refresh()
    job.say(f"Found a published email for {len(got)} of {len(todo)}"); return len(got)
