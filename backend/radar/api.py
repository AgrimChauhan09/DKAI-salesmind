"""The /radar/... requests. Each one is a small JSON action on one session. Every answer carries the complete state for the page."""
import re
from . import people, place, plan, recover, score, setup, talk, work
from .. import router
from ..discovery import geo, prospects, taxonomy

PATHS = ('open','restore','locate','set','say','state','doctor','research','mark','reference','stop','hand','close')
n_of = lambda n,w: f'{n} {w}'+('' if n==1 else 's')
def plain(text,size=300): return prospects.text(text,size)
def ids_of(s,value,most=5): return [p for i in (value if isinstance(value,list) else [value])[:most] if (p:=s.person(str(i)))]
def show(s,answer='',**more): return dict(view=s.view(),answer=answer,blocks=more.pop('blocks',[]),suggestions=more.pop('suggestions',[]),**more)
def start(s,call,who,kind,**more): s.run(call,kind,who,**more); return show(s,running=True)

def found(s):
    """The reply after a search, from counted numbers only."""
    if not s.start: return show(s,s.job.problem or 'The search was stopped before it began.')
    v = s.view(); c, j = v['counts'], s.job; what = f"within {s.radius:g} km of {s.start['label']}"; say = []
    if c['inside']: say.append(f"I found **{n_of(c['inside'],'doctor')}** with a verified place of work {what}.")
    elif j.state=='failed': say.append('The search could not finish. This does not mean that there are no doctors.')
    else: say.append(f"I found no doctor with a verified place of work {what}. Public pages do not list everyone, so there may still be some.")
    must = [w for w in v['wants'] if w['must']]; full = sum(not x['needs']['unmatched'] and not any(n['must'] for n in x['needs']['unverified']) for x in v['inside'])
    if v['wants']: say.insert(0,'I looked for: '+', '.join(w['text']+('' if w['must'] else ' (if possible)') for w in v['wants'])+(f", similar to {s.reference['name']}" if s.reference else '')+'.')
    if s.reference and s.reference.get('note') and j.more.get('ref'): say.insert(0,f"Reference: **{s.reference['name']}** ({s.reference['about']}). {s.reference['note']}\n\n")
    if c['inside'] and len(must)>1: say.append(f"{full or 'None'} of them {'match' if full>1 else 'matches'} every must-have with a source.")
    bare = [w['text'] for w in must if v['inside'] and not any(w['text'] in [n['text'] for n in x['needs']['matched']] for x in v['inside'])]
    if bare: say.append(f"No source that I read proves this for anyone inside the radius: {', '.join(bare)}. That does not mean no. Research a doctor to look deeper.")
    if c['unsure']: say.append(f"For {n_of(c['unsure'],'more doctor') if c['inside'] else n_of(c['unsure'],'doctor')}, the distance is not verified. They are listed apart.")
    if c['outside']: say.append(f"{n_of(c['outside'],'doctor')} {'is' if c['outside']==1 else 'are'} outside the radius"+(f", the nearest about {v['nearest']['km']:g} km away." if v['nearest'] else '.'))
    if c['hidden']: say.append(f"{n_of(c['hidden'],'doctor')} {'is' if c['hidden']==1 else 'are'} hidden by your filters. A missing sign on a page does not prove that it does not exist.")
    if j.problem: say.append(j.problem)
    elif j.state=='cancelled': say.append('You stopped the search, and I kept what was found.')
    bigger = next((r for r in setup.DATA['radius'] if r>s.radius),None); next_ = []
    if c['inside']>1: next_ += ['Which doctor should I visit first and why?','Compare the first three doctors' if c['inside']>2 else 'Compare the first two doctors']
    if c['inside']: next_.append('Research the first doctor')
    if bare: next_.insert(0,'Research the first three doctors')
    if j.looked: next_.append('Find more doctors')
    if bigger and c['inside']<5: next_.append(f'Increase the radius to {bigger} km')
    return show(s,' '.join(say),suggestions=next_[:4],list=True)
