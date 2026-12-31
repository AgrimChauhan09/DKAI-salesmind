"""Places in India: names, spellings, PIN codes and distances. Works offline from geo.json.gz (GeoNames, CC BY 4.0)."""
import difflib, functools, gzip, json, math, re
from .. import config

STATES = ('Andhra Pradesh','Arunachal Pradesh','Assam','Bihar','Chhattisgarh','Goa','Gujarat','Haryana','Himachal Pradesh','Jharkhand','Karnataka','Kerala','Madhya Pradesh','Maharashtra','Manipur','Meghalaya','Mizoram','Nagaland','Odisha','Punjab','Rajasthan','Sikkim','Tamil Nadu','Telangana','Tripura','Uttar Pradesh','Uttarakhand','West Bengal')
TERRITORIES = ('Andaman and Nicobar Islands','Chandigarh','Dadra and Nagar Haveli and Daman and Diu','Delhi','Jammu and Kashmir','Ladakh','Lakshadweep','Puducherry')
ALL_STATES = STATES+TERRITORIES
STATE_NAMES = {'orissa':'Odisha','pondicherry':'Puducherry','uttaranchal':'Uttarakhand','chattisgarh':'Chhattisgarh','chhatisgarh':'Chhattisgarh','tamilnadu':'Tamil Nadu','telengana':'Telangana','andaman':'Andaman and Nicobar Islands','andaman and nicobar':'Andaman and Nicobar Islands','andaman nicobar':'Andaman and Nicobar Islands',
    'daman':'Dadra and Nagar Haveli and Daman and Diu','diu':'Dadra and Nagar Haveli and Daman and Diu','daman and diu':'Dadra and Nagar Haveli and Daman and Diu','dadra and nagar haveli':'Dadra and Nagar Haveli and Daman and Diu','dnh':'Dadra and Nagar Haveli and Daman and Diu','dnhdd':'Dadra and Nagar Haveli and Daman and Diu','ut of dnh and dd':'Dadra and Nagar Haveli and Daman and Diu',
    'jammu kashmir':'Jammu and Kashmir','j and k':'Jammu and Kashmir','nct of delhi':'Delhi','nct delhi':'Delhi','up':'Uttar Pradesh','mp':'Madhya Pradesh'}
# Everyday and older names. The place file has many more spellings, but these are safe to spot inside a sentence.
CITY_NAMES = {'baroda':'Vadodara','badodara':'Vadodara','vadodra':'Vadodara','calcutta':'Kolkata','bangalore':'Bengaluru','banglore':'Bengaluru','bombay':'Mumbai','gurgaon':'Gurugram','allahabad':'Prayagraj','madras':'Chennai','poona':'Pune','trivandrum':'Thiruvananthapuram','cochin':'Kochi','calicut':'Kozhikode','mysore':'Mysuru','mangalore':'Mangaluru',
    'hubli':'Hubballi','belgaum':'Belagavi','vizag':'Visakhapatnam','simla':'Shimla','banaras':'Varanasi','benares':'Varanasi','cawnpore':'Kanpur','trichy':'Tiruchirappalli','tuticorin':'Thoothukudi','pondy':'Puducherry','silvasa':'Silvassa','selvas':'Silvassa','selvasa':'Silvassa','silwasa':'Silvassa','silvaasa':'Silvassa','new delhi':'Delhi','amdavad':'Ahmedabad','ahmadabad':'Ahmedabad','sambhajinagar':'Aurangabad','chhatrapati sambhajinagar':'Aurangabad','nasik':'Nashik'}
