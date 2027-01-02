"""A controlled live check of Doctor Radar. It uses credits (about $0.05 to $0.15 for a city).

python -m tests.radar_live "Kolkata" 25 "Find breast cancer surgeons"          prints the numbers and the list
python -m tests.radar_live "Kolkata" 25 "Find breast cancer surgeons" --deep 1  also researches the first doctor
The results are printed and not stored. They are public facts about real people, so do not paste them into the repository."""
import json, sys, time
from backend import server as app
from backend.radar import api

def wait(s,d,limit=200):
    end = time.time()+limit
    while d.get('running') and time.time()<end: time.sleep(1); d = api.handle('state',dict(session=s),None,None)
    return d
def main(place,radius,text,deep=0):
    began = time.time(); s = api.handle('open',{},None,None)['view']['session']; v = api.handle('locate',dict(session=s,text=place),None,None)['view']; print('Start:',v['start'])
    api.handle('set',dict(session=s,radius=float(radius)),None,None); d = wait(s,api.handle('say',dict(session=s,text=text),None,app.call)); v = d['view']
    print('Wanted:',[(w['text'],w['must']) for w in v['wants']],v['area'],v['mode'],v['chips'])
    print(d['answer']); print('Seconds:',round(time.time()-began)); print(json.dumps({k:x for k,x in v['stats'].items() if k not in ('sites',)},ensure_ascii=False)); print('Groups:',v['counts'])
    for name in ('inside','unsure'):
        print('==',name)
        for c in v[name]: q = c['distance'] or {}; print(f"- {c['name']} | {', '.join(c['specialties'])} | {c['hospital']} ({c['area']}) | {q.get('km')}{'-'+str(q['to']) if q.get('to') else ''} km {q.get('status')} {q.get('source')} | {c['match']['points']}% "+' '.join(k+':'+','.join(n['text'] for n in v) for k,v in c['needs'].items() if v)+f" | {c['confidence']} | {c['experience'] or '?'} y | {(c['sources'] or [{}])[0].get('url')}")
    if deep and v['inside']:
        d = wait(s,api.handle('say',dict(session=s,text=f'Research doctor number {deep}'),None,app.call)); print(d['answer'])
        if d['view']['selected']: print(json.dumps(api.handle('doctor',dict(session=s,id=d['view']['selected']),None,None)['doctor']['deep'],ensure_ascii=False,indent=1))
if __name__=='__main__':
    a = [x for x in sys.argv[1:] if x!='--deep']; deep = int(a.pop(3)) if '--deep' in sys.argv and len(a)>3 else 0
    if len(a)<3: print(__doc__)
    else: main(*a[:3],deep)
