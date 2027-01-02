"""The deep look at one doctor, only when the rep asks for it: collect evidence, let the model judge it, check every claim, and work out the scores here."""
import json, re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from pydantic import ValidationError
from . import pages as web, people, recover, score, setup, shape
from .. import leads, router
from ..discovery import contacts, evidence, geo, jobs, prospects, research, sources, taxonomy

MOST, ITEM = 46, 900   # pieces of evidence for the model, and characters in one piece
papers = jobs.Cache(120,setup.CACHE_MINUTES*60)
ABOUT_HOSPITAL = {'digital','facility','recent','need'}   # factors that a page about the hospital may support

def questions(p,target):
    """Two requests with five searches each. The name and hospital are always in them, so pages about a namesake are rarer."""
    x = p['places'][0]; n = '"'+re.sub(r'^(?:dr|prof)\.?\s+','Dr ',p['name'],flags=re.I)+'"'; spot = x['name'] or x['city']; t = setup.TARGETS[target]
    return [[f"{n} {spot} {(p['specialties'] or [''])[0]} profile",f"{n} {x['city']} publications research {t['study']}",f"{n} conference speaker faculty {t['study']}",f"{n} head of department director award association",f"{n} clinical trial investigator {t['study']}"],
            [f"{n} artificial intelligence machine learning {t['study']}",f"{n} {spot} interview",f"{n} collaboration advisory board industry",f"{x['name'] or x['city']+(' cancer hospital' if t['cancer'] else ' hospital')} artificial intelligence digital technology new system",f"{x['name'] or x['city']+' hospital'} {t['field']} department technology launch partnership"]]

def same_place(p,name):
    """Does an institute in a research database belong to this doctor?"""
    mine = [n for n in [*(x['name'] for x in p['places']),*p['former']] if n]; a = setup.entry_of(name)
    return any(a and a is setup.entry_of(n) or prospects.places_match(n,name) for n in mine)
def read_json(url):
    old = papers.get(url)
    if old is None: old = json.loads(sources.get(url,timeout=15)[2].decode('utf8','replace')); papers.put(url,old)
    return old

def research_papers(p):
    """Papers and co-authors from OpenAlex. Only an author record that lists this doctor's hospital counts, because names repeat."""
    name = re.sub(r'^(?:dr|prof)\.?\s+','',p['name'],flags=re.I); rows = read_json('https://api.openalex.org/authors?search='+quote(name)+'&per-page=10').get('results') or []
    hits = [a for a in rows if prospects.names_match(name,a.get('display_name'))=='same' and any(same_place(p,(x.get('institution') or {}).get('display_name') or '') for x in a.get('affiliations') or [])]
    if not hits: return [], [], f"{'No author with this name' if not rows else 'No author with this name and hospital'} was found in OpenAlex, so papers by others with the same name are left out."
    out, team = [], {}
    for a in hits[:2]:
        key = a['id'].rsplit('/',1)[-1]
        for w in read_json(f'https://api.openalex.org/works?filter=author.id:{key}&sort=publication_date:desc&per-page=25').get('results') or []:
            title = re.sub(r'\s+',' ',re.sub(r'<[^>]+>|\$+|[\^_](?=\{)|[{}]','',str(w.get('title') or ''))).strip(' “”"')
            if not title or len(out)>=25: continue
            # A paper is this doctor's only when the paper itself gives the hospital for this author.
            me = next((s for s in w.get('authorships') or [] if str((s.get('author') or {}).get('id','')).endswith(key)),{}); sure = any(same_place(p,i.get('display_name') or '') for i in me.get('institutions') or [])
            if not sure: continue
            venue = ((w.get('primary_location') or {}).get('source') or {}).get('display_name') or ''; url = contacts.web(w.get('doi') or w.get('id'))
            out.append(dict(title=title[:300],year=w.get('publication_year'),venue=venue[:120],url=url,cited=w.get('cited_by_count') or 0,ai=bool(setup.AI.search(title))))
            for s in w.get('authorships') or []:
                other = s.get('author') or {}
                if other.get('id') and not other['id'].endswith(key):
                    t = team.setdefault(other['id'],dict(name=str(other.get('display_name'))[:100],place=next((i['display_name'] for i in s.get('institutions') or [] if i.get('display_name')),''),papers=0,url=url)); t['papers'] += 1
    team = sorted(team.values(),key=lambda t: -t['papers'])
    return out, [t for t in team if t['papers']>1][:10] or team[:5], ''