def ended(s):
    """A request that ended without a search: a question back, an answer, or a job for the page."""
    o = s.job.outcome; kind = o['kind']
    if kind=='locate': return show(s,do='locate')
    if kind=='chat': return hand(s,dict(ids=s.job.more.get('ids') or [],known=s.job.more.get('known')),'copilot')
    if kind=='list': return show(s,summary(s)+unknown(s),list=True)
    if kind=='choices': return referred(s)
    return show(s,o.get('answer',''),blocks=o.get('blocks',[]),suggestions=o.get('suggestions',[]))
def unknown(s):
    """What a strict filter cannot know."""
    n = sum(s.hidden(p)=='experience' and not p['experience'] for p in s.people if s.fits(p)) if any(s.filters['years'] or ()) else 0
    return f" {n_of(n,'doctor')} {'is' if n==1 else 'are'} hidden because no page gives the years of experience." if n else ''
def referred(s):
    j = s.job
    if s.reference and not s.choices and j.state=='done': return show(s,f"The reference is now **{s.reference['name']}** ({s.reference['about']}). {s.reference.get('note','')}".strip()+(' The list shows how similar each doctor is.' if s.people else ' Choose where to search, and I will look for similar doctors.'),suggestions=[] if s.people else ['Search now'],list=bool(s.people))
    if s.choices:
        shut = s.choices[0].get('closed'); intro = f'I could not open the page on {shut}, so I looked in other public sources. ' if shut else ''
        if len(s.choices)==1: p = s.choices[0]; return show(s,intro+f"Is this the doctor you mean? **{p['name']}** ({work.about(p)}). Found on {recover.names_of(people.read_urls(p)) or 'search results only'}. If not, give the hospital, city and speciality, or upload a profile screenshot.",blocks=['choices','ask_reference'])
        return show(s,intro+f"I found {n_of(len(s.choices),'doctor')} who could be meant. Choose the right one, so nobody is compared with the wrong person. If none fits, give the hospital, city and speciality.",blocks=['choices'])
    return show(s,j.problem or 'I could not confirm the reference doctor.')
def analysed(s):
    j = s.job; done = [p for i in j.new if (p:=s.person(i))]
    if not done: return show(s,(j.problem or 'The research was stopped.')+' Nothing was added to the profile.')
    lines = []
    for p in done:
        d = p['deep']; both = score.potential(p,s.target); part = lambda k,n: f"{n} potential {both[k]['points']} of 100 ({both[k]['label'].lower()}{', estimate' if both[k]['estimate'] else ', provisional' if both[k]['provisional'] else ''})" if both[k]['points'] is not None else f"{n.lower() if lines else n} potential: not enough evidence"
        lines.append(f"**{p['name']}**: {part('purchase','Purchase')}, {part('partnership','Partnership')}. Approach as {d['strategy']['approach_as']}."+(f" Not found on public pages: {', '.join(d['missing'][:6])}." if d['missing'] else ''))
    s.selected = done[-1]['id']; tail = ' These numbers show what public evidence supports. They are not a chance of a sale.'+(' '+recover.INCOMPLETE if any(p['deep']['missing'] for p in done) else '')+(' '+j.problem if j.problem else '')
    return show(s,('I researched '+('this doctor' if len(done)==1 else n_of(len(done),'doctor'))+'.\n\n'+'\n'.join('- '+l if len(done)>1 else l for l in lines))+'\n\n'+tail.strip(),blocks=[dict(kind='profile',id=done[0]['id'])] if len(done)==1 else [dict(kind='compare',rows=compare(s,done))],
        suggestions=['What should I ask in the first meeting?',f"Create a PPT and email for {done[0]['name']}",f"Explain the score of {done[0]['name']}"] if len(done)==1 else ['Who has the highest partnership potential?','Who is more suitable for a product demonstration?'])
DONE = dict(find=found,reference=referred,deep=analysed)

def compare(s,chosen):
    rows = []
    for p in chosen[:5]:
        c = s.card(p); d = p.get('deep'); rows.append(dict(c,signals={k:len([x for x in p['signals'] if x['kind']==k]) for k in people.KINDS},approach=d and d['strategy']['approach_as']))
    return rows
def best_for(s,by):
    """The doctors of the list with their score of this kind, the strongest first."""
    g = s.groups(); rows = [(p,score.potential(p,s.target)[by]) for p in g['inside']+g['unsure']]
    return sorted([r for r in rows if r[1]['points'] is not None],key=lambda r: (-r[1]['points'],r[1]['estimate']))
