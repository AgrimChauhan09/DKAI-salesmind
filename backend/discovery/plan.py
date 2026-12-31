"""Plan My Day: a visit order from known areas and published facts. Every visit stays unconfirmed until someone calls."""
import re
from . import geo, prospects, score, spec as specs

PACE = 20          # km per hour, a cautious allowance for city traffic
DETOUR = 1.4       # roads are longer than a straight line
UNKNOWN_LEG = 30   # minutes when a location is not known

def minutes_in(text):
    """Meeting time available: '6 hours', '4 ghante', '10 am to 4 pm'. None if not given."""
    low = str(text or '').lower()
    words = dict(one=1,two=2,three=3,four=4,five=5,six=6,seven=7,eight=8,do=2,teen=3,char=4,paanch=5,chhe=6)
    m = re.search(r'(\d+(?:\.\d+)?|'+'|'.join(words)+r')\s*(?:and a half |\.5 )?(?:hours?|hrs?|ghante|ghanta)',low)
    if m: return int(60*(words.get(m[1]) or float(m[1])))
    m = re.search(r'(\d{1,2})(?::(\d\d))?\s*(am|pm)?\s*(?:to|-|–|se)\s*(\d{1,2})(?::(\d\d))?\s*(am|pm)',low)
    if not m: return None
    clock = lambda h,mi,half: (int(h)%12+(12 if half=='pm' else 0))*60+int(mi or 0)
    end = clock(m[4],m[5],m[6]); start = clock(m[1],m[2],m[3] or ('am' if int(m[1])%12>int(m[4])%12 or m[6]=='am' else 'pm'))
    return end-start if end>start else None

def options_in(text):
    """Start time, hours and number of visits from a sentence. Anything not said keeps its default."""
    low, out = str(text or '').lower(), {}
    if minutes_in(low): out['minutes'] = minutes_in(low)
    m = re.search(r'(\d{1,2})(?::(\d\d))?\s*(am|pm)?\s*(?:to|-|–|se)\s*\d{1,2}(?::\d\d)?\s*(am|pm)',low) or re.search(r'(?:start\w*|from|leav\w*|begin\w*)\s+(?:at\s+|by\s+)?(\d{1,2})(?::(\d\d))?\s*(am|pm)?()',low)
    if m and int(m[1])<24:
        hour = int(m[1]); half = m[3] or (m[4] if m[4]=='am' or hour in (12,1,2,3,4,5,6) else 'am')
        out['start'] = f"{hour%12+(12 if half=='pm' else 0) if hour<13 and half else hour:02d}:{m[2] or '00'}"
    if m := re.search(r'(\d{1,2})\s+(?:visits?|meetings?|doctors?|leads?|clinics?)',low): out['visits'] = int(m[1])
    if m := re.search(r'(\d{2,3})\s*min\w*\s*(?:each|per|for each|visits?|meetings?)',low): out['meeting'] = int(m[1])
    if m := re.search(r'(\d{2,3})\s*min\w*\s*(?:lunch|break|rest)',low): out['rest'] = int(m[1])
    return out

def clean(value):
    v = value if isinstance(value,dict) else {}
    num = lambda k,d,lo,hi: max(lo,min(hi,int(v[k]))) if type(v.get(k)) in (int,float) else d
    start = str(v.get('start') or '')
    fixed = []
    for a in (v.get('fixed') if isinstance(v.get('fixed'),list) else [])[:6]:
        if isinstance(a,dict) and clock(a.get('time')) is not None: fixed.append(dict(at=clock(a['time']),minutes=max(5,min(240,int(a['minutes']))) if type(a.get('minutes')) in (int,float) else 30,label=str(a.get('label') or 'Fixed appointment')[:80]))
    return dict(minutes=num('minutes',360,30,840),meeting=num('meeting',30,10,120),visits=num('visits',5,1,12),rest=num('rest',0,0,180),start=clock(start) if clock(start) is not None else 600,max_km=num('max_km',0,0,300) or None,fixed=sorted(fixed,key=lambda a: a['at']))
def clock(text):
    m = re.fullmatch(r'\s*(\d{1,2}):(\d\d)\s*',str(text or '')); return int(m[1])*60+int(m[2]) if m and int(m[1])<24 and int(m[2])<60 else None
def show(m): return f'{m//60%24:02d}:{m%60:02d}'

def leg(a,b):
    """(km in a straight line, minutes to allow). Not a road time."""
    d = geo.km(a['lat'],a['lon'],b['lat'],b['lon']) if a and b else None
    return (None,UNKNOWN_LEG) if d is None else (round(d,1),max(10,round(d*DETOUR/PACE*60/5+.5)*5))