def trials(p):
    """Studies at ClinicalTrials.gov that name this doctor and this doctor's hospital or city."""
    name = re.sub(r'^(?:dr|prof)\.?\s+','',p['name'],flags=re.I); out = []
    for s in read_json('https://clinicaltrials.gov/api/v2/studies?query.term='+quote(f'"{name}"')+'&pageSize=10').get('studies') or []:
        m = s.get('protocolSection') or {}; c = m.get('contactsLocationsModule') or {}; i = m.get('identificationModule') or {}; sponsor = m.get('sponsorCollaboratorsModule') or {}
        named = [(o.get('name'),o.get('affiliation') or '') for o in c.get('overallOfficials') or []]+[(q.get('name'),l.get('facility') or '') for l in c.get('locations') or [] for q in l.get('contacts') or []]+[((sponsor.get('responsibleParty') or {}).get('investigatorFullName'),(sponsor.get('responsibleParty') or {}).get('investigatorAffiliation') or '')]
        if any(n and prospects.names_match(name,re.split(r',',n)[0])=='same' and same_place(p,place) for n,place in named) and re.fullmatch(r'NCT\d{8}',str(i.get('nctId'))): out.append(dict(title=str(i.get('briefTitle'))[:300],id=i['nctId'],status=str((m.get('statusModule') or {}).get('overallStatus') or '').replace('_',' ').lower(),url='https://clinicaltrials.gov/study/'+i['nctId']))
    return out

def pieces(name,text,most):
    """The part of a page about this person, in pieces that are short enough to cite."""
    part = ' '.join(l.strip() for l in research.section(name,text).split('\n') if l.strip()); out = []
    while part and len(out)<most:
        cut = part[:ITEM]; end = max(cut.rfind('. '),cut.rfind('; ')) if len(part)>ITEM else len(cut); end = end+1 if end>ITEM//2 else len(cut); out.append(cut[:end].strip()); part = part[end:].strip()
    return [o for o in out if len(o)>25]

