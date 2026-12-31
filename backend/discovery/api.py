"""The /leads/... requests of Agent Mode. Each one is a small JSON action on one search."""
import base64
from . import agent, jobs, places, prospects, research, sheet
from .. import config, limits

PATHS = ('agent','state','block','lead','stop','sheet','export','restore','place')
MAX_BODY = 7_200_000   # a 5 MB sheet, written as text
AT_ONCE = 4 if config.PUBLIC else 2
each_day = limits.Limit(research.setting('LEAD_JOBS_PER_DAY',40,0,10000) if config.PUBLIC else None,86400)

class Busy(ValueError): pass

def starter(call,who):
    """The one way to begin paid work: with a key, within the daily limit, and one search at a time for each account."""
    def start(s,kind='search',extra=0,ids=None):
        if not call: raise ValueError('Add PERPLEXITY_API_KEY and OPENAI_API_KEY to .env and restart Python.')
        if (s.owner is not None and jobs.running(s.owner)) or jobs.running()>=AT_ONCE: raise Busy('Another search is still running. Wait for it, or stop it first.')
        if not each_day.take(who): raise Busy('You have used today’s searches. Try again tomorrow.')
        s.run(call,kind,extra,ids)
    return start

def keep(s,out):
    """Add the packed list to a finished reply. The page saves it with the chat, in the account or in a guest's browser."""
    return dict(out,saved=jobs.pack(s))

def handle(action,data,owner,call,who='all'):
    """One request. call reaches the search and the model, or is None when a key is missing. Returns JSON data, or bytes for a file."""
    if action=='agent':
        out = agent.turn(data,owner,call,starter(call,who))
        return keep(jobs.get(out['session'],owner),out) if out.get('session') and not out.get('running') else out
    if action=='restore': jobs.restore(data.get('session'),owner,data.get('saved')); return {}
    if action=='sheet':
        try: raw = base64.b64decode(data.get('file') or '',validate=True)
        except (ValueError,TypeError): raise ValueError('The file could not be read.') from None
        found = sheet.read(prospects.text(data.get('name'),120),raw)
        try: s = jobs.get(data['session'],owner) if data.get('session') else jobs.new(owner)
        except jobs.Closed: s = jobs.new(owner)
        with s.lock:
            s.sheet = found
            if s.people: s.refresh()
        return keep(s,agent.sheet_reply(s,found))
    s = jobs.get(data.get('session'),owner)
    if action=='state':
        if not s.job: raise ValueError('Nothing is running.')
        return dict(session=s.id,job=s.job.view(),reply=keep(s,agent.finished(s)) if s.job.state!='running' else None)
    if action=='stop':
        if s.job: s.job.cancel()
        return {}
    if action=='block':
        b = s.blocks.get(str(data.get('id')))
        if not b: raise jobs.Closed('This result is no longer in memory.')
        return b
    if action=='lead':
        p = s.person(str(data.get('id')))
        if not p: raise ValueError('This lead is not in the list any more.')
        with s.lock: return dict(jobs.profile(p),maps=bool(places.KEY))
    if action=='place':
        p = s.person(str(data.get('id')))
        if not p: raise ValueError('This lead is not in the list any more.')
        return dict(place=places.look(p))
    return s.export(data.get('block') and str(data['block']),data.get('spoc'))