def build(people,options,origin=None,end=None):
    """Pick the visits that fit, nearest first among the stronger leads. Returns the plan and what was left out."""
    o = clean(options)
    pool = [p for p in people if p['identity']!='conflict' and (p.get('existing') or {}).get('class')!='stop']
    spots = {p['id']:next((at for x in p['places'] if (at:=geo.locate(x))),None) for p in pool}
    ranked = score.sort(pool)
    if origin and o['max_km']: ranked = [p for p in ranked if spots[p['id']] and geo.km(origin['lat'],origin['lon'],spots[p['id']]['lat'],spots[p['id']]['lon'])<=o['max_km']]
    chosen, rest = ranked[:o['visits']], ranked[o['visits']:]
    here, now, stop, stops, left, rested = origin, o['start'], o['start']+o['minutes'], [], list(chosen), not o['rest']
    fixed = list(o['fixed'])
    while left:
        # Nearest next stop. Unknown locations come last, and equal distances keep the ranking.
        order = sorted(range(len(left)),key=lambda i: (geo.km(here['lat'],here['lon'],spots[left[i]['id']]['lat'],spots[left[i]['id']]['lon']) if here and spots[left[i]['id']] else 9e9,i))
        p = left.pop(order[0]); at = spots[p['id']]; far, drive = leg(here,at)
        if not stops and not origin: far, drive = None, 0
        if not rested and now-o['start']>=o['minutes']/2: stops.append(dict(kind='break',start=show(now),end=show(now+o['rest']),label='Break')); now += o['rest']; rested = True
        while fixed and now+drive+o['meeting']>fixed[0]['at']:
            f = fixed.pop(0); begin = max(now,f['at']); stops.append(dict(kind='fixed',start=show(begin),end=show(begin+f['minutes']),label=f['label'])); now = begin+f['minutes']
        back = leg(at,end)[1] if end else 0
        if now+drive+o['meeting']+back>stop: rest.insert(0,p); continue
        now += drive; stops.append(visit(p,at,far,drive,show(now),show(now+o['meeting']))); now += o['meeting']; here = at or here
    for f in fixed:
        if f['at']<stop: stops.append(dict(kind='fixed',start=show(f['at']),end=show(f['at']+f['minutes']),label=f['label']))
    known = [s['km'] for s in stops if s['kind']=='visit' and s['km'] is not None]
    count = sum(s['kind']=='visit' for s in stops)
    notes = ['Visits are not confirmed. Call each clinic first. An open clinic does not mean that the doctor is free.',
             f'Travel time is only an allowance: straight-line distance × {DETOUR} at {PACE} km per hour. It is not a road time. Check the route in your map app.',
             'Places are taken from the PIN code or area, so the clinic may be a few kilometres from the point used.']
    if count<o['visits']: notes.insert(0,f"Only {count} of {o['visits']} visits fit. "+('There are not enough suitable leads in this list.' if len(ranked)<o['visits'] else 'There is not enough time. Shorten the meetings or add time.'))
    return dict(stops=stops,visits=count,km=round(sum(known),1) if known else None,from_=origin and origin['label'],end=show(now),notes=notes,
                others=[dict(id=p['id'],name=p['name'],area=area(p),points=p['score']['points']) for p in sorted(rest,key=lambda p: -p['score']['points'])[:4]])

def area(p): x = p['places'][0]; return ', '.join(v for v in (x['locality'],x['city'],x['pin']) if v)
def visit(p,at,far,drive,start,end):
    x = p['places'][0]; phone = next((c for c in p['contacts'] if c['type'] in ('phone','whatsapp') and c['owner']!='conflicting'),None)
    booking = next((c['value'] for c in p['contacts'] if c['type']=='booking'),None)
    return dict(kind='visit',id=p['id'],name=p['name'],facility=x['name'],area=area(p),start=start,end=end,km=far,allow=drive,accuracy=at and at['accuracy'],phone=phone and dict(show=phone['show'],label=phone['label']),level=p['score']['level'],points=p['score']['points'],
        product=p['products'][0]['name'] if p.get('products') else None,goal='Confirm who this is and what they treat. No pitch yet.' if p['bucket']=='verify' else 'Learn about daily work, find who decides, and agree a short demo.',timings=x['timings'],
        confirm='Book first: '+booking if booking else 'Call first to confirm a time.' if phone else 'No checked number. Ask at the front desk.',confirmed=False,ask=score.opener(p))
