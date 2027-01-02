"""A stand-in for the web, the map and the models, with made-up doctors and hospitals. No request leaves the computer."""
import json, threading, time
from types import SimpleNamespace
from backend.discovery import sources
from backend.radar import deep, pages, place, recover, shape, setup

HOME = (22.5800,88.4700)
def spot(km_north,km_east=0): return HOME[0]+km_north/111.2, HOME[1]+km_east/102.7
# Made-up hospitals. "far" is 30 km north of the start.
MAP = {'Alaknanda Cancer Hospital':spot(1),'Bhagirathi General Hospital':spot(4),'Chaitanya Hospital':spot(8),'Damodar Cancer Institute':spot(30),'Sterling Hospitals Garia':spot(3),'Sterling Hospitals Behala':spot(20)}

def doctor(name,hospital='Alaknanda Cancer Hospital',specialty='Breast Surgeon',city='Kolkata',state='West Bengal',years=12,url=None,says='',signals=(),locality='',phone=None,qualifications=()):
    slug = name.lower().replace('.','').replace(' ','-'); return dict(name=name,hospital=hospital,specialty=specialty,city=city,state=state,years=years,url=url or f'https://{hospital.lower().replace(" ","")}.example.in/{slug}',says=says,signals=list(signals),locality=locality,phone=phone,qualifications=list(qualifications))
def page(d): return '\n'.join(filter(None,[f"{d['hospital']} {d['locality']} {d['city']}",f"{d['name']}, {d['specialty']}",f"{d['years']} years experience" if d['years'] else '',', '.join(d['qualifications']),f"Hospital reception {d['phone']}" if d['phone'] else '',d['says']]))
def record(d):
    return dict(name=d['name'],specialties=[d['specialty']],qualifications=d['qualifications'],expertise=[],experience_years=d['years'],experience_note='',designation='',places=[dict(name=d['hospital'],locality=d['locality'],address='',city=d['city'],state=d['state'],pin='')],former=[],
        contacts=[dict(type='phone',value=d['phone'],belongs_to='hospital',source=d['url'])] if d['phone'] else [],signals=[dict(kind=k,text=t,quote=q,url=d['url']) for k,t,q in d['signals']],evidence=[dict(field=f,url=d['url'],quote='') for f in ('name','specialty','city','facility')])

def analysis(**more):
    """A correct analysis that cites only the first piece of evidence."""
    one = [dict(text='Breast surgery is the field of work.',sources=['E1'])]; none = dict.fromkeys(('clinical_interests','publications','clinical_trials','conferences','leadership','memberships','international'),[])
    out = dict(about='This doctor is a breast surgeon. [E1]',background=dict(summary=one,**none),network=dict(summary='',collaborations=[]),technology=dict(ai_research=[],digital_initiatives=[],existing_technology=[]),
        purchase=[dict(factor=k,level='unknown',reason='',sources=[]) for k in setup.WEIGHTS['purchase']],partnership=[dict(factor=k,level='unknown',reason='',sources=[]) for k in setup.WEIGHTS['partnership']],partnership_types=[],
        match=dict(why='The field of work fits.',how_it_helps=[],gaps=[]),strategy=dict(approach_as='not clear yet',why_this_doctor='The field fits.',why_now='',recommended_approach='Ask for a short talk.',conversation_starter='May I ask about your work?',pitch='I would like to hear your view.',questions=['Which step takes the most time?'],objections=[],next_action='Call the reception.'),inferences=[],unknowns=['Budget'],to_confirm=['The branch'])
    out.update(more); return out
def levels(kind,**given):
    """Factor rows: given=(level, reason, sources)."""
    return [dict(factor=k,**dict(zip(('level','reason','sources'),given.get(k,('unknown','',[]))))) for k in setup.WEIGHTS[kind]]

def wish(**more):
    """What the model makes of a message."""
    return dict(dict(action='find',understood='',focus='',specialties=[],specialty_named=False,people='clinical',years_min=None,years_max=None,needs=[],exclude_specialties=[],exclude_places=[],location='',near_me=False,radius_km=None,reference='none',reference_text='',reference_number=None,purpose='',queries=[],question=''),**more)

