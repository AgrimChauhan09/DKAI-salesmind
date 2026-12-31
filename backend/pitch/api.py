"""The /pitch/... requests: the files of a pitch, and sending it. Nothing is stored, every file is drawn from the pitch in the chat."""
import base64, functools, json, re
from .. import config
from . import draw, mail, writer

PATHS = ('file','preview','send')
TYPES = dict(pptx='application/vnd.openxmlformats-officedocument.presentationml.presentation',pdf='application/pdf')

def file_name(spec,kind): return 'DKAI for '+(re.sub(r'[^A-Za-z0-9 ]+','',spec['doctor']['name']).strip()[:50] or 'doctor')+'.'+kind
@functools.lru_cache(12)
def made(text,kind,seller=''):
    """The same pitch is often asked for twice: once to look at it and once to download it."""
    spec = json.loads(text); slides, look = writer.drawn(spec,json.loads(seller or 'null')); title = 'DKAI Technologies for '+spec['doctor']['name']
    if kind=='pptx': return draw.pptx(slides,look,title)
    if kind=='pdf': return draw.pdf(slides,look,title)
    return tuple(draw.pictures(made(text,'pdf',seller)))

def handle(action,data,me,who):
    """Returns JSON data, or (bytes, type, file name)."""
    spec = writer.clean(data.get('pitch'))
    if not spec: raise ValueError('There is no presentation in this request.')
    letter = spec['email']; text = json.dumps({k:v for k,v in spec.items() if k not in ('email','facts','told_us')},sort_keys=True); kind = data.get('kind'); seller = json.dumps({k:me.get(k,'') for k in ('name','email','phone')}) if me else ''
    if action=='file':
        if kind=='pictures': return dict(slides=[base64.b64encode(b).decode() for b in made(text,'pictures',seller)])
        if kind not in TYPES: raise ValueError('Choose PowerPoint or PDF.')
        return made(text,kind,seller), TYPES[kind], file_name(spec,kind)
    # On the public server only a logged-in person may send, or anyone could use it for spam.
    if config.PUBLIC and not me: raise PermissionError('Log in to send an email.')
    kind = kind if kind in TYPES else 'pdf'; name = file_name(spec,kind)
    if action=='preview': return mail.preview(who,data.get('to'),letter,kind,name)
    return mail.send(who,data.get('to'),data.get('again'),data.get('confirmed'),data.get('ticket'),letter,kind,name,made(text,kind,seller),(me or {}).get('email',''),writer.person(me).get('name') or 'DKAI Technologies')
