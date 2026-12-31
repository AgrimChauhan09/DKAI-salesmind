"""Phone numbers, emails and web addresses: cleaning and checking. A valid format never proves who a number belongs to."""
import re
from urllib.parse import urlsplit
import phonenumbers

KINDS = dict(direct='Direct professional contact',clinic='Clinic reception',hospital='Hospital reception',appointment='Appointment booking',department='Department contact',admin='Administrative contact',
             shared='Shared business number',whatsapp='Published business WhatsApp',unknown='Unknown contact type',conflicting='Conflicting contact')
PIECE = re.compile(r'\+?\(?\d[\d ().\-]{5,18}\d')
EXT = re.compile(r'\s*(?:ext\.?|extn\.?|extension|x)\s*[:.\-]?\s*(\d{1,5})\b',re.I)
EMAIL = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}",re.I)
FAKE_MAIL = re.compile(r'^(?:test|abc|xyz|na|none|noemail|no-?reply|example|dummy|email|your-?name|user|name|sample)@|@(?:example|test|domain|email|yourdomain|abc|xyz|sentry|wixpress)\.',re.I)
PUBLIC_MAIL = ('gmail.com','yahoo.com','yahoo.co.in','yahoo.in','hotmail.com','outlook.com','rediffmail.com','live.com','icloud.com','ymail.com')

def placeholder(digits):
    """9999999999, 1234567890 and similar fillers."""
    d = digits[-10:]
    return len(set(d))<=2 or d in ('1234567890','0123456789','9876543210','9123456789') or bool(re.search(r'0{6,}$',d))

def phone(text):
    """One Indian number as {value, show, type, ext}, or None if it cannot be a real one."""
    text = str(text or '').strip()
    ext = EXT.search(text); body = text[:ext.start()] if ext else text
    # Spreadsheets turn 8347165451 into 8,347,165,451, 8347165451.0 or 8.34717E+09. The last one has lost digits.
    if re.search(r'\d[eE][+]?\d',body): return None
    body = re.sub(r'\.0$','',body)
    if re.fullmatch(r'\d{1,2}(?:,\d{3}){3}',body): body = body.replace(',','')
    digits = re.sub(r'\D','',body)
    if body.strip().startswith('+') and not digits.startswith('91'): return None
    if not 10<=len(digits)<=13: return None
    try: n = phonenumbers.parse(digits if not digits.startswith('91') or len(digits)<12 else '+'+digits,'IN')
    except phonenumbers.NumberParseException: return None
    if n.country_code!=91 or not phonenumbers.is_valid_number(n) or placeholder(str(n.national_number)): return None
    kind = phonenumbers.number_type(n); T = phonenumbers.PhoneNumberType
    return dict(value=phonenumbers.format_number(n,phonenumbers.PhoneNumberFormat.E164),show=phonenumbers.format_number(n,phonenumbers.PhoneNumberFormat.INTERNATIONAL),
                type='mobile' if kind==T.MOBILE else 'landline' if kind==T.FIXED_LINE else 'toll_free' if kind==T.TOLL_FREE else 'other',ext=ext[1] if ext else None)

def phones(text):
    """Every different number in a cell or a page. 98250 12345 / 0265-2345678 gives two."""
    text, out = str(text or ''), {}
    for part in re.split(r'[/;|\n]|,(?!\d{3}(?:,|\b(?!\d)))|\bor\b|&',text):
        whole = phone(part)
        for p in [whole] if whole else [phone(m.group()+(e.group() if (e:=EXT.match(part,m.end())) else '')) for m in PIECE.finditer(part)]+split_pair(part):
            if p: out.setdefault(p['value'],p)
    return list(out.values())

def split_pair(part):
    """Two ten-digit numbers written with only a space between them."""
    m = re.fullmatch(r'\D*([6-9]\d{4}[ -]?\d{5})[ ,]+([6-9]\d{4}[ -]?\d{5})\D*',part)
    return [phone(m[1]),phone(m[2])] if m else []

def email(text):
    """One address in lower case, or None. Never built from a name."""
    m = EMAIL.search(re.sub(r'\s*(?:\[at\]|\(at\))\s*','@',re.sub(r'\s*(?:\[dot\]|\(dot\))\s*','.',str(text or ''),flags=re.I),flags=re.I))
    if not m: return None
    value = m.group().strip(".'-").lower()
    local, _, host = value.partition('@')
    if FAKE_MAIL.search(value) or '..' in value or len(local)>64 or len(value)>200 or re.search(r'\.(?:png|jpe?g|gif|webp|svg)$',host): return None
    return value
def emails(text): return list(dict.fromkeys(e for m in EMAIL.finditer(str(text or '')) if (e:=email(m.group()))))

def mail_kind(value,site=None):
    """'organisation' for a role address or the facility's own domain, otherwise 'professional'."""
    local, _, host = value.partition('@')
    if re.match(r'(?:info|contact|care|help|support|admin|reception|appointments?|enquir\w*|office|hr|hospital|clinic|mail|feedback)\b',local): return 'organisation'
    return 'organisation' if host not in PUBLIC_MAIL and not re.search(r'dr[._]?\w+|\w+[._]\w+',local) else 'professional'

def domain(url):
    """The site name without www: https://www.apollo.com/x gives apollo.com. Copied pages on one site count once."""
    try: host = (urlsplit(str(url)).hostname or '').lower()
    except ValueError: return ''
    parts = host.removeprefix('www.').split('.')
    keep = 3 if len(parts)>2 and parts[-2] in ('co','gov','org','net','ac','nic','edu','res') and len(parts[-1])==2 else 2
    return '.'.join(parts[-keep:])

def web(url):
    """A plain public http(s) address, or None."""
    url = str(url or '').strip()
    if url and not re.match(r'[a-z][a-z0-9+.-]*:',url,re.I) and re.match(r'(?:www\.)?[\w-]+(?:\.[\w-]+)+(?:/|$)',url): url = 'https://'+url
    try: u = urlsplit(url); port = u.port
    except ValueError: return None
    if u.scheme not in ('http','https') or not u.hostname or u.username or '\\' in url or '.' not in u.hostname or re.fullmatch(r'[\d.]+',u.hostname) or port not in (None,80,443): return None
    return url[:500]