BROKEN = '[fetch_url: no content could be retrieved for {} — no_result_returned. The content service returned no result for this URL.]'
def tools(pages=(),broken=(),hits=(),queries=('more about the doctor',),identity='one'):
    """A reply of the Agent API: what its search found, and what its fetch really opened."""
    return dict(status='completed',output=[dict(type='search_results',queries=list(queries),results=[dict(url=u,title='',snippet=t) for u,t in hits]),dict(type='fetch_url_results',contents=[dict(url=u,title='',snippet=t) for u,t in pages]+[dict(url=u,title='',snippet=BROKEN.format(u)) for u in broken])],output_text=json.dumps(dict(identity=identity,pages=[u for u,_ in pages])),usage=dict(cost=dict(total_cost=.05)))

class World:
    """Every outside service in one object."""
    def __init__(self,doctors,analysis=None): self.doctors, self.analysis, self.bodies, self.read, self.asked, self.lock = doctors, analysis or globals()['analysis'](), [], [], [], threading.Lock(); self.wait = self.fail = None; self.map_ok, self.extra, self.replies, self.closed, self.unlisted = True, {}, {}, {}, set(); self.data = lambda url: {}
    def __call__(self,body,timeout=0,emit=None):
        with self.lock: self.bodies.append(body)
        if self.wait: self.wait.wait(5)
        if self.fail:
            e = self.fail(body)
            if e: raise e
        if 'query' in body:
            words = ' '.join(body['query']).lower(); hits = [d for d in self.doctors if d['url'] not in self.unlisted and (d['city'].lower() in words or d['name'].lower() in words)]
            return dict(results=[dict(url=d['url'],title='',snippet=page(d)) for d in {d['url']:d for d in hits}.values()],usage=dict(cost=dict(total_cost=.005)))
        name = body['response_format']['json_schema']['name']; data = json.loads(body['input'][0]['content'])
        if name=='analysis': return dict(status='completed',output=[],output_text=json.dumps(self.analysis(data) if callable(self.analysis) else self.analysis))
        # Without a prepared reply the understanding fails, and the fixed rules of the app take over.
        if name in ('plan','judge'): out = self.replies.get(name); return dict(status='completed',output=[],output_text=json.dumps(out(data) if callable(out) else out) if out else '')
        if name=='recover': out = self.replies.get(name); return out(data) if callable(out) else out or tools()
        rows = [record(d) for d in self.doctors for g in data['pages'] if g['url']==d['url'] and d['name'] in g['text']]
        return dict(status='completed',output=[],output_text=json.dumps(dict(records=rows)))
    def searches(self): return [q for b in self.bodies if 'query' in b for q in b['query']]
    def kinds(self): return [b['response_format']['json_schema']['name'] if 'response_format' in b else 'web' for b in self.bodies]
    # ---------- pages and maps ----------
    def open(self,url):
        self.read.append(url)
        if url in self.closed: raise sources.Refused(self.closed[url])
        if url in self.extra: return dict(dict(url=url,title='',text='',anchors=[],points=[]),**self.extra[url])
        found = [d for d in self.doctors if d['url']==url]
        if not found: raise sources.Refused('the site answered 404')
        return dict(url=url,title='',text='\n'.join(page(d) for d in found),anchors=[],points=[])
    def fetch(self,url,data=None,timeout=0):
        self.asked.append((url,data))
        if not self.map_ok: raise OSError('down')
        return dict(elements=[dict(lat=a,lon=b,tags=dict(amenity='hospital',name=n)) for n,(a,b) in MAP.items()]+[dict(lat=spot(5)[0],lon=spot(5)[1],tags=dict(place='suburb',name='Lalbagan'))])
    def nominatim(self,path,**q):
        self.asked.append((path,q)); text = (q.get('q') or '').lower()
        if path=='reverse': return dict(address=dict(suburb='Lalbagan',state='West Bengal'))
        if 'lalbagan' in text or q.get('postalcode')=='700091': return [dict(lat=str(HOME[0]),lon=str(HOME[1]),name='Lalbagan',category='place',type='suburb')]
        return []
    def patches(self,patch): return [patch.object(pages,'read',self.open),patch.object(place,'fetch',self.fetch),patch.object(place,'nominatim',self.nominatim),patch.object(recover,'may_read',lambda url: 'closed.example' not in url),patch.object(deep,'read_json',lambda url: self.data(url)),patch.object(place,'time',SimpleNamespace(sleep=lambda s: None,monotonic=time.monotonic))]
