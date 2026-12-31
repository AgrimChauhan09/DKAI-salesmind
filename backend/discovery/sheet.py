"""The team's sales sheet (read only, kept in memory) and the Excel export."""
import csv, io, re, zipfile
from datetime import date, datetime
from . import contacts, evidence, geo, prospects, score, sources, spec as specs, taxonomy

MAX_FILE, MAX_ROWS = 5_000_000, 20000
COLUMNS = dict(date=r'date|lead date|created',spoc=r'sales spoc|spoc|sales rep\w*|sales person|salesperson|owner name|assigned to',name=r'prospect(?: name)?|(?:doctor|dr|customer|lead|client|contact)(?: s)? name|name|doctor|name of (?:the )?(?:doctor|prospect)',category=r'category|special\w+|department|type of doctor',
    experience=r'experience.*|exp\w*|years',facility=r'facility(?: type)?|type of facility|practice type|clinic type|setup',clinic=r'(?:clinic|hospital|facility|organi[sz]ation)(?: hospital)? name|clinic|hospital|clinic hospital',staff=r'(?:number|no|num|count) of staff|staff.*|team size',phone=r'phone.*|mobile.*|contact(?: (?:no|number|details))?|whatsapp.*|telephone',email=r'e ?mail.*',
    city=r'city.*|location|town|place',status=r'status|lead status|stage|current status',next=r'next (?:follow ?up|action).*|follow ?up(?: date)?',remarks=r'remarks?|notes?|comments?|feedback|previous interactions?|history',product=r'product.*|pitched.*',payment=r'payment.*',registration=r'registration.*|reg(?: no| number)?',address=r'address|area|locality',pin=r'pin ?code|pin|zip')
FIXED = ('date','spoc','name','category','experience','facility','staff','phone','email','city','status','next','remarks')
CLASSES = dict(stop='Marked do not contact in your sheet',rejected='Rejected or lost before',paid='Existing paid customer',customer='Existing customer',trial='Existing trial',contacted='Contacted before',lead='Already a lead in your sheet',probable='Probable duplicate of a sheet lead',review='Needs a manual check against your sheet')

def status_class(*values):
    """What the sheet says about this lead. The strongest statement wins."""
    t = ' '.join(str(v or '') for v in values).lower()
    for name,words in (('stop',r"do ?n[o']t (?:contact|call)|\bdnc\b|do not disturb|never contact"),('rejected',r'not interested|uninterested|reject|\blost\b|declin|refus'),('trial',r'trial'),('paid',r'\bpaid\b|payment (?:done|received|complete)|renew'),('customer',r'customer|\bwon\b|converted|closed won|payment pending|payment due|upsell'),('contacted',r'contact|conversation|demo|visit|follow|interested|negotiat|proposal|called|met\b|spoke')):
        if re.search(words,t): return name
    return 'lead'

def cell(value):
    if value is None: return ''
    if isinstance(value,(datetime,date)): return value.strftime('%d/%m/%Y')
    # Excel stores 9825012345 as a number. Keep every digit and drop the ".0".
    if isinstance(value,float) and value.is_integer(): return str(int(value))
    text = ' '.join(str(value).split())
    return '' if re.fullmatch(r'#(?:N/A|REF!|VALUE!|NAME\?|DIV/0!|NULL!|NUM!)',text) else text[:4000]

