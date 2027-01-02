"""Where things are: the start point, the hospitals around it, and the position of one hospital.

Only OpenStreetMap data (© OpenStreetMap contributors) and coordinates that a hospital publishes count as verified. The exact position of the rep
never leaves this computer: every request uses a point rounded to about one kilometre."""
import json, re, threading, time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from . import setup
from ..discovery import geo, jobs, prospects, spec as specs, taxonomy

COMMON = {'new','town','city','nagar','salt','lake','park','road','east','west','north','south','greater','old','shri','shree','sri','dr','cancer','oncology','general','hospitals','center'}   # words that do not tell two hospitals apart
map_turn = threading.Lock()   # the free map service allows few requests at once
maps, looked = jobs.Cache(40,setup.CACHE_MINUTES*60), jobs.Cache(400,setup.CACHE_MINUTES*60)
MAX_LOOKS, TOWN_KM = 8, 60
turn, last = threading.Lock(), [0.0]

def fetch(url,data=None,timeout=25):
    with urlopen(Request(url,urlencode(data).encode() if data else None,{'User-Agent':setup.AGENT}),timeout=timeout) as r: return json.loads(r.read(12_000_000))
def coarse(x): return round(x,2)

def nominatim(path,**query):
    """One polite request: never more than one a second for the whole app, and the same question is not asked twice."""
    if not setup.GEOCODER: return None
    key = path+json.dumps(query,sort_keys=True); old = looked.get(key)
    if old is not None: return old
    with turn:
        time.sleep(max(0,last[0]+1.1-time.monotonic())); last[0] = time.monotonic()
        try: out = fetch(f'{setup.GEOCODER}/{path}?'+urlencode(dict(query,format='jsonv2')),timeout=10)
        except (OSError,ValueError) as e: print('Map lookup failed:',type(e).__name__,flush=True); return None
    looked.put(key,out); return out

# ---------- the start point ----------
def gps(value):
    """The position from the browser, or None when it is not a place in India. The label says how exact it is."""
    at = specs.origin_of(value)
    if not at: return None
    wide = value.get('accuracy'); wide = float(wide) if type(wide) in (int,float) and 0<=wide<1e7 else None
    town = geo.town_near(at['lat'],at['lon']) or {}
    found = nominatim('reverse',lat=coarse(at['lat']),lon=coarse(at['lon']),zoom=14) or {}
    a = found.get('address') or {}; local = next((a[k] for k in ('suburb','city_district','town','village','city') if a.get(k)),'')
    label = ', '.join(dict.fromkeys(v for v in (local,town.get('name') or a.get('city')) if v)) or 'Your location'
    rough = wide is None or wide>1500
    return dict(lat=at['lat'],lon=at['lon'],kind='gps',label=label,city=town.get('name') or '',state=town.get('state') or a.get('state') or '',accuracy=wide and round(wide),rough=rough,
                note=f"Your device gives this position only to about {wide/1000:.0f} km. Type your area for exact distances." if wide and rough else 'Your device did not say how exact this position is.' if rough else '')