def collect(call,p,target,budget,cancelled,say,desk=None,stage=None,keep=None):
    """All evidence for one doctor: [{id, about, kind, url, text}], plus papers, co-authors, studies and notes on what could not be used."""
    notes, found, x = [], {}, p['places'][0]
    def search(words): return research.web(call,words,budget)
    with ThreadPoolExecutor(4) as pool:
        asked = [pool.submit(search,w) for w in questions(p,target)]; lib, reg = pool.submit(research_papers,p), pool.submit(trials,p); wrong = None
        for f in asked:
            try:
                for u,t in f.result().items(): found[u] = '\n'.join(filter(None,(found.get(u),t)))
            except Exception as e: wrong = e; notes.append('One web search did not work, so some evidence may be missing.')
        if wrong and not found and isinstance(wrong,research.Stop): raise wrong
        try: works, team, why = lib.result(); notes += [why] if why else []
        except Exception as e: works, team = [], []; notes.append('The research database did not answer, so papers may be missing.')
        try: studies = reg.result()
        except Exception as e: studies = []; notes.append('The clinical trial register did not answer.')
    say(f"Found {len(found)} pages, {len(works)} papers and {len(studies)} registered studies that may be about {p['name']}")
    known = prospects.urls(p); names = lambda t: bool(research.section(p['name'],t)); first = [u for u in [*known,*found] if u in known or names(found.get(u,''))]
    opened, refused = web.read_all(first[:14]+[u for u in found if u not in first][:4],cancelled,16)
    # A faculty CV or profile that the hospital's list links to is the best single source.
    more = list(dict.fromkeys(h for u in known if u in opened for h in web.own_page(opened[u],p['name'],lambda a,b: prospects.names_match(a,b)=='same')))[:3]
    if more: extra, no = web.read_all(more,cancelled,12); opened.update(extra); refused += no
    places = [y['name'] for y in p['places'] if y['name']]; left = 0; rescued = dict(keep or {}); rescued = {u:t for u,t in rescued.items() if recover.belongs(p,t)}
    whole = {u:'\n'.join(filter(None,(opened.get(u,{}).get('text',''),found.get(u,''),rescued.get(u,'')))) for u in {**found,**opened,**rescued}}
    # Facts that are still missing, and sources that disagree, get up to two rounds of wider research. Each round asks only for what is still open.
    gaps = []
    if desk:
        desk.refused(refused); mine_ = lambda: '\n'.join(research.section(p['name'],t) for u,t in whole.items() if (u in known or u in more or u in opened or u in rescued) and recover.belongs(p,t)); facts = lambda: [g for g in recover.gaps(p,mine_()+(' research paper' if works else '')) if not (g=='ai' and any(w['ai'] for w in works))]
        gaps = facts(); clash = [c['why'] for c in p['conflicts'] if c['field'] not in ('phone','email')]
        while (gaps or clash) and desk.can(70):
            if stage: stage('recover')
            say(recover.STATUS); got = {u:t for u,t in desk.look([recover.clue(p)],gaps,verify=clash,read=[*opened,*rescued]).items() if recover.belongs(p,t)}; clash = []
            fresh = {u:t for u,t in got.items() if u not in rescued}; rescued.update(got); whole.update({u:'\n'.join(filter(None,(t,whole.get(u,'')))) for u,t in fresh.items()}); now = facts()
            if not fresh or now==gaps: break
            gaps = now
        if desk.problem: notes.append(desk.problem)
    items = []
    def add(about,kind,url,text,seen=True):
        text = ' '.join(l for l in str(text).split('\n') if not router.INJECTION.search(l)).strip()
        for c in contacts.phones(text): text = text.replace(c['show'],'')
        text = re.sub(r'[\w.+-]+@[\w-]+\.[\w.-]+','',text)
        if text and len(items)<MOST: items.append(dict(id=f'E{len(items)+1}',about=about,kind=kind,url=url,text=text[:ITEM],opened=seen))
    for s in p['signals'][:12]: add('doctor',sources.kind_of(s['url']),s['url'],s['quote'],research.key(s['url']) not in p.get('unread',()) or s['url'] in opened or s['url'] in rescued)
    rank = lambda u: (u not in more,u not in rescued,u not in known,sources.kind_of(u) not in ('hospital','government','association'),sources.kind_of(u) in ('directory','profile'))
    for u in sorted(whole,key=rank):
        text = whole[u]
        if not names(text): continue
        # A page about someone else with the same name is left out: it must also give the hospital, or the city with the specialty.
        mine = u in known or u in more or u in rescued or any(evidence.on_page('facility',n,text) for n in places) or bool(x['city'] and evidence.on_page('city',x['city'],text) and any(evidence.on_page('specialty',s,text) for s in p['specialties']))
        if not mine: left += 1; continue
        for t in pieces(p['name'],text,5 if u in more or u in known else 3 if u in rescued else 2): add('doctor','faculty file' if u.lower().endswith('.pdf') else sources.kind_of(u),u,t,u in opened or u in rescued)
        if len(items)>=MOST-16: break
    if left: notes.append(f"{left} page{'s' if left>1 else ''} about a person with the same name could not be tied to this doctor, so {'they are' if left>1 else 'it is'} not used.")
    for w in sorted(works,key=lambda w: (not w['ai'],-(w['year'] or 0)))[:10]: add('doctor','research paper',w['url'],f"Author of the paper “{w['title']}”"+(f", {w['venue']}" if w['venue'] else '')+(f", {w['year']}" if w['year'] else '')+'.')
    for t in team[:4]: add('doctor','research paper',t['url'],f"Wrote {t['papers']} of the recent papers together with {t['name']}"+(f" ({t['place']})" if t['place'] else '')+'.')
    for t in studies[:5]: add('doctor','clinical trial register',t['url'],f"Named in the registered study “{t['title']}” ({t['id']}), status: {t['status']}.")
    for u,text in whole.items():
        if places and not names(text) and any(evidence.on_page('facility',n,text[:3000]) for n in places):
            lines = [l.strip() for l in text.split('\n') if re.search(r'\bAI\b|artificial intelligence|digital|robot\w*|technolog\w*|software|electronic (?:medical|health) record',l,re.I) and 40<len(l.strip())<700][:2]
            for l in lines: add('hospital',sources.kind_of(u),u,l,u in opened or u in rescued)
    return dict(items=items,papers=works,team=team,trials=studies,notes=notes,read=len(opened)+len(rescued),refused=len(refused),gaps=gaps,rescued=rescued)

