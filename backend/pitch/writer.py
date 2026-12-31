"""What the slides and the email say. A complete draft comes from the checked content file, and the model adapts it to the specialty.
Each sentence of the model is checked. What fails is written once more, and then the draft stays."""
import json, re
from datetime import datetime
from .. import config, leads, session
from ..discovery import evidence, research, taxonomy
from . import design, draw, site

PROMPT = (config.CONTENT/'pitch.txt').read_text(encoding='utf8'); BOOK = site.BOOK
item = lambda **kw: dict(kw)
LINE = item(name=34,text=95,icon=12)
# The parts of every slide: a number is the longest text, a pair is a list of up to so many items. Every slide is drawn and tested at these lengths.
SHAPE = dict(cover=dict(title=62,subtitle=130),
    about=dict(title=58,lead=190,facts=(item(name=20,text=34,icon=12),3),items=(item(name=28,text=80,icon=12),4)),
    support=dict(title=58,lead=112,items=(item(name=36,text=115),3)),
    challenges=dict(title=58,lead=112,items=(item(name=36,text=100),4)),
    solutions=dict(title=58,lead=112,items=(item(tool=12,problem=100),3)),
    how=dict(title=58,lead=112,ask=190,get=(80,3)),
    case=dict(title=58,situation=210,steps=(item(name=22,text=110),3),work=130,gain=130),
    day=dict(title=58,lead=112,before=(82,3),during=(82,3),after=(82,3)),
    platform=dict(title=58,lead=112,items=(LINE,5)),features=dict(title=58,lead=112,spot=dict(name=34,text=190),items=(LINE,4)),
    models=dict(title=58,lead=112,groups=(item(name=30,items=(item(name=34,text=62,icon=12,state=10),3)),4)),imaging=dict(title=58,lead=112,items=(item(name=34,text=95,icon=12,state=10),4)),
    clinic=dict(title=58,lead=112,flow=(item(name=14,icon=12),5),items=(item(name=28,text=75,icon=12),4),app=dict(name=28,text=75)),
    benefits=dict(title=58,lead=112,rows=(item(task=22,today=52,dkai=64),5),gains=(item(name=34,text=75),4)),
    why=dict(title=58,lead=112,items=(item(name=36,text=100,icon=12),4),safety=230),
    demo=dict(title=58,text=210,agenda=(62,3)))
ADAPT = ('cover','support','challenges','solutions','how','case','day','benefits','demo')   # the rest is the same for every doctor
MAIL = dict(subject=90,body=1800); PLACE = dict(facility=90,city=40,source=6)
SAFE_MAIL = dict(subject='How DKAI could help your {field}practice',body='I am writing because DKAI builds tools for the kind of work that you do every day as a {who}.\n\nDKAI Health answers clinical questions and shows its sources. It also prepares a draft note from the conversation with the patient, so there is less to write after clinic hours. You check everything, and the decision stays with you.\n\nThe attached presentation explains in simple words what DKAI does and how a day with it could look.\n\nWould you have 20 minutes for a short demo in the next two weeks? Just reply with a day and time that suit you.')

BUZZ = re.compile(r'revolution\w*|cutting[- ]edge|state[- ]of[- ]the[- ]art|game[- ]chang\w*|seamless\w*|leverag\w*|\bunlock\w*|\bdelv\w*|synerg\w*|empower\w*|transform(?:ative|ing|s)?\b|next[- ]gen\w*|world[- ]class|best[- ]in[- ]class|unparalleled|\bharness\w*|\belevat\w*|streamlin\w*|holistic|paradigm|ever[- ]evolving|finds you well|in today.s'
    r'|\benhanc\w*|\boptimi[sz]\w*|\bcomprehensive\w*|\brobust\w*|\bfacilitat\w*|\butili[sz]\w*|\bensur\w*|\bprecis\w*|\baccura\w*|\binnovat\w*|\bstate-of|\bsolutions?\b|\bworkflow integration|\bmultidisciplinary|\bmulti-?modal\w*|\bSLMs?\b|\bVLMs?\b|\bLLMs?\b|\bRAG\b|\balgorithm\w*|\bretriev\w*|\bgrounded\b|\binfo\b|\bconsults\b|\bpost-?op\b|\bdata\b|\bwastes?\b|;',re.I)