# Areas people name that are not one state or city. Each part is (kind, name, state).
REGIONS = {
    'delhi ncr':[('state','Delhi','Delhi'),('city','Gurugram','Haryana'),('city','Faridabad','Haryana'),('city','Noida','Uttar Pradesh'),('city','Greater Noida','Uttar Pradesh'),('city','Ghaziabad','Uttar Pradesh')],
    'tricity':[('state','Chandigarh','Chandigarh'),('city','Mohali','Punjab'),('city','Panchkula','Haryana')],
    'south india':[('state',s,s) for s in ('Andhra Pradesh','Karnataka','Kerala','Tamil Nadu','Telangana','Puducherry')],
    'north india':[('state',s,s) for s in ('Chandigarh','Delhi','Haryana','Himachal Pradesh','Jammu and Kashmir','Ladakh','Punjab','Rajasthan','Uttar Pradesh','Uttarakhand')],
    'west india':[('state',s,s) for s in ('Dadra and Nagar Haveli and Daman and Diu','Goa','Gujarat','Maharashtra','Rajasthan')],
    'east india':[('state',s,s) for s in ('Bihar','Jharkhand','Odisha','West Bengal')],
    'northeast india':[('state',s,s) for s in ('Arunachal Pradesh','Assam','Manipur','Meghalaya','Mizoram','Nagaland','Sikkim','Tripura')]}
REGIONS.update({'ncr':REGIONS['delhi ncr'],'western india':REGIONS['west india'],'eastern india':REGIONS['east india'],'northern india':REGIONS['north india'],'southern india':REGIONS['south india'],'north east india':REGIONS['northeast india'],'chandigarh tricity':REGIONS['tricity']})

def norm(text):
    """Lower case, no accents or punctuation, so spellings can be compared."""
    text = str(text or '').lower().replace('&',' and ')
    return ' '.join(re.sub(r'[^\w\s]',' ',text).split())

@functools.lru_cache(1)
def data(): return json.loads(gzip.decompress((config.CONTENT/'geo.json.gz').read_bytes()))

def city(row,exact=True): return dict(kind='city',name=row[0],state=row[2],district=row[3],lat=row[4],lon=row[5],population=row[6])

@functools.lru_cache(1)
def index():
    """Lookup tables, built once: towns by any spelling, districts, and areas with their PIN codes."""
    towns, districts, areas = {}, {}, {}
    for row in data()['cities']:
        for name in dict.fromkeys(map(norm,[row[0],*row[1]])): towns.setdefault(name,[]).append(row)
    for state,name in data()['districts']: districts.setdefault(norm(name),[]).append((state,name))
    for pin,names in data()['areas'].items():
        for name in names: areas.setdefault(norm(name),[]).append(pin)
    return dict(towns=towns,districts=districts,areas=areas)

@functools.lru_cache(4096)
def state_of(text):
    """The official state or UT name for any common spelling, or None."""
    key = re.sub(r'^(state of|ut of|union territory of|the) ','',norm(text))
    if key in STATE_NAMES: return STATE_NAMES[key]
    names = {norm(s):s for s in ALL_STATES}
    if key in names: return names[key]
    close = difflib.get_close_matches(key,names,1,.86) if len(key)>4 else []
    return names[close[0]] if close else None

def district_rows(state): return [n for s,n in data()['districts'] if s==state]

@functools.lru_cache(8192)
def find(text,state=None):
    """Every town, then every district, with this name. The largest town comes first. Never guesses between states."""
    key = norm(text); key = re.sub(r' (city|town|district|dist)$','',key)
    key = norm(CITY_NAMES.get(key,key))
    rows = [r for r in index()['towns'].get(key,[]) if not state or r[2]==state]
    # An exact name beats a spelling variant of some other town.
    rows = [r for r in rows if norm(r[0])==key] or rows
    if rows: return [city(r) for r in rows]
    found = [dict(kind='district',name=n,state=s,district=n) for s,n in index()['districts'].get(key,[]) if not state or s==state]
    if found: return [dict(d,**centre(d['state'],d['name'])) for d in found]
    # A misspelt town. Not when the text is a real area name, and never with another first letter (Alkapuri is not Malkapur).
    if len(key)>5 and key not in index()['areas']:
        close = difflib.get_close_matches(key,[k for k,rs in index()['towns'].items() if k[0]==key[0] and rs[0][6]>=50000 and k==norm(rs[0][0])],1,.8)
        if close: return [city(r) for r in index()['towns'][close[0]] if not state or r[2]==state]
    return []

def city_of(text,state=None):
    """One place, or None if unknown. A much larger town wins over small ones with the same name."""
    found = find(text,state)
    return found[0] if found and not unclear(found) else None