ASKS = re.compile(r'^\W*(?:what|how|why|when|where|should|can|could|is|are|does|do|did|will|tell|explain|prepare|draft|write|suggest|summar\w*)\b',re.I)
def direct(text,c,s):
    """A plain sales question goes straight to the copilot. Everything else is read as a wish first."""
    return bool(c.get('ids') or c.get('which') or ASKS.search(text) and (s.people or not re.search(talk.WHO,text,re.I)))

def place_it(s,text):
    at, problem = place.manual(text,s.start)
    if problem: return problem
    s.move(at)
def search(s,call,who,**more): return start(s,call,who,'find',**more)

def chosen(s,c,default=0):
    g = s.groups(); rows = g['inside']+g['unsure']
    if c.get('ids'): return ids_of(s,c['ids'])
    if c.get('which'): return [rows[i-1] for i in c['which'] if 0<i<=len(rows)]
    return ids_of(s,[s.selected]) if s.selected else rows[:default]

def say(s,text,data,call,who):
    """One chat message."""
    text = plain(text,8000); stop = router.screen(text)
    if stop: return dict(show(s,router.REFUSALS[stop]),refused=True)
    if not text: raise ValueError('Write what you are looking for.')
    if plan.outside(text): return show(s,plan.NOT_MEDICAL)
    c = talk.read(text,s); do = c['do']; ids = [p['id'] for p in ids_of(s,data.get('ids') or [])]
    if ids: c.update(ids=ids)
    if s.job and s.job.state=='running' and do not in (None,'stop'): raise work.Busy('I am still working on the last request. Wait for it, or stop it first.')
    if s.later and s.later['text']!=text: s.later = None
    if do=='stop':
        if s.job: s.job.cancel()
        return show(s,'Stopped.')
    if do=='find' and c.get('alike') and not s.reference: return show(s,'Who is the reference doctor? Give the full name with hospital and city, a link to the official profile, or a pasted biography. You can also describe the doctors you want instead.',blocks=['ask_reference'])
    if do=='reference':
        # The rest of the sentence is kept, so it still counts after the reference is clear.
        who_is, ask = talk.reference_of(c['text'])
        if ask: s.later = dict(text=text); return show(s,ask,blocks=['ask_reference'])
        return start(s,call,who,'find',text=text,ref=who_is,located=bool(data.get('located')))
    if do=='find' or s.question and do in (None,'place') or do is None and not direct(text,c,s): return start(s,call,who,'find',text=text,located=bool(data.get('located')),known=data.get('known'),ids=ids)
    if do in ('place','radius','more'):
        if c.get('km'):
            problem = resize(s,c['km'])
            if problem: return show(s,problem)
        if c.get('where'):
            problem = place_it(s,c['where'])
            if problem: return show(s,problem)
        if not s.start:
            # The page asks the browser, and then sends the same message again.
            if data.get('located'): return show(s,'I could not get your location. Type a city, area, PIN code or landmark in the filters beside the send button, and send the request again.')
            return show(s,do='locate')
        if do=='radius' and s.radius<=s.reached: return show(s,f"The radius is now {s.radius:g} km. "+summary(s),list=True)
        return search(s,call,who,goal=len(s.groups()['inside'])+10 if do=='more' else setup.RESULTS)
    if do=='filter':
        with s.lock: s.filters = dict(s.filters,**dict(c['change'],**({'exclude':list(dict.fromkeys(s.filters['exclude']+c['change']['exclude']))} if c['change'].get('exclude') else {}))); s.version += 1
        return show(s,summary(s)+unknown(s)+(' A missing sign on the pages that I read does not prove that it does not exist. Research a doctor to look deeper.' if c['change'].get('signals') else ''),list=True)
    if do=='clear': clear(s); return show(s,'All filters are off. '+summary(s),list=True)
    if do=='sort': s.sort = c['by']; s.version += 1; return show(s,f"Sorted by {work.SORTS[s.sort].lower()}.",list=True)
    if not s.people and do: return show(s,'There is no list yet. Tell me whom to find, for example “Find breast cancer surgeons within 10 km of Salt Lake, Kolkata”.')
    if do=='rank':
        rows = best_for(s,c['by']); word = dict(partnership='partnership potential',purchase='fit for a product demonstration')[c['by']]
        if not rows: return show(s,'There is not enough evidence for this score yet. Research a doctor first.')
        s.sort = c['by']; s.version += 1; top, d = rows[0]; known = sum(not v['estimate'] for _,v in rows); why = [f"{f['label']}: {f['reason']}" for f in sorted(d['factors'],key=lambda f: -(f['points'] or 0)) if f['points']][:3]
        return show(s,f"Of the {n_of(len(rows),'doctor')} in the list, **{top['name']}** has the best {word}: {d['points']} of 100 ({d['label'].lower()}), with {d['coverage']}% of the factors known.\n\n"+'\n'.join('- '+w for w in why)+'\n\nThe number shows what public evidence supports. It is not a chance of a sale.'+('' if known==len(rows) else f" {'All' if not known else len(rows)-known} of these scores are estimates from the pages that the search read. Research a doctor to check them."),blocks=[dict(kind='compare',rows=compare(s,[p for p,_ in rows]))],suggestions=[] if top.get('deep') else [f"Research {top['name']}"])
    if do=='first':
        g = s.groups(); rows = [p for p in g['inside'] if not p.get('reviewed')] or g['inside']
        if not rows: return show(s,'No doctor in the list has a verified place of work inside the radius yet. Widen the radius, or check one of the doctors with an unverified distance by phone.')
        def worth(p): d = p.get('deep'); top = max([d[k]['points'] or 0 for k in ('purchase','partnership')],default=0) if d else 0; return (-top,)+s.order(p)
        p = min(rows,key=worth); k = s.card(p); why = k['why'][:3]+[f"{k['distance']['km']:g} km away in a straight line"]
        return show(s,f"Start with **{p['name']}**"+(f" at {k['hospital']}" if k['hospital'] else '')+'.\n\n'+'\n'.join('- '+w for w in why)+('' if p.get('deep') else '\n\nThis order uses only the match, the evidence and the distance. The purchase and partnership potential are estimates until you research this doctor.'),blocks=[dict(kind='card',id=p['id'])],suggestions=[] if p.get('deep') else [f"Research {p['name']}"])
    if do is None: return hand(s,dict(ids=[p['id'] for p in chosen(s,c)] if c.get('ids') or c.get('which') or s.selected else [],known=data.get('known')),'copilot')
    rows = chosen(s,c)
    if not rows: return show(s,'Which doctor do you mean? Give the name or the number in the list.')
    if do=='pitch': return hand(s,dict(ids=[rows[0]['id']],known=data.get('known')),'pitch')
    if do=='compare':
        if len(rows)<2: return show(s,'I need at least two doctors in the list to compare.')
        return show(s,f"Here are {len(rows[:5])} doctors side by side."+('' if all(p.get('deep') for p in rows[:5]) else ' Purchase and partnership potential are estimates until a doctor is researched.'),blocks=[dict(kind='compare',rows=compare(s,rows))],suggestions=[] if all(p.get('deep') for p in rows[:5]) else ['Research the first three doctors'])
    if do=='explain': p = rows[0]; s.selected = p['id']; return show(s,f"This is how the score of **{p['name']}** is built. Each factor has a fixed weight, and the app adds the points.",blocks=[dict(kind='explain',id=p['id'])])
    if do=='mark':
        for p in rows[:5]: p[c['key']] = True
        s.version += 1; return show(s,f"{', '.join(p['name'] for p in rows[:5])}: {'marked as reviewed' if c['key']=='reviewed' else 'saved'}.")
    if do=='alike': return like(s,rows[0],call,who)
    if do=='deep':
        todo = [p for p in rows[:3] if not p.get('deep')] or rows[:1]
        if len(rows)==1 and todo[0].get('deep') and not re.search(r'\b(?:again|further|more)\b',text,re.I): s.selected = rows[0]['id']; return show(s,f"I have already researched {rows[0]['name']} in this session.",blocks=[dict(kind='profile',id=rows[0]['id'])])
        return start(s,call,who,'deep',ids=[p['id'] for p in todo])
    raise ValueError('I did not understand that.')