def product_facts(target):
    """What the model may say about DKAI: the official catalogue, and for a product that is not on the website only that fact."""
    t = setup.TARGETS[target]
    return dict(selected=dict(name=t['product'],confirmed=t['listed'],note=t['note']),official=[dict(name=q['name'],facts=q['facts'],status=taxonomy.availability(k)['label']) for k,q in leads.PRODUCTS.items() if k in ('platform',target)],limits=leads.CATALOG['limits'])

def consult(call,body,form,budget,limit,what='The analysis'):
    """One question with a strict form. The Agent API first, and the OpenAI model when it fails or returns something broken. Returns (form, which service)."""
    ways = ([('Perplexity Agent API',dict(body,service='agent',model=setup.MODEL,reasoning=dict(effort='low')))] if setup.MODEL else [])+[('OpenAI',dict(body,model=research.READ_MODEL))]; wrong = None
    for name,b in ways:
        try: return form.model_validate_json(re.sub(r'^\s*```(?:json)?|```\s*$','',research.text_of(research.ask(call,b,budget,limit)).strip())), name
        except (ValidationError,ValueError) as e: wrong = ValueError(what+' came back in a form that I cannot check.'); print('Radar reply not usable:',name,type(e).__name__,flush=True)
        except research.Stop as e:
            if budget.cancelled.is_set() or budget.left()<=0 or budget.used>=budget.calls_left: raise
            wrong = e; print('Radar request refused:',name,flush=True)
        except OSError as e: wrong = ValueError('The analysis service did not answer.'); print('Radar request failed:',name,type(e).__name__,getattr(e,'code',''),flush=True)
    raise wrong

def analyse(call,p,ev,target,reference,place,budget):
    """One request to the model. The Agent API first, and the OpenAI model when it fails or returns something broken. Returns (Analysis, which service)."""
    data = dict(doctor=dict(name=p['name'],specialties=p['specialties'],qualifications=p['qualifications'],experience_years=p['experience'],designation=p['designation'],places=[dict(name=x['name'],city=x['city']) for x in p['places']],conflicts=[c['why'] for c in p['conflicts'] if c['field'] not in ('phone','email')]),
        evidence=[dict(id=e['id'],about=e['about'],source=e['kind']+('' if e['opened'] else ' (search result, page not opened)'),text=e['text']) for e in ev['items']],reference=reference,product=product_facts(target),search=place,factors=dict(purchase=setup.LABELS['purchase'],partnership=setup.LABELS['partnership']),today=str(datetime.now(timezone(timedelta(hours=5,minutes=30))).date()))
    body = dict(instructions=setup.SYSTEM,input=[dict(role='user',content=json.dumps(data,ensure_ascii=False))],max_output_tokens=9000,response_format=dict(type='json_schema',json_schema=dict(name='analysis',schema=shape.SCHEMA)))
    return consult(call,body,shape.Analysis,budget,110)

