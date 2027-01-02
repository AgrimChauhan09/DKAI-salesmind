"""The settings of Doctor Radar from content/radar.json, checked once at the start."""
import json, os, re
from .. import config, leads
from ..discovery import research, taxonomy

DATA = json.loads((config.CONTENT/'radar.json').read_text(encoding='utf8'))
SYSTEM = (config.CONTENT/'radar_system_prompt.txt').read_text(encoding='utf8').strip()
EXTRACT = (config.CONTENT/'radar_extract_prompt.txt').read_text(encoding='utf8').strip()
PLAN = (config.CONTENT/'radar_plan_prompt.txt').read_text(encoding='utf8').strip()
RECOVER = (config.CONTENT/'radar_recover_prompt.txt').read_text(encoding='utf8').strip()
JUDGE = (config.CONTENT/'radar_judge_prompt.txt').read_text(encoding='utf8').strip()
CANCER = dict(person='oncologist',field='oncology',clinics='cancer|oncolog|breast',base=[],cancer=True,facts='',note='',product='',listed=False,people='clinical',needs=[])
def area(t):
    """A cancer area from radar.json."""
    return dict(CANCER|t,specialties={**({n:t['others'] for n in taxonomy.SPECIALTIES if taxonomy.human([n])} if t.get('others') else {}),**t['specialties']})
def official(key,t):
    """A product from the catalog as an area. The catalog says which specialties it suits. The general platform suits any practice."""
    p = leads.PRODUCTS[key]; fit = {}
    for n in taxonomy.buyers(key): r = leads.rule('categories',n); fit[n] = r.get('fits',{}).get(key,r['fit'])
    if t.get('others'): fit = {n:t['others'] for n in taxonomy.SPECIALTIES if taxonomy.human([n])}
    return dict(dict(focus=None,cancer=False,people='clinical',needs=[])|t,key=key,name=t['domain'],product=p['name'],listed=True,note=taxonomy.availability(key)['label'],facts=p['facts'],url=p['url'],specialties={**fit,**t.get('specialties',{})})
TARGETS = {t['key']:dict(t,find=re.compile(r'\b(?:'+t['words']+r')\b',re.I)) for t in [*(area(t) for t in DATA['targets']),*(official(k,DATA['products'][k]) for k in leads.PRODUCTS if k in DATA['products'])]}
AREAS = [k for k in TARGETS if k not in ('brain','oncology','ai')]; AREAS = ['brain',*[k for k in AREAS if TARGETS[k]['cancer']],'oncology','ai',*[k for k in AREAS if not TARGETS[k]['cancer']]]   # the narrow ones first
MEDICAL_FOCUS = DATA['medical_focus']
FOCUS = {k:re.compile(w,re.I) for k,w in DATA['focus'].items()}
SIGNALS = {k:re.compile(r'(?:'+w+r')',re.I) for k,w in DATA['signals'].items()}
AI = re.compile(DATA['ai_words'],re.I)
CHAINS = re.compile(r'\b(?:'+DATA['chains']+r')\b',re.I)
PLACES = [dict(d,find=re.compile(d['same'],re.I)) for d in DATA['directories']]
WEIGHTS, LABELS, LEVELS, BANDS = DATA['weights'], DATA['labels'], DATA['levels'], DATA['bands']
for name,w in WEIGHTS.items():
    if sum(w.values())!=100 or set(w)!=set(LABELS[name]): raise ValueError(f'radar.json: the {name} weights must add up to 100 and each needs a label.')

MAX_CALLS = research.setting('RADAR_MAX_CALLS',60,2,200)
MAX_COST = research.setting('RADAR_MAX_COST',.5,.01,20.0)
MAX_SECONDS = research.setting('RADAR_MAX_SECONDS',150,20,900)
RESULTS = research.setting('RADAR_RESULTS',DATA['results'],1,100)
# The wider research with the Agent API: rounds for one doctor, steps and seconds in one round, and US dollars for one doctor. 0 rounds switches it off.
RECOVER_ROUNDS = research.setting('RADAR_RECOVER_ROUNDS',2,0,4)
RECOVER_STEPS = research.setting('RADAR_RECOVER_STEPS',5,2,12)
RECOVER_SECONDS = research.setting('RADAR_RECOVER_SECONDS',60,15,180)
RECOVER_COST = research.setting('RADAR_RECOVER_COST',.25,.01,5.0)
CACHE_MINUTES = research.setting('RADAR_CACHE_MINUTES',60,1,240)
MODEL = os.getenv('RADAR_MODEL','').strip() or os.getenv('PPLX_MODEL','').strip()   # empty: the OpenAI model does the analysis
def service(name,default):
    """The address of a map service. "off" switches it off."""
    value = os.getenv(name,'').strip() or default
    return '' if value.lower()=='off' else value.rstrip('/')
MAP_DATA = service('RADAR_MAP_DATA','https://overpass-api.de/api/interpreter')
GEOCODER = service('RADAR_GEOCODER','https://nominatim.openstreetmap.org')
AGENT = 'DoctorRadar/1.0'   # says which program asks. No person or company is named.
def entry_of(name): return next((d for d in PLACES if name and d['find'].search(name)),None)
def target_in(text):
    """The medical area that a text names. The narrow one wins, so a brain tumour is not just "cancer"."""
    return next((k for k in AREAS if TARGETS[k]['find'].search(text or '')),None)
def target_for(names,current):
    """The area for the specialties in a request when it names no area: the open one when it suits them, then the special one, then any practice."""
    if not names or any(TARGETS[current]['specialties'].get(n,0)>=.6 for n in names) and current!='platform': return None
    return next((k for k,t in TARGETS.items() if set(names)&set(t['base'])),None) or ('oncology' if any(n in TARGETS['oncology']['specialties'] for n in names) else 'platform')
RARE = {'Breast Surgeon','Breast Radiologist','Head and Neck Oncologist','Gynecologic Oncologist'}   # few doctors in one city share such a specialty and a full name
MODEL_WORDS = re.compile(r'\b(?:breast|cancer|oncolog\w*)\b[\w ,-]{0,30}\b(?:models?|ai|tools?|products?)\b',re.I)
def caution(text):
    """An instruction for the Sales Copilot when a message is about a cancer model. DKAI publishes none, so there is nothing to claim."""
    if not MODEL_WORDS.search(text or ''): return ''
    return ('\n\nNo facts exist about a DKAI breast cancer or cancer model: it is not on the official website. Never describe it and never say what it does, how it works, whom it supports, how accurate it is or that it is ready. '
        'When it matters, say that DKAI must first confirm what may be shown. Words for the rep to say must not promise anything about it. They may ask the doctor what evidence would be needed, and they may speak about the official DKAI Health platform with its own facts only.')
