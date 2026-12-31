"""A stand-in for the model that writes pitches, with a made-up doctor. No request leaves the computer."""
import copy, json
from unittest.mock import patch
from backend import server as app
from backend.pitch import site, writer

BRAIN = """Decision support for WHO 2021 CNS tumour classification, molecular markers and treatment pathways.
WHO 2021 CNS tumor classification, molecular marker integration (IDH, 1p/19q, MGMT), and evidence-based neuro-oncology treatment pathways.
Guidance on the Stupp protocol, radiation field planning, and adjuvant temozolomide cycles.
Identification of targeted therapy criteria for recurrent or refractory disease.
Seizure prophylaxis protocols and corticosteroid tapering strategies.
Input pathology reports and molecular panels. The Brain Tumor SLM synthesizes the markers.
User submits a clinical question to the specialist model. Streamed, evidence-grounded answer with citations and guardrails."""
PLACE = dict(facility='Example Neuro Centre',city='Vadodara',source='F1')
PLATFORM = """Appointments (in-clinic or video), patient records, conversation recorder, SOAP notes, prescriptions, follow-up, evidence-cited clinical answers. Clinic dashboard covers branches, staff and billing. Front desk dashboard covers queue, booking, check-in and payments.
Clinical questions connected to research, guidelines, citations and transparent source trails.
Conversations and clinical information become structured documentation, SOAP notes, reports and shared records.
Prescriptions, follow-up and completed visit information remain part of a connected longitudinal care experience."""
URL = 'https://clinic.example.in/team/demo-mehta'
PAGE = 'Dr Demo Mehta - Neurosurgeon in Vadodara\nDr Demo Mehta is a neurosurgeon at Example Neuro Centre, Vadodara with 15 years of experience.\nQualifications: MBBS, MS (General Surgery), MCh (Neurosurgery).\nSpecial interest in brain tumour surgery and minimally invasive spine surgery.'
DOCTOR = dict(name='Dr. Demo Mehta',specialty='Neurosurgeon',facility='Example Neuro Centre',city='Vadodara')
def good():
    """What a careful model would send back: the draft, with examples for this specialty."""
    o = copy.deepcopy({k:v for k,v in writer.base(DOCTOR,('brain','platform')).items() if k in writer.ADAPT})
    o['cover'] = dict(title='More room for the tumour cases that need you',subtitle='A short look at how DKAI can help with brain tumour cases and visit notes.')
    o['challenges']['items'][0] = dict(name='Long talks need long notes',text='Explaining surgery to a family takes time, and the record is often finished later.')
    o['solutions']['items'][1]['problem'] = 'Looking up tumour guidelines between two patients takes time.'
    o['email'] = dict(subject='Brain tumour cases at Example Neuro Centre',body='Your special interest in brain tumour surgery at Example Neuro Centre is the reason for this note. The reports for such cases rarely arrive on the same day.\n\nDKAI has a tool that brings the pathology and marker results together and shows its sources. It also prepares a draft note from the conversation with the patient, so there is less to write after clinic hours. You check everything, and the decision stays with you.\n\nThe attached presentation explains both in simple words.\n\nWould you have 20 minutes next week for a short demo? A reply with a day and time is enough.')
    return o
ROUTE = dict(intents=['research_doctor'],safety='ok',new_doctor='',needs_web=True,question='',numbers=None,several_leads=False,searches=[],lead=dict(dict.fromkeys(app.leads.FIELDS,''),name='Dr Demo Mehta',category='Neurosurgeon',city='Vadodara'))
REQUEST = 'Create a personalized PPT and email pitch for Dr. Demo Mehta, neurosurgeon in Vadodara'

class Service:
    """Answers the three kinds of request. spoil(content) changes the first text, to test the checks."""
    def __init__(self,spoil=None,again=None,pages=None): self.bodies, self.spoil, self.again, self.pages = [], spoil, again, pages if pages is not None else [dict(url=URL,title='Dr Demo Mehta',snippet=PAGE)]
    def __call__(self,body,timeout=0,emit=None):
        self.bodies.append(body)
        if 'query' in body: return dict(results=self.pages)
        name = body['response_format']['json_schema']['name']
        if name!='pitch': return dict(output_text=json.dumps(ROUTE))
        sent = json.loads(body['input'][0]['content']); out = dict(good(),place=dict(PLACE)); want = body['response_format']['json_schema']['schema']['required']
        if self.spoil and not sent.get('problems'): self.spoil(out)
        if self.again: self.again(out,sent)
        return dict(output_text=json.dumps({k:out[k] for k in want}))
    writes = property(lambda s: [json.loads(b['input'][0]['content']) for b in s.bodies if 'query' not in b and b['response_format']['json_schema']['name']=='pitch'])
    searches = property(lambda s: [b['query'] for b in s.bodies if 'query' in b])

def talk(service,text=REQUEST,**more):
    """One message through the real chat function."""
    with patch.object(app,'call',service), patch.object(app.research,'read_pages',lambda urls,c,n: ({},[])), patch.object(site,'refresh',lambda wait=0: None), patch.object(site,'lines',lambda k: dict(brain=BRAIN,platform=PLATFORM).get(k,app.leads.PRODUCTS[k]['facts'])), patch('builtins.print'):
        return app.chat(dict(dict(messages=[dict(role='user',content=text)]),**more))