def summary(s):
    v = s.view(); c = v['counts']; text = f"{n_of(c['inside'],'doctor')} {'is' if c['inside']==1 else 'are'} inside {s.radius:g} km with a verified place of work"+(f", and {c['unsure']} {'has' if c['unsure']==1 else 'have'} an unverified distance" if c['unsure'] else '')+'.'
    return text+(f" The nearest one outside is about {v['nearest']['km']:g} km away." if not c['inside'] and v['nearest'] else '')
def clear(s):
    with s.lock: s.filters = dict(verified=False,fresh=False,signals=[],specialties=[],roles=[],exclude=[],avoid=[],years=()); s.version += 1
def resize(s,km):
    """A new radius. Returns a problem as text, or None. Nothing is searched here."""
    if type(km) not in (int,float) or not 1<=km<=500: return 'Choose a radius between 1 and 500 km.'
    with s.lock: s.radius = float(km); s.version += 1
    s.measure()
def set_reference(s,data,call,who):
    """A typed, pasted or uploaded reference. With a place, the search for similar doctors follows at once."""
    text, later = data.get('text'), (s.later or {}).get('text'); f = data.get('file')
    if isinstance(f,dict): who_is, ask = plan.upload(f.get('name'),f.get('data')), None
    else: who_is, ask = talk.reference_of(text)
    if ask: return show(s,ask,blocks=['ask_reference'])
    if who_is.get('name') and plan.outside(str(text)): return show(s,plan.NOT_DOCTOR)
    known = talk.named(s,'Dr '+who_is['name']) if who_is.get('name') and not who_is.get('hospital') else None
    if known: return like(s,known,call,who)
    if s.start or later: return start(s,call,who,'find',ref=who_is,text=later,kept=True,located=bool(data.get('located')))
    return start(s,call,who,'reference',**who_is)
