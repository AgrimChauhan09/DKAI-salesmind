"""Opening public pages for Doctor Radar: normal pages, PDF files such as a faculty CV, and the map position a hospital publishes."""
import re, threading
from concurrent.futures import ThreadPoolExecutor, wait
from urllib.parse import unquote, urljoin, urlsplit
from . import setup
from ..discovery import geo, jobs, sources

seen = jobs.Cache(300,setup.CACHE_MINUTES*60)
pdf_lock = threading.Lock()   # the PDF library cannot work on two files at once
PDF_PAGES = 25
POINT = (re.compile(r'!3d(-?\d{1,2}\.\d{3,})!4d(-?\d{1,3}\.\d{3,})'),re.compile(r'[?&](?:q|query|ll|destination)=(-?\d{1,2}\.\d{3,}),\s*(-?\d{1,3}\.\d{3,})'),re.compile(r'/@(-?\d{1,2}\.\d{4,}),(-?\d{1,3}\.\d{4,})'))
SWAPPED = re.compile(r'!2d(-?\d{1,3}\.\d{3,})!3d(-?\d{1,2}\.\d{3,})')   # the "embed" form of a Google map
NAMED = re.compile(r'/maps/place/([^/@]+)/|!2s([^!]{4,120})!')

def pdf_text(raw):
    """The text of the first pages. A file that the library cannot read counts as refused."""
    try:
        import pypdfium2
        with pdf_lock:
            doc = pypdfium2.PdfDocument(raw)
            try: return '\n'.join(doc[i].get_textpage().get_text_range() for i in range(min(len(doc),PDF_PAGES)))[:200000]
            finally: doc.close()
    except Exception as e: raise sources.Refused('the PDF could not be read: '+type(e).__name__) from None

def spots(frames,anchors):
    """Positions in the map links of a page: [(name in the link, lat, lon)]."""
    out = []
    for url in dict.fromkeys([*frames,*(h for h,_ in anchors)]):
        if not re.search(r'(?:google\.[a-z.]+|goo\.gl|openstreetmap\.org)/',url): continue
        url = unquote(url).replace('&amp;','&'); at = next(((float(m[1]),float(m[2])) for p in POINT if (m:=p.search(url))),None) or ((float(m[2]),float(m[1])) if (m:=SWAPPED.search(url)) else None)
        name = NAMED.search(url)
        if at and 6<=at[0]<=37.6 and 68<=at[1]<=97.5: out.append((' '.join((name[1] or name[2]).replace('+',' ').split()) if name else '',*at))
    return out

def read(url):
    """One page as {url, title, text, anchors, points}. Kept for a while, so the same page is opened once. Raises Refused."""
    old = seen.get(url)
    if old: return old
    if urlsplit(url).path.lower().endswith('.pdf'):
        final, kind, raw = sources.get(url,types=('application/pdf','application/octet-stream'))
        out = dict(url=final,title='',text=pdf_text(raw),anchors=[],points=[])
    else:
        d = sources.read(url); points = spots(d.get('frames') or [],d.get('anchors') or [])
        points += [(i['name'],i['lat'],i['lon']) for i in d['items'] if i['kind']=='facility' and i['lat'] is not None and i['lon'] is not None]
        out = dict(url=d['url'],title=d['title'],text=d['text'],anchors=[(urljoin(d['url'],h),t) for h,t in (d.get('anchors') or [])[:1500]],points=points)
    seen.put(url,out); return out

def read_all(urls,cancelled,seconds=15,at_once=8):
    """Several pages side by side: {url: page}, [(url, reason)]. A slow site does not hold up the rest."""
    done, refused = {}, []
    def one(u):
        if cancelled.is_set(): return
        try: done[u] = read(u)
        except sources.Refused as e: refused.append((u,str(e)))
        except Exception as e: refused.append((u,type(e).__name__))
    urls = list(dict.fromkeys(urls))
    if not urls: return {}, []
    pool = ThreadPoolExecutor(at_once); work = {pool.submit(one,u):u for u in urls}; late = wait(work,timeout=seconds)[1]; pool.shutdown(wait=False,cancel_futures=True)
    return dict(done), list(refused)+[(work[f],'too slow') for f in late]

PROFILE = re.compile(r'(?:^|[/_-])(?:dr|doctor|prof)[._-]?[a-z]',re.I)
def follow(page,words,most=5):
    """Links of a list page that lead to the wanted departments. Only the same site, and only one step."""
    host, out = urlsplit(page['url']).hostname, []
    for h,label in page['anchors']:
        u = h.split('#')[0]
        if urlsplit(u).hostname!=host or u.rstrip('/')==page['url'].rstrip('/') or u in out or re.search(r'\.(?:jpe?g|png|webp|docx?|xlsx?|zip)$',u,re.I) or PROFILE.search(urlsplit(u).path.rsplit('/',1)[-1]): continue
        if re.search(words,urlsplit(u).path+' '+label,re.I): out.append(u)
    return out[:most]
def own_page(page,name,same):
    """The profile page of one doctor that a list page links to, if there is one."""
    host = urlsplit(page['url']).hostname; words = [w for w in geo.norm(name).split() if len(w)>2 and w not in ('dr','prof','doctor')]
    return [h for h,label in page['anchors'] if urlsplit(h).hostname==host and words and (same(name,label) or all(w in geo.norm(re.sub(r'[-_/]',' ',urlsplit(h).path)) for w in words))][:2]