CLAIM = re.compile(r'guarant\w*|proven to|\bFDA\b|\bCE[- ]mark\w*|HIPAA|\bcertified\b|\breplac\w+ (?:you|the doctor|doctors|a doctor|your judg\w+)|\b(?:DKAI|it|AI|tool) (?:\w+ )?(?:diagnos|confirm)\w*|\bconfirm\w* (?:the |a |your )?(?:diagnos|classif|tumou?r)\w*|eliminat\w*|never miss\w*|error[- ]free|trusted by|our (?:clients|customers)|other (?:neurosurgeons|doctors|hospitals|clinics|surgeons|practices) (?:use|are using|have|already)|testimonial|\bEHR\b|\bEMR\b|\bPACS\b|\bHIS\b|integrat\w+ (?:with|into)|\bROI\b|return on investment|[%₹$]|per ?cent|\bsav(?:e|es|ing) (?:you )?(?:\w+ ){0,3}(?:hours?|minutes?|days?|money|lakhs?|crores?|rupees)|\bsaves (?:you|time|doctors)\b|\b(?:twice|double|triple|half) (?:the|as|your)',re.I)
# Functions that the official pages do not give, or not in a form that we may promise.
NOT_OURS = re.compile(r'\binsurance|\blab orders?|whats ?app|\bwearable|\brobot|\bnavigat\w+|\b3d\b|\bpredict\w*|\bdetect\w*|\balert\w*|\bautomatic\w*|\bmonitors?\b|\bvoice command|\blanguages?\b|\bhindi\b|\bgujarati\b|\boffline\b|\bintegrat\w+|\bsyncs?\b|\boperating (?:room|theatre)|\bintra-?operative|\bsurgical plan\w*|\bremote monitoring|\bpharmacy\b|\btranslat\w+',re.I)
PAST = re.compile(r'as (?:we )?discussed|when we (?:met|spoke)|(?:following up on|after) our|(?:great|nice|good|pleasure) (?:meeting|speaking|talking)|as you (?:told|mentioned|said)',re.I)
# Telegram style: a sentence that starts with a bare noun, such as "Recorder captures your talk".
BARE = re.compile(r'^(?:recorder|patient|doctor|tool|reception|receptionist|front desk|clinic|assistant|system|surgeon|specialist|platform|app|nurse) (?:is|was|has|captures?|listens|drafts|receives|gets|checks|confirms|shows|sends|makes|reviews|opens|turns|returns|comes|arrives|needs|asks|helps|keeps|gives|talks|records the|enters|adds|sees)\b',re.I)
LOOSE = re.compile(r'\b(?:and|or|the|a|an|of|with|for|to|by|from|into|your|their|its|which|as|per|but)[ .,;:]*$',re.I)
COMMON = set('i ai dkai dr doctor tech technologies health may would could the a an we you your our it this that these those what where who how when why which if in on for and but or not no one two three four each every is are do does can from with at to of as by after before during next first then there here clinic hospital soap who mri ct ecg opd icu india january february march april june july august september october november december monday tuesday wednesday thursday friday saturday sunday x-ray ray abha tb bp ent ivf'.split())

plain = evidence.plain
def tidy(text):
    """Typography that a person would use: no long dashes, no exclamation marks, one kind of space. Nothing is ever cut off."""
    text = re.sub(r'\s*[—–]\s*(?=\d)','-',str(text)) if re.search(r'\d\s*[–—]\s*\d',str(text)) else re.sub(r'\s*[—–]\s*',', ',str(text))
    return '\n\n'.join(' '.join(p.split()) for p in re.split(r'\n\s*\n',draw.printable(text.replace('!','.').replace('**','')))).strip()
def short(text,most): text = tidy(text); return text if len(text)<=most else text[:most].rsplit(' ',1)[0].rstrip(' ,;:')
def calm(text):
    """"Common Neurosurgery Challenges" becomes "Common neurosurgery challenges". Names and abbreviations keep their capitals."""
    w = text.split(); caps = [x for x in w[1:] if re.fullmatch(r"[A-Z][a-z’'-]{2,}[:,]?",x)]
    return text if len(caps)<2 or len(caps)<len([x for x in w[1:] if len(x)>3])*.6 else ' '.join([w[0]]+[x.lower() if x in caps and x!='Health' else x for x in w[1:]])

