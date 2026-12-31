"""Sending the email, only after a person checked the address and the text. Optional: it needs the SMTP settings in .env."""
import hashlib, hmac, json, os, re, secrets, smtplib, ssl, threading, time
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from .. import limits

HOST, USER, PASSWORD = (os.getenv(k,'').strip() for k in ('SMTP_HOST','SMTP_USER','SMTP_PASSWORD'))
PORT = int(os.getenv('SMTP_PORT') or 587); FROM = os.getenv('MAIL_FROM','').strip() or USER
ADDRESS = re.compile(r'[A-Za-z0-9._%+-]{1,64}@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24}')
SECRET, LIFE = secrets.token_bytes(32), 600
each_day = limits.Limit(int(os.getenv('MAILS_PER_DAY') or 30),86400)
used, lock = {}, threading.Lock()
ready = lambda: bool(HOST and FROM and (PASSWORD or not USER))
class Off(ValueError): pass

def address(value):
    value = str(value or '').strip()
    if len(value)>254 or not ADDRESS.fullmatch(value) or '..' in value: raise ValueError('This email address is not valid. Check it.')
    return value.lower()

def mark(who,to,mail,kind,name,until):
    """A signature over exactly what was shown. Any change afterwards makes it invalid."""
    return hmac.new(SECRET,json.dumps([who,to,mail['subject'],mail['body'],kind,name,until]).encode(),hashlib.sha256).hexdigest()

def preview(who,to,mail,kind,name):
    """Step one. Nothing is sent. Returns what will be sent, and a ticket for exactly this message."""
    if not ready(): raise Off('Sending is not set up. Add SMTP_HOST, SMTP_USER and SMTP_PASSWORD to .env and restart, or copy the email.')
    to = address(to)
    if not mail['subject'].strip() or len(mail['body'])<40: raise ValueError('The email needs a subject and a text.')
    until = int(time.time())+LIFE
    return dict(to=to,sender=FROM,subject=mail['subject'],body=mail['body'],file=name,ticket=f'{until}.{mark(who,to,mail,kind,name,until)}')

def send(who,to,again,confirmed,ticket,mail,kind,name,raw,reply_to='',person=''):
    """Step two. Sends once, to the address that was typed twice, and only with the ticket from step one."""
    if not ready(): raise Off('Sending is not set up.')
    to = address(to)
    if address(again)!=to: raise ValueError('The two addresses are not the same. Type the address again.')
    if confirmed is not True: raise ValueError('Confirm that you checked the address and the text.')
    until, _, sign = str(ticket or '').partition('.')
    if not until.isdigit() or int(until)<time.time(): raise ValueError('This preview is too old. Open it again.')
    if not hmac.compare_digest(sign,mark(who,to,mail,kind,name,int(until))): raise ValueError('The email changed after the preview. Open the preview again.')
    with lock:
        for k in [k for k,v in used.items() if v<time.time()]: del used[k]
        if sign in used: raise ValueError('This email was already sent.')
        used[sign] = int(until)
    try:
        if not each_day.take(who): raise ValueError('You have reached today’s limit for sending.')
        m = EmailMessage(); clean = lambda s: ' '.join(str(s).split()); m['Subject'] = clean(mail['subject']); m['From'] = formataddr((clean(person)[:60],FROM)) if person else FROM; m['To'] = to; m['Message-ID'] = make_msgid(domain=FROM.split('@')[-1])
        if reply_to and ADDRESS.fullmatch(reply_to): m['Reply-To'] = reply_to
        m.set_content(mail['body']); sub = 'pdf' if kind=='pdf' else 'vnd.openxmlformats-officedocument.presentationml.presentation'; m.add_attachment(raw,maintype='application',subtype=sub,filename=name)
        safe = ssl.create_default_context()
        with (smtplib.SMTP_SSL(HOST,PORT,timeout=40,context=safe) if PORT==465 else smtplib.SMTP(HOST,PORT,timeout=40)) as s:
            if PORT!=465 and HOST not in ('127.0.0.1','localhost'): s.starttls(context=safe)
            if USER: s.login(USER,PASSWORD)
            s.send_message(m)
    except Exception as e:
        with lock: used.pop(sign,None)   # nothing left the server, so the same preview may be tried again
        if isinstance(e,ValueError): raise
        print('Email not sent:',type(e).__name__,flush=True)   # no address and no text in the log
        why = {smtplib.SMTPAuthenticationError:'The mail server did not accept SMTP_USER or SMTP_PASSWORD.',smtplib.SMTPRecipientsRefused:'The mail server refused this address.'}.get(type(e),'The mail server could not be reached or refused the email.')
        raise ValueError(why+' Nothing was sent.') from None
    return dict(sent=True,to=to)
