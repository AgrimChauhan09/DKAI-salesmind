"""Accounts, logins and saved chats, kept in three Milvus collections.

Forgot a password? Run in the project folder: python -m backend.auth name@example.com"""
import hashlib, hmac, json, re, secrets, threading, time
from . import milvus

USERS, CHATS, PROFILES = 'dkai_users', 'dkai_conversations', 'dkai_profiles'
# Field name and text size in bytes. 0 is a whole number.
USER_FIELDS = dict(id=64,email=400,name=400,password=300,created=0,logins=8000)
# The phone number came later. It has its own collection, so accounts made before it stay as they are.
PROFILE_FIELDS = dict(id=64,phone=60)
# Milvus keeps at most 65,535 bytes in one field, so a long chat is stored as several numbered parts.
CHAT_FIELDS = dict(id=200,user=64,chat=64,title=1000,version=0,part=0,parts=0,data=65535)
PART = 16000   # characters. One takes at most four bytes.
DAYS, MAX_LOGINS = 30, 20
TRIES, WAIT = 8, 900   # wrong passwords allowed per email, and the pause in seconds
KEEP = 60   # seconds a checked login is remembered, so each click does not ask Milvus again
EMAIL = re.compile(r'[^@\s]+@[^@\s]+\.[^@\s]{2,}')
CHAT_ID = re.compile(r'[A-Za-z0-9_-]{1,64}')
failed, seen, lock, writing = {}, {}, threading.Lock(), threading.Lock()
hashing = threading.BoundedSemaphore(2)
state = dict(ready=False,version=0)

class Denied(Exception):
    """A login problem that is safe to show."""

def setup():
    """Create the collections once."""
    with lock:
        if not state['ready']:
            for name,fields in ((USERS,USER_FIELDS),(CHATS,CHAT_FIELDS),(PROFILES,PROFILE_FIELDS)):
                if milvus.create(name,fields): print('Created Milvus collection',name,flush=True)
            state['ready'] = True

def scrypt(password,salt):
    with hashing: return hashlib.scrypt(password.encode(),salt=salt,n=2**16,r=8,p=1,maxmem=2**27).hex()
def hashed(password):
    salt = secrets.token_bytes(16)
    return salt.hex()+':'+scrypt(password,salt)
def matches(password,stored):
    salt,_,value = stored.partition(':')
    return hmac.compare_digest(scrypt(password,bytes.fromhex(salt)),value)
# Checked when the email is unknown, so both cases take the same time.
NOBODY = '00'*16+':'+'00'*64

def text(data,key,top):
    value = data.get(key)
    if not isinstance(value,str) or len(value)>top: raise ValueError(f'Enter a valid {key}.')
    return value
def email_of(data):
    email = text(data,'email',200).strip().lower()
    if not EMAIL.fullmatch(email): raise ValueError('Enter a valid email address.')
    return email
def name_of(data):
    name = ' '.join(''.join(c if c.isprintable() else ' ' for c in text(data,'name',80)).split())
    if not name: raise ValueError('Enter your name.')
    return name
def phone_of(data):
    """One clear way to write a number, because it is printed on the last slide. Ten digits alone are an Indian mobile number."""
    raw = text({'phone number':data.get('phone')},'phone number',40); digits = re.sub(r'\D','',raw)
    if not re.fullmatch(r'\s*\+?[\d\s().-]+',raw): raise ValueError('Enter a valid phone number.')
    if m:=re.fullmatch(r'(?:91|0)?([6-9]\d{4})(\d{5})',digits): return f'+91 {m[1]} {m[2]}'
    if raw.strip()[0]!='+' or not 8<=len(digits)<=15: raise ValueError('Enter a valid phone number with the country code, for example +91 98765 43210.')
    return ' '.join(raw.split())
def strong(password):
    if len(password)<8: raise ValueError('Use a password with at least 8 characters.')
    return password

def digest(token): return hashlib.sha256(token.encode()).hexdigest()
# The email decides the id, so one email can only ever have one account.
def user_id(email): return digest('dkai:'+email)[:32]
def find(user):
    setup()
    rows = milvus.query(USERS,f'id == "{user}"',list(USER_FIELDS),1)
    return dict({f:rows[0][f] for f in USER_FIELDS},created=int(rows[0]['created']),logins=json.loads(rows[0]['logins'])) if rows else None
def store(row): milvus.put(USERS,[dict(row,logins=json.dumps(row['logins']))])

def phone(user):
    rows = milvus.query(PROFILES,f'id == "{user}"',['id','phone'],1)
    return rows[0]['phone'] if rows else ''

def start(row):
    """Open a login. Only a hash of the token is stored."""
    token, now = row['id']+'.'+secrets.token_urlsafe(32), time.time()
    live = sorted(((k,v) for k,v in row['logins'].items() if v>now),key=lambda x:x[1])[-(MAX_LOGINS-1):]
    store(dict(row,logins={**dict(live),digest(token):int(now+DAYS*86400)}))
    return token

def signup(data):
    name, email, number, password = name_of(data), email_of(data), phone_of(data), strong(text(data,'password',200))
    secret = hashed(password)
    with writing:
        if find(user_id(email)): raise ValueError('This email already has an account. Log in instead.')
        milvus.put(PROFILES,[dict(id=user_id(email),phone=number)])
        return start(dict(id=user_id(email),email=email,name=name,password=secret,created=int(time.time()),logins={}))

