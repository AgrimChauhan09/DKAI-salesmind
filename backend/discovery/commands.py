"""Follow-up messages about the list on the screen. Fixed rules read the common ones, so they cost nothing."""
import re
from . import spec as specs, taxonomy

ORDINALS = dict(first=1,second=2,third=3,fourth=4,fifth=5,sixth=6,seventh=7,eighth=8,ninth=9,tenth=10)
COUNT = dict(two=2,three=3,four=4,five=5,six=6,seven=7,eight=8,nine=9,ten=10)
NUM = r'(\d{1,3}|'+'|'.join(COUNT)+')'
def n(word): return COUNT.get(word) or int(word)
REMOVE = r'\b(?:remove|exclude|drop|delete|without|hide|take out|leave out)\b'

def which(low):
    """(positions, top): 'second and fifth' gives [2, 5], 'top three' gives 3."""
    top = re.search(r'\b(?:top|first|best)\s+'+NUM+r'\b',low)
    if top: return [], n(top[1])
    spots = [ORDINALS[w] for w in re.findall(r'\b('+'|'.join(ORDINALS)+r')\b',low)]
    spots += [int(x) for x in re.findall(r'(?:#|\bnumber |\bno\.? |\bdoctor |\blead )(\d{1,3})\b(?!\s*(?:years?|yrs?|km|beds?))',low)]+[int(x) for x in re.findall(r'\b(\d{1,3})(?:st|nd|rd|th)\b',low)]
    return list(dict.fromkeys(spots)), None