def tables(name,raw):
    """[(worksheet name, rows)] from a CSV or XLSX file. The content decides the type, not the file name."""
    if not raw: raise ValueError('The file is empty.')
    if len(raw)>MAX_FILE: raise ValueError('The file is larger than 5 MB. Remove extra sheets and try again.')
    if raw[:4]==b'PK\x03\x04':
        import openpyxl
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                if sum(i.file_size for i in z.infolist())>80_000_000: raise ValueError('The file is too large when opened.')
                if not any(i.filename=='xl/workbook.xml' for i in z.infolist()): raise ValueError('This is not an Excel workbook.')
            book = openpyxl.load_workbook(io.BytesIO(raw),data_only=True)
        except ValueError: raise
        except Exception: raise ValueError('This Excel file is damaged or protected with a password.') from None
        out = []
        for ws in book.worksheets:
            # A merged cell holds its value once. Give it to every row it covers.
            spans = {}
            for m in list(ws.merged_cells.ranges)[:5000]:
                top = ws.cell(m.min_row,m.min_col).value
                if m.max_row-m.min_row<2000: spans.update({(r,c):top for r in range(m.min_row,m.max_row+1) for c in range(m.min_col,m.max_col+1)})
            out.append((ws.title,[[cell(spans.get((c.row,c.column),c.value)) for c in row[:60]] for row in ws.iter_rows(max_row=min(ws.max_row or 0,MAX_ROWS+20))]))
        return out
    if raw[:4] in (b'%PDF',b'\xd0\xcf\x11\xe0') or b'\x00' in raw[:2000]: raise ValueError('Upload an .xlsx or .csv file. Save an old .xls file as .xlsx first.')
    try: text = raw.decode('utf-8-sig')
    except UnicodeDecodeError: text = raw.decode('cp1252','replace')
    first = text[:5000]
    mark = max(',;\t|',key=lambda d: first.count(d))
    try: rows = [[cell(c) for c in r[:60]] for _,r in zip(range(MAX_ROWS+20),csv.reader(io.StringIO(text),delimiter=mark))]
    except csv.Error: raise ValueError('This CSV file could not be read.') from None
    return [(re.sub(r'\.\w+$','',name or 'Sheet')[:60],rows)]

def header(row):
    """{column index: field}. The first column with a meaning keeps it."""
    found = {}
    for i,c in enumerate(row):
        key = geo.norm(c)
        field = next((f for f,w in COLUMNS.items() if key and f not in found.values() and re.fullmatch(w,key)),None)
        if field: found[i] = field
    return found

def read(name,raw):
    """The sheet as clean rows, with a summary of what was understood."""
    rows, sheets, skipped = [], [], []
    for title,table in tables(name,raw):
        at, columns = next(((i,h) for i,r in enumerate(table[:15]) if 'name' in (h:=header(r)).values() and len(h)>=2),(None,None))
        if columns is None:
            # No header row, but the usual column order.
            if table and len(table[0])>=10 and any(re.match(r'\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d\d-\d\d',r[0]) for r in table[:3]): at, columns = -1, dict(enumerate(FIXED))
            else:
                if any(any(r) for r in table): skipped.append(title)
                continue
        n = 0
        for r in table[at+1:]:
            v = {f:r[i] for i,f in columns.items() if i<len(r)}
            if len(prospects.plain_name(v.get('name')))<2 or header(r).get(0): continue
            rows.append(dict(v,row=len(rows)+1,sheet=title,phones=[p['value'] for p in contacts.phones(v.get('phone'))],emails=contacts.emails(v.get('email')),cls=status_class(v.get('status'),v.get('payment')) if status_class(v.get('remarks'))!='stop' else 'stop',specs=list(taxonomy.specialties(v.get('category') or ''))))
            n += 1
            if len(rows)>=MAX_ROWS: break
        sheets.append(dict(name=title,rows=n,columns=sorted(set(columns.values()))))
    if not rows: raise ValueError('No prospects found. The sheet needs a header row with a name column, such as Prospect Name.')
    return dict(name=str(name or 'Sales sheet')[:120],rows=rows,sheets=sheets,skipped=skipped,problems=problems(rows))