def conform(value,shape,name=''):
    """Text from the model or from a saved chat, brought into the known form. Anything unknown or too long is dropped, not cut."""
    if isinstance(shape,int):
        t = tidy(value) if isinstance(value,(str,int,float)) and not isinstance(value,bool) else ''; return t if len(t)<=shape else ''
    if isinstance(shape,tuple):
        return [conform(v,shape[0]) for v in value[:shape[1]]] if isinstance(value,list) else []
    value = value if isinstance(value,dict) else {}
    return {k:conform(value.get(k),s) for k,s in shape.items()}
def filled(row): return bool(row) if isinstance(row,(str,list)) else all(v for k,v in row.items() if k not in ('icon','state'))

def schema(shape):
    if isinstance(shape,int): return dict(type='string')
    if isinstance(shape,tuple): return dict(type='array',items=schema(shape[0]))
    return dict(type='object',additionalProperties=False,required=list(shape),properties={k:schema(v) for k,v in shape.items()})
def limits(shape):
    if isinstance(shape,int): return round(shape*.9)
    return limits(shape[0]) if isinstance(shape,tuple) else {k:limits(v) for k,v in shape.items()}

# ---------- products ----------
def close(text):
    """The catalogue rule for a specialty that a text names, such as "Neurosurgery AI"."""
    found = leads.rule('categories',text)
    return found if found and found['match']!='.' and found['fit'] is not None else None

def choose(text,doctor,memory=None,old=()):
    """Which products the pitch is about. A product or specialty that the rep names comes first."""
    said = text
    for name in (doctor['name'],doctor['facility'],doctor['city']):
        if name: said = re.sub(re.escape(name),' ',said,flags=re.I)
    alone = bool(re.search(r'\b(?:only|just|solely|sirf)\b',said,re.I)); named = taxonomy.product(said) if re.search(r'\b(?:focus\w*|about|on|for|only|use|include|add|recommend|with|instead)\b',said,re.I) else None
    if not named and re.search(r'\bfocus\w*|\bonly\b|\binstead\b',said,re.I) and (r:=close(said)): named = next((k for k in r['products'] if k!='platform'),None)
    if named:
        if re.search(r'\b(?:also|add|include|too|as well)\b',said,re.I) and old and named not in old: return tuple([k for k in old if k!='platform'][:1]+[named,'platform'])
        return (named,) if alone or named=='platform' else (named,'platform')
    if old: return tuple(old)
    found = leads.match(dict(category=doctor['specialty']),memory); rule = close(doctor['specialty']) or {}
    keys = [k for k in found['keys'] if k!='platform' and rule.get('fits',{}).get(k,found['fit'] or 0)>=.5][:2]
    keys.sort(key=lambda k: site.standing(k)=='research')   # what can be used now comes before research
    return tuple(keys+(['platform'] if 'platform' in found['keys'] or not keys else []))
def lead_tool(products):
    """The tool that the "how it works" and example slides explain. A research tool only when the rep asked for nothing else."""
    return products[0] if len(products)==1 else next((k for k in products if site.standing(k)!='research'),'platform')

def field(specialty): return BOOK['fields'].get(specialty,'')
def cards(products):
    """The three tools of the solutions slide: those of the specialty first, then what every doctor uses."""
    main = lead_tool(products); own = [k for k in products if k!='platform']; own.sort(key=lambda k: k!=main)
    ready, later = [k for k in own if site.standing(k)!='research' or k==main], [k for k in own if site.standing(k)=='research' and k!=main]
    return (ready+['answers','recorder','desk'][:3-len(own)]+later)[:3] if len(own)<3 else own[:3]
TOOLS = dict(recorder=('Conversation Recorder','mic'),answers=('Answers with sources','book'),desk=('Clinic desk','calendar'))
def tool(key):
    if key in TOOLS: t = BOOK['draft'][key]; return dict(name=TOOLS[key][0],icon=TOOLS[key][1],what=t['what'],problem=t['problem'],official='Part of DKAI Health',state='available')
    t = BOOK['products'][key]; return dict(name=t['area'],icon=t['icon'],what=t['what'],problem=t['problem'],official=leads.PRODUCTS[key]['name'],state=site.standing(key))