def like(s,p,call,who):
    """Doctors like one in the list. The wishes of the earlier search end here, and the field follows the reference."""
    with s.lock: s.reference, s.choices, s.plan = work.refer(p), [], None; s.sort = 'match'; s.version += 1
    thin = '' if len({x['kind'] for x in p['signals']})>1 else ' Little is known about this doctor yet, so the comparison is provisional. Research the doctor to make it better.'
    if s.start and s.reached<s.radius: return start(s,call,who,'find',ref=dict(person=p),kept=True)
    return show(s,f"The list is now compared with **{p['name']}**.{thin}",suggestions=['Find more doctors'],list=True)
def hand(s,data,to):
    """Pass checked facts to the Sales Copilot, or to the presentation and email writer."""
    rows = ids_of(s,data.get('ids') or [])
    if to=='pitch':
        if not rows: raise ValueError('Choose a doctor first.')
        p = rows[0]
        if p['identity']=='conflict': return show(s,f"Sources disagree about who {p['name']} is, so I will not write to them yet. Research the doctor first.")
        s.selected = p['id']; return dict(show(s),do='chat',action='pitch',doctor=talk.doctor(p,s),profile=talk.brief([p],s)['profile'],known=None)
    if not rows: g = s.groups(); rows = (g['inside']+g['unsure'])[:6]
    if len(rows)==1: s.selected = rows[0]['id']
    return dict(show(s),do='chat',action='leads' if rows else 'chat',**(talk.brief(rows,s,data.get('known') if isinstance(data.get('known'),list) else []) if rows else dict(profile='',known=None)))

def handle(action,data,owner,call,who='all'):
    """One request, and a packed copy of the session for the chat when something may have changed."""
    out = act(action,data,owner,call,who)
    if action in ('open','close','doctor') or out.get('running') or out.get('same'): return out
    try: return dict(out,saved=work.pack(work.get(data.get('session'),owner)))
    except (TypeError,ValueError) as e: print('A Doctor Radar chat could not be packed:',type(e).__name__,flush=True); return out
