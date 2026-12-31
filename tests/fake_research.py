"""A stand-in for the Search API and the model, with made-up people on example.in pages. No request leaves the computer."""
import json, re, threading

FIRST = ['Asha','Bhavin','Chirag','Devika','Eshan','Falguni','Girish','Hetal','Ishaan','Jignesh','Kavita','Lalit','Manisha','Nikhil','Omkar','Pallavi','Rakesh','Sejal','Tejas','Urvi','Vikram','Yamini','Zubin','Anjali','Bharat','Chetna','Dhruv','Ekta','Farhan','Gauri']
LAST = ['Desai','Trivedi','Solanki','Bhatt','Rana','Chauhan','Vyas','Joshi','Parmar','Dave','Kothari','Modi','Nair','Iyer','Kulkarni','Reddy','Banerjee','Mehta','Shah','Pillai']

def person(n,specialty='Cardiologist',city='Vadodara',state='Gujarat',pin='390007',**more):
    """One made-up doctor whose page states every value."""
    name = f'Dr {FIRST[n%30]} {LAST[(n*7+n//30)%20]}'; host = f'https://clinic{n}.example.in/'
    d = dict(name=name,specialty=specialty,city=city,state=state,pin=pin,years=8+n%25,role='owner',phone=f'98250{10000+n*37}',email=f'care@clinic{n}.example.in',clinic=f'{LAST[n%20]} Care Clinic {n}',type='Clinic',ownership='private',url=host,beds=None,locality='Alkapuri')
    d.update(more); return d

def page(d):
    say = {'owner':'Owner and founder','director':'Director','visiting':'Visiting consultant'}.get(d['role'],'')
    return '\n'.join(filter(None,[f"{d['clinic']} - private clinic",f"{d['name']}, {d['specialty']}",say,f"{d['years']} years experience" if d['years'] else '',f"Phone {d['phone']}" if d['phone'] else '',d['email'] or '',f"{d['beds']} beds" if d['beds'] else '',f"{d['locality']}, {d['city']} {d['pin']}, {d['state']}"]))

def record(d,ref=''):
    ev = [dict(field=f,url=d['url'],quote='') for f in ('name','specialty','city','facility','role','experience','ownership')]
    contacts = [dict(type='phone',value=d['phone'],belongs_to='clinic',source=d['url'])] if d['phone'] else []
    if d['email']: contacts.append(dict(type='email',value=d['email'],belongs_to='clinic',source=d['url']))
    return dict(ref=ref,kind='doctor',name=d['name'],specialties=[d['specialty']],qualifications=[],expertise=[],experience_years=d['years'],experience_note='',registration='',council='',designation='',
        facility=dict(name=d['clinic'],type=d['type'],ownership=d['ownership'],owner_name='',roles=[d['role']] if d['role'] else [],address='',locality=d['locality'],city=d['city'],district='',state=d['state'],pin=d['pin'],beds=d['beds'],branches=None,staff=None,services=[],accreditation=[],website=d['url'],timings='',software='',registration='',teleconsult=None),contacts=contacts,evidence=ev)

def reply(rows,pages,cost=.01,status='completed'):
    return dict(status=status,output=[dict(type='search_results',results=[dict(id=i,url=u,title='',snippet=t) for i,(u,t) in enumerate(pages.items(),1)]),dict(type='message',content=[dict(type='output_text',text=json.dumps(rows))])],usage=dict(total_tokens=1000,cost=dict(total_cost=cost)))

class Service:
    """Give it a list of people. Each search returns the next ones that match the place and are not in the skip list."""
    def __init__(self,people,each=8,wait=None,fail=None):
        self.people, self.each, self.wait, self.fail, self.bodies, self.lock = people, each, wait, fail or (lambda n: None), [], threading.Lock()
        self.given = set()
    def __call__(self,body,timeout=0,emit=None):
        with self.lock: self.bodies.append(body); n = len(self.bodies)
        if self.wait: self.wait.wait(5)
        error = self.fail(n)
        if error: raise error
        if 'query' in body: return self.find(body)
        name = body['response_format']['json_schema']['name']; data = json.loads(body['input'][0]['content'])
        if name in ('search','command'): return dict(output=[],output_text='{}')
        if 'check' in data:
            found = [(c['ref'],d) for c in data['check'] for d in self.people if d['name']==c['name']]
            return reply(dict(records=[record(d,ref) for ref,d in found]),{d['url']:page(d) for _,d in found})
        if 'pages' in data:
            # Reads only what it was given, like the real model must.
            seen = [d for d in self.people for g in data['pages'] if g['url']==d['url'] and d['name'] in g['text'] and d['name'] not in data['skip']]
            return reply(dict(records=[record(d) for d in seen]),{})
        with self.lock:
            out = [d for d in self.people if d['name'] not in data['skip'] and d['url']+d['name'] not in self.given and (d['city'].lower() in data['place'].lower() or d['state'].lower()==data['place'].split(', ')[-1].lower() and d.get('wide'))][:min(self.each,data['want'])]
            self.given |= {d['url']+d['name'] for d in out}
        return reply(dict(records=[record(d) for d in out]),{d['url']:page(d) for d in out})
    def find(self,body):
        """The Search API: pages only, and no names or facts of its own."""
        with self.lock:
            named = [d for d in self.people if any(d['name'] in q for q in body['query'])]
            if named: return dict(results=[dict(url=d['url'],title=d['name'],snippet=page(d)) for d in named])
            place = ' '.join(body['query']).lower(); out = [d for d in self.people if d['url'] not in self.given and d['city'].lower() in place][:min(self.each,body['max_results'])]
            self.given |= {d['url'] for d in out}
        return dict(results=[dict(url=d['url'],title=d['name'],snippet=page(d)) for d in out],usage=dict(cost=dict(total_cost=.005)))