def base(doctor,products):
    """A complete presentation without the model: correct for any doctor, and already about the right tools."""
    f, D, K = field(doctor['specialty']), BOOK['draft'], BOOK['deck']; main = BOOK['products'][lead_tool(products)]
    word = lambda t: ' '.join(t.replace('{field}',f).split()); keep = lambda rows: [r for r in rows if site.holds(r)]; use = cards(products)
    out = {k:{a:word(b) if isinstance(b,str) else b for a,b in D[k].items()} for k in ('cover','support','challenges','solutions','how','case','day','benefits','demo')}
    out['solutions']['items'] = [dict(tool=k,problem=tool(k)['problem']) for k in use]
    out['how'] = dict(out['how'],ask=main['ask'],get=main['get']); out['case'] = dict(out['case'],**{k:main[k] for k in ('situation','steps','work','gain')})
    for k in ('about','platform','features','imaging','models','clinic','why'): out[k] = {a:keep(b) if isinstance(b,list) else b for a,b in K[k].items()}
    rest = [k for k in leads.PRODUCTS if k in BOOK['products'] and k!='platform' and k not in use and site.holds(BOOK['products'][k])]
    row = lambda k: dict(name=BOOK['products'][k]['area'],text=BOOK['products'][k]['short'],icon=BOOK['products'][k]['icon'],state=site.standing(k)); groups = {}
    for k in rest:
        if BOOK['products'][k]['group']: groups.setdefault(BOOK['products'][k]['group'],[]).append(row(k))
    if new:=site.new_tools(): groups['New from DKAI'] = new
    out['models']['groups'] = [dict(name=g,items=r[:3]) for g,r in groups.items()][:4]
    # A product with an "image" text reads pictures too, so it has a place on the imaging slide.
    out['imaging']['items'] = [dict(row(k),**BOOK['products'][k].get('image',{})) for k in sorted(rest,key=lambda k: 'image' in BOOK['products'][k]) if not BOOK['products'][k]['group'] or 'image' in BOOK['products'][k]][:4]
    return {k:conform(v,SHAPE[k]) for k,v in out.items()}

def orders(content,products):
    """Which slides this pitch has. A slide without enough content is left out."""
    skip = {'features','models','imaging','clinic'} if len(products)==1 and products[0]!='platform' else set()
    if len(content['models']['groups'])<2: skip.add('models')
    if len(content['imaging']['items'])<2: skip.add('imaging')
    return [k for k in design.ORDER if k not in skip]

# ---------- checking ----------
def stems(text): return {w[:5] for w in re.findall(r'[a-z]{5,}',text.lower())}
def digits(text): return set(re.findall(r'\d+(?:\.\d+)?',text.replace(',','')))
def texts(v): return [v] if isinstance(v,str) else [t for x in (v.values() if isinstance(v,dict) else v) for t in texts(x)] if isinstance(v,(dict,list)) else []
SPEAKS = ('support','day','case.steps','case.work','case.gain','how.get','benefits.rows','benefits.gains','demo.agenda')   # here the text says what DKAI does