def manual(text,near=None):
    """A city, locality, PIN code or landmark that the rep typed. Returns (start point, problem). A name is never replaced by another place without saying so."""
    text = ' '.join(str(text or '').split()).strip(' .,!?')[:120]
    if not text: return None, 'Type a city, area, PIN code or landmark.'
    def point(lat,lon,label,rough,note=''):
        town = geo.town_near(lat,lon) or {}
        return dict(lat=lat,lon=lon,kind='manual',label=label,city=town.get('name') or '',state=town.get('state') or '',accuracy=None,rough=rough,note=note), None
    if m:=re.fullmatch(r'(?:pin(?: ?code)? ?)?(\d{3}) ?(\d{3})',text,re.I):
        code = m[1]+m[2]; p = geo.pin(code)
        spot = next((r for r in nominatim('search',postalcode=code,countrycodes='in',limit=1) or []),None)
        if spot: return point(float(spot['lat']),float(spot['lon']),'PIN '+code,True,'Measured from the middle of this PIN code area.')
        if p and p['lat'] is not None: return point(p['lat'],p['lon'],'PIN '+code,True,'Measured from the middle of this PIN code area.')
        return None, f'I do not know the PIN code {code}. Please check it.'
    city = geo.city_of(text)
    if city and city.get('lat') is not None and city.get('population',0)>=50000 and geo.norm(text) in {geo.norm(city['name'])}|{k for k,v in geo.CITY_NAMES.items() if v==city['name']}|{geo.norm(n) for r in geo.index()['towns'].get(geo.norm(city['name']),[]) for n in r[1]}:
        return point(city['lat'],city['lon'],city['name'],True,'Measured from the city centre. Name your area for distances from where you are.')
    whole = ',' in text; tries = [text]
    if not whole: tries = [f'{text}, {c}' for c in dict.fromkeys(filter(None,[(near or {}).get('city'),*setup.DATA['regions']]))]+[text]
    for q in tries[:4]:
        rows = [r for r in nominatim('search',q=q,countrycodes='in',limit=6) or [] if r.get('lat')]
        home = geo.city_of(q.split(',')[-1].strip()) if ',' in q else None
        if home and home.get('lat') is not None: rows = [r for r in rows if geo.km(float(r['lat']),float(r['lon']),home['lat'],home['lon'])<=TOWN_KM]
        spot = next((r for r in rows if r.get('category') in ('place','boundary')),None) or next(iter(rows),None)
        if spot:
            area = spot.get('category') in ('place','boundary')
            shown = ', '.join(w.strip()[:1].upper()+w.strip()[1:] for w in q.split(','))
            return point(float(spot['lat']),float(spot['lon']),shown,area,'Measured from the middle of this area.' if area else '')
    # The offline list is the last resort. Inside large cities it can be some kilometres off, and the label says so.
    name, _, rest = text.partition(','); town = geo.city_of(rest.strip() or (near or {}).get('city') or '')
    spot = geo.area(name,town) if town else None
    spot = spot or city
    if spot and spot.get('lat') is not None: return point(spot['lat'],spot['lon'],text,True,'The map service did not answer, so this position may be some kilometres off.')
    return None, f'I could not find “{text}”. Add the city, or use a PIN code.'

# ---------- what is around ----------
NAMES = ('name:en','name','official_name','alt_name','short_name','old_name')
BIG = 'cancer|oncolog|medical college|tata|apollo|fortis|narayana|manipal|institute|hcg|sterling|zydus|heritage|general hospital|super ?special'
def around(lat,lon,radius,clinics='cancer|oncolog|breast'):
    """Hospitals and areas around a point, from one map request: {hospitals, areas, ok}. A wide circle asks only for larger hospitals."""
    lat, lon = coarse(lat), coarse(lon); wide = radius>30; reach = min(150,radius+2)
    if not setup.MAP_DATA: return dict(hospitals=[],areas=[],ok=False)
    key = f'{lat} {lon} {reach} {clinics}'; old = maps.get(key)
    if old: return old
    near = f'(around:{int(reach*1000)},{lat},{lon})'
    what = f'nwr["amenity"="hospital"]["name"~"{BIG}",i]{near};node["place"~"^(city|town)$"]["name"]{near};' if wide else f'nwr["amenity"="hospital"]["name"]{near};nwr["amenity"="clinic"]["name"~"{clinics}",i]{near};node["place"~"^(city|town|suburb|quarter)$"]["name"]{near};'
    rows = None
    with map_turn:
        for wait in (0,4):
            time.sleep(wait)
            try: rows = fetch(setup.MAP_DATA,dict(data=f'[out:json][timeout:20];({what});out center tags 2500;'),22).get('elements') or []; break
            except (OSError,ValueError) as e: print('Map data unavailable:',type(e).__name__,getattr(e,'code',''),flush=True)
    if rows is None: return dict(hospitals=[],areas=[],ok=False)
    out = dict(hospitals=[],areas=[],ok=True)
    for r in rows:
        t, at = r.get('tags') or {}, r if 'lat' in r else r.get('center') or {}
        names = list(dict.fromkeys(str(t[k])[:120] for k in NAMES if t.get(k)))
        if not names or 'lat' not in at: continue
        row = dict(name=names[0],names=names,lat=at['lat'],lon=at['lon'],area=str(t.get('addr:suburb') or t.get('addr:street') or '')[:80])
        out['hospitals' if t.get('amenity') else 'areas'].append(dict(row,kind=t.get('place','')))
    maps.put(key,out); return out