def login(data):
    email, password, now = email_of(data), text(data,'password',200), time.time()
    with lock:
        recent = failed[email] = [t for t in failed.get(email,[]) if t>now-WAIT]
        if len(recent)>=TRIES: raise Denied('Too many wrong passwords. Try again in 15 minutes.')
        # Counted before the check, so parallel guesses cannot slip through.
        recent.append(now)
        for key in [k for k,v in failed.items() if not v or v[-1]<now-WAIT]: del failed[key]
    try: row = find(user_id(email))
    except milvus.Down:
        with lock: failed.get(email,[]) and failed[email].pop()
        raise
    if not matches(password,row['password'] if row else NOBODY) or not row: raise Denied('Wrong email or password.')
    with lock: failed.pop(email,None)
    with writing: return start(find(row['id']))

def owner(token):
    user = token.partition('.')[0]
    return user if re.fullmatch(r'[0-9a-f]{32}',user) else None
def logout(token):
    if not owner(token): return
    with lock: seen.pop(digest(token),None)
    with writing:
        row = find(owner(token))
        if row and row['logins'].pop(digest(token),None): store(row)
    with lock: seen.pop(digest(token),None)

def user(token):
    if not owner(token): return None
    key, now = digest(token), time.time()
    with lock:
        for k in [k for k,v in seen.items() if v[1]<now]: del seen[k]
        if key in seen: return seen[key][0]
    row = find(owner(token))
    if not row or row['logins'].get(key,0)<=now: return None
    me = dict({k:row[k] for k in ('id','name','email')},phone=phone(row['id']))
    with lock: seen[key] = (me,now+KEEP)
    return me

def update(user,data):
    """Change the name and phone number. The email is the login, so it stays."""
    name, number = name_of(data), phone_of(data)
    with writing:
        row = find(user)
        if not row: raise ValueError('This account no longer exists.')
        milvus.put(PROFILES,[dict(id=user,phone=number)])
        if row['name']!=name: store(dict(row,name=name))
    with lock:
        for k in [k for k,v in seen.items() if v[0]['id']==user]: del seen[k]
    return dict(id=user,name=name,email=row['email'],phone=number)

# Every chat request names the user, so one account can never reach another account's chats.
def newest(user):
    """The newest complete copy of each chat: its version and row ids."""
    setup()
    rows = []
    while len(rows)%1000==0:
        page = milvus.query(CHATS,f'user == "{user}"',['id','chat','version','part','parts'],1000,len(rows))
        rows += page
        if not page or len(rows)>=16000: break
    copies = {}
    for r in rows: copies.setdefault((r['chat'],int(r['version'])),{})[int(r['part'])] = (r['id'],int(r['parts']))
    best = {}
    for (chat,version),parts in copies.items():
        # A copy with a missing part was cut off while saving. The one before it is still there.
        if len(parts)==next(iter(parts.values()))[1] and version>best.get(chat,(0,))[0]: best[chat] = (version,[parts[i][0] for i in range(len(parts))])
    return sorted(best.values(),reverse=True)
def chats(user):
    wanted = newest(user)
    ids, text = [i for _,parts in wanted for i in parts], {}
    for n in range(0,len(ids),100):
        text.update((r['id'],r['data']) for r in milvus.query(CHATS,'id in '+json.dumps(ids[n:n+100]),['id','data'],100))
    return '['+','.join(''.join(text[i] for i in parts) for _,parts in wanted if all(i in text for i in parts))+']'
def save(user,chat):
    """Write the new copy first, then remove older ones. A failure in between never loses the chat."""
    if not isinstance(chat,dict) or not isinstance(chat.get('id'),str) or not CHAT_ID.fullmatch(chat['id']): raise ValueError('Invalid chat.')
    setup()
    with lock: version = state['version'] = max(state['version']+1,int(time.time()*1000))
    data, key = json.dumps(chat,ensure_ascii=False), chat['id']
    pieces = [data[i:i+PART] for i in range(0,len(data),PART)]
    milvus.put(CHATS,[dict(id=f'{user}:{key}:{version}:{n}',user=user,chat=key,title=str(chat.get('title') or '')[:200],version=version,part=n,parts=len(pieces),data=p) for n,p in enumerate(pieces)])
    milvus.delete(CHATS,f'user == "{user}" and chat == "{key}" and version < {version}')
def remove(user,ids):
    if not isinstance(ids,list) or not all(isinstance(i,str) and CHAT_ID.fullmatch(i) for i in ids): raise ValueError('Invalid chat.')
    setup()
    for n in range(0,len(ids),100): milvus.delete(CHATS,f'user == "{user}" and chat in {json.dumps(ids[n:n+100])}')

def reset(email,password):
    """Set a new password and log the account out everywhere."""
    row = find(user_id(email.strip().lower()))
    if not row: raise ValueError('No account uses this email.')
    store(dict(row,password=hashed(strong(password)),logins={}))

if __name__=='__main__':
    import getpass, sys
    if len(sys.argv)!=2: sys.exit(__doc__)
    try: reset(sys.argv[1],getpass.getpass('New password (hidden): '))
    except (ValueError,milvus.Down) as e: sys.exit(str(e))
    print('Password changed. Log in again in the browser.')