class Check:
    def __init__(self,ctx):
        self.ctx, self.problems, d = ctx, [], ctx['doctor']; book = ' '.join(texts([ctx['base'],BOOK['draft'],BOOK['deck'],BOOK['products']]))
        self.world = ' '.join([*(f['text'] for f in ctx['facts']),*ctx['tools'].values(),*(leads.PRODUCTS[k]['name'] for k in ctx['tools']),book,d['name'],d['specialty'],d['facility'],d['city'],*ctx['told_us']])
        self.words = COMMON|set(re.findall(r"[a-z0-9]+",self.world.lower())); self.numbers = digits(self.world)
        self.known = stems(book+' '+' '.join(ctx['tools'].values())+' '+d['specialty']+' '+field(d['specialty'])+' '+' '.join(ctx['told_us'])); self.last = (evidence.name_words(d['name']) or [''])[-1]
    def bad(self,where,text,why): self.problems.append(f'{where}: "{text[:110]}" {why}'); return False
    def plainly(self,where,text,mail=False):
        """Rules for every sentence: finished, simple, no invented number or name, no hype and no promise."""
        if m:=(BUZZ.search(text) or CLAIM.search(text) or NOT_OURS.search(text)): return self.bad(where,text,f'uses "{m[0]}", which is not allowed. Say it in a simpler or more modest way.')
        if LOOSE.search(text): return self.bad(where,text,'is not a finished phrase.')
        if where.split('.')[-1] not in ('title','subject') and BARE.search(text): return self.bad(where,text,'leaves out small words such as "the". Write a whole, natural sentence.')
        if (m:=PAST.search(text)) and not self.ctx['told_us']: return self.bad(where,text,'suggests earlier contact.')
        example = where in ('how.ask','case.situation')
        if new:=digits(re.sub(r'\b(?:15|20|30)[- ]minutes?\b','',text))-self.numbers:
            if not example: return self.bad(where,text,f'has a number without a source: {", ".join(sorted(new))}.')
        if any(len(s.split())>(30 if mail else 24) for s in re.split(r'(?<=[.?])\s+',text)): return self.bad(where,text,'has a sentence that is too long. Use two short ones.')
        if mail and len(self.last)>2 and re.search(r'\b'+re.escape(self.last)+r'\b',text,re.I): return self.bad(where,text,'repeats the name of the doctor. Write "you".')
        if not mail:
            if '?' in text and where!='how.ask': return self.bad(where,text,'asks the doctor a question.')
            if len(self.last)>2 and re.search(r'\b'+re.escape(self.last)+r'\b',text,re.I): return self.bad(where,text,'speaks about the doctor by name.')
            if where.startswith('challenges') and re.search(r'\byour?\b',text,re.I): return self.bad(where,text,'speaks about this doctor, but challenges are general.')
            if re.search(r'\byour (?:\w+ ){0,2}(?:experience|qualifications?|degrees?|training|awards?|fellowship|reputation|publications?)\b|\b\d+ years\b',text,re.I): return self.bad(where,text,'repeats the career of the doctor.')
        # A capital letter inside a sentence marks a name. It must come from a fact, a product or the doctor's details.
        for s in re.split(r'(?<=[.?:])\s+|\n+',text):
            for w in re.findall(r"(?<=[\s(])[A-Z][A-Za-z0-9]+",s):
                if w.lower() not in self.words and w.lower().rstrip('s') not in self.words: return self.bad(where,text,f'names "{w}", which is in no source.')
        return True
    def ours(self,where,text):
        """A sentence about DKAI uses the words of the official text. Many new words mean a new function."""
        own = stems(text); new = own-self.known
        return True if len(own)<3 or len(new)<=len(own)*.45 else self.bad(where,text,'says something about DKAI that is not in the material.')