SMALL = re.compile(r'\b(?:clinics?|diagnos\w*|eye|pharmacy|medicals? (?:shop|store)|ward|building|nethralaya|dental)\b',re.I)
def words(name): return prospects.place_key(name)
class Where:
    """Positions of hospitals for one session. Each hospital is looked up once, however many doctors work there."""
    def __init__(self): self.rows, self.areas, self.pages, self.known, self.looks, self.ok, self.lock = [], [], [], {}, 0, None, threading.RLock()
    def add(self,found):
        with self.lock:
            have = {(r['name'],r['lat'],r['lon']) for r in self.rows+self.areas}
            self.rows += [r for r in found['hospitals'] if (r['name'],r['lat'],r['lon']) not in have]; self.areas += [r for r in found['areas'] if (r['name'],r['lat'],r['lon']) not in have]
            self.ok = found['ok'] or bool(self.ok)
            # A hospital that was not found before may be on the larger map.
            self.known = {k:v for k,v in self.known.items() if v['status'] in ('verified','branch')}
    def page(self,url,name,lat,lon):
        """A position that a hospital's own page publishes."""
        with self.lock:
            if (url,name) not in {(p['url'],p['name']) for p in self.pages}: self.pages.append(dict(url=url,name=name,names=[name],lat=lat,lon=lon)); self.known = {k:v for k,v in self.known.items() if v['status']=='verified'}
    def area_of(self,text,town):
        """The middle of a named area near a town, such as Salt Lake."""
        # "Old Padra Road" is a street in the city, not the town of Padra.
        low = ' '+re.sub(r'\b(?:old |new )?[a-z]+(?: [a-z]+)? (?:road|rd|marg|highway|expressway|bypass|by pass)\b',' ',geo.norm(text))+' '
        rows = [a for a in self.areas if any(len(n)>3 and ' '+geo.norm(n)+' ' in low for n in a['names']) and geo.norm(a['name'])!=geo.norm((town or {}).get('name'))]
        return min(rows,key=lambda a: low.index(next(' '+geo.norm(n)+' ' for n in a['names'] if len(n)>3 and ' '+geo.norm(n)+' ' in low)),default=None)
    def find(self,x,look=True):
        """dict(status, spots, source, url, note). status: verified, branch (one of several branches), rough (only an area, PIN code or town is known) or unknown."""
        entry = setup.entry_of(x['name']); key = f"{entry['name'] if entry else ' '.join(sorted(words(x['name'])))}|{geo.norm(x['city'])}|{geo.norm(x['locality'])}|{x['pin']}"
        with self.lock:
            if key in self.known: return self.known[key]
        out = self.work(x,entry,look)
        # Without a lookup, a rough answer is only for now. The next search may still find the hospital.
        if look or out['status'] in ('verified','branch'):
            with self.lock: self.known[key] = out
        return out
    def work(self,x,entry,look):
        town = geo.city_of(x['city'],x['state'] or None) if x['city'] else geo.city_of(entry['city'],entry['state']) if entry else None
        town = town if town and town.get('lat') is not None else None
        close = lambda r: not town or geo.km(r['lat'],r['lon'],town['lat'],town['lon'])<=TOWN_KM
        say = lambda status,rows,source,note='',url='': dict(status=status,spots=[(r['lat'],r['lon'],r['name']) for r in rows],source=source,note=note,url=url)
        if x['name']:
            own = self.choose(x,entry,[p for p in self.pages if close(p) and self.fits(x,entry,p) and (entry or self.same_branch(x,p))],town)
            rows = self.choose(x,entry,[r for r in self.rows if close(r) and self.fits(x,entry,r)],town)
            if not rows and not own and look and self.looks<MAX_LOOKS and town: rows = self.choose(x,entry,[r for r in self.ask(x,entry) if close(r)],town)
            if own:
                if len(own)>1: return say('branch',own[:6],'Hospital page',f'The source does not say which of {len(own)} branches it is.',own[0]['url'])
                p = own[0]; far = min((geo.km(p['lat'],p['lon'],r['lat'],r['lon']) for r in rows),default=0)
                if far>3: return say('branch',[p,*rows],'Hospital page and OpenStreetMap',f'The hospital page and the map differ by {far:.0f} km. Check the branch before you go.',p['url'])
                return self.campuses(entry,x,say('verified',[p],'Hospital page',url=p['url']),town)
            if rows: return self.campuses(entry,x,say('verified' if len(rows)==1 else 'branch',rows[:6],'OpenStreetMap','' if len(rows)==1 else f'The source does not say which of {len(rows)} branches it is.'),town)
        # One branch of the chain is on the map and the source names no area. It is probably this one, but nobody says so.
        if x['name'] and not entry and setup.CHAINS.search(x['name']) and not x['locality'] and not x['address']:
            one = [r for r in self.rows if close(r) and self.fits(x,entry,r)]; one = [r for i,r in enumerate(one) if not any(geo.km(r['lat'],r['lon'],q['lat'],q['lon'])<.7 for q in one[:i])]
            if len(one)==1: return say('branch',one,'OpenStreetMap',f"The map shows one branch here ({one[0]['name']}), but the source does not say that it is this one.")
        spot = self.area_of(' '.join((x['locality'],x['address'],x['name'])),town)
        if spot and close(spot): return say('rough',[spot],'OpenStreetMap',f"Only the area is known ({spot['name']}).")
        if x['pin'] and (at:=geo.locate(dict(pin=x['pin'],city=x['city'],state=x['state']))) and at['accuracy']=='pin': return say('rough',[dict(at,name='PIN '+x['pin'])]+([town] if town else []),'PIN code list','Only the PIN code area is known.')
        if town: return say('rough',[town],'City centre','Only the city is known.')
        return say('unknown',[],'','No place of work with a known position.')
    def fits(self,x,entry,r):
        if entry: return any(entry['find'].search(n) for n in r['names'])
        if SMALL.search(r['name']) and not SMALL.search(x['name']): return False
        # "New Town Nursing Home" and "HCG New Town" share only the name of the area. That is not the same hospital.
        area = COMMON|set(geo.norm(x['city']).split())|set(geo.norm(x['locality']).split())|{w for a in self.areas for n in a['names'] for w in geo.norm(n).split()}
        if any(prospects.places_match(x['name'],n) and (words(x['name'])==words(n) or (words(x['name'])&words(n))-area) for n in r['names']): return True
        # "Fortis Hospital Anandapur" is a branch of the chain that the map calls "Fortis Hospitals".
        # "Fortis Memorial Research Institute" is one certain hospital in another city, not a branch.
        chain = setup.CHAINS.search(x['name']); own = set(re.findall(r'memorial|institute',x['name'].lower()))
        return bool(chain) and any(own<=set(re.findall(r'memorial|institute',n.lower())) and re.search(r'\b'+chain[0]+r'\b',n,re.I) for n in r['names'])
    def same_branch(self,x,p):
        """A position from a page of a chain belongs to one branch. It counts only when the doctor's place names that branch too."""
        chain = setup.CHAINS.search(x['name'])
        if not chain: return True
        skip = set(re.findall(r'\w+',chain[0].lower()))|COMMON|set(geo.norm(x['city']).split()); tell = lambda *v: {w for w in re.findall(r'[a-z]+',geo.norm(' '.join(v))) if len(w)>3 and w not in skip and w not in prospects.FILLER and w not in ('doctors','doctor','contact','https','location','locations','branch','kolkata')}
        there = tell(p['name'],re.sub(r'^https?://[^/]+|/(?:doctors?|dr)[/-].*$','',p['url'])); return bool(there&tell(x['name'],x['locality'],x['address'])) or words(x['name'])==words(p['name']) and bool(words(x['name'])-skip)
    def choose(self,x,entry,rows,town):
        """Buildings of one hospital count once. Of several branches, the one that the address names."""
        out = []
        for r in rows:
            if not any(geo.km(r['lat'],r['lon'],q['lat'],q['lon'])<.7 for q in out): out.append(r)
        if len(out)<2: return out if not out or entry or not setup.CHAINS.search(x['name']) or words(x['name'])==words(out[0]['name']) or self.names_area(x,out[0],town) else []
        text = geo.norm(' '.join((x['name'],x['locality'],x['address']))); common = {w for w in words(x['name'])}
        named = [r for r in out if any(w in text.split() for n in r['names'] for w in words(n)-set(re.findall(r'\w+',(setup.CHAINS.search(n) or [''])[0].lower())) if len(w)>3)]
        if len(named)==1: return named
        near = [r for r in out if self.names_area(x,r,town)]
        return near if len(near)==1 else out
    def names_area(self,x,r,town):
        spot = self.area_of(' '.join((x['name'],x['locality'],x['address'])),town)
        return bool(spot) and geo.km(spot['lat'],spot['lon'],r['lat'],r['lon'])<=3
    def ask(self,x,entry):
        """One or two questions to the geocoder for a hospital that the map request did not have."""
        rows = []
        for q in dict.fromkeys(filter(None,(f"{x['name']}, {x['city'] or (entry or {}).get('city','')}",*(f"{n}, {entry['city']}" for n in (entry or {}).get('map_names',[]))))):
            with self.lock:
                if self.looks>=MAX_LOOKS: break
                self.looks += 1
            for r in nominatim('search',q=q,countrycodes='in',limit=4) or []:
                name = str(r.get('name') or r.get('display_name','').split(',')[0]); row = dict(name=name,names=[name],lat=float(r['lat']),lon=float(r['lon']),area='')
                if r.get('type') in ('hospital','clinic','doctors','college','university') and self.fits(x,entry,row): rows.append(row)
            if rows: break
        return rows
    def campuses(self,entry,x,out,town):
        """An institute with several campuses: the page seldom says which one, so all of them count."""
        others = (entry or {}).get('campuses') or []
        if not others: return out
        text = geo.norm(x['locality']+' '+x['address']); named = next((c for c in others if geo.norm(c) in text),None)
        if named and named==others[0]: return out
        more = [a for c in others[1:] for a in self.areas if geo.norm(c) in map(geo.norm,a['names'])]
        return dict(out,status='branch',spots=out['spots']+[(a['lat'],a['lon'],f"{a['name']} campus") for a in more[:3]],note=f"{entry['name']} has campuses in {' and '.join(others)}. Ask where the doctor sits.")