def problems(rows):
    """Conflicts inside the sheet itself, for a person to check. Nothing is changed or joined."""
    out, by_name, by_phone = [], {}, {}
    for r in rows:
        by_name.setdefault((prospects.plain_name(r['name']),geo.norm(r.get('city'))),[]).append(r)
        for v in r['phones']: by_phone.setdefault(v,[]).append(r)
        if r.get('phone') and not r['phones']: out.append(f"{r['name']}: the phone number in row {r['row']} is not valid.")
    for (name,_),rs in by_name.items():
        cats = [r['specs'] for r in rs if r['specs']]+[[s] for r in rs if len(r['specs'])>1 and prospects.related(r['specs'][:1],r['specs'][1:]) is False for s in r['specs']]
        if any(prospects.related(a,b) is False for a in cats for b in cats): out.append(f"{rs[0]['name']}: the sheet gives different specialties ("+', '.join(dict.fromkeys(s for c in cats for s in c))+').')
    for v,rs in by_phone.items():
        names = list(dict.fromkeys(r['name'] for r in rs))
        if len(names)>1: out.append(' and '.join(names[:4])+' share one phone number. Check which one it belongs to.')
    return list(dict.fromkeys(out))[:50]

def match(p,rows):
    """How a prospect relates to the sheet, or None when it is new. The sheet keeps its own status."""
    best = None
    def offer(rank,cls,label,r,exact=False):
        nonlocal best
        if best is None or rank>best[0]: best = (rank,dict({'class':cls,'label':label,'exact':exact,'name':r['name'],'row':r['row'],'sheet':r['sheet'],'status':r.get('status') or ''}))
    towns = prospects.cities(p); mine = {c['value'] for c in p['contacts']}
    for r in rows:
        town = geo.city_of(r['city']) if r.get('city') else None
        place = geo.norm((town or {}).get('name') or r.get('city'))
        near = None if not place or not towns else place in towns
        contact = bool(mine&set(r['phones']+r['emails']))
        if p['kind']=='facility':
            for n in (r.get('clinic'),r['name']):
                if n and prospects.places_match(p['name'],n):
                    if near or contact: offer(5,r['cls'],CLASSES[r['cls']],r,True)
                    elif near is False: offer(1,'branch','Another branch of an organisation in your sheet',r)
                    else: offer(2,'probable',CLASSES['probable'],r)
            continue
        m = prospects.names_match(p['name'],r['name'])
        if not m:
            # One front-desk number can serve many doctors, so a shared number alone proves nothing.
            if contact and not any(c['owner'] in ('hospital','shared') for c in p['contacts'] if c['value'] in r['phones']): offer(2,'review',f"Same number as {r['name']} in your sheet, but another name",r)
            continue
        fit = prospects.related(p['specialties'],r['specs'])
        if fit is False:
            if near is not False: offer(3,'review',f"Your sheet says {', '.join(r['specs'])} for this name",r)
        elif m=='same' and near and (fit or contact): offer(5,r['cls'],CLASSES[r['cls']],r,True)
        elif m=='same' and near is not False: offer(4,'probable',CLASSES['probable'],r)
        elif m=='same' and contact: offer(3,'other_place','Same doctor at another facility',r)
        elif m=='maybe' and near and fit is not False: offer(4 if contact else 2,'probable',CLASSES['probable'],r)
    return best and best[1]

# ---------- export ----------
def safe(value):
    """Text from the web can start like a formula. A leading quote mark makes Excel show it as plain text."""
    if isinstance(value,(int,float)) or value is None: return value
    t = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]','',str(value))[:32000]
    if re.match(r'\+91[\d ]{10,14}(?:$|[;,/] | ext )',t) and not re.search(r'[=(@!|]',t): return t
    return "'"+t if re.match(r'\s*[=+\-@\t\r|]',t) else t

def join(values): return '; '.join(dict.fromkeys(str(v) for v in values if v not in (None,'')))
def of(p,*kinds): return join(c['show'] for c in p['contacts'] if c['type'] in kinds and c['owner']!='conflicting')
OUTREACH = 'Published business contact. Permission for marketing is not confirmed.'

def lead_row(p,spoc,today):
    x, top = p['places'][0], (p.get('products') or [None])[0]
    note = join([f"Found by DKAI Agent on {today}",p['next'],'Check: '+', '.join(p['why']) if p['bucket']=='verify' else ''])
    return [today,spoc,p['name'],join(p['specialties']) or x['type'] or '',p['experience'],x['type'] or '',int(x['staff']) if x['staff'] else None,of(p,'phone','whatsapp'),of(p,'email'),x['city'],'New Lead Generated','',note,
            x['name'],join([x['locality'],x['pin']]),p['score']['level'],p['score']['points'],top['name'] if top else '',prospects.IDENTITY[p['identity']],(prospects.urls(p) or [''])[0]]