def act(action,data,owner,call,who='all'):
    """call reaches the search and the models, or is None when a key is missing."""
    if action=='open':
        s = work.new(owner); return show(s)
    if action=='restore': return show(work.restore(data.get('session'),owner,data.get('saved')))
    s = work.get(data.get('session'),owner)
    if action=='close': work.close(s.id,owner); return {}
    if action=='state':
        j = s.job; done = bool(j) and j.state!='running'
        # An unchanged list is not sent again while the page waits.
        if j and not done and data.get('version')==s.version: return dict(same=True,job=j.view())
        return dict((ended if j.outcome and j.state!='cancelled' else DONE[j.kind])(s) if done else show(s),running=bool(j) and not done)
    if action=='stop':
        if s.job: s.job.cancel()
        return show(s)
    if action=='doctor':
        p = s.person(str(data.get('id')))
        if not p: raise ValueError('This doctor is not in the list any more.')
        s.selected = p['id']
        with s.lock: return dict(doctor=s.profile(p))
    if action=='mark':
        rows = ids_of(s,data.get('ids'))
        if data.get('key') not in ('reviewed','saved') or not rows: raise ValueError('Choose a doctor first.')
        with s.lock:
            for p in rows: p[data['key']] = data.get('on') is not False
            s.version += 1
        return show(s)
    if action=='hand': return hand(s,data,'pitch' if data.get('to')=='pitch' else 'copilot')
    if action=='say': return say(s,data.get('text'),data,call,who)
    if s.job and s.job.state=='running': raise work.Busy('I am still working on the last request. Wait for it, or stop it first.')
    if action=='locate':
        if data.get('text'):
            at, problem = place.manual(data['text'],s.start)
            if problem: raise ValueError(problem)
        else:
            at = place.gps(data.get('at'))
            if not at: raise ValueError('This position is outside India or not valid. Type your city or area instead.')
        s.move(at); return show(s)
    if action=='set':
        if data.get('radius') is not None:
            problem = resize(s,data['radius'])
            if problem: raise ValueError(problem)
        if data.get('focus') in dict(setup.MEDICAL_FOCUS):
            s.focus = data['focus']; s.version += 1
            # Another area asks for other doctors. What was wished besides the area stays.
            if s.focus in setup.TARGETS: s.aim(s.focus); s.plan = s.plan and dict(s.plan,target=s.focus,stated=True,names=[],narrow=[],queries=[],wants=plan.wants(s.focus,True,[],s.plan['years'],s.plan['needs']))
        if data.get('drop') and s.plan:
            with s.lock: s.plan = dict(s.plan,wants=[w for w in s.plan['wants'] if w['id']!=data['drop']]); s.version += 1
            if data['drop']=='specialty': s.filters['specialties'] = []
        if data.get('sort') in work.SORTS: s.sort = data['sort']; s.version += 1
        if data.get('clear'):
            k = data['clear']
            if k=='all': clear(s)
            elif k in s.filters: s.filters = dict(s.filters,**{k:False if isinstance(s.filters[k],bool) else []}); s.version += 1
        s.measure(); return show(s)
    if action=='reference':
        if data.get('clear'): s.reference, s.choices = None, []; s.version += 1; return show(s)
        if data.get('ideal'): s.reference, s.choices = work.ideal(s.target), []; s.sort = 'match'; s.version += 1; return show(s)
        if data.get('choice'):
            p = next((c for c in s.choices if c['id']==data['choice']),None)
            if not p: raise ValueError('Choose one of the doctors in the list.')
            s.choices = []; s.sort = 'match'; s.version += 1; later = (s.later or {}).get('text')
            # The person is clear now. Missing facts are looked up, and the search for similar doctors follows when a place is known.
            if s.start or later: return start(s,call,who,'find',ref=dict(person=p),text=later,kept=True,located=bool(data.get('located')))
            return start(s,call,who,'reference',person=p)
        if data.get('id'):
            rows = ids_of(s,data['id'])
            if not rows: raise ValueError('This doctor is not in the list any more.')
            return like(s,rows[0],call,who)
        return set_reference(s,data,call,who)
    if action=='research':
        rows = ids_of(s,data.get('ids'),3)
        if not rows: raise ValueError('Choose a doctor first.')
        return start(s,call,who,'deep',ids=[p['id'] for p in rows])
    raise ValueError('Unknown request.')