def unclear(found):
    """True when the same name is a real town in two states and none is clearly the main one."""
    others = [p for p in found[1:] if p['state']!=found[0]['state']]
    return bool(others) and others[0].get('population',0)>=10000 and found[0].get('population',0)<8*others[0].get('population',0)

def centre(state,district):
    towns = [r for r in data()['cities'] if r[2]==state and r[3]==district]
    if not towns: return dict(lat=None,lon=None)
    best = next((r for r in towns if norm(district) in map(norm,[r[0],*r[1]])),towns[0])
    return dict(lat=best[4],lon=best[5])

def main_town(state,district):
    """The town a rep would name for a district. Used to word a search."""
    towns = [r for r in data()['cities'] if r[2]==state and r[3]==district]
    best = next((r for r in towns if norm(district) in map(norm,[r[0],*r[1]])),towns[0] if towns else None)
    return best[0] if best else district

@functools.lru_cache(64)
def segments(state):
    """Districts of a state in search order, larger towns first, so a small budget covers most people."""
    size = {}
    for r in data()['cities']:
        if r[2]==state: size[r[3]] = max(size.get(r[3],0),r[6])
    return sorted(district_rows(state),key=lambda d: (-size.get(d,0),d))

def pin(code):
    row = data()['pins'].get(re.sub(r'\D','',str(code or '')))
    return dict(state=row[0],district=row[1],lat=row[2],lon=row[3]) if row else None

def area(name,near=None,state=None):
    """An area such as Alkapuri. With `near`, the one closest to that place. Returns an area centre, never a street address."""
    best = None
    for code in index()['areas'].get(norm(name),[]):
        p = pin(code)
        if state and p['state']!=state: continue
        far = km(near['lat'],near['lon'],p['lat'],p['lon']) if near and near.get('lat') is not None else 0
        if far is not None and (not near or far<=60) and (best is None or far<best[0]): best = (far,dict(kind='area',name=str(name).strip(),pin=code,**p))
    return best[1] if best else None

def nearest(lat,lon,count=6,within=60):
    """Areas around a point, nearest first. This happens here, so exact coordinates are not sent to any other service."""
    # One degree of latitude is about 111 km. The box keeps the search short.
    box, side = within/111, within/111/max(.2,math.cos(math.radians(lat)))
    near = sorted((km(lat,lon,r[2],r[3]),code) for code,r in data()['pins'].items() if abs(r[2]-lat)<=box and abs(r[3]-lon)<=side)
    return [dict(pin=code,name=data()['areas'][code][0],km=round(d,1),**pin(code)) for d,code in near[:count] if d<=within]

def town_near(lat,lon):
    """The main town around a point: a large one a little further away beats a village next door."""
    rows = [(km(lat,lon,r[4],r[5]),r) for r in data()['cities'] if abs(r[4]-lat)<.7 and abs(r[5]-lon)<.8]
    rows = [(d,r) for d,r in rows if d<=60]
    return city(max(rows,key=lambda x: (x[1][6]+2000)/(3+x[0])**2)[1]) if rows else None

def km(a,b,c,d):
    """Straight-line distance (haversine), or None if a coordinate is missing."""
    if None in (a,b,c,d): return None
    a,b,c,d = map(math.radians,(a,b,c,d))
    h = math.sin((c-a)/2)**2+math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
    return 2*6371.0088*math.asin(min(1,math.sqrt(h)))

def locate(place):
    """Coordinates for a prospect, with how exact they are: 'published', 'pin', 'area' or 'city'. None if unknown."""
    if place.get('lat') is not None and place.get('lon') is not None: return dict(lat=place['lat'],lon=place['lon'],accuracy='published')
    town = city_of(place['city'],place.get('state')) if place.get('city') else None
    p = pin(place.get('pin'))
    # Some PIN codes in the source file sit far from their town, so a PIN that disagrees with the city is not used.
    if p and (not town or (km(p['lat'],p['lon'],town['lat'],town['lon']) or 0)<=60): return dict(lat=p['lat'],lon=p['lon'],accuracy='pin')
    spot = area(place['locality'],town,place.get('state')) if place.get('locality') and town else None
    if spot: return dict(lat=spot['lat'],lon=spot['lon'],accuracy='area')
    return dict(lat=town['lat'],lon=town['lon'],accuracy='city') if town and town['lat'] is not None else None

