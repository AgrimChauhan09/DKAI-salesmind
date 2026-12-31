"""One description of a slide, three outputs: an editable PowerPoint, a PDF and preview pictures.

A slide is a list of simple shapes in inches. Both writers use the same measured line breaks and sizes, so they look the same.
The files name Arial and Georgia, which every Office has. The PDF embeds Arimo and Gelasio, open fonts with the same letter widths."""
import functools, io, math, random, re, threading
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_THEME_COLOR as T
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt
from lxml import etree
from fpdf import FPDF

W, H = 13.333, 7.5
ASSETS = Path(__file__).resolve().parent/'assets'
FONTS = dict(sans=('Arial','Arimo'),serif=('Georgia','Gelasio'))
# Where each colour name sits in the PowerPoint theme, so changing the theme there recolours the whole deck.
THEME = dict(ink=('dk1',T.TEXT_1),paper=('lt1',T.BACKGROUND_1),main=('dk2',T.TEXT_2),tint=('lt2',T.BACKGROUND_2),soft=('accent1',T.ACCENT_1),accent=('accent2',T.ACCENT_2),
             muted=('accent3',T.ACCENT_3),line=('accent4',T.ACCENT_4),on=('accent5',T.ACCENT_5),icon=('accent6',T.ACCENT_6))

@functools.lru_cache(8)
def ruler(kind,bold): return ImageFont.truetype(str(ASSETS/'fonts'/f"{FONTS[kind][1]}-{'Bold' if bold else 'Regular'}.ttf"),100)
def width(text,size,kind='sans',bold=False): return ruler(kind,bold).getlength(text)*size/7200
@functools.lru_cache(1)
def letters():
    from fontTools.ttLib import TTFont
    return frozenset(TTFont(ASSETS/'fonts'/'Arimo-Regular.ttf').getBestCmap())&frozenset(TTFont(ASSETS/'fonts'/'Gelasio-Regular.ttf').getBestCmap())
def printable(text): return ''.join(c for c in str(text) if ord(c) in letters() or c=='\n')

def wrap(text,size,room,kind,bold):
    """The lines of one paragraph. A little room is kept free, because PowerPoint measures slightly differently."""
    lines, now = [], ''
    for word in text.split():
        new = (now+' '+word).strip()
        if now and width(new,size,kind,bold)>room*.97: lines.append(now); now = word
        else: now = new
    return lines+[now]

class Slide:
    def __init__(self,name,back='paper'): self.name, self.back, self.shapes, self.notes, self.tight = name, back, [], '', []
    def box(self,x,y,w,h,fill=None,line=None,radius=0): self.shapes.append(dict(kind='box',x=x,y=y,w=w,h=h,fill=fill,line=line,radius=radius))
    def dot(self,x,y,d,fill): self.shapes.append(dict(kind='dot',x=x,y=y,w=d,h=d,fill=fill))
    def line(self,x1,y1,x2,y2,color='line',size=1.25,arrow=False): self.shapes.append(dict(kind='line',x1=x1,y1=y1,x2=x2,y2=y2,color=color,size=size,arrow=arrow))
    def picture(self,data,x,y,w,h,alt=''): self.shapes.append(dict(kind='picture',data=data,x=x,y=y,w=w,h=h,alt=alt))
    def text(self,x,y,w,h,text,size=16,color='ink',bold=False,font='sans',align='left',valign='top',least=None,role=None,gap=.35,pitch=1.25):
        """Text that fits its box. It becomes smaller down to `least`, and what still does not fit is reported in `tight`."""
        paras = [printable(p) for p in ([text] if isinstance(text,str) else text) if str(p).strip()]
        if not paras: return 0
        least, now = least or size*.8, size
        while True:
            rows = [wrap(p,now,w,font,bold) for p in paras]
            tall = (sum(map(len,rows))*pitch+(len(rows)-1)*gap)*now/72
            if (tall<=h+.01 and all(width(l,now,font,bold)<=w for r in rows for l in r)) or now<=least: break
            now = max(least,now-.5)
        if tall>h+.01: self.tight.append(paras[0][:60])
        if role=='title' and len(paras)==1 and len(rows[0])>1:
            # Even lines, so no word stands alone in the last one.
            while w>2 and len(narrow:=wrap(paras[0],now,w-.1,font,bold))==len(rows[0]) and all(width(l,now,font,bold)<=w-.1 for l in narrow): w -= .1; rows = [narrow]
        self.shapes.append(dict(kind='text',x=x,y=y,w=w,h=h,rows=rows,size=now,color=color,bold=bold,font=font,align=align,valign=valign,role=role,gap=gap,pitch=pitch,tall=tall))
        return tall
    def icon(self,name,x,y,d=.62,fill='tint',color='icon'):
        self.dot(x,y,d,fill); p = d*.24; self.shapes.append(dict(kind='icon',name=name,color=color,x=x+p,y=y+p,w=d-2*p,h=d-2*p,alt=''))