LEAD_HEAD = ['Date','Sales SPOC','Prospect Name','Category','Experience','Facility Type','Number of Staff','Phone','Email','City','Status','Next Follow-Up','Remarks','Facility','Area and PIN','Lead Priority','Priority Points (of 100)','DKAI Product to Show','Identity Confidence','Main Source']

def export(people,info,scope='all',spoc=''):
    """An .xlsx workbook as bytes. people are the records in scope. info describes the search and its counts."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    book, today = Workbook(), date.today().strftime('%d/%m/%Y')
    book.remove(book.active)
    def sheet(title,head,rows,widths=()):
        ws = book.create_sheet(title); ws.append(head)
        for r in rows:
            ws.append([safe(v) for v in r])
            for c in ws[ws.max_row]:
                if isinstance(c.value,str):
                    c.data_type = 's'
                    if contacts.web(c.value) and c.value.startswith('http') and ';' not in c.value: c.hyperlink = c.value; c.font = Font(color='0E4F4A',underline='single')
                c.alignment = Alignment(vertical='top',wrap_text=True)
        for c in ws[1]: c.font = Font(bold=True,color='FFFFFF'); c.fill = PatternFill('solid',fgColor='0E4F4A'); c.alignment = Alignment(vertical='center',wrap_text=True)
        for i in range(1,len(head)+1):
            longest = max((len(str(ws.cell(r,i).value or '')) for r in range(1,min(ws.max_row,200)+1)),default=10)
            ws.column_dimensions[get_column_letter(i)].width = widths[i-1] if i<=len(widths) else max(10,min(46,longest+2))
        ws.freeze_panes = 'A2'; ws.auto_filter.ref = ws.dimensions; return ws
    good = [p for p in people if p['bucket']=='qualified']; check = [p for p in people if p['bucket']=='verify']
    sheet('Qualified Leads',LEAD_HEAD,[lead_row(p,spoc,today) for p in good])
    sheet('Professional Profiles',['ID','Name','Doctor or Facility','Other Spellings','Specialties','Qualifications','Experience (years)','Registration','Council','Designation','Role','Facility','Facility Type','Ownership','Owner','Beds','Branches','Services','Accreditation','Address','Locality','City','District','State','PIN Code','Distance (km, straight line)','Phone','Phone Type','Email','Website','Appointment Link','Timings','Other Places of Work','Identity','Contact Confidence','Complete %','Missing','Outreach Status'],
        [[p['id'],p['name'],p['kind'].title(),join(p['other_names']),join(p['specialties']),join(p['qualifications']),p['experience'],p['registration'],p['council'],p['designation'],join(specs.ROLES[r] for x in p['places'] for r in x['roles']),x['name'],x['type'],(x['ownership'] or '').title(),x['owner'],x['beds'],x['branches'],join(x['services']),join(x['accreditation']),x['address'],x['locality'],x['city'],x['district'],x['state'],x['pin'],
          (p.get('distance') or {}).get('km'),of(p,'phone','whatsapp'),join(c['label'] for c in p['contacts'] if c['type'] in ('phone','whatsapp')),of(p,'email'),x['website'],next((c['value'] for c in p['contacts'] if c['type']=='booking'),''),x['timings'],join(join([o['name'],o['city']]) for o in p['places'][1:]),prospects.IDENTITY[p['identity']],p['contact_confidence'].title(),p['complete'],join(p['missing']),OUTREACH if of(p,'phone','whatsapp','email') else 'No checked contact'] for p in good+check for x in [p['places'][0]]])
    sheet('DKAI Opportunities',['Name','Product','Match (starting guess)','Why It May Fit (to be confirmed)','Availability','Official Page','Lead Priority','Points','Evidence Covered %','Known Factors','Unknown Factors','Opening Question','Next Step'],
        [[p['name'],t['name'],f"{round(t['fit']*100)}%",t['why'],t['label'],t['url'],p['score']['level'],p['score']['points'],p['score']['coverage'],join(f"{f['label']} {f['points']:g}/{f['weight']}" for f in p['score']['factors'] if f['points'] is not None),join(f['label'] for f in p['score']['factors'] if f['points'] is None),score.opener(p),p['next']] for p in good+check for t in p['products'][:3]])
    sheet('Needs Verification',['Name','Specialty','Facility','City','What to Check','Conflicting Information','Possible Double','Missing','Notes','Source'],
        [[p['name'],join(p['specialties']),p['places'][0]['name'],p['places'][0]['city'],join(p['why']),join(f"{c['field']}: {' or '.join(c['values'])} ({c['why']})" for c in p['conflicts']),join(f"{q['name']}, {q['place']} ({q['why']})" for q in p.get('similar',[])),join(p['missing']),join(p['notes']),(prospects.urls(p) or [''])[0]] for p in people if p['bucket']=='verify' or p['conflicts']])
    old = [p for p in people if p.get('existing')]
    sheet('Duplicates and Existing',['Name','Facility','City','Result','Matched With','Reason','Sheet and Row','Status in Your Sheet'],
        [[p['name'],p['places'][0]['name'],p['places'][0]['city'],'In your sales sheet' if p['existing']['exact'] else 'Check by hand',p['existing']['name'],p['existing']['label'],f"{p['existing']['sheet']}, row {p['existing']['row']}",p['existing']['status']] for p in old]
        +[[p['name'],p['places'][0]['name'],p['places'][0]['city'],'Same record found twice, joined',m['name'],m['why'],m['place'],''] for p in people for m in p.get('merged',[])])
    sheet('Research Sources',['Name','Field','Value','Evidence','Confidence','Source Type','Source','Retrieved (UTC)','Reuse Note'],
        [[p['name'],f['field'].replace('_',' ').title(),f['value'] if isinstance(f['value'],(int,float)) else str(f['value']),f['label'],f['confidence'].title(),(sources.kind_of(u) if u else '').title(),u,(f['retrieved_at'] or '')[:19].replace('T',' '),reuse(u)] for p in good+check for f in facts(p) for u in f['sources'][:3]])
    counts = info.get('counts',{})
    sheet('Discovery Summary',['Item','Value'],[['Request',info.get('text','')],['Exported on',today],['Records in this file',{'all':'All results','selected':'Selected leads','view':'Current filtered view','high':'High priority','verify':'Needs verification','existing':'Existing lead comparison'}.get(scope,scope)],['Filters used',join(info.get('chips',[]))],['Extra filters on the results',join(info.get('filters',[]))],['Research depth',info.get('mode','')],
        *[[k,v] for k,v in counts.items()],*[['Area: '+c['name'],c['label']] for c in info.get('coverage',[])],*[['Source: '+c['name'],c['label']] for c in info.get('sources',[])],['Research calls',info.get('calls')],['Cost reported by the API (USD)',info.get('cost')],['Limits of this research',join(info.get('limits',[]))]],(38,100))
    out = io.BytesIO(); book.save(out); return out.getvalue()

def reuse(url):
    kind = sources.kind_of(url) if url else ''
    return {'directory':'Commercial directory. Confirm with an official source before use.','government':'Government record. Name the source.','profile':'Public professional profile.'}.get(kind,'Public page. Link to it, do not copy it.')

def facts(p):
    """One line per important field, with its evidence label and sources."""
    site, out = next(iter(p['sites']),None), []
    for field,entries in p['facts'].items():
        clash = next((c['values'] for c in p['conflicts'] if c['field']==field),None)
        for e in entries: out.append(evidence.fact(field,e['value'],e['items'],site,clash))
    for c in p['contacts']: out.append(evidence.fact(c['type'],c['show'],c['items'],site,[c['show']] if c['owner']=='conflicting' else None))
    return out