# ---------- checking ----------
MARK = re.compile(r'\s*[\[(]E\d+(?:\s*(?:[,;]|and)\s*E\d+)*[\])]')   # the model sometimes writes its source numbers into the text
def unmark(x):
    if isinstance(x,str): return MARK.sub('',x)
    if isinstance(x,list): return [unmark(v) for v in x]
    return {k:unmark(v) for k,v in x.items()} if isinstance(x,dict) else x
NUMBER = re.compile(r'\d[\d,.]*\d|\d'); MONEY = re.compile(r'(?:₹|\brs\.?|\binr\b|\$|%)',re.I)
PROMISE = re.compile(r'guarant\w*|proven to|\bFDA\b|\bCE[- ]mark\w*|HIPAA|\bcertified\b|clinically validated|already used (?:by|in|at)|our (?:clients|customers)|trusted by|\d+ ?%|never miss\w*|replace (?:you|the doctor|doctors)',re.I)
HONEST = re.compile(r"\b(?:no|not|cannot|can't|don't|do not|without|ask|confirm|check|whether)\b",re.I)
def numbers(text): return {n.replace(',','').rstrip('.') for n in NUMBER.findall(text)}
def sentences(text): return [s for s in re.split(r'(?<=[.!?])\s+',' '.join(str(text or '').split())) if s]
def spoken(text,target,most=900):
    """Text for the rep to say. A sentence with a promise, a contact or a made-up ability of an unlisted product is taken out."""
    t = setup.TARGETS[target]; able = re.compile(r'\b(?:model|tool|product|ai)\b[^.]{0,60}\b(?:detects?|predicts?|diagnos\w+|classif\w+|finds|identif\w+|analy[sz]es|reads|flags|reduces|improves|saves)\b',re.I)
    keep = [s for s in sentences(text) if not (PROMISE.search(s) and not HONEST.search(s)) and not (not t['listed'] and t['find'].search(s) and able.search(s) and not HONEST.search(s)) and not contacts.phones(s) and not contacts.emails(s) and not router.INJECTION.search(s)]
    return ' '.join(keep)[:most].strip()