# ---------- pictures made here ----------
# Simple line icons on a 24 by 24 grid: polylines, and circles as (x, y, radius).
ICONS = dict(calendar=[[(4,6),(20,6),(20,20),(4,20),(4,6)],[(4,10),(20,10)],[(8,3),(8,7)],[(16,3),(16,7)]],
    mic=[[(9,5),(9,11),(10,13),(12,14),(14,13),(15,11),(15,5),(14,3),(12,2),(10,3),(9,5)],[(5,11),(6,15),(9,18),(12,18.5),(15,18),(18,15),(19,11)],[(12,18.5),(12,22)]],
    note=[[(6,3),(15,3),(19,7),(19,21),(6,21),(6,3)],[(9,10),(16,10)],[(9,14),(16,14)],[(9,18),(13,18)]],
    search=[(10,10,6.5),[(15,15),(21,21)]],clock=[(12,12,9),[(12,6.5),(12,12),(16,14.5)]],shield=[[(12,2.5),(20,6),(20,12),(17,18),(12,21.5),(7,18),(4,12),(4,6),(12,2.5)],[(8.5,12),(11,14.5),(15.5,9.5)]],
    chat=[[(4,4),(20,4),(20,16),(11,16),(6,20.5),(6,16),(4,16),(4,4)],[(8,8.5),(16,8.5)],[(8,12),(13,12)]],people=[(9,8,3.5),[(2.5,20),(3.5,16),(6.5,14),(11.5,14),(14.5,16),(15.5,20)],(17,9,2.7),[(17.5,14.3),(20,15.5),(21.5,19)]],
    network=[(12,12,3),(4.5,5,2),(19.5,5,2),(4.5,19,2),(19.5,19,2),[(6,6.4),(9.8,10)],[(18,6.4),(14.2,10)],[(6,17.6),(9.8,14)],[(18,17.6),(14.2,14)]],
    pulse=[[(2,13),(7,13),(9.5,6),(13.5,19),(16,11),(17.5,13),(22,13)]],steps=[[(3,20),(8,20),(8,15),(13,15),(13,10),(18,10),(18,5),(21,5)]],check=[(12,12,9),[(7.5,12.5),(10.8,15.5),(16.5,9)]],
    chart=[[(4,3),(4,20),(21,20)],[(8,16),(8,12)],[(12.5,16),(12.5,8)],[(17,16),(17,5)]],book=[[(12,6),(9,4),(3,4),(3,18),(9,18),(12,20),(15,18),(21,18),(21,4),(15,4),(12,6)],[(12,6),(12,20)]])
def bend(points,closed=False,steps=7):
    """A smooth line through a few points, for the medical icons."""
    n = len(points); out = []; at = lambda i: points[i%n] if closed else points[max(0,min(n-1,i))]
    for i in range(n if closed else n-1):
        a, b, c, d = (at(i+k) for k in (-1,0,1,2))
        for s in range(steps): t = s/steps; out.append(tuple(.5*(2*b[k]+(c[k]-a[k])*t+(2*a[k]-5*b[k]+4*c[k]-d[k])*t*t+(3*b[k]-a[k]-3*c[k]+d[k])*t**3) for k in (0,1)))
    return out+[at(0) if closed else points[-1]]
