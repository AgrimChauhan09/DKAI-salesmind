# Agent Mode: implementation report

Date: 2026-12-31. It answers docs/agent_prompt.txt and the later request for one conversational agent. The separate discovery pages, filter forms and confirmation steps were removed.

## What was checked, and what was not

- Offline tests, all passing: 98 server tests and 32 page tests for the chat, 92 agent tests and 26 agent page tests. The agent tests use made-up people (tests/fake_research.py).
- Not done: a search with the real Perplexity API. Lead quality, real cost and real time are unknown.
- Not done: a check in a real browser. The page tests use a stand-in, so layout, phone view, the location prompt and the file download have not been seen.
- Not done: the 200+ tests of the first brief, at the owner's request.

## Features

"Tested" means with made-up data.

| Feature | Status |
|---|---|
| Agent switch in the message box, one for each chat | Implemented, tested |
| Search starts from one message, without filters | Implemented, tested |
| Questions only when a place is missing or unclear | Implemented, tested |
| Progress in the chat, stop and keep results | Implemented, tested |
| Tables, profiles that open in place, sources, Excel | Implemented, tested |
| Find buyers for a DKAI product | Implemented, tested |
| Near me, with a question if the location is refused | Implemented, tested without a real browser |
| Day plan, from a list or in the first message | Implemented, tested |
| Deep research on chosen leads | Implemented, tested |
| Pitches and sales questions through the Sales Copilot | Implemented. The handover is tested. The text needs the live API |
| Follow-ups: filter, undo, sort, compare, more, other city, export | Implemented, tested |
| Unusual follow-ups that need the small model | Implemented. Needs the live API to judge |
| Sales sheet comparison (.xlsx, .csv) | Implemented, tested with CSV |
| Invented people and contacts are dropped | Implemented, tested |
| All 28 states and 8 UTs, state searches split by district | Implemented, tested for Gujarat |
| Limits for calls, cost and time | Implemented. The cost limit is tested |
| Search API finds pages, the app reads them, GPT-4.1 mini at OpenAI collects the doctors | Implemented, tested. Not yet run with the real API |
| Google Maps details in a profile | Implemented, tested. Off until a Google key is set |
| Government registers | Partial. Off until the ministry gives permission. Table reading was tried on sample pages for 17 files |
| Scanned PDF files | Not implemented. They are counted and reported, not read |
| Map view, road distance and road time | Not implemented. Leads have a directions link, and distances are straight lines |
| Automatic import from data.gov.in, ABDM and the medical councils | Not implemented. They need a key, a login or a search by hand |

## Known limits

- Many small clinics have no public page, so no list is complete.
- The app compares text. A page that is wrong or old gives a wrong fact with a source.
- Places come from PIN code or area centres, so a clinic can be a few kilometres away.
- Government files for Uttarakhand, Haryana and Tamil Nadu have a layout that could not be read on the sample pages. Later Gujarat parts need part 1 first, which the import does in order.
- A finished list is saved with its chat, at the owner's request on 2026-12-31. A search that is still running when the app stops is lost, and so are lists made before that change. Run one server instance.
- GeoNames place data is under CC BY 4.0. Keep the credit in the README.

## Cost

The agent chooses the depth. The rep does not see it.

The last column is the most that can be checked again. Without "deep research" in the request, only leads with an unclear identity or disagreeing sources are.

| Depth | Most calls | Areas in the first run | Leads checked again |
|---|---|---|---|
| Quick | 5 | 2 | 0 |
| Verified | 26 | 5 | 12 |
| Deep | 60 | 10 | 24 |

Reading a request in words makes one extra small call. An unclear follow-up message can make one too. A search stops starting calls at LEAD_MAX_COST ($1 by default). The Excel summary shows the cost that the API reports.

## Sources by state

Checked on 2026-12-31. "Answered" means that the site opened. State sites are listed so a person can confirm a lead by hand. The app does not log in or fill forms there. National sources, such as NABH, NABL and the professional associations, apply everywhere.

| State or UT | Ministry register file | State source |
|---|---|---|
| Andhra Pradesh | Yes | Andhra Pradesh Dr NTR Vaidya Seva hospital list (answered) |
| Arunachal Pradesh | Yes | Arunachal Pradesh CMAAY hospital list (did not answer) |
| Assam | Yes | None found |
| Bihar | Yes | None found |
| Chhattisgarh | Summary only | None found |
| Goa | Yes | Goa DDSSY hospital list (did not answer) |
| Gujarat | Yes | None found |
| Haryana | Yes | Haryana health department hospital list (answered) |
| Himachal Pradesh | Yes | None found |
| Jharkhand | Yes | None found |
| Karnataka | No | KPME registered establishments (answered) |
| Kerala | No | Kerala register of clinical establishments (did not answer); Kerala State Health Agency hospital list (did not answer) |
| Madhya Pradesh | No | Madhya Pradesh nursing home and clinic directory (answered) |
| Maharashtra | Yes | Maharashtra MJPJAY hospital list (did not answer) |
| Manipur | Yes | None found |
| Meghalaya | Scanned, cannot be read | Meghalaya MHIS hospital list (answered) |
| Mizoram | No | Mizoram health department (answered) |
| Nagaland | Scanned, cannot be read | Nagaland CMHIS hospital list (answered) |
| Odisha | No | Odisha clinical establishments (answered) |
| Punjab | No | None found |
| Rajasthan | Yes | Rajasthan RGHS hospital list (answered) |
| Sikkim | Yes | None found |
| Tamil Nadu | Yes | Tamil Nadu CMCHIS hospital list (answered) |
| Telangana | Yes | Telangana Aarogyasri hospital list (did not answer) |
| Tripura | No | Tripura government health facilities (answered) |
| Uttar Pradesh | Yes | None found |
| Uttarakhand | Yes | None found |
| West Bengal | No | West Bengal hospital list (did not answer) |
| Andaman and Nicobar Islands | Yes | None found |
| Chandigarh | Yes | None found |
| Dadra and Nagar Haveli and Daman and Diu | Yes | None found |
| Delhi | Yes | None found |
| Jammu and Kashmir | Yes | None found |
| Ladakh | Yes | None found |
| Lakshadweep | Yes | None found |
| Puducherry | Yes | None found |

## Presentations and emails (added 31 December 2026)

A lead or a chat about one doctor can become an editable PowerPoint, a PDF and an email. See "Presentations and emails for one doctor" in README.md. Checked with a stand-in for the paid services: tests/test_pitch.py, five tests in tests/test_agent.py, two page tests, the whole path in headless Edge, and every slide in PowerPoint. Also written by the real model for a neurosurgeon and a dentist: about 25 to 50 seconds and $0.005 to $0.011 each. Not checked yet: the wording of the real model for other specialties, and a real mail server.