def check(a,p,ev,target,reference_score):
    """The analysis as the page shows it. Claims without a real source, and numbers that the source does not have, are dropped and counted."""
    index, gone = {e['id']:e for e in ev['items']}, [0]; about_ids = re.findall(r'E\d+',' '.join(MARK.findall(a.about))); a = shape.Analysis.model_validate(unmark(a.model_dump()))
    def proof(text,ids,own=True):
        """The cited evidence when it can carry the sentence, otherwise nothing."""
        rows = [index[i] for i in dict.fromkeys(ids) if i in index]
        if own: rows = [e for e in rows if e['about']=='doctor']
        said = ' '.join(e['text'] for e in rows); return rows if rows and numbers(text)<=numbers(said) and not contacts.phones(text) and not contacts.emails(text) else []
    def claims(rows,own=True,most=8):
        out = []
        for c in rows:
            e = proof(c.text,c.sources,own)
            if not e or not c.text.strip(): gone[0] += 1; continue
            e = sorted(e,key=lambda i: not i['opened']); out.append(dict(text=c.text.strip()[:400],weak=not any(i['opened'] for i in e),sources=[dict(id=i['id'],url=i['url'],kind=i['kind'],quote=i['text'][:220],hospital=i['about']=='hospital') for i in e[:3]]))
        return out[:most]
    fit = score.full_fit(p,target)
    def factors(kind,rows):
        given, out = {f.factor:f for f in rows}, []
        for key in setup.WEIGHTS[kind]:
            # How well the specialty fits is worked out by the app from checked facts, not judged by the model.
            if key in ('product','domain'): out.append(score.row(kind,key,*fit)); continue
            f = given.get(key); rows_ = proof(f.reason,f.sources,key not in ABOUT_HOSPITAL) if f and f.level!='unknown' else []
            if f and f.level!='unknown' and not rows_: gone[0] += 1
            out.append(score.row(kind,key,setup.LEVELS[f.level],f.reason.strip()[:300]+('' if any(e['opened'] for e in rows_) else ' (Seen only in a search result. Confirm it.)'),[e['url'] for e in rows_]) if rows_ else score.row(kind,key,None,'Not known from public pages. Ask in the meeting.'))
        return score.total(out)
    b, s = a.background, a.strategy; said = lambda t,n=900: spoken(t,target,n)
    replies = {o.case:said(o.reply,500) for o in s.objections}; prepared = setup.DATA['objections']
    buy, partner = factors('purchase',a.purchase), factors('partnership',a.partnership)
    types = [dict(type=t.type,why=t.why.strip()[:300],sources=[e['url'] for e in r[:3]]) for t in a.partnership_types if (r:=proof(t.why,t.sources))]; gone[0] += len(a.partnership_types)-len(types)
    about = ' '.join(x for x in sentences(a.about) if numbers(x)<=numbers(' '.join(e['text'] for e in ev['items'])+f" {p['experience'] or ''}".replace('.0','')) and not contacts.phones(x))[:700]
    q = leads.PRODUCTS[target if target in leads.PRODUCTS else 'platform']
    out = dict(about=about,about_sources=[dict(id=i,url=index[i]['url'],kind=index[i]['kind'],quote=index[i]['text'][:220],hospital=False) for i in dict.fromkeys(about_ids) if i in index][:3],background={k:claims(getattr(b,k)) for k in type(b).model_fields},
        network=dict(summary=said(a.network.summary,500) if ev['team'] or a.network.collaborations else 'No verified collaboration was found on public pages.',collaborations=claims(a.network.collaborations),team=ev['team']),
        technology=dict(ai_research=claims(a.technology.ai_research),digital_initiatives=claims(a.technology.digital_initiatives,False),existing_technology=claims(a.technology.existing_technology,False)),
        papers=ev['papers'][:12],trials=ev['trials'],purchase=buy,partnership=partner,types=types[:5] if partner['points'] is not None else [],
        match=dict(product=setup.TARGETS[target]['product'],listed=setup.TARGETS[target]['listed'],note=setup.TARGETS[target]['note'],why=said(a.match.why,600),helps=[t for v in a.match.how_it_helps if (t:=said(v,240))][:5],gaps=[v.strip()[:240] for v in a.match.gaps][:5],official=dict(name=q['name'],url=q['url'])),
        strategy=dict(approach_as=s.approach_as,why=said(s.why_this_doctor,600),why_now=said(s.why_now,400),approach=said(s.recommended_approach,600),starter=said(s.conversation_starter,500),pitch=said(s.pitch,1100),questions=[t for v in s.questions if (t:=said(v,240))][:7],next=said(s.next_action,400)),
        objections=[dict(case=k,label=prepared[k]['label'],reply=replies.get(k) or prepared[k]['reply']) for k in shape.CASES],
        inferences=[v.strip()[:300] for v in a.inferences if numbers(v)<=numbers(' '.join(e['text'] for e in ev['items']))][:6],unknowns=[v.strip()[:240] for v in a.unknowns][:8],confirm=[v.strip()[:240] for v in a.to_confirm][:8],
        notes=ev['notes']+([f"{gone[0]} statement{'s' if gone[0]>1 else ''} of the model had no source that supports {'them' if gone[0]>1 else 'it'}, so {'they were' if gone[0]>1 else 'it was'} removed."] if gone[0] else []),
        sources=[dict(id=e['id'],url=e['url'],kind=e['kind'],about=e['about'],quote=e['text'][:300],opened=e['opened']) for e in ev['items']],missing=[recover.FIELDS[g] for g in ev.get('gaps',[])],wider=recover.names_of(ev.get('rescued',{})),removed=gone[0])
    return research.clean(out)
