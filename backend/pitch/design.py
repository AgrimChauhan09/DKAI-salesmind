"""The slides themselves. Each kind of slide has its own layout, and three designs change colours, type and the cover."""
from .draw import H, ICONS, W, Slide, art, field_icon, icon_for, photo, width, ASSETS

LOOKS = dict(
    clinical=dict(label='Clinical teal',head='sans',dark=False,cover='split',colors=dict(ink='141414',paper='FFFFFF',main='0E4F4A',tint='EAF3F1',soft='7CC4BA',accent='C4A35A',muted='4A5754',line='C9D6D3',on='FFFFFF',icon='0E4F4A')),
    midnight=dict(label='Midnight',head='sans',dark=True,cover='full',colors=dict(ink='F3F7F6',paper='0F1A19',main='16524C',tint='1B2B29',soft='7CC7BD',accent='D8B96F',muted='B7C6C3',line='36504C',on='FFFFFF',icon='7CC7BD')),
    editorial=dict(label='Editorial black and gold',head='serif',dark=False,cover='paper',colors=dict(ink='1A1A1A',paper='FFFFFF',main='1D1D1B',tint='F4F4F5',soft='D3B878',accent='C4A35A',muted='505050',line='D4D4D2',on='FFFFFF',icon='7A5F22')))
ORDER = ('cover','about','support','challenges','solutions','how','case','day','platform','features','models','imaging','clinic','benefits','why','demo')
# What stays when the rep asks for fewer slides, most important first.
KEEP = ('cover','demo','solutions','day','platform','benefits','about','why','case','how','clinic','support','challenges','models','features','imaging')
NAMES = dict(cover='Cover',about='Introducing DKAI',support='How DKAI can support the practice',challenges='Everyday challenges',solutions='AI for the specialty',how='How it works',case='Example from practice',day='A day with DKAI',platform='DKAI Health platform',features='AI features',models='Other specialty AI',imaging='Imaging AI',clinic='Clinic management',benefits='Time and business benefits',why='Why DKAI',demo='Demo invitation and contact')
STATES = dict(available='Available',rollout='Access on request',gated='Access on request',research='In research')
SMALL = 'AI gives support. The doctor checks every result and decides.'
L, R = .75, W-.75   # margins
FULL = R-L; TOP = 2.05

def logo(s,x,y,h,white): s.picture((ASSETS/('logo-white.png' if white else 'logo.png')).read_bytes(),x,y,h*(274/94 if white else 254/95),h,'DKAI Tech logo')
def pick(row,used=()):
    k = row.get('icon'); return k if k in ICONS else icon_for(row.get('name','')+' '+row.get('text',''),used)
def pill(s,right,y,state,dark=False):
    """A small label: can it be used today, on request, or is it still in research?"""
    t = STATES.get(state,STATES['available']); w = width(t,11,'sans',True)+.34
    s.box(right-w,y,w,.32,'accent' if state=='research' else 'on' if dark else 'paper',radius=.15,line=None if dark or state=='research' else 'line'); s.text(right-w,y,w,.32,t,11,'main' if dark or state=='research' else 'icon',True,align='center',valign='middle',least=10)
def frame(s,name,x,y,w,h,alt,note=''):
    s.box(x-.07,y-.07,w+.14,h+.14,'tint',radius=.16,line='line'); s.picture(photo(name,round(w,3),round(h,3)),x,y,w,h,alt)
    if note: s.text(x,y+h+.13,w,.25,note,10.5,'muted',least=9.5)
def label(s,x,y,w,t,color='icon',size=13): s.text(x,y,w,.3,t,size,color,True,least=11.5)

