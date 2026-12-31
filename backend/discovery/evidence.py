"""Which source says what. Each important fact keeps its own sources, and the app checks the page text itself."""
import re
from datetime import datetime, timezone
from . import contacts, geo, sources, taxonomy

STATUS = dict(official='Officially published',corroborated='Independently corroborated',sales='Sales team provided',single='Single source',probable='Cited, not confirmed by the app',
              conflict='Conflicting information',inferred='Inferred business opportunity',unknown='Unknown')
CONFIDENCE = dict(official='high',corroborated='high',sales='medium',single='medium',probable='low',conflict='low',inferred='low',unknown='low')
now = lambda: datetime.now(timezone.utc).isoformat(timespec='seconds')

def item(field,value,url,checked,source_type=None):
    """One source for one fact. checked means the app found the value in that page's own text."""
    return dict(field=field,value=value,source_url=url,source_type=source_type or sources.kind_of(url),checked=bool(checked),retrieved_at=now())

def plain(text): return ' '.join(re.sub(r'[^\w@.+]',' ',str(text or '').lower()).split())

def on_page(field,value,text,quote=''):
    """Is this value really in the page text? Rules differ by field, because a name or a number is easy to misread."""
    if not text or value in (None,'',[]): return False
    if field=='phone': return value in {p['value'] for p in contacts.phones(text)} or digits_in(value,text)
    if field=='email': return value in contacts.emails(text)
    low = plain(text)
    if field=='experience':
        n = f'{float(value):g}'
        return bool(re.search(rf'(?<![\d.]){re.escape(n)}\s*\+?\s*(?:years?|yrs?)|experience\W{{0,20}}{re.escape(n)}(?![\d.])',low))
    if field=='beds':
        n = f'{float(value):g}'
        return bool(re.search(rf'(?<!\d){n}\s*\+?\s*(?:\w+ )?bed|beds?\W{{0,12}}{n}(?!\d)',low))
    if field in ('name','facility'):
        words = [w for w in name_words(value) if len(w)>2]
        return bool(words) and all(re.search(r'\b'+re.escape(w),low) for w in words)
    if field=='specialty': return value in taxonomy.specialties(text) or any(taxonomy.covers(value,s) for s in taxonomy.specialties(text))
    if field=='role':
        from .spec import ROLE_WORDS
        return bool(re.search(r'\b(?:'+ROLE_WORDS.get(value,re.escape(str(value)))+r')',low))
    if field=='city':
        names = {geo.norm(value)}|{k for k,v in geo.CITY_NAMES.items() if geo.norm(v)==geo.norm(value)}
        return any(re.search(r'\b'+re.escape(n)+r'\b',low) for n in names)
    want = plain(quote) or plain(value)
    if len(want)>3 and want in low: return True
    words = [w for w in plain(value).split() if len(w)>2]
    return bool(words) and all(w in low for w in words)

def digits_in(value,text):
    """The same ten digits in the page, however they are spaced, and not as part of a longer number."""
    tail = value[-10:]
    return bool(re.search(r'(?<!\d)(?:\+?91[\s-]*|0)?'+r'[\s().-]{0,3}'.join(tail)+r'(?!\d)',text))

def name_words(name):
    """The parts of a person's or place's name that identify it."""
    return [w for w in re.sub(r'[^\w\s]',' ',str(name or '').lower()).split() if w not in ('dr','doctor','prof','professor','mr','mrs','ms','smt','shri','md','ms','mbbs','dnb','the','col','brig','retd')]

def status(items,own_site=None):
    """The evidence label for one value, from its own sources. Pages copied inside one site count once."""
    good = [i for i in items if i['checked']]
    if any(i['source_type']=='sales' for i in items) and not good: return 'sales'
    if not good: return 'probable' if items else 'unknown'
    own = contacts.domain(own_site) if own_site else None
    if any(i['source_type'] in ('government','association','hospital','accreditation') or (own and contacts.domain(i['source_url'])==own) for i in good): return 'official'
    sites = {contacts.domain(i['source_url']) for i in good}
    # Directories copy from each other, so two directories are not independent.
    independent = {d for d in sites if sources.kind_of('https://'+d)!='directory'}
    if len(sites)>1 and independent: return 'corroborated'
    return 'single'

def fact(field,value,items,own_site=None,conflict=None):
    """The record kept for one field, as shown in the profile and the export."""
    kind = 'conflict' if conflict else status(items,own_site)
    first = next((i for i in items if i['checked']),items[0] if items else {})
    return dict(field=field,value=value,status=kind,label=STATUS[kind],confidence=CONFIDENCE[kind],conflict=bool(conflict),others=conflict or [],
                source_type=first.get('source_type'),source_url=first.get('source_url'),retrieved_at=first.get('retrieved_at'),
                sources=list(dict.fromkeys(i['source_url'] for i in items if i.get('source_url')))[:6])
