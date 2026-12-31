"""Google Maps details for one lead, through the official Places API. Off until GOOGLE_PLACES_KEY is set.

Google does not allow its data to be stored. So it is asked for only when the rep opens it, shown as Google Maps data,
and never added to the lead, the saved chat or the Excel file."""
import json, os, urllib.request
from urllib.error import HTTPError
from . import contacts, geo, prospects, research
from .. import limits

KEY = os.getenv('GOOGLE_PLACES_KEY','').strip()
URL = 'https://places.googleapis.com/v1/places:searchText'
FIELDS = ','.join('places.'+f for f in ('id','displayName','formattedAddress','nationalPhoneNumber','websiteUri','googleMapsUri','rating','userRatingCount','regularOpeningHours','businessStatus'))
# Google gives 1,000 of these free each month. 30 a day stays below that.
each_day = limits.Limit(research.setting('PLACES_PER_DAY',30,1,10000),86400)

def ask(text):
    req = urllib.request.Request(URL,json.dumps(dict(textQuery=text,regionCode='IN',languageCode='en',pageSize=5)).encode(),{'Content-Type':'application/json','X-Goog-Api-Key':KEY,'X-Goog-FieldMask':FIELDS})
    with urllib.request.urlopen(req,timeout=15) as r: return json.load(r).get('places') or []

def look(p):
    """The Google Maps entry of this lead, or None. The name and the town must both agree, so another doctor's entry is never shown."""
    if not KEY: raise ValueError('Google Maps details are off. Add GOOGLE_PLACES_KEY to .env and restart the app.')
    if not each_day.take('all'): raise ValueError('Today’s limit for Google Maps details is used up. Try again tomorrow.')
    x = p['places'][0]; town = x['city'] or x['district'] or ''
    try: found = ask(', '.join(v for v in (p['name'],x['name'] if x['name']!=p['name'] else '',x['locality'],town,x['state']) if v))
    except HTTPError as e:
        print('Google Places failed:',e.code,flush=True)
        raise ValueError({400:'Google did not accept the request. Check GOOGLE_PLACES_KEY.',403:'Google refused the key. Turn on Places API (New) and billing for it.',429:'Google’s limit is reached. Try again later.'}.get(e.code,'Google Maps did not answer. Try again.')) from None
    except (OSError,ValueError): raise ValueError('Google Maps did not answer. Try again.') from None
    best = None
    for g in found:
        name, address = str((g.get('displayName') or {}).get('text') or ''), str(g.get('formattedAddress') or '')
        if town and geo.norm(town) not in geo.norm(address): continue
        person = p['kind']=='doctor' and prospects.names_match(p['name'],name)
        place = bool(x['name']) and prospects.places_match(x['name'],name)
        if person or place:
            best = (g,name,address,bool(person)); 
            if person: break
    if not best: return None
    g, name, address, person = best
    phone = str(g.get('nationalPhoneNumber') or ''); mine = {c['value'] for c in p['contacts'] if c['type'] in ('phone','whatsapp')}
    same = bool(mine&{n['value'] for n in contacts.phones(phone)}) if phone and mine else None
    return dict(name=name,about='doctor' if person else 'facility',address=address,phone=phone,same=same,website=contacts.web(g.get('websiteUri')),rating=g.get('rating'),ratings=g.get('userRatingCount'),
                hours=[str(h) for h in ((g.get('regularOpeningHours') or {}).get('weekdayDescriptions') or [])][:7],closed={'CLOSED_PERMANENTLY':'Google says this place is permanently closed','CLOSED_TEMPORARILY':'Google says this place is closed for now'}.get(g.get('businessStatus')),url=contacts.web(g.get('googleMapsUri')))
