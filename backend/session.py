"""What the chat remembers, how long chats are shortened, and the value calculator. Saving is done in auth.py."""
import math

LISTS = ('requirements','objections','rejected_products','corrections','next_steps','unknowns')
TEXTS = ('current_software','stage')
LIMITS = dict(visits_per_day=2000,minutes_saved=240,working_days=31,fee=1e7,extra_visits_per_day=500,
              variable_cost_per_visit=1e7,monthly_cash_savings=1e9,monthly_cost=1e9,one_time_cost=1e10)
HISTORY = 60000

def numbers(value):
    """Keep only sensible numbers that the rep gave."""
    value = value if isinstance(value,dict) else {}
    return {k:value[k] for k,top in LIMITS.items() if type(value.get(k)) in (int,float) and math.isfinite(value[k]) and 0<=value[k]<=top}

def clean(value):
    """Validate remembered facts. Unknown keys and wrong types are dropped."""
    value = value if isinstance(value,dict) else {}
    memory = {}
    for key in LISTS:
        if isinstance(value.get(key),list):
            memory[key] = [s.strip()[:160] for s in value[key] if isinstance(s,str) and s.strip()][:8]
    for key in TEXTS:
        if isinstance(value.get(key),str): memory[key] = value[key].strip()[:160]
    if isinstance(value.get('do_not_contact'),bool): memory['do_not_contact'] = value['do_not_contact']
    if numbers(value.get('numbers')): memory['numbers'] = numbers(value['numbers'])
    return memory

def merge(old,new):
    """New facts replace old ones key by key. A missing key keeps the earlier fact."""
    old, new = clean(old), clean(new)
    both = {**old,**new}
    if 'numbers' in old or 'numbers' in new: both['numbers'] = {**old.get('numbers',{}),**new.get('numbers',{})}
    return both

def shorten(turns):
    """Keep the first question and answer plus the newest turns. The memory block carries the rest."""
    size = lambda ts: sum(len(t['content']) for t in ts)
    if size(turns)<=HISTORY: return turns
    head, tail = turns[:2], turns[2:]
    while len(tail)>1 and size(head)+size(tail)>HISTORY: tail = tail[2:]
    return head+tail if size(head)+size(tail)<=HISTORY else tail

def value_case(n):
    """Exact results from the rep's numbers, as lines the model must copy."""
    n = numbers(n); lines = []; missing = []
    fmt = lambda x: f'{x:,.2f}'.rstrip('0').rstrip('.')
    has = lambda *keys: all(k in n for k in keys)
    if has('visits_per_day','minutes_saved','working_days'):
        hours = n['visits_per_day']*n['minutes_saved']*n['working_days']/60
        lines.append(f"Time saved per month = {fmt(n['visits_per_day'])} visits × {fmt(n['minutes_saved'])} minutes × {fmt(n['working_days'])} days ÷ 60 = {fmt(hours)} hours. If only half is achieved: {fmt(hours/2)} hours.")
    else: missing += [k for k in ('visits_per_day','minutes_saved','working_days') if k not in n]
    gain = None
    if has('extra_visits_per_day','fee','working_days'):
        visits = n['extra_visits_per_day']*n['working_days']
        lines.append(f"Extra gross revenue per month = {fmt(n['extra_visits_per_day'])} extra paid visits × ₹{fmt(n['fee'])} × {fmt(n['working_days'])} days = ₹{fmt(visits*n['fee'])}. Only if demand and time allow these visits.")
        if has('variable_cost_per_visit') or n['extra_visits_per_day']==0:
            gain = visits*(n['fee']-n.get('variable_cost_per_visit',0))
            lines.append(f'Contribution after variable costs = ₹{fmt(gain)} per month.')
        else: missing.append('variable_cost_per_visit')
    if has('monthly_cash_savings'): gain = (gain or 0)+n['monthly_cash_savings']
    if gain is not None and has('monthly_cost') and 'variable_cost_per_visit' not in missing:
        net = gain-n['monthly_cost']
        lines.append(f"Net benefit per month = ₹{fmt(gain)} − ₹{fmt(n['monthly_cost'])} running cost = ₹{fmt(net)}.")
        if n['monthly_cost']>0: lines.append(f"Monthly ROI on running cost = {fmt(100*net/n['monthly_cost'])}%.")
        if n.get('one_time_cost'):
            lines.append(f"Payback on one-time cost = {fmt(n['one_time_cost']/net)} months." if net>0 else 'No payback, because the monthly net benefit is not positive.')
    elif lines: missing.append('monthly_cost' if 'monthly_cost' not in n else 'monthly_cash_savings or extra_visits_per_day')
    return lines, list(dict.fromkeys(missing))