def verify(out,ctx,parts):
    """Keep what passes. Returns (content with gaps, problems)."""
    c = Check(ctx); good, seen = {}, set()
    def look(where,value,shape):
        if isinstance(shape,dict): return {k:look(f'{where}.{k}',(value if isinstance(value,dict) else {}).get(k),s) for k,s in shape.items()}
        if isinstance(shape,tuple):
            rows = []
            for v in (value if isinstance(value,list) else [])[:shape[1]]:
                r = look(where,v,shape[0]) if isinstance(shape[0],int) else {k:look(where+('' if k in ('name','task') else '.'+k),(v if isinstance(v,dict) else {}).get(k),s) for k,s in shape[0].items()}
                rows.append(r if filled(r) else ('' if isinstance(shape[0],int) else {}))
            return rows
        key = where.split('.')[-1]; t = tidy(value) if isinstance(value,str) else ''
        if key=='tool': return t
        if not t: c.problems.append(f'{where}: the text is missing.'); return ''
        if len(t)>shape: c.bad(where,t,f'has {len(t)} characters, but at most {round(shape*.95)} fit. Write a shorter complete text.'); return ''
        t = calm(t); phrase = key in ('title','subject') or where in ('support.items','challenges.items','case.steps','benefits.rows','benefits.gains','benefits.rows.today','benefits.rows.dkai','demo.agenda','how.get')
        t = t.rstrip('.') if phrase and t.count('. ')==0 else t if t[-1] in '.?' else t+'.'
        if not c.plainly(where,t): return ''
        if where.startswith(SPEAKS) and not where.endswith(('.title','.lead','.today')) and not c.ours(where,t): return ''
        if len(t)>40 and plain(t) in seen: c.bad(where,t,'stands on two slides.'); return ''
        seen.add(plain(t)); return t
    for name in parts: good[name] = look(name,out.get(name),SHAPE[name])
    if 'email' in out:
        mail = conform(out['email'],dict(subject=140,body=3000)); keep = []
        if not c.plainly('email.subject',mail['subject'],True): mail['subject'] = ''
        for p in mail['body'].split('\n\n'):
            s = [x for x in re.split(r'(?<=[.?])\s+',p) if c.plainly('email.body',x,True)]
            if s and not re.match(r'(?:dear|hello|hi|regards|best|warm|sincerely|thank you,|thanks,)\b[^.?]{0,40}$',p,re.I): keep.append(' '.join(s))
        mail['body'] = '\n\n'.join(keep)
        if not re.search(r'attach\w*|presentation|slides',mail['body'],re.I): c.problems.append('email.body: it does not mention the attached presentation.')
        if len(mail['body'].split())<55: c.problems.append('email.body: it is too short after the checks.')
        good['email'] = mail
    return good, c.problems

WHOLE = dict(how=('ask','get'),case=('situation','steps','work','gain'))   # one story: all of it from one hand, or the draft
def merge(new,old,name):
    """The model's slide on top of the draft. A gap keeps the draft's text for exactly that place, so no slide is ever half empty."""
    out = {}
    for k,before in old.items():
        got = new.get(k)
        if isinstance(before,list):
            rows = [(g if g and filled(g) else b) for g,b in zip([*(got or []),*[None]*len(before)],before)]+[g for g in (got or [])[len(before):] if g and filled(g)]
            out[k] = rows if name!='solutions' else [dict(tool=b['tool'],problem=next((g['problem'] for g in got or [] if g and g.get('tool')==b['tool'] and g.get('problem')),b['problem'])) for b in before]
        elif isinstance(before,dict): out[k] = {a:(got or {}).get(a) or b for a,b in before.items()}
        else: out[k] = got or before
    if name in WHOLE and any(not new.get(k) or (isinstance(new[k],list) and (len(new[k])<len(old[k]) or not all(map(filled,new[k])))) for k in WHOLE[name]): out.update({k:old[k] for k in WHOLE[name]})
    names = [plain(r.get('name','')) for r in out.get('items') or [] if isinstance(r,dict)]
    if name!='solutions' and len(set(names))<len(names): out['items'] = old['items']
    return out

# ---------- writing ----------
def ask(call,model,ctx,parts,mail,wait=90,**more):
    shape = {k:SHAPE[k] for k in parts}; spec = schema(shape) if parts else dict(type='object',additionalProperties=False,required=[],properties={})
    if ctx['facts'] and not (ctx['doctor']['facility'] and ctx['doctor']['city']) and not more.get('current'): spec['properties']['place'] = schema(PLACE); spec['required'] = [*spec['required'],'place']
    if mail: spec['properties']['email'] = schema(MAIL); spec['required'] = [*spec['required'],'email']
    data = dict(doctor={k:ctx['doctor'][k] for k in ('name','specialty','facility','city')},facts=[dict(id=f['id'],text=f['text']) for f in ctx['facts']],told_us=ctx['told_us'],
        tools=[dict(tool=k,name=tool(k)['name'],what=tool(k)['what'],status=site.STATES[tool(k)['state']]) for k in cards(ctx['products'])],product=ctx['tools'].get(lead_tool(ctx['products']),''),
        draft={k:ctx['base'][k] for k in parts},email_draft=draft_mail(ctx['doctor'])['body'] if mail else '',limits=limits(shape),**{k:v for k,v in more.items() if v})
    body = dict(model=model,instructions=PROMPT,input=[dict(role='user',content=json.dumps(data,ensure_ascii=False))],max_output_tokens=7000,temperature=.8 if more.get('fresh') else .3,response_format=dict(type='json_schema',json_schema=dict(name='pitch',schema=spec)))
    out = json.loads(research.text_of(call(body,wait)))
    if not isinstance(out,dict): raise ValueError('The answer could not be read.')
    return out