ICONS.update(phone=[[(7,2.5),(17,2.5),(17,21.5),(7,21.5),(7,2.5)],[(10.5,18.5),(13.5,18.5)]],card=[[(2.5,5.5),(21.5,5.5),(21.5,18.5),(2.5,18.5),(2.5,5.5)],[(2.5,10),(21.5,10)],[(6,14.5),(10.5,14.5)]],
    building=[[(4,21),(4,4),(14,4),(14,21)],[(14,10),(20,10),(20,21)],[(2.5,21),(21.5,21)],[(7.5,8),(10.5,8)],[(7.5,12),(10.5,12)],[(7.5,16),(10.5,16)],[(17,14),(17,14.2)],[(17,17.5),(17,17.7)]],
    mail=[[(3,5),(21,5),(21,19),(3,19),(3,5)],[(3,6),(12,13),(21,6)]],globe=[(12,12,9),[(3,12),(21,12)],bend([(12,3),(8,12),(12,21)]),bend([(12,3),(16,12),(12,21)])],pin=[bend([(12,21.5),(6,13.5),(5.2,9),(8,4.2),(12,3),(16,4.2),(18.8,9),(18,13.5)],True),(12,9.5,2.4)],
    pill=[bend([(4.5,13.5),(13.5,4.5),(17.2,3.6),(20,6),(19.5,10.5),(10.5,19.5),(6.8,20.4),(4,18)],True),[(9,9),(15,15)]],
    heart=[bend([(12,20.5),(4.6,13.4),(2.8,9),(4.6,5.2),(8.2,4.2),(12,7.4),(15.8,4.2),(19.4,5.2),(21.2,9),(19.4,13.4)],True),[(6,12),(9.3,12),(10.8,9),(13,14.8),(14.6,12),(18,12)]],
    brain=[bend([(12,4.6),(9.6,2.9),(6.9,4.2),(6.2,6.4),(3.8,8),(3.9,11.2),(3,13.8),(5,16.6),(6.6,19.4),(9.6,20.8),(12,19)]),bend([(12,4.6),(14.4,2.9),(17.1,4.2),(17.8,6.4),(20.2,8),(20.1,11.2),(21,13.8),(19,16.6),(17.4,19.4),(14.4,20.8),(12,19)]),[(12,4.6),(12,19)],bend([(6.4,10.6),(8.6,9.8),(9.4,7.6)]),bend([(6.6,15.6),(8.8,14.2),(9.4,16.4)]),bend([(17.6,10.6),(15.4,9.8),(14.6,7.6)]),bend([(17.4,15.6),(15.2,14.2),(14.6,16.4)])],
    lungs=[[(12,2.5),(12,10)],bend([(12,9),(9.6,11.4),(9.4,16),(9,20),(5,21),(2.8,19),(3.4,13),(6,7.4),(8.6,6.6),(9.5,9.5),(9.5,12)]),bend([(12,9),(14.4,11.4),(14.6,16),(15,20),(19,21),(21.2,19),(20.6,13),(18,7.4),(15.4,6.6),(14.5,9.5),(14.5,12)])],
    bone=[bend([(8.6,13),(5.6,13.2),(3.4,15.4),(4.4,18),(6,18),(6,19.6),(8.6,20.6),(10.8,18.4),(11,15.4),(15.4,11),(18.4,10.8),(20.6,8.6),(19.6,6),(18,6),(18,4.4),(15.4,3.4),(13.2,5.6),(13,8.6)],True)],
    drop=[bend([(12,2.5),(8,8),(5.5,13),(6.6,18),(12,21.3),(17.4,18),(18.5,13),(16,8)],True),bend([(9,14.5),(9.8,17),(12,18.2)])],child=[(8.6,6.4,3.3),bend([(2.6,20.5),(3.2,15.6),(5.6,12.8),(8.6,12.2),(11.4,12.8),(13,14.4)]),(17,12.6,2.5),bend([(12.4,21),(13,18.6),(14.8,17.2),(17,16.8),(19.2,17.2),(21,18.6),(21.6,21)])],
    scan=[[(3,8),(3,3),(8,3)],[(16,3),(21,3),(21,8)],[(21,16),(21,21),(16,21)],[(8,21),(3,21),(3,16)],(12,12,4.6),[(6,12),(18,12)]],
    tooth=[bend([(12,6),(8.4,3.4),(5,4.6),(4,8.6),(5.6,13),(6.4,18.6),(8.4,21),(10,18),(12,14.6),(14,18),(15.6,21),(17.6,18.6),(18.4,13),(20,8.6),(19,4.6),(15.6,3.4)],True)],
    eye=[bend([(2,12),(6.6,7),(12,5.2),(17.4,7),(22,12),(17.4,17),(12,18.8),(6.6,17)],True),(12,12,3.3)],
    kidney=[bend([(9,3.4),(5,6),(4,12),(5.4,18),(9.4,20.6),(12.2,18),(10.6,14.4),(10.6,10),(12.4,6.4)],True),bend([(11,12.4),(15,12.6),(16.6,16),(16.6,21)])],
    care=[bend([(5,3),(4.2,8),(6,12),(9,13.4),(12,12),(13.8,8),(13,3)]),[(5,3),(7,3)],[(13,3),(11,3)],bend([(9,13.4),(9.4,18),(12.6,21),(16.4,20),(18.6,16.4),(18.6,13)]),(18.6,10.8,2.2)])
