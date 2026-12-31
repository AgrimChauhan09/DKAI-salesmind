"""What dkaitech.com says today: the pages are read once a day, for free, and every line of the slides is compared with them."""
import json, re, threading, time
from urllib.parse import urlsplit
from .. import config, leads, router
from ..discovery import sources, taxonomy
from ..discovery.evidence import plain

HOME, DAY = 'https://dkaitech.com/', 86400
BOOK = json.loads((config.CONTENT/'portfolio.json').read_text(encoding='utf8'))
STATES = dict(available='Available',rollout='Access on request',gated='Access on request',research='In research')
# Lines that go beyond what we may promise, and page furniture. They are never shown to the model.
SKIP = re.compile(r'HIPAA|\bEHR\b|FDA|millions|predict|[%“”]|ChatGPT|Med-PaLM|Aloe|Llama|LoRA|GGUF|benchmark|\bGB\b|\bMB\b|RAG|SLM Pipeline|vector|privacy|cookie|©|competitive|accura|outperform|HealthBot|careers|on-device|zero-trust|triage|\d ?yo\b|^Explore|Cloudflare|Powered by|combines advanced|secure infrastructure|screenshot',re.I)
pages, lock, state = {}, threading.Lock(), dict(at=0,job=None,all=[])   # path -> dict(text, flat, title)

path_of = lambda url: urlsplit(url).path.strip('/')
def paths():
    """Our own list, the catalogue, and every product page that the site map names."""
    try: found = [path_of(u) for u in re.findall(r'<loc>\s*(https://dkaitech\.com/[^<\s]*)',sources.get(HOME+'sitemap.xml',types=None)[2].decode('utf8','replace'))]
    except sources.Refused: found = []
    state['all'] = [p for p in dict.fromkeys(found) if re.match(r'(?:model|product|features)/[\w-]+$',p)][:40]
    return list(dict.fromkeys([*BOOK['pages'],*(path_of(p['url']) for p in leads.PRODUCTS.values()),*state['all']]))

def load():
    good = 0
    for p in paths():
        try: raw = sources.get(HOME+p+'/')[2]
        except sources.Refused as e: print('DKAI page not read:',p,e,flush=True); continue
        page = sources.parse(raw); hidden = re.search(rb'data-cfemail="([0-9a-f]{6,200})"',raw); mail = ''
        if hidden: b = bytes.fromhex(hidden[1].decode()[:len(hidden[1])//2*2]); mail = ''.join(chr(c^b[0]) for c in b[1:])
        pages[p] = dict(text=page.text[:60000],flat=plain(page.text),title=page.title.strip(),mail=mail); good += 1
    state['at'] = time.time() if good else time.time()-DAY+600   # nothing read: try again after ten minutes
    lost = gone(BOOK['deck'])+gone(BOOK['products'])+gone(BOOK['backing'])
    if lost: print('Lines without a source on dkaitech.com, left out of slides:',*lost,sep='\n  ',flush=True)

def refresh(wait=0):
    """Read the site again when a day has passed. What is not read in time comes from the checked copy."""
    with lock:
        if time.time()-state['at']>DAY and not (state['job'] and state['job'].is_alive()): state['job'] = threading.Thread(target=load,daemon=True); state['job'].start()
        job = state['job']
    if job and wait: job.join(wait)

def holds(row):
    """Is the sentence behind this line still on its page? A page that could not be read counts as unchanged."""
    page = pages.get(row.get('page')); return not page or not row.get('proof') or plain(row['proof']) in page['flat']
def gone(v):
    if isinstance(v,list): return [x for r in v for x in gone(r)]
    if not isinstance(v,dict): return []
    return ([f"{v['page']}: {v['proof']}"] if not holds(v) else [])+[x for r in v.values() for x in gone(r)]

def lines(key):
    """The useful sentences of one product page, for the model."""
    p = leads.PRODUCTS[key]; page = pages.get(path_of(p['url'])) if '/research/' not in p['url'] else None
    rows = list(dict.fromkeys(l.strip() for l in (page or dict(text=''))['text'].split('\n') if 28<len(l.strip())<400 and not SKIP.search(l) and not router.INJECTION.search(l)))
    return p['facts']+'\n'+'\n'.join(rows)[:2600]

def standing(key): return taxonomy.availability(key)['state'] if key in leads.PRODUCTS else 'available'
def new_tools():
    """Product pages that the site has and the catalogue does not know yet. They get a line of their own."""
    known, out = json.dumps(leads.CATALOG['products']), []
    for p in state['all']:
        page = pages.get(p)
        if not page or p.startswith('features/') or p+'/' in known: continue
        name = re.split(r'\s*[|–—]\s*|\s-\s',page['title'])[0].strip()
        text = next((l.strip() for l in page['text'].split('\n') if 30<len(l.strip())<=62 and not SKIP.search(l) and l.strip()!=name),'')
        if 3<len(name)<=34 and not router.INJECTION.search(name+text): out.append(dict(name=name,text=text or 'Details are on dkaitech.com.',state='rollout'))
    return out[:3]

def contact():
    """The company's own contact details, from its contact page when that was read."""
    c, page = dict(BOOK['contact']), pages.get('contact')
    if page:
        found = re.findall(r'\+\d[\d ]{8,16}\d',page['text'])   # the link gives only digits, the text is easier to read
        if found and c['phone'].replace(' ','') not in [f.replace(' ','') for f in found]: c['phone'] = max(found,key=lambda f: f.count(' '))
        if re.fullmatch(r'[\w.+-]+@dkaitech\.com',page['mail']): c['email'] = page['mail']
    return c