def distance(where,start,radius):
    """How far one place of work is, and whether it is inside the radius: in, out or unsure. A rough position never counts as inside."""
    far = sorted(geo.km(start['lat'],start['lon'],a,b) for a,b,_ in where['spots'])
    if not far: return dict(km=None,to=None,status='unknown',inside='unsure',note=where['note'],source='',url='')
    low, high = far[0], far[-1]; s = where['status']
    inside = ('in' if low<=radius else 'out') if s=='verified' else ('unsure' if len(far)<2 and low<=radius else 'in' if high<=radius else 'out' if low>radius else 'unsure') if s=='branch' else 'out' if low>radius+(12 if where['source']=='OpenStreetMap' else 30) else 'unsure'
    # The middle of a city or of a PIN code says nothing about one street in it, so no number is shown for it.
    if s=='rough' and where['source']!='OpenStreetMap' and inside!='out': return dict(km=None,to=None,status=s,inside=inside,note=where['note'],source=where['source'],url=where['url'])
    return dict(km=round(low,1),to=round(high,1) if high-low>=.5 else None,status=s,inside=inside,note=where['note'],source=where['source'],url=where['url'])
def offset(start,spot):
    """East and north of the start in kilometres, for the small map. The start itself is not part of it."""
    x = geo.km(start['lat'],start['lon'],start['lat'],spot[1]) or 0; y = geo.km(start['lat'],start['lon'],spot[0],start['lon']) or 0
    return dict(x=round(x if spot[1]>=start['lon'] else -x,2),y=round(y if spot[0]>=start['lat'] else -y,2))