def content(p,look,name,lead=True):
    """A normal slide: the title always sits in the same place, with one plain sentence below and the same small footer."""
    s = Slide(name); part = p['content'][name]
    s.text(L,.5,FULL,.8,part['title'],32,bold=look['head']=='sans',font=look['head'],least=25,role='title',valign='middle',pitch=1.08)
    if lead: s.text(L,1.32,FULL,.55,part['lead'],17,'muted',least=14)
    logo(s,L,H-.55,.29,look['dark']); s.text(L+1.2,H-.55,8,.29,'Prepared for '+p['doctor']['name'],10.5,'muted',valign='middle',least=9)
    s.text(R-1,H-.55,1,.29,str(p['order'].index(name)+1),10.5,'muted',align='right',valign='middle',role='number')
    return s, part

def cover(p,look):
    c, d, style = p['content']['cover'], p['doctor'], look['cover']; dark = style!='paper'; C = look['colors']
    s = Slide('cover','main' if style=='split' else 'paper'); ink = 'on' if style=='split' else 'ink'; wide = 5.4; x = W-wide
    if style=='paper': s.box(x,0,wide,H,'main')
    s.picture(art(p['art'],d['name'],dict(split='6BB5AC',full='3E7F77',paper='8E9290')[style],C['accent'],wide,H),x,0,wide,H,'Abstract picture for the specialty')
    s.dot(x+wide/2-1.35,H/2-1.35,2.7,'on'); s.icon(field_icon(d['specialty']),x+wide/2-1.2,H/2-1.2,2.4,'on','main')
    room = 6.6; logo(s,L,.7,.56,dark)
    s.text(L,1.7,room,2.3,c['title'],42,ink,look['head']=='sans',look['head'],least=29,role='title',valign='bottom',pitch=1.12)
    s.text(L,4.22,room,1.0,c['subtitle'],19,'on' if style=='split' else 'muted',least=15)
    s.text(L,5.6,room,.3,'Prepared for',13,'soft' if dark else 'muted')
    s.text(L,5.87,room,.42,d['name'],22,ink,True,least=13,valign='middle')
    s.text(L,6.3,room,.44,', '.join(dict.fromkeys(v for v in (d['specialty'],d['facility'],d['city']) if v)),14.5,'on' if style=='split' else 'muted',least=9.5)
    s.text(L,6.8,room,.28,p['date'],12,'soft' if dark else 'muted')
    return s

def about(p,look):
    s, c = content(p,look,'about',False); left = 6.05
    s.text(L,1.45,left,1.55,c['lead'],19,least=15); w = left/max(1,len(c['facts']))
    for i,f in enumerate(c['facts'][:3]):
        x = L+i*w; s.text(x,3.22,w-.2,.42,f['name'],19,'icon',True,look['head'],least=13); s.text(x,3.64,w-.2,.6,f['text'],13.5,'muted',least=11.5)
    x = L+left+.45; wide = R-x; frame(s,'records.png',x,1.5,wide,2.75,'Patient timeline in DKAI Health','Patient timeline with sample data. Picture from dkaitech.com')
    n = len(c['items'][:4]) or 1; s.box(L,4.78,FULL,1.85,'main',radius=.14); w = (FULL-.6)/n
    for i,t in enumerate(c['items'][:4]):
        x = L+.3+i*w; s.icon(pick(t),x+.05,5.0,.55,'on','main'); s.text(x+.72,5.0,w-.9,.55,t['name'],16,'on',True,least=12.5,valign='middle',pitch=1.12); s.text(x+.05,5.65,w-.25,.85,t['text'],14,'on',least=12)
    return s

def support(p,look):
    s, c = content(p,look,'support'); d = p['doctor']; h = 4.55; wide = 3.5; s.box(L,TOP,wide,h,'main',radius=.14)
    s.icon(field_icon(d['specialty']),L+wide/2-.95,TOP+.45,1.9,'on','main')
    s.text(L+.3,TOP+2.6,wide-.6,.4,'Planned around',14,'soft',align='center'); s.text(L+.3,TOP+2.95,wide-.6,.75,d['specialty'] and f"the {d['specialty'].lower() if not d['specialty'].startswith('ENT') else d['specialty']}’s day" or 'your day',20,'on',True,look['head'],align='center',least=13,pitch=1.15)
    if d['facility']: s.text(L+.3,TOP+3.72,wide-.6,.6,d['facility'],13.5,'on',align='center',least=10.5)
    x = L+wide+.5; w = R-x; each = h/3; used = []
    for i,t in enumerate(c['items'][:3]):
        y = TOP+i*each; k = pick(t,used); used.append(k); s.icon(k,x,y+.22,.95); s.text(x+1.3,y+.12,w-1.3,.4,t['name'],21,bold=True,least=16); s.text(x+1.3,y+.56,w-1.3,.82,t['text'],17,'muted',least=14)
        if i<2: s.line(x,y+each-.04,R,y+each-.04,'line',.75)
    return s