def read(text):
    """{action, mode, which, top, sort, limit, filter} or None when the rules are not sure."""
    text = ' '.join(str(text or '').split()); low = text.lower().strip(' .!?')
    out = lambda action,**kw: dict(dict(action=action,mode='keep',which=[],top=None,sort='',limit=None,filter=None),**kw)
    has = lambda words: re.search(r'(?<!\w)(?:'+words+r')(?!\w)',low)
    spots, top = which(low)
    if re.fullmatch(r'(?:please )?(?:undo|go back|undo (?:the )?(?:last|previous|that)(?: filter| step)?|(?:last|previous) filter undo)',low): return out('undo')
    if has(r'(?:reset|clear|remove) (?:all )?(?:the )?filters?|show all(?: results| leads| doctors)?(?: again)?') and not specs.places_in(text)[0]: return out('reset')
    if has(r'export\w*|excel|xlsx|spreadsheet|download'): return out('export',which=spots,top=top,limit='selected' if has('selected') else None)
    if has(r'(?:plan|prepare) .{0,20}(?:day|visits?|route)|visit plan|route plan|day plan|hours? (?:available|free|today)|i have .{0,12}hours?'): return out('plan',which=spots,top=top)
    if (has(r'\d+ (?:more|additional|extra)|more (?:doctors|leads|results|prospects|hospitals|clinics|customers)|additional (?:doctors|leads|prospects)|find more') and not has(r'more than|\d+ or more')): return out('more',limit=specs.limit_in(re.sub(r'\b(additional|extra)\b','more',low)) or 10)
    if has(r'try again|retry|continue|carry on') and len(low.split())<6: return out('retry')
    if has(r'compare|difference between|vs'): return out('compare',which=spots,top=top or (None if spots else 5))
    if has(r'why') and has(r'rank\w*|higher|above|priority|score|first|top|listed'): return out('explain',which=spots or [1])
    if has(r'(?:which|whom|who).{0,40}(?:visit|meet|call|contact).{0,20}first|visit first|(?:which|whom) .{0,30}should i (?:visit|meet|call)'): return out('visit',top=next((n(m[1]) for m in [re.search(r'\b'+NUM+r'\b',low)] if m),None) or 5)
    if has(r'pitch\w*|sales strategy|meeting strategy|meeting plan|what (?:should|do) i say|whats ?app message|follow[ -]?up message|objections?'): return out('pitch',which=spots,top=top)
    if has(r'(?:deep |complete |full |detailed )?research|background|re-?check|double[- ]check') or re.match(r'\W*(?:please )?(?:check|verify)\b.*\b(?:again|top|leads?|doctors?|first|second|third|fourth|fifth)\b',text,re.I): return out('research',which=spots,top=top)
    if has(r'business opportunit\w*|multiple (?:dkai )?products|relevant for|which .{0,40}(?:products?|dkai|purchase|buy)|suit\w* .{0,30}dkai'): return out('products',which=spots,top=top,filter=dict(product=taxonomy.product(text)))
    by = next((k for k,w in (('experience',r'experience|senior'),('distance',r'distance|nearest|closest|near'),('size',r'size|beds|biggest|largest'),('contact',r'contact'),('complete',r'complete\w*'),('name',r'name|alphabet\w*'),('priority',r'priority|relevance|score|rank\w*')) if has(w)),None)
    if has(r'sort|order|arrange') and by: return out('sort',sort=by)
    if has(r'change|switch|instead|same (?:thing |search )?(?:for|in)|what about|how about') and specs.places_in(text)[0]: return out('search',filter=specs.by_rules(text))
    if re.match(r'(?:find|search|discover|look for)\b',low): return out('search',filter=specs.by_rules(text))
    s = specs.by_rules(text)
    # "Remove unverified contacts" keeps the leads whose phone or email the app found on a page.
    if has(r'(?:un ?verified|un ?checked|not verified|invalid|wrong) (?:\w+ )?(?:contacts?|numbers?|phones?|emails?)') or (has(r'(?:verified|checked|valid) (?:\w+ )?(?:contacts?|numbers?|phones?|emails?)') and has(r'only|just|keep|show|with')): return out('filter',filter=dict(checked=True))
    if has(r'(?:un ?verified|not verified|needs? verification)') and re.search(REMOVE,low): return out('filter',filter=dict(qualified=True))
    if has(r'sales (?:sheet|record)|existing (?:customers?|leads?|sales|clients?)|already contacted|contacted by|our (?:team|sheet)|previously contacted'): return out('filter',mode='remove',filter=dict(existing=True))
    rules = {k:s[k] for k in ('places','exclude_places','radius_km','specialties','roles','facilities','ownership','exclude_ownership','experience','beds','branches','accreditation','contacts','teleconsult') if s[k]}
    if m := has(r'(?:offer\w*|provid\w*|with|doing) ([a-z ]{4,40}?) (?:treatments?|services?|procedures?|surger(?:y|ies))'): rules['services'] = [m[1].split(' the ')[-1].strip()]
    if has(r'high[ -]priority|high priority'): rules['level'] = 'High'
    if has(r'verified identit\w*|verified doctors?'): rules['identity'] = 'high'
    only = has(r'only|just|keep|show|include|filter')
    remove = bool(re.search(REMOVE,low))
    if (remove or only) and has(r'(?:hospitals?|clinics?|facilit\w+)') and not s['roles'] and not s['contacts'] and not s['ownership'] and not s['exclude_ownership']: rules['kinds_of'] = s['facilities']
    if spots and not rules: return out('show',which=spots) if len(spots)==1 or has('show|open') else None
    if not rules or not (remove or only or len(low.split())<=6 or has(r'who|with|having')): return None
    # "Remove those without a number": the two negatives mean that a number is needed.
    lacking = has(r'without|no|not have|missing|don.?t have|do not have')
    if remove and rules.get('contacts') and lacking: remove = False
    if remove and rules.get('exclude_ownership') and not rules.get('ownership'): remove = False
    if remove and set(rules)=={'exclude_places'}: remove = False
    rules.pop('kinds_of',None)
    return out('filter',mode='remove' if remove else 'keep',filter=rules)

def from_model(data,text):
    """The small model's reading, checked. Numbers still come from the rules."""
    if not isinstance(data,dict): return None
    ruled = specs.by_rules(text)
    f = {k:data[k] for k in ('places','exclude_places','radius_km','specialties','roles','facilities','ownership','exclude_ownership','accreditation','qualifications','services','contacts','teleconsult','product','kinds') if data.get(k)}
    for key in ('experience','beds','branches','radius_km'):
        f.pop(key,None)
        if ruled[key]: f[key] = ruled[key]
    spots = [i for i in data.get('which') or [] if type(i) is int and 0<i<=500][:20]
    top, limit = (data.get(k) if type(data.get(k)) in (int,float) and 0<data[k]<=100 else None for k in ('top','limit'))
    action = data.get('action')
    return dict(action=action if isinstance(action,str) else 'other',mode='remove' if data.get('mode')=='remove' else 'keep',which=spots,top=top and int(top),sort=data.get('sort') if data.get('sort') in specs.SORTS else '',limit=limit and int(limit),filter=f)