FIELD_ICONS = (('brain',r'neuro|brain|psych'),('heart',r'cardi|heart'),('lungs',r'pulmo|chest|respir|asthma'),('bone',r'ortho|bone|rheum|physio|spine|joint'),('tooth',r'dent'),('child',r'pa?ediat|child|neonat|obstet|gyn|fertil|matern'),('drop',r'diabet|endocr|haemat|hemat'),('eye',r'oph?th|eye'),('kidney',r'nephro|urolog|kidney'),('scan',r'derma|skin|radio|sono|plastic|cosmet'))
def field_icon(specialty): return next((k for k,w in FIELD_ICONS if re.search(w,specialty,re.I)),'care')
WORDS = (('mic',r'record|dictat|voice|listen|conversation'),('calendar',r'appointment|schedul|book|follow|visit'),('shield',r'review|safe|control|judg|decision stay|responsib'),('book',r'evidence|guideline|literature|citation|cited|source|research|who 20'),
    ('network',r'molecul|marker|classif|speciali|model|context'),('note',r'note|soap|document|record|report|prescri|paper'),('people',r'team|staff|front desk|branch|patient|famil'),('clock',r'time|hour|minute|faster|wait|late'),('chat',r'question|answer|ask|explain'),
    ('chart',r'billing|cost|revenue|track|dashboard|growth'),('steps',r'pathway|sequenc|treatment|step|plan'),('search',r'find|search|scan|image|review'))
def icon_for(text,used=()):
    found = [k for k,w in WORDS if re.search(w,text.lower())]
    return next((k for k in found+['check','pulse','search','steps'] if k not in used),'check')

@functools.lru_cache(256)
def icon(name,color,size=192):
    s = size*2; k = s/24; im = Image.new('RGBA',(s,s)); d = ImageDraw.Draw(im); w = round(1.7*k); ink = '#'+color
    for p in ICONS[name]:
        if isinstance(p,tuple): d.ellipse([(p[0]-p[2])*k-w/2,(p[1]-p[2])*k-w/2,(p[0]+p[2])*k+w/2,(p[1]+p[2])*k+w/2],outline=ink,width=w)
        else:
            q = [(x*k,y*k) for x,y in p]
            if len(q)==2 and math.dist(*q)<k: w2 = w*.75; d.ellipse([q[0][0]-w2,q[0][1]-w2,q[0][0]+w2,q[0][1]+w2],fill=ink); continue
            d.line(q,fill=ink,width=w,joint='curve')
            for x,y in q: d.ellipse([x-w/2,y-w/2,x+w/2,y+w/2],fill=ink)
    return png(im.resize((size,size),Image.LANCZOS))

def png(im): b = io.BytesIO(); im.save(b,'PNG',optimize=im.width<300); return b.getvalue()

