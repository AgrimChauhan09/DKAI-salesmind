"""The strict form of the analysis. A reply that does not fit is refused, and no score in it is ever used: the model gives levels only."""
from typing import Literal, get_args
from pydantic import BaseModel, ConfigDict, Field
from . import setup

Level = Literal['strong','good','partial','weak','none','unknown']
Role = Literal['buyer','research collaborator','evaluation partner','institutional contact','not clear yet']
Case = Literal['not_interested','too_busy','other_solution','no_trust_in_ai','clinical_validation','pricing','data_privacy','proof','management_approval','research_only']
Partner = Literal['Clinical evaluation','Research collaboration','Model validation','Data or study advice','Product feedback','Pilot at the hospital','Professional introduction','Training or education']

class Strict(BaseModel): model_config = ConfigDict(extra='forbid',strict=True)
class Claim(Strict): text: str; sources: list[str]
class Factor(Strict): factor: str; level: Level; reason: str; sources: list[str]
class Partnership(Strict): type: Partner; why: str; sources: list[str]
class Background(Strict): summary: list[Claim]; clinical_interests: list[Claim]; publications: list[Claim]; clinical_trials: list[Claim]; conferences: list[Claim]; leadership: list[Claim]; memberships: list[Claim]; international: list[Claim]
class Network(Strict): summary: str; collaborations: list[Claim]
class Technology(Strict): ai_research: list[Claim]; digital_initiatives: list[Claim]; existing_technology: list[Claim]
class Match(Strict): why: str; how_it_helps: list[str]; gaps: list[str]
class Objection(Strict): case: Case; reply: str
class Strategy(Strict): approach_as: Role; why_this_doctor: str; why_now: str; recommended_approach: str; conversation_starter: str; pitch: str; questions: list[str]; objections: list[Objection]; next_action: str
class Analysis(Strict):
    about: str; background: Background; network: Network; technology: Technology; purchase: list[Factor]; partnership: list[Factor]; partnership_types: list[Partnership]; match: Match; strategy: Strategy; inferences: list[str]; unknowns: list[str]; to_confirm: list[str]

CASES = get_args(Case)
def schema():
    """The same form for the API. The factor names are written out, so the model cannot invent one."""
    out = Analysis.model_json_schema(); defs = out['$defs']
    def tidy(x):
        if isinstance(x,dict):
            x.pop('title',None)
            for v in list(x.values()): tidy(v)
        elif isinstance(x,list):
            for v in x: tidy(v)
    for name in ('purchase','partnership'):
        f = {**defs['Factor'],'properties':dict(defs['Factor']['properties'],factor=dict(type='string',enum=list(setup.WEIGHTS[name])))}; defs[name.title()+'Factor'] = f; out['properties'][name] = dict(type='array',items={'$ref':f'#/$defs/{name.title()}Factor'})
    defs.pop('Factor'); tidy(out); return out
SCHEMA = schema()
