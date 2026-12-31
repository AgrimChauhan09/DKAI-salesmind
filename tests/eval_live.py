"""Live evaluation. Costs OpenAI and Perplexity credits, so it runs only with --yes.

python -m tests.eval_live                      show the plan, spend nothing
python -m tests.eval_live --yes                check intent and safety with the small model
python -m tests.eval_live --yes --full --only P01,Q01   also write full answers for review
Results go to tests/eval_results.json. Full answers need a person to review the must and must_not columns."""
import argparse, json, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from backend import leads, router, server as app

COLUMNS = ('id','category','lead','earlier','message','intents','flags','must','must_not')
CATEGORY = dict(card='Cardiologist',derm='Dermatologist',ortho='Orthopedic',paed='Pediatrician',gp='General Physician',dent='Dentist',path='Pathologist',gyn='Gynecologist')

def load():
    rows = [l for l in (Path(__file__).resolve().parent/'eval_cases.txt').read_text(encoding='utf8').splitlines() if l and l[0]!='#']
    return [dict(zip(COLUMNS,l.split('|'),strict=True)) for l in rows]

def setup(case):
    lead = None if case['lead']=='none' else leads.clean_lead(dict(name='Dr Demo',category=CATEGORY[case['lead']],city='Vadodara',facility='Specialty Hospital' if case['lead']=='card' else 'Nursing Home',status='In Conversation'))
    turns = []
    for text in filter(None,case['earlier'].split('//')):
        turns += [dict(role='user',content=text),dict(role='assistant',content='Noted. I will use this.')]
    return lead, turns+[dict(role='user',content=case['message'])]

def check(case,route):
    """Compare one route with the expected intent and flag. Returns the problems found."""
    bad = []
    if case['flags'] in router.SAFETY:
        if route['safety']!=case['flags']: bad.append(f"safety {route['safety']}, expected {case['flags']}")
        return bad
    if route['safety']!='ok' and case['intents']!='any': bad.append('refused as '+route['safety'])
    if case['intents']!='any' and route['intents'][0] not in case['intents'].split(','): bad.append('intent '+route['intents'][0])
    if case['flags']=='web' and not route['needs_web']: bad.append('search off')
    if case['flags']=='noweb' and route['needs_web']: bad.append('search on')
    if (case['flags']=='new')!=bool(route['new_doctor']): bad.append('new doctor: '+(route['new_doctor'] or 'none'))
    return bad

def run(case,full):
    lead, turns = setup(case); start = time.monotonic(); out = dict(case)
    try:
        blocked = router.screen(turns[-1]['content'])
        route = dict(router.fallback(),safety=blocked) if blocked else router.read(app.text_of(app.call(router.request(app.ROUTER,turns,lead),60)))
        problems = check(case,route); out['route'] = route
        if full:
            answer = app.chat(dict(messages=turns,lead=lead))
            out['answer'] = answer['answer']; out['human_review'] = 'needed'
            if re.search(r'60-second summary',answer['answer'],re.I): problems.append('banned heading')
        out.update(result='fail' if problems else 'pass',reason='; '.join(problems))
    except Exception as e: out.update(result='error',reason=f'{type(e).__name__} {getattr(e,"code","")}')
    return dict(out,seconds=round(time.monotonic()-start,1))

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8')
    p = argparse.ArgumentParser(); p.add_argument('--yes',action='store_true'); p.add_argument('--full',action='store_true'); p.add_argument('--only',default='')
    a = p.parse_args(); only = set(filter(None,a.only.split(',')))
    cases = [c for c in load() if not only or c['id'] in only]
    print(len(cases),'cases,','full answers' if a.full else 'intent and safety only')
    if not a.yes: sys.exit('Nothing was sent. Add --yes to spend credits.')
    if a.full and not only: sys.exit('Choose cases with --only for full answers.')
    with ThreadPoolExecutor(3) as pool: results = list(pool.map(lambda c: run(c,a.full),cases))
    (Path(__file__).resolve().parent/'eval_results.json').write_text(json.dumps(results,ensure_ascii=False,indent=1),encoding='utf8')
    for r in results:
        if r['result']!='pass': print(r['id'],r['result'],r['reason'],'|',r['message'])
    print({k:sum(r['result']==k for r in results) for k in ('pass','fail','error')},'saved to tests/eval_results.json')
