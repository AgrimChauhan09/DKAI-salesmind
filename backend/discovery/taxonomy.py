"""Specialty and facility names in any spelling, and which DKAI product suits which specialty."""
import functools, json, re
from .. import config, leads

DATA = json.loads((config.CONTENT/'taxonomy.json').read_text(encoding='utf8'))
SPECIALTIES = {s['name']:dict(s,find=re.compile(r'\b(?:'+s['words']+r')\b',re.I)) for s in DATA['specialties']}
FACILITIES = {f['name']:dict(f,find=re.compile(r'\b(?:'+f['words']+r')\b',re.I)) for f in DATA['facilities']}
GROUPS = ('hospital','clinic','diagnostic')

def pick(table,text):
    """Names found in a text, in table order. A longer match hides a shorter one inside it."""
    text, taken, found = str(text or ''), [], []
    for name,row in table.items():
        for m in row['find'].finditer(text):
            if any(a<=m.start() and m.end()<=b for a,b in taken): continue
            taken.append(m.span())
            if name not in found: found.append(name)
    return found

# A bare "surgeon" or "physician" beside another specialty is only its title, as in "orthopedic surgeon".
TITLES = {'General Surgeon':r'general surg','General Physician':r'general (?:phys|prac|doc)|\bgps?\b|mbbs|physicians? (?:and|&|,|/)|(?:and|&|,|/) (?:\w+ )?physician'}
@functools.lru_cache(8192)
def specialties(text):
    found = pick(SPECIALTIES,text)
    return tuple(n for n in found if n not in TITLES or len(found)==1 or re.search(TITLES[n],text,re.I))
@functools.lru_cache(8192)
def facilities(text): return tuple(pick(FACILITIES,text))

def specialty(text):
    """One official name, or the text itself for a specialty that is not in the list yet."""
    text = ' '.join(str(text or '').split())
    if text in SPECIALTIES: return text
    found = specialties(text)
    return found[0] if found else text[:60].title()

def line(name):
    """The specialty and its wider ones: Neonatologist, then Pediatrician."""
    out = []
    while name and name not in out: out.append(name); name = SPECIALTIES.get(name,{}).get('parent')
    return out

def covers(wanted,actual):
    """Does this specialty satisfy the request? A wider request accepts a narrower doctor, not the other way round."""
    return wanted.lower() in (n.lower() for n in line(actual))

def human(names): return not any(SPECIALTIES.get(n,{}).get('not_human') for n in names)

def group(kind): return FACILITIES.get(kind,{}).get('group')

# ---------- DKAI products ----------
WORDS = [('cardio',r'cardio\w*|heart'),('diabetes',r'diabet\w*|sugar'),('asthma',r'asthma'),('arthritis',r'arthritis|rheumat\w*'),('liver',r'liver|masld|hepat\w*'),('alzheimer',r'alzheimer\w*|dementia'),
    ('ms',r'multiple sclerosis|\bms (?:module|ai|model)'),('brain',r'brain tumou?r'),('measles',r'measles'),('ultrasound',r'ultra ?sound|sonograph\w*|fetal'),('ortho',r'ortho\w*|bone'),('derm',r'derma\w*|skin'),
    ('platform',r'conversation recorder|recorder|documentation|soap|scribe|clinic management|hospital (?:workflow|management|software)|workflow|appointment\w*|follow[ -]?up management|tele ?consult\w*|patient records?|prescriptions?|health platform|platform|clinical ai|ai assistan\w*')]

def product(text):
    """The catalog key a rep means, or None. A specialty tool wins over the general platform."""
    text = str(text or '')
    if text in leads.PRODUCTS: return text
    return next((k for k,words in WORDS if k in leads.PRODUCTS and re.search(r'\b(?:'+words+r')',text,re.I)),None)

def buyers(key):
    """Specialties the catalog matches with this product, best first. The general platform suits any practice, so it gives none."""
    if key=='platform': return []
    fit = []
    for name in SPECIALTIES:
        row = leads.rule('categories',name)
        if row and row['fit'] is not None and key in row['products']: fit.append((row.get('fits',{}).get(key,row['fit']),row['products'].index(key),name))
    return [n for _,_,n in sorted(fit,key=lambda f: (-f[0],f[1]))]

def availability(key):
    """What may be promised. Research pages are not products on sale."""
    url = leads.PRODUCTS[key]['url']
    if '/research/' in url: return dict(state='research',label='Research model. Do not offer it as ready to buy. Confirm access with DKAI first.')
    if '/model/' in url: return dict(state='rollout',label='Specialty model, rollout in progress. Confirm demo and licence with DKAI.')
    return dict(state='available' if key=='platform' else 'gated',label='Main platform on the official site. Confirm India pricing with DKAI.' if key=='platform' else 'Access is limited. Confirm with DKAI.')