def draft_mail(doctor):
    f = field(doctor['specialty']); return {k:v.format(field=f+' ' if f else '',who=(doctor['specialty'] or 'doctor').lower()) for k,v in SAFE_MAIL.items()}
def adapted(products):
    """What the model writes in a first version. For a specialty tool, "how it works" and the example are already about that specialty."""
    return ADAPT if lead_tool(products)=='platform' else tuple(k for k in ADAPT if k not in WHOLE)

def write(call,model,ctx,parts,mail,emit,old=None,**more):
    """Adapt, check, repair once, and keep the draft where the text did not pass. Returns (content, email, points not solved)."""
    emit(dict(step='Writing the email' if not parts else 'Writing the slides and the email' if mail else 'Writing the slides'))
    out = ask(call,model,ctx,parts,mail,**more); emit(dict(step='Checking every sentence')); placed(out.get('place'),ctx); good, problems = verify(out,ctx,parts)
    if problems:
        print('Pitch check:',len(problems),'points to fix',flush=True)
        # Only the parts with a problem are written again.
        again = [p for p in parts if any(x.startswith(p+'.') for x in problems)]; letter = mail and any(x.startswith('email.') for x in problems)
        try:
            new = ask(call,model,ctx,again,letter,30,**dict(more,current={k:out.get(k) for k in [*again,*(['email'] if letter else [])]},problems=problems[:40]))
            better, left = verify(new,ctx,again)
            for k in again: good[k] = merge(better[k],merge(good[k],ctx['base'][k],k),k) if k not in WHOLE else better[k] if merge(better[k],ctx['base'][k],k)[WHOLE[k][0]]!=ctx['base'][k][WHOLE[k][0]] else good[k]
            if letter and len(better['email']['body'].split())>=min(55,len(good['email']['body'].split())): good['email'] = dict(better['email'],subject=better['email']['subject'] or good['email']['subject'])
            problems = left
        except (ValueError,KeyError,TypeError,OSError) as e: print('Pitch repair skipped:',type(e).__name__,flush=True)   # the first text is still good
        for p in problems: print('  kept the draft for',p[:170],flush=True)
    before = dict(ctx['base'],**{k:v for k,v in (old or {}).get('content',{}).items() if k in ctx['base']}); content = {k:merge(good[k],before[k],k) for k in parts}; letter = None
    if mail:
        spare = (old or {}).get('email') or draft_mail(ctx['doctor']); got = good['email']
        letter = dict(subject=got['subject'] or spare['subject'],body=got['body'] if len(got['body'].split())>=40 else spare['body'])
        if not re.search(r'attach\w*|presentation|slides',letter['body'],re.I): letter['body'] += '\n\nI have attached a short presentation with more detail.'
    return content, letter, len(problems)

def placed(found,ctx):
    """The hospital and city, when the rep did not give them. Both must stand on the same page as the doctor's name."""
    p = conform(found,PLACE); text = next((f['text'] for f in ctx['facts'] if f['id']==p['source'] and f['url']),'')
    for key in ('facility','city'):
        if p[key] and not ctx['doctor'][key] and evidence.on_page(key,p[key],text): ctx['doctor'][key] = p[key]

# ---------- who sends it ----------
def person(me=None):
    """The salesperson: the logged-in account, or else the one in .env. Nothing here is guessed, and an account has no job title."""
    if me and me.get('name'): return {k:me.get(k) or '' for k in ('name','phone','email')}
    return config.SENDER if config.SENDER.get('name') else {}
def signed(mail,doctor,me=None):
    """The greeting and signature are added here, so the names are always right."""
    last = re.sub(r'^\s*(?:dr|prof)\b\.?\s*','',doctor['name'],flags=re.I).split(); c, p = site.contact(), person(me)
    rows = [p['name'],p.get('title')] if p else []; rows += ['DKAI Technologies',' | '.join(filter(None,(p.get('phone') or c['phone'],p.get('email') or c['email']))),'https://dkaitech.com']
    return dict(subject=mail['subject'],body=f"Dear Dr. {last[-1] if last else ''},\n\n{mail['body']}\n\nKind regards,\n"+'\n'.join(filter(None,rows)))