def same(a,b): return bool(a and b) and norm(a)==norm(b)

@functools.lru_cache(4096)
def district_of(text,state):
    """The district name used in the place file, so Ahmedabad and Ahmadabad are the same district."""
    names = {norm(n):n for n in district_rows(state)}
    key = re.sub(r' (district|dist)$','',norm(text))
    if key in names: return names[key]
    town = next(iter(find(text,state)),None)
    if town and town.get('district'): return town['district']
    close = difflib.get_close_matches(key,names,1,.85)
    return names[close[0]] if close else None

def inside(place,spot):
    """Is a prospect's place inside one searched area? True, False, or None when its own details do not say."""
    state = state_of(place.get('state')) or (pin(place.get('pin')) or {}).get('state')
    if spot['kind']=='pin': return None if not place.get('pin') else str(place['pin'])==spot['name']
    if state and spot.get('state') and state!=spot['state']:
        # A border PIN can belong to two states. The written state wins, and it already differs here.
        return False
    if spot['kind']=='state': return True if state else None
    town = city_of(place.get('city'),spot.get('state')) if place.get('city') else None
    if spot['kind']=='area':
        text = norm(' '.join(str(place.get(k) or '') for k in ('locality','address')))
        if norm(spot['name']) in text: return True
        if place.get('pin'): return str(place['pin'])==str(spot.get('pin'))
        return False if place.get('locality') else None
    names = {norm(spot['name'])}
    if spot['kind']=='district':
        wanted = district_of(spot['name'],spot['state']) or spot['name']
        if place.get('district'): return same(district_of(place['district'],spot['state']) or place['district'],wanted)
        return same(town.get('district'),wanted) if town else None
    if place.get('city'):
        if norm(place['city']) in names or (town and same(town['name'],spot['name'])): return True
        # "Fatehgunj, Vadodara" written in the city field.
        if re.search(r'\b'+re.escape(norm(spot['name']))+r'\b',norm(place['city'])): return True
        return False
    if place.get('address') and re.search(r'\b'+re.escape(norm(spot['name']))+r'\b',norm(place['address'])): return True
    return None

STOP = set('''clinic hospital doctor doctors near city town area private number contact find with only from show sales lead leads best list india nagar
    colony road street east west north south central owner owners buyer buyers more than years experience phone email good need want some they them this that have
    khud naam wale dikhao apna senior level home care health life centre center'''.split())
@functools.lru_cache(1)
def spotter():
    """Names that are safe to pick out of a sentence: states, regions, larger towns, districts and everyday older names."""
    names = {k:('region',k) for k in REGIONS}
    for rows in data()['cities']:
        if rows[6]>=15000: names.setdefault(norm(rows[0]),('city',rows[0]))
    for state,name in data()['districts']: names.setdefault(norm(name),('city',name))
    names.update({k:('city',v) for k,v in CITY_NAMES.items()})
    names.update({norm(s):('state',s) for s in ALL_STATES}); names.update({k:('state',v) for k,v in STATE_NAMES.items() if len(k)>3})
    # These are both a city and a UT. As a UT they cover the whole city, which is what a rep means.
    return {k:v for k,v in names.items() if len(k)>=3 and k not in STOP}

def spot(text):
    """Places named in a sentence, in order: [(kind, name, start, end)]. The longest name wins."""
    words = [(m.group().lower(),m.start(),m.end()) for m in re.finditer(r"[^\W_]+",text)]
    names, found, i = spotter(), [], 0
    while i<len(words):
        for size in range(min(8,len(words)-i),0,-1):
            key = ' '.join(w[0] for w in words[i:i+size])
            if key in names: found.append((*names[key],words[i][1],words[i+size-1][2])); i += size; break
        else: i += 1
    return found