@functools.lru_cache(64)
def photo(name,w,h,radius=.12):
    """An official picture, cut to the shape of its place, with round corners. Never stretched."""
    im = Image.open(ASSETS/name).convert('RGB'); a, b = im.size; want = w/h
    if a/b>want: c = round(b*want); im = im.crop(((a-c)//2,0,(a+c)//2,b))
    else: im = im.crop((0,0,a,round(a/want)))
    im = im.resize((1100,round(1100/want)),Image.LANCZOS).convert('RGBA'); m = Image.new('L',(im.width*2,im.height*2),0)
    ImageDraw.Draw(m).rounded_rectangle([0,0,m.width-1,m.height-1],radius/w*m.width,fill=255); im.putalpha(m.resize(im.size,Image.LANCZOS)); return png(im)

@functools.lru_cache(32)
def art(kind,seed,color,accent,w,h):
    """A quiet picture for the specialty: a neural network, a heartbeat, a scan or a wave of points. The doctor's name varies it."""
    k = 150; im = Image.new('RGBA',(round(w*k),round(h*k))); d = ImageDraw.Draw(im,'RGBA'); r = random.Random(seed); X, Y = im.size
    c, a = (tuple(int(v[i:i+2],16) for i in (0,2,4)) for v in (color,accent))
    if kind=='network':
        pts = []
        for _ in range(4000):
            p = (r.uniform(.03,.97)*X,r.uniform(.03,.97)*Y)
            if ((p[0]/X-.55)/.5)**2+((p[1]/Y-.5)/.5)**2<1 and all(math.dist(p,q)>.62*k for q in pts): pts.append(p)
        for i,p in enumerate(pts):
            for q in sorted(pts[i+1:],key=lambda q: math.dist(p,q))[:3]:
                if math.dist(p,q)<1.35*k: d.line([p,q],fill=c+(105,),width=3)
        for i,p in enumerate(pts): s = r.choice((7,9,12,17)); d.ellipse([p[0]-s,p[1]-s,p[0]+s,p[1]+s],fill=(a if i%6==0 else c)+(255,))
    elif kind=='pulse':
        for row,op in ((.3,70),(.5,255),(.7,70)):
            y, x, line = row*Y, 0, [(0,row*Y)]
            while x<X:
                s = r.uniform(.8,1.15)*k; line += [(x+.45*s,y),(x+.55*s,y-.18*s),(x+.68*s,y),(x+.78*s,y+.2*s),(x+.92*s,y-1.05*s),(x+1.08*s,y+.45*s),(x+1.18*s,y),(x+1.45*s,y-.22*s),(x+1.65*s,y)]; x += 1.9*s
            d.line(line,fill=(a if op==255 else c)+(op,),width=7 if op==255 else 4,joint='curve')
    elif kind=='scan':
        o = (X*.5,-Y*.05)
        for i in range(1,15): q = i*Y*.071; d.arc([o[0]-q,o[1]-q,o[0]+q,o[1]+q],50,130,fill=(a if i%5==0 else c)+(60+i*12,),width=5)
        for t in range(50,131,10): e = math.radians(t); d.line([(o[0]+Y*.1*math.cos(e),o[1]+Y*.1*math.sin(e)),(o[0]+Y*.99*math.cos(e),o[1]+Y*.99*math.sin(e))],fill=c+(50,),width=2)
    else:
        f, g = r.uniform(.8,1.3), r.uniform(0,6)
        for i in range(26):
            for j in range(20):
                x, y = (i+.5)*X/26, (j+.5)*Y/20; v = (math.sin(i*.42*f+g)+math.cos(j*.5+i*.18+g))/2; s = 2+9*max(0,v)
                d.ellipse([x-s,y-s,x+s,y+s],fill=(a if v>.93 else c)+(round(70+170*max(0,v)),))
    return png(im)

# ---------- PowerPoint ----------
def rgb(v): return RGBColor.from_string(v)
def paint(target,name): target.theme_color = THEME[name][1]

def base(look):
    """An empty deck with our own colours and fonts in its theme, so new slides added by hand match."""
    prs = Presentation(); prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    for l in list(prs.slide_layouts):
        if l.name not in ('Title Slide','Title Only','Blank'): prs.slide_layouts.remove(l)
    scale = W/10
    for part in (prs.slide_master,*prs.slide_layouts):
        for s in part.placeholders:
            if s._element.spPr.find(qn('a:xfrm')) is not None: s.left, s.width = int(s.left*scale), int(s.width*scale)
    part = prs.slide_master.part.part_related_by(RT.THEME); root = etree.fromstring(part.blob); colors = root.find('.//'+qn('a:clrScheme')); colors.set('name','DKAI')
    for name,(slot,_) in THEME.items():
        node = colors.find(qn('a:'+slot)); [node.remove(c) for c in list(node)]; etree.SubElement(node,qn('a:srgbClr')).set('val',look['colors'][name])
    fonts = root.find('.//'+qn('a:fontScheme')); fonts.set('name','DKAI')
    for slot,kind in (('majorFont',look['head']),('minorFont','sans')): fonts.find(qn('a:'+slot)).find(qn('a:latin')).set('typeface',FONTS[kind][0])
    part._blob = etree.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
    return prs

def pptx(slides,look,title,author='DKAI Technologies'):
    prs = base(look); only = next(l for l in prs.slide_layouts if l.name=='Title Only'); C = look['colors']
    prs.core_properties.title, prs.core_properties.author, prs.core_properties.comments = title, author, ''
    for s in slides:
        page = prs.slides.add_slide(only); head = page.shapes.title; paint(page.background.fill.fore_color if page.background.fill.solid() is None else None,s.back)
        for o in s.shapes:
            if o['kind']=='line':
                c = page.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,*(Inches(o[k]) for k in ('x1','y1','x2','y2'))); paint(c.line.color,o['color']); c.line.width = Pt(o['size']); c._element.remove(c._element.find(qn('p:style')))
                if o['arrow']: etree.SubElement(c.line._get_or_add_ln(),qn('a:tailEnd')).set('type','triangle')
                continue
            at = [Inches(o[k]) for k in ('x','y','w','h')]
            if o['kind'] in ('picture','icon'):
                p = page.shapes.add_picture(io.BytesIO(o['data'] if o['kind']=='picture' else icon(o['name'],C[o['color']],640 if o['w']>.9 else 192)),*at); p._element.nvPicPr.cNvPr.set('descr',o['alt']); continue
            if o['kind'] in ('box','dot'):
                b = page.shapes.add_shape(MSO_SHAPE.OVAL if o['kind']=='dot' else MSO_SHAPE.ROUNDED_RECTANGLE if o['radius'] else MSO_SHAPE.RECTANGLE,*at); b.shadow.inherit = False
                if o.get('radius'): b.adjustments[0] = o['radius']/min(o['w'],o['h'])
                if o['fill']: b.fill.solid(); paint(b.fill.fore_color,o['fill'])
                else: b.fill.background()
                if o.get('line'): paint(b.line.color,o['line']); b.line.width = Pt(1)
                else: b.line.fill.background()
                continue
            if o['role']=='title': b = head; b.left, b.top, b.width, b.height = at
            else: b = page.shapes.add_textbox(*at)
            f = b.text_frame; f.word_wrap = True; f.margin_left = f.margin_right = f.margin_top = f.margin_bottom = 0; f.vertical_anchor = dict(top=MSO_ANCHOR.TOP,middle=MSO_ANCHOR.MIDDLE,bottom=MSO_ANCHOR.BOTTOM)[o['valign']]
            for i,rows in enumerate(o['rows']):
                p = f.paragraphs[0] if not i else f.add_paragraph(); p.alignment = dict(left=PP_ALIGN.LEFT,center=PP_ALIGN.CENTER,right=PP_ALIGN.RIGHT)[o['align']]
                p.line_spacing = Pt(o['size']*o['pitch']); p.space_before = Pt(o['size']*o['gap'] if i else 0); p.space_after = Pt(0)
                if o['role']=='number':
                    x = etree.SubElement(p._p,qn('a:fld')); x.set('id','{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}'); x.set('type','slidenum'); e = etree.SubElement(x,qn('a:rPr')); e.set('lang','en-IN'); e.set('sz',str(round(o['size']*100)))
                    etree.SubElement(etree.SubElement(e,qn('a:solidFill')),qn('a:schemeClr')).set('val',THEME[o['color']][0].replace('dk1','tx1').replace('lt1','bg1').replace('dk2','tx2').replace('lt2','bg2')); etree.SubElement(x,qn('a:t')).text = ' '.join(rows); continue
                run = p.add_run(); run.text = ' '.join(rows); run.font.size = Pt(o['size']); run.font.bold = o['bold']; paint(run.font.color,o['color'])
                run.font.name = '+mj-lt' if o['font']==look['head'] and look['head']!='sans' else '+mn-lt'
        if not any(o.get('role')=='title' for o in s.shapes): head._element.getparent().remove(head._element)
        if s.notes: page.notes_slide.notes_text_frame.text = s.notes
    out = io.BytesIO(); prs.save(out); return out.getvalue()

# ---------- PDF and pictures ----------
def pdf(slides,look,title):
    d = FPDF(unit='in',format=(H,W),orientation='L'); d.set_auto_page_break(False); d.set_margin(0); d.set_title(title); d.set_author('DKAI Technologies'); d.c_margin = 0; C = look['colors']
    for kind,(_,file) in FONTS.items():
        for bold in ('','B'): d.add_font(kind,bold,ASSETS/'fonts'/f"{file}-{'Bold' if bold else 'Regular'}.ttf")
    tone = lambda name: tuple(int(C[name][i:i+2],16) for i in (0,2,4))
    for s in slides:
        d.add_page(); d.set_fill_color(*tone(s.back)); d.rect(0,0,W,H,'F')
        for o in s.shapes:
            if o['kind']=='line':
                d.set_draw_color(*tone(o['color'])); d.set_line_width(o['size']/72); d.line(o['x1'],o['y1'],o['x2'],o['y2'])
                if o['arrow']:
                    t = math.atan2(o['y2']-o['y1'],o['x2']-o['x1']); z = .1; d.set_fill_color(*tone(o['color']))
                    d.polygon([(o['x2'],o['y2']),*((o['x2']-z*math.cos(t+k),o['y2']-z*math.sin(t+k)) for k in (-.5,.5))],style='F')
            elif o['kind'] in ('picture','icon'): d.image(io.BytesIO(o['data'] if o['kind']=='picture' else icon(o['name'],C[o['color']],640 if o['w']>.9 else 192)),o['x'],o['y'],o['w'],o['h'],alt_text=o['alt'] or None)
            elif o['kind'] in ('box','dot'):
                style = ('D' if o.get('line') else '')+('F' if o['fill'] else '')
                if o['fill']: d.set_fill_color(*tone(o['fill']))
                if o.get('line'): d.set_draw_color(*tone(o['line'])); d.set_line_width(1/72)
                if o['kind']=='dot': d.ellipse(o['x'],o['y'],o['w'],o['h'],style)
                elif o['radius']: d.rect(o['x'],o['y'],o['w'],o['h'],style,round_corners=True,corner_radius=o['radius'])
                else: d.rect(o['x'],o['y'],o['w'],o['h'],style)
            else:
                d.set_font(o['font'],'B' if o['bold'] else '',o['size']); d.set_text_color(*tone(o['color'])); step = o['size']*o['pitch']/72
                y = o['y']+dict(top=0,middle=(o['h']-o['tall'])/2,bottom=o['h']-o['tall'])[o['valign']]
                for i,rows in enumerate(o['rows']):
                    if i: y += o['size']*o['gap']/72
                    for l in rows:
                        spare = o['w']-width(l,o['size'],o['font'],o['bold']); d.text(o['x']+dict(left=0,center=spare/2,right=spare)[o['align']],y+step*.79,l); y += step
    return bytes(d.output())

one_at_a_time = threading.Lock()   # the PDF renderer is not safe to use from two requests at once
def pictures(raw,wide=1280):
    import pypdfium2
    out = []
    with one_at_a_time:
        doc = pypdfium2.PdfDocument(raw)
        try:
            for page in doc: b = io.BytesIO(); page.render(scale=wide/page.get_width()).to_pil().convert('RGB').save(b,'JPEG',quality=86); out.append(b.getvalue())
        finally: doc.close()
    return out