def challenges(p,look):
    s, c = content(p,look,'challenges'); w = (FULL-.35)/2; h, used = 1.85, []
    for i,t in enumerate(c['items'][:4]):
        x, y = L+(i%2)*(w+.35), TOP+(i//2)*(h+.28); s.box(x,y,w,h,'tint',radius=.14); k = pick(t,used); used.append(k); s.icon(k,x+.3,y+.5,.85,'paper')
        s.text(x+1.45,y+.27,w-1.7,.42,t['name'],19,bold=True,least=14.5); s.text(x+1.45,y+.72,w-1.7,.98,t['text'],16,'muted',least=13.5)
    s.text(L,6.22,FULL,.35,'The next pages show how DKAI can help with each of these.',15,'icon',True,least=13)
    return s

def solutions(p,look):
    s, c = content(p,look,'solutions'); rows = p['cards'][:3]; n = max(1,len(rows)); w = (FULL-.32*(n-1))/n; h = 4.42
    for i,t in enumerate(rows):
        x = L+i*(w+.32); first = not i; ink, dim = ('on','on') if first else ('ink','muted'); s.box(x,TOP,w,h,'main' if first else 'tint',radius=.14)
        s.icon(t['icon'],x+.28,TOP+.25,.72,'on' if first else 'paper','main' if first else 'icon'); pill(s,x+w-.25,TOP+.3,t['state'],first)
        s.text(x+.28,TOP+1.1,w-.56,.4,t['name'],20,ink,True,look['head'],least=14); s.text(x+.28,TOP+1.48,w-.56,.27,t['official'],12,'soft' if first else 'muted',least=10)
        label(s,x+.28,TOP+1.8,w-.56,'What it does','soft' if first else 'icon'); s.text(x+.28,TOP+2.07,w-.56,1.06,t['what'],14.5,ink,least=12.5)
        label(s,x+.28,TOP+3.2,w-.56,'Where it helps','soft' if first else 'icon'); s.text(x+.28,TOP+3.47,w-.56,.85,t['problem'],14.5,dim,least=12)
    s.text(L,6.56,FULL,.26,SMALL,11.5,'muted',least=10)
    return s

def how(p,look):
    s, c = content(p,look,'how'); flow = p['flow']; n = len(flow); w = FULL/n
    for i,t in enumerate(flow):
        x = L+i*w; s.icon(t['icon'],x,TOP,.88,'main','on'); 
        if i<n-1: s.line(x+1.0,TOP+.44,x+w-.14,TOP+.44,'accent',2,True)
        s.text(x,TOP+1.0,w-.3,.36,t['name'],18,bold=True,least=14); s.text(x,TOP+1.36,w-.35,.62,t['text'],14.5,'muted',least=12.5)
    y, h = 4.18, 2.28; a = 5.5; s.box(L,y,a,h,'tint',radius=.14); s.icon('chat',L+.28,y+.28,.62,'paper'); label(s,L+1.1,y+.25,a-1.3,'You could ask'); s.text(L+1.1,y+.57,a-1.4,1.42,'“'+c['ask']+'”',18,least=13.5)
    s.line(L+a+.1,y+h/2,L+a+.62,y+h/2,'accent',2.5,True); x = L+a+.72; b = R-x; s.box(x,y,b,h,'main',radius=.14); label(s,x+.35,y+.18,b-.7,'You get back','soft')
    for i,t in enumerate(c['get'][:3]): s.icon('check',x+.33,y+.6+i*.56,.36,'on','main'); s.text(x+.88,y+.52+i*.56,b-1.15,.52,t,15,'on',valign='middle',least=11.5,pitch=1.12)
    s.text(L,6.56,FULL,.26,'An example. '+SMALL,11.5,'muted',least=10)
    return s

def case(p,look):
    s, c = content(p,look,'case',False); top, h, a = 1.55, 4.85, 3.9; s.box(L,top,a,h,'main',radius=.14); s.icon(field_icon(p['doctor']['specialty']),L+.35,top+.35,1.05,'on','main')
    label(s,L+.35,top+1.6,a-.7,'The situation','soft',14); s.text(L+.35,top+1.95,a-.7,2.7,c['situation'],19,'on',least=15)
    x = L+a+.45; w = R-x; steps = c['steps'][:3]; each = .98; s.line(x+.28,top+.4,x+.28,top+.2+each*(len(steps)-1),'line',2)
    for i,t in enumerate(steps):
        y = top+i*each; s.dot(x,y,.56,'icon' if not look['dark'] else 'main'); s.text(x,y,.56,.56,str(i+1),16,'on',True,align='center',valign='middle'); s.text(x+.85,y-.03,w-.85,.34,t['name'],17.5,bold=True,least=14); s.text(x+.85,y+.31,w-.85,.6,t['text'],15.5,'muted',least=13)
    y = top+3.08; b = (w-.3)/2; hh = h-3.08
    for i,(k,t,text) in enumerate((('clock','How it reduces work',c['work']),('people','What the practice gains',c['gain']))):
        z = x+i*(b+.3); s.box(z,y,b,hh,'tint',radius=.12); s.icon(k,z+.22,y+.18,.46,'paper'); s.text(z+.82,y+.18,b-1,.46,t,15,'icon',True,valign='middle',least=12.5); s.text(z+.22,y+.72,b-.44,hh-.8,text,14.5,least=11.5)
    s.text(L,6.56,FULL,.26,'An example of typical work, not a real patient. '+SMALL,11.5,'muted',least=10)
    return s

def day(p,look):
    s, c = content(p,look,'day'); w = (FULL-.9)/3; h = 4.5
    for i,(k,ic,t) in enumerate((('before','calendar','Before the visit'),('during','mic','During the visit'),('after','check','After the visit'))):
        x = L+i*(w+.45); mid = i==1; s.box(x,TOP,w,h,'main' if mid else 'tint',radius=.14); s.icon(ic,x+.28,TOP+.28,.7,'on' if mid else 'paper','main' if mid else 'icon'); s.text(x+1.15,TOP+.28,w-1.35,.7,t,19,'on' if mid else 'ink',True,look['head'],valign='middle',least=15)
        if i<2: s.line(x+w+.06,TOP+h/2,x+w+.4,TOP+h/2,'accent',2.5,True)
        for j,b in enumerate(c[k][:3]):
            y = TOP+1.25+j*1.06; s.dot(x+.33,y+.09,.13,'accent'); s.text(x+.62,y,w-.85,1.0,b,16,'on' if mid else 'ink',least=13.5)
    return s

def platform(p,look):
    s, c = content(p,look,'platform'); a = 5.95; h = a/1.62; frame(s,'platform.png',L+.07,TOP+.07,a,h,'The DKAI Health workspace for doctors','The doctor workspace of DKAI Health. Picture from dkaitech.com')
    x = L+a+.6; w = R-x; rows = c['items'][:5]; each = 4.6/max(4,len(rows))
    for i,t in enumerate(rows): y = TOP+i*each; s.icon(pick(t),x,y+.05,.64); s.text(x+.9,y-.02,w-.9,.34,t['name'],16.5,bold=True,least=14); s.text(x+.9,y+.29,w-.9,each-.42,t['text'],13.5,'muted',least=12)
    return s

def features(p,look):
    s, c = content(p,look,'features'); a, h = 5.3, 4.5; s.box(L,TOP,a,h,'main',radius=.14); s.picture(photo('recorder.png',a-.5,2.15),L+.25,TOP+.25,a-.5,2.15,'Recording a consultation in DKAI Health')
    s.icon('mic',L+.28,TOP+2.6,.5,'on','main'); s.text(L+.95,TOP+2.6,a-1.2,.5,c['spot']['name'],20,'on',True,look['head'],valign='middle',least=15); s.text(L+.28,TOP+3.2,a-.56,1.2,c['spot']['text'],15.5,'on',least=13)
    x = L+a+.5; w = R-x; rows = c['items'][:4]; each = h/max(3,len(rows))
    for i,t in enumerate(rows):
        y = TOP+i*each; s.icon(pick(t),x,y+.08,.76); s.text(x+1.05,y+.02,w-1.05,.36,t['name'],18,bold=True,least=14.5); s.text(x+1.05,y+.4,w-1.05,each-.5,t['text'],15,'muted',least=13)
        if i<len(rows)-1: s.line(x,y+each-.06,R,y+each-.06,'line',.75)
    return s

def models(p,look):
    s, c = content(p,look,'models'); g = c['groups'][:4]; n = max(1,len(g)); w = (FULL-.3*(n-1))/n; h = 4.05
    for i,t in enumerate(g):
        x = L+i*(w+.3); s.box(x,TOP,w,h,'tint',radius=.14); s.text(x+.28,TOP+.2,w-.56,.4,t['name'],17,'icon',True,look['head'],least=10.5,valign='middle'); s.line(x+.28,TOP+.72,x+w-.28,TOP+.72,'line',1)
        for j,m in enumerate(t['items'][:3]):
            y = TOP+.92+j*1.02
            if n>3: s.text(x+.22,y-.08,w-.4,.42,m['name'],14.5,bold=True,least=11.5,pitch=1.1,valign='bottom'); s.text(x+.22,y+.36,w-.4,.62,m['text'],13,'muted',least=11,pitch=1.18); continue   # four narrow columns have no room for icons
            s.icon(pick(m),x+.26,y+.04,.58,'paper'); s.text(x+1.02,y-.02,w-1.2,.32,m['name'],15.5,bold=True,least=10.5); s.text(x+1.02,y+.3,w-1.2,.62,m['text'],13.5,'muted',least=11.5,pitch=1.18)
    pill(s,L+width(STATES['rollout'],11,'sans',True)+.34,6.28,'rollout'); s.text(L+1.78,6.26,FULL-1.8,.36,'These AI models are opened step by step. DKAI tells you which ones are ready for your clinic.',13.5,'muted',valign='middle',least=11.5)
    return s

def imaging(p,look):
    s, c = content(p,look,'imaging'); a, h = 3.3, 4.4; s.box(L,TOP,a,h,'main',radius=.14); s.picture(art('scan','imaging','6BB5AC' if look['head']=='sans' else '8E9290',look['colors']['accent'],a,h),L,TOP,a,h,'Drawing of an ultrasound scan')
    x0 = L+a+.45; rows = c['items'][:4]; two = len(rows)>3; w = (R-x0-.35)/2 if two else R-x0; lines = 2 if two else max(2,len(rows)); hh = (h-.3*(lines-1))/lines
    for i,t in enumerate(rows):
        x, y = (x0+(i%2)*(w+.35),TOP+(i//2)*(hh+.3)) if two else (x0,TOP+i*(hh+.3)); s.box(x,y,w,hh,'tint',radius=.14); pill(s,x+w-.22,y+.26,t['state'])
        if two: s.icon(pick(t),x+.25,y+.24,.6,'paper'); s.text(x+.25,y+.95,w-.5,.36,t['name'],16.5,bold=True,least=12.5); s.text(x+.25,y+1.29,w-.5,.72,t['text'],14,'muted',least=12)
        else: s.icon(pick(t),x+.3,y+hh/2-.38,.76,'paper'); s.text(x+1.35,y+.22,w-3.2,.38,t['name'],18,bold=True,least=14); s.text(x+1.35,y+.62,w-1.65,.62,t['text'],15.5,'muted',least=13)
    s.text(L,6.56,FULL,.26,'In research means that the tool is shown but is not a finished product yet. The doctor always makes the final reading.',11.5,'muted',least=10)
    return s

def clinic(p,look):
    s, c = content(p,look,'clinic'); left = 8.0; flow = c['flow'][:5]; n = max(1,len(flow)); w = left/n
    for i,t in enumerate(flow):
        x = L+i*w; s.icon(pick(t),x+(w-.35)/2-.4,TOP,.8,'main','on'); s.text(x,TOP+.86,w-.35,.34,t['name'],15.5,bold=True,align='center',least=12.5)
        if i<n-1: s.line(x+(w-.35)/2+.5,TOP+.4,x+w+(w-.35)/2-.5,TOP+.4,'accent',2,True)
    b = (left-.3)/2; top = TOP+1.45; h = 1.5
    for i,t in enumerate(c['items'][:4]):
        x, y = L+(i%2)*(b+.3), top+(i//2)*(h+.2); s.box(x,y,b,h,'tint',radius=.12); s.icon(pick(t),x+.22,y+.4,.68,'paper'); s.text(x+1.15,y+.22,b-1.35,.36,t['name'],17,bold=True,least=12); s.text(x+1.15,y+.58,b-1.35,.78,t['text'],14.5,'muted',least=12.5)
    x = L+left+.42; wide = R-x; s.box(x,TOP,wide,4.65,'main',radius=.14); s.picture(photo('app.jpg',round(wide-.3,3),2.78),x+.15,TOP+.15,wide-.3,2.78,'The DKAI Health app for patients'); s.text(x+.3,TOP+3.08,wide-.6,.36,c['app']['name'],18,'on',True,look['head'],least=12.5); s.text(x+.3,TOP+3.47,wide-.6,1.0,c['app']['text'],15,'on',least=12.5)
    return s

def benefits(p,look):
    s, c = content(p,look,'benefits'); rows = c['rows'][:5]; a, b, d = 1.95, 2.75, 3.4; left = a+b+d; h = 4.42; each = (h-.5)/max(4,len(rows)); xb, xd = L+a, L+a+b
    s.box(xd,TOP,d,h,'tint',radius=.14); s.text(xb,TOP+.1,b,.32,'Common today',13.5,'muted',True); s.text(xd+.25,TOP+.1,d-.4,.32,'With DKAI',13.5,'icon',True)
    for i,t in enumerate(rows):
        y = TOP+.5+i*each; s.line(L,y,L+left-.0,y,'line',.75); s.text(L,y,a-.15,each,t['task'],16,bold=True,valign='middle',least=12.5); s.text(xb,y,b-.25,each,t['today'],14.5,'muted',valign='middle',least=12); s.text(xd+.25,y,d-.45,each,t['dkai'],14.5,valign='middle',least=12)
    x = L+left+.35; w = R-x; s.box(x,TOP,w,h,'main',radius=.14); e = p['estimate']; g = c['gains'][:4]
    if e.get('hours'):
        label(s,x+.3,TOP+.25,w-.6,'From the numbers you gave us','soft'); s.text(x+.3,TOP+.6,w-.6,.95,e['hours'],46,'on',True,look['head'],least=28); s.text(x+.3,TOP+1.58,w-.6,.62,'hours a month that notes could give back',15,'on',least=12.5)
        s.text(x+.3,TOP+2.4,w-.6,.8,e['sum'],13,'on',least=11); s.text(x+.3,TOP+3.3,w-.6,.95,'An estimate, not a promise. A short trial in your clinic shows the real number.',13,'on',least=11)
    else:
        step = (h-.75)/max(3,len(g)); label(s,x+.3,TOP+.2,w-.6,'What this can mean','soft')
        for i,t in enumerate(g): y = TOP+.62+i*step; s.text(x+.3,y,w-.6,.52 if len(g)<4 else .34,t['name'],16 if len(g)<4 else 14.5,'on',True,least=11.5,pitch=1.1,valign='bottom' if len(g)<4 else 'top'); s.text(x+.3,y+(.55 if len(g)<4 else .34),w-.6,step-(.6 if len(g)<4 else .38),t['text'],13.5,'on',least=11,pitch=1.18)
    s.text(L,6.56,FULL,.26,'A simple way to check: note the minutes you spend on records in one week before a trial and in one week during it.',12,'muted',least=10)
    return s

def why(p,look):
    s, c = content(p,look,'why'); rows = c['items'][:4]; n = max(1,len(rows)); w = (FULL-.4*(n-1))/n
    for i,t in enumerate(rows):
        x = L+i*(w+.4); s.icon(pick(t),x,TOP+.05,.95); s.text(x+w-1,TOP+.1,1,.8,f'0{i+1}',34,'line',True,look['head'],align='right',valign='middle')
        s.text(x,TOP+1.2,w,.72,t['name'],19,bold=True,least=14.5,pitch=1.14); s.text(x,TOP+1.95,w,1.1,t['text'],15.5,'muted',least=13)
    y = 5.3; s.box(L,y,FULL,1.2,'main',radius=.14); s.icon('shield',L+.3,y+.25,.7,'on','main'); s.text(L+1.3,y+.12,FULL-1.65,.96,c['safety'],15.5,'on',valign='middle',least=13)
    return s

def demo(p,look):
    c = p['content']['demo']; dark = look['cover']!='paper'; s = Slide('demo','main'); C = look['colors']; k, who = p['contact'], p['person']
    s.picture(art('network' if p['art']=='scan' else p['art'],p['doctor']['name']+'2','2F766E' if dark else '55554F',C['accent'],W,1.25),0,H-1.25,W,1.25,'Abstract picture for the specialty')
    logo(s,L,.6,.46,True); room = 6.7; s.text(L,1.25,room,1.35,c['title'],36,'on',look['head']=='sans',look['head'],least=27,role='title',valign='middle',pitch=1.1)
    s.text(L,2.75,room,1.35,c['text'],18,'on',least=15); label(s,L,4.25,room,'What we will show you','soft',14)
    for i,t in enumerate(c['agenda'][:3]): y = 4.62+i*.52; s.icon('check',L,y,.42,'on','main'); s.text(L+.62,y,room-.7,.42,t,16.5,'on',valign='middle',least=13)
    x = 8.0; w = R-x; h = 4.95; s.box(x,1.1,w,h,'paper',radius=.16); rows = [('phone',who.get('phone') or k['phone']),('mail',who.get('email') or k['email']),('globe',k['web']),('pin',k['address'])]
    y = 1.42; s.text(x+.4,y,w-.8,.42,who.get('name') or 'Contact DKAI Technologies',20,bold=True,font=look['head'],least=12); s.text(x+.4,y+.44,w-.8,.32,', '.join(filter(None,(who.get('title'),'DKAI Technologies'))) if who else 'Call, write or visit our website',14,'muted',least=9.5); s.line(x+.4,y+.98,x+w-.4,y+.98)
    for i,(ic,t) in enumerate(rows): z = y+1.22+i*.8; s.icon(ic,x+.4,z,.56); s.text(x+1.2,z-.05,w-1.6,.66,t,16.5,valign='middle',least=12)
    return s

MAKE = dict(cover=cover,about=about,support=support,challenges=challenges,solutions=solutions,how=how,case=case,day=day,platform=platform,features=features,models=models,imaging=imaging,clinic=clinic,benefits=benefits,why=why,demo=demo)
def slides(p): look = LOOKS[p['design']]; return [MAKE[k](p,look) for k in p['order']], look