def unsigned(mail): return dict(subject=mail['subject'],body=re.sub(r'\n\nKind regards,\n.*$','',re.sub(r'^Dear [^\n]*\n\n','',mail['body']),flags=re.S))

def estimate(memory):
    n = session.numbers((memory or {}).get('numbers')); keys = ('visits_per_day','minutes_saved','working_days')
    if not all(n.get(k) for k in keys): return {}
    a, b, c = (n[k] for k in keys); f = lambda x: f'{x:,.1f}'.rstrip('0').rstrip('.')
    return dict(hours=f(a*b*c/60),sum=f'{f(a)} patients a day × {f(b)} minutes × {f(c)} days, divided by 60')
ART = (('network',r'neuro|brain|psych|spine'),('pulse',r'cardi|heart|emerg|critical|intensiv|anaesth|anesth|physician|pulmo|chest'),('scan',r'gyn|obstet|radio|sono|ortho|bone|urolog|fetal|fertil'))
def picture_for(specialty): return next((k for k,w in ART if re.search(w,specialty,re.I)),'wave')
def month(): return datetime.now().strftime('%B %Y')

# ---------- the saved form ----------
def clean(value):
    """A pitch that comes back from the page with a request. Everything is checked again, because the chat is kept outside the server."""
    if not isinstance(value,dict) or not isinstance(value.get('doctor'),dict): return None
    one = lambda v,n: short(v,n) if isinstance(v,str) else ''; rows = lambda k: value[k] if isinstance(value.get(k),list) else []
    d = value['doctor']; doctor = dict({k:one(d.get(k),90) for k in ('name','specialty','facility','city')},sources=[u[:400] for u in (d.get('sources') if isinstance(d.get('sources'),list) else [])[:8] if isinstance(u,str) and re.match(r'https?://',u)])
    keys = list(dict.fromkeys(k for k in rows('products') if isinstance(k,str) and k in leads.PRODUCTS))[:3] or ['platform']
    if not doctor['name']: return None
    # Presentations from before the new structure are drawn in the new one. Their old texts are not reused.
    old = value.get('v')!=2; given = {} if old or not isinstance(value.get('content'),dict) else value['content']; start = base(doctor,keys); content = {}
    for k in design.ORDER:
        kept = conform(given.get(k),SHAPE[k]); content[k] = merge(kept,start[k],k) if k in ADAPT or not isinstance(given.get(k),dict) else {a:(b if not isinstance(b,list) else [r for r in b if filled(r)]) or start[k][a] for a,b in kept.items()}
    may = orders(content,keys); want = [] if old else rows('order'); order = [k for k in design.ORDER if k in want and (k in may or k in given)] or may
    e = value.get('estimate') if isinstance(value.get('estimate'),dict) else {}; mail = value.get('email') if isinstance(value.get('email'),dict) else {}
    facts = [dict(id=f"F{i+1}",text=one(f.get('text'),700),url=f['url'][:400] if isinstance(f.get('url'),str) and re.match(r'https?://',f['url']) else '') for i,f in enumerate(rows('facts')[:16]) if isinstance(f,dict)]
    return dict(v=2,doctor=doctor,products=keys,content=content,order=order,design=value.get('design') if value.get('design') in design.LOOKS else 'clinical',art=picture_for(doctor['specialty']),date=one(value.get('date'),30) or month(),
        estimate={k:one(e.get(k),120) for k in ('hours','sum')} if e.get('hours') else {},told_us=[one(t,160) for t in rows('told_us')[:6] if isinstance(t,str)],
        facts=facts,email=dict(subject=' '.join(str(mail.get('subject') or '').split())[:150],body=str(mail.get('body') or '').replace('\r','')[:6000]))
def drawn(spec,me=None): return design.slides(dict(spec,contact=site.contact(),person=person(me),flow=BOOK['flow'],cards=[dict(tool(i['tool']),problem=i['problem']) for i in spec['content']['solutions']['items'] if i['tool'] in TOOLS or i['tool'] in BOOK['products']]))
