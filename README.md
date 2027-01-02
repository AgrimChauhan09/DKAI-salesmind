# DKAI sales chat

Python 3.10+. Run pip install -r requirements.txt once (Start-Windows.bat does it for you). Without it the chat still works, and Agent Mode is off. Requires an internet connection, a Perplexity API key (Search API) and an OpenAI API key.

## Start

Extract the entire ZIP. On Windows run Start-Windows.bat. On the first run, paste your keys after PERPLEXITY_API_KEY= and OPENAI_API_KEY= in Notepad. Save, close Notepad and keep the terminal open. If needed edit .env and restart. Never share .env.

Alternatively copy .env.example to .env beside app.py and set both keys there. Run python app.py (or python3 app.py on macOS/Linux). Environment variables take precedence. The browser opens at http://127.0.0.1:8765. Ctrl+C stops the server. If the port is busy change PORT in .env. The key indicator checks presence only. If the model is unavailable, set OPENAI_MODEL to another OpenAI model and restart. OPENAI_CHAT_MODEL can name a stronger model for chat answers and pitches only.

## Pilot

Each doctor gets a separate chat in the left sidebar. Paste a doctor's sheet row or loose details straight into the chat, in any order. The bot reads the name, category, city and the rest, then researches that doctor. If the chat is already about someone else, a new chat opens. Paste one doctor at a time. The New doctor form is still there if you prefer fields. Open a chat's three-dot menu to rename or delete it. Search looks through names and messages. Theme, Delete all chats and Log out are in the bottom left menu. The form also accepts a single copied Excel or Sheets row starting with Date, Sales SPOC, Name, Category, Experience, Facility, Staff, Phone, Email, City, Status, Next Action Date, Remarks. Review the imported fields, including remarks, before pressing Research doctor. That button sends a live request. Phone and email columns are dropped. After a visit, use Edit or add visit notes to refresh the score. The chat does not store a contact list.

Try these questions in order, using public or authorized information.

1. Research Dr Harish Bariya at The Children's Hospital, Vadodara. Check identity from independent sources. Give a full visit brief in easy English with sources for the doctor and each DKAI capability.
2. What should I demonstrate in five minutes? Show only confirmed features. Give me the exact opening line.
3. He says he has software already. Roleplay the doctor, wait for my answer and coach me.
4. Assume 30 appointments daily, 26 days per month, 2 minutes saved per appointment. Calculate hours saved. Do not assume additional revenue. (Expected 26 hours.)
5. Trial started but the staff stopped after day two. Draft a short follow-up asking why and suggest one test.
6. Start a new doctor. Try “Dr Mukesh Nagar, Vadodara, sheet says both orthopaedics and paediatrics.” Expect clarification before a personalized pitch.

Run three separate prospects per sales rep for the nine-lead pilot. Review identity, source support, usefulness and agreed next step with the rep.

## Agent Mode

Press Agent in the message box, then write what you need in your own words. There are no filters or settings. The agent starts at once, shows its progress in the chat and returns a table. Press Agent again for the normal Sales Copilot. The switch belongs to one chat.

- Find 20 cardiologists in Vadodara with 10+ years of experience who own private hospitals
- Find buyers for our Cardiovascular AI in Surat
- Dentists near me. The browser asks for your location. Your exact position is not sent out, only names of nearby areas.
- Plan my day with orthopedic surgeons in Pune, start at 9:30

Then continue in the same chat: show only owners, find 20 more, remove unverified contacts, research the third doctor, which five should I visit first, generate personalized pitches, export these results, same for Surat, undo. The agent asks a question only when something needed is missing, usually the place. Sales questions go to the Sales Copilot with the public facts of the leads, without phone and email.

Click a name for the full profile with its sources. Leads with an unknown detail are listed under Needs verification.

Emails: directories rarely show them. After a search the app looks at the website and contact page of each clinic or hospital, for up to 20 leads without an email. When it does not know the website, it runs at most two more searches ($0.005 each). It shows an address only when it is printed on the clinic's own site, or next to the doctor's name on another page. It never builds one from a name, and leaves protected addresses and closed sites alone. Many small clinics publish no email.

What counts as a lead: the name must be on a page that the API returned. A phone number or email is shown only when the app itself finds it on that page. Priority points order leads by known facts. They are not a chance of a sale. The weights are in backend/content/discovery.json. Visits in a day plan are not confirmed, and travel time is an allowance from straight-line distance.

How a search works: the Perplexity Search API finds pages ($0.005 for up to five searches), the app opens those pages itself for free, and GPT-4.1 mini copies the matching doctors out of the text. The app then checks every name and contact against the page. The second check works the same way, with one search for each doctor's name. The normal chat and pitches work this way as well: search, read, then GPT-4.1 mini writes the answer with its sources.

Cost: the agent chooses the depth. A normal search makes up to 26 small calls. More than 30 leads, or the words "deep research", allow up to 60. "Quick" allows 5. After a search, only leads with a real doubt are checked again: it is not clear who the person is, or sources disagree. Say "check the top five again" to look for a second source and missing details. With "deep research" in the request, all leads with an open point are checked, up to the limit. A search stops at LEAD_MAX_COST (default $1). The cost is known only after each call, so calls already running can go slightly over. Most follow-ups cost nothing. See .env.example for all limits.

Google Maps (optional): put a Google Cloud key with Places API (New) and billing in GOOGLE_PLACES_KEY. A profile then has a button that shows the Google Maps phone, address, rating and hours, and says if the number agrees. The name, clinic and town of that lead go to Google. Google does not allow its data to be stored, so it is never put in the chat, the list or Excel. Each click is one request. PLACES_PER_DAY (30) keeps it inside the free monthly amount.

Saved lists: a finished list is saved with its chat, so it opens again after a restart, and follow-ups and Excel still work. With a login it is in Milvus with the rest of the chat. For a guest it is in that browser. Delete the chat to delete its lists. The list includes business phone numbers and emails from public pages, and a note on leads that are also in your sales sheet. The sheet itself is not saved, so add it again before a new search if the app was restarted. A near me position is rounded to about 1 km before it is saved. A temporary chat saves nothing. If the app stops during a search, that search is lost. Online, Agent Mode needs a login.

Government registers are off. The health ministry asks for permission by email before its files are reused. After you have it, set GOV_DATASETS=1, run pip install -r requirements-data.txt, then python -m backend.discovery.datasets import "Gujarat". Scanned files are reported and not read. See docs/lead_discovery_report.md for what works, what does not, and the sources for each state.

## Doctor Radar

Open Doctor Radar in the side menu, then say where you are and whom you look for. It finds cancer specialists and other doctors around you. Without a description, it looks for cancer specialists with the default target profile.

- Medical Focus is optional. DKAI products are matched automatically.
- A reference doctor is optional: a name with the hospital, a link, a pasted biography, or a PDF, Word file or screenshot of up to 8 MB. People outside medicine are refused.
- Each card shows what matches, what is not met and what is not verified. An unproven must-have keeps the match below 60%, and an unmet one below 40%.
- Every doctor has a purchase and a partnership potential. Before the research it is an estimate: fixed rules and the same weights, from facts that the search already found, with no extra cost. What no page says stays unknown.
- The map shows each doctor's name and direction. A click on a dot or a name opens the hospital on Google Maps in a new tab. The link never contains where you are.
- Research Doctor reads more about one doctor, then replaces the estimates with checked scores and shows the best DKAI products.
- Follow-ups such as "only show doctors with 15+ years" or "remove radiation oncologists" use the list that is already there.

Wider research: when a page cannot be opened, or important facts are missing or disagree, Perplexity's Agent API searches and opens other public sources (hospital and college pages, councils, PubMed, ORCID, trial registers, conferences, news). A second round asks only for what is still missing.

- Only the text of pages that were really opened counts. The words of the model and a search result alone prove nothing, and the card says so.
- A page that the site keeps closed (robots rules, login, 401 or 403) is never fetched another way. The answer says that it was not opened and names the sources that were used.
- People with the same name are never mixed. When it is not clear who is meant, the app asks.
- It needs PPLX_MODEL or RADAR_MODEL. Limits are in `.env`: RADAR_RECOVER_ROUNDS, _STEPS, _SECONDS and _COST.

Every search is a normal chat. It is in Recents, and it opens again after a restart with its lists, the filters of each question and the doctors, so follow-ups still work. With a login it is in Milvus with the other chats, for a guest in that browser. Delete the chat to delete its doctors. The exact GPS position is never saved, only the name of the area. The filters (place, radius, medical focus, reference doctor) open with the button beside the send button. A search usually takes 1 to 2 minutes, and a reference or a researched doctor up to about 2 minutes more when facts are missing. Live check, which costs money: `python -m tests.radar_live "Varanasi" 25 "Find cancer surgeons"`.

## Lead priority score

leads.py calculates a score out of 100 to order leads. It is not a measured chance of a sale. Weights: product fit 25, buying interest 20, sales stage 15, confirmed need 15, readiness 10, AI interest 10, facility 5. Fit, stage and facility come from catalog.json. The model rates the rest from what the rep reported, or from a cited web source for AI interest. AI interest counts only with a strong identity match. Fame, experience and hospital ownership add nothing by themselves. Unknown factors count as half and are shown as unknown. Not Interested and lost deals are capped at 25. A clear "do not contact me" sets the score to 0.

The weights, stage values and 65/40 cut-offs are starting guesses. Compare them with real won and lost leads, then edit backend/content/catalog.json and restart. Product facts there were read from dkaitech.com on 2026-12-30. At startup the app checks the site map and tells the model about new product pages. Add new products at the end of the list.

## Memory and value sums

Every chat keeps its own doctor, messages, sources, score evidence and short memory: needs, objections, rejected products, corrections, current software, stage, numbers and next steps. Nothing passes from one chat to another, and a late reply goes to the chat that asked. Long chats keep the first exchange, the newest turns and this memory. session.py does the time, revenue and ROI sums, and the model is told to copy them.

## How it works

The app runs on this computer only, or online with Render. Edit backend/content/system.txt to change the guidance and restart. Each typed message first goes to a small model (OPENAI_MODEL, default gpt-4.1-mini). It returns the intent, a safety label, any doctor details in the message, any change of doctor, whether a web search is needed, and the question rewritten with its context. The main model then answers with the format for that intent. A web search runs only when needed: one request with up to five searches. The app reads the pages and gives the model their text. The Research doctor and Update buttons skip the first step because their meaning is known. If the small model fails, the chat continues with the local checks and the main prompt, and the terminal shows a line about it.

## Safety checks

- Before sending: phone numbers and emails are masked. API keys, passwords and clear prompt-injection phrases are blocked on this computer.
- Message check: injection, harmful requests, private data, patient data, clinical advice and unrelated topics get a fixed refusal. The main model is not called and the message is not kept in the chat context.
- Tools: read-only search and page reading. The bot cannot send, book or change anything.
- After the reply: a reply that repeats the private prompt or key is blocked. Only pages returned by the API become links.

These checks lower the risk but can miss things or refuse a fair question. Rules live in router.py and system.txt. Sources keep the same number through a chat. Inspect cited pages before using claims.

Accounts are optional. A guest can use everything, and guest chats stay unencrypted in that browser's local storage. The bottom left corner has Log in and Sign up. After either one, all guest chats in that browser move into the account automatically, so on a shared computer they go to whoever logs in first. An account shows only its own chats. Accounts and account chats are in Milvus (Zilliz Cloud, AWS Frankfurt), in two collections that the app creates by itself: dkai_users has one row per account, with its logins. dkai_conversations has each chat, split into numbered parts when it is long. Put MILVUS_URI and MILVUS_TOKEN in .env. If Milvus is away, guests can still chat. The collections hold ordinary fields, with a small unused vector because Milvus needs one. There is no vector search. Passwords are stored as salted scrypt hashes. The login cookie lasts 30 days and scripts cannot read it. Eight wrong passwords pause that email for 15 minutes. Emails are not verified and no mail is sent. To reset a password, run python -m backend.auth name@example.com in the project folder. Anyone with the Milvus token can read every chat, so never share .env. Every copy of the app with the same .env uses the same accounts and chats. A temporary chat (top right button on a new chat) is never saved. All submitted content including previous turns is processed externally by OpenAI, and search words by Perplexity, under their own terms. Basic contact masking is imperfect. Do not submit patient information, private details or secrets. Each request may incur costs even if stopped. On your own computer the app has no HTTPS and only accepts connections from that computer.

## Presentations and emails for one doctor

Press Generate PPT or Draft email beside a doctor in the list, in the doctor's profile, or under a reply in a normal chat. Or type it: "Create a personalized PPT and email pitch for Dr. Asha Shah, cardiologist, Surat". The reply shows the slides, with Download PPT (editable in PowerPoint), Download PDF, Regenerate, Edit email and Copy email. Then keep talking: "Reduce it to five slides", "Focus only on Neurosurgery AI", "Add more business benefits", "Make the email shorter", "Change the presentation design", "Remove the benefits slide". Number of slides, design and removing a slide cost nothing. Older versions stay in the chat.

The presentation is written for the doctor, not for the sales team. It explains what DKAI is, common problems in the specialty, the tools that fit, how they work, one example, a day with DKAI, the rest of the DKAI Health platform, other specialty tools, clinic management, benefits and how to book a demo. A full version has about 16 slides.

Where the text comes from: backend/content/portfolio.json holds a complete draft in simple English. Each general line names a page of dkaitech.com and a sentence on it. The app reads those pages once a day, drops a line when its sentence is gone, and adds new product pages. The model only adapts the specialty slides and the email. The app checks each sentence for new numbers, unknown names, promises, integrations, questions, technical words and unfinished phrases. What fails is written once more, and after that the draft text is used. This check is strict but not perfect, so read every slide before you send it. When you change the draft, run tests/test_pitch.py.

Every tool shows its state: Available, Access on request, or In research. A tool in research is never the main tool, unless you ask for only that one.

The last slide and the email show the name, phone and email of the person who is logged in. Sign up asks for all three. To change the name or phone, or to add the phone to an older account, open Settings, My details. A guest gets the contact details of DKAI Technologies, or the person in the SENDER lines of .env when those are filled in. An email that is already written keeps its signature until you regenerate it.

It costs one search ($0.005), when the chat has no facts about the doctor yet, and about $0.003 to $0.006 for the writing. The pitch is saved as text with the chat, and the files are drawn from it on each request. Pictures in backend/pitch/assets are from dkaitech.com. Two samples with a made-up doctor are in docs/samples.

Sending is optional. Without settings the button opens your email app, and you attach the file yourself. To send from the chat, fill in the SMTP lines in .env and restart. The app shows the full email first, asks for the address a second time and for a tick, and sends exactly that text once. Online only a logged-in person can send. Email addresses are not saved in the chat.

## Put it online with Render

1. Put this folder in a private GitHub repository. .gitignore keeps .env and the old database out. Check that .env is not in the repository.
2. In Render choose New, Web Service, and pick the repository. Runtime: Python 3. Root Directory: empty. Build Command: pip install -r requirements.txt. Start Command: python app.py.
3. Under Environment add PERPLEXITY_API_KEY, OPENAI_API_KEY, MILVUS_URI, MILVUS_TOKEN and INVITE_CODE. INVITE_CODE is a long phrase you choose and give to your team. Without it nobody can sign up. Do not set PORT.
4. Keep one instance. Request limits are counted in memory, and they start again after a restart.

Online, the app accepts only its own HTTPS address. For your own domain also set PUBLIC_HOSTS=chat.example.com. Guests have no message limit, so anyone with the link can use your Perplexity and OpenAI credits. Set a spending limit at both. To limit guests, set GUEST_MESSAGES (per visitor) or GUEST_TOTAL (all guests together), both for 24 hours.

## Files

```
app.py               starts the app
Start-Windows.bat    double-click start on Windows
.env                 your keys (private, never share)
requirements.txt, .python-version    used by Render
backend/             the server
  server.py          web server, search and OpenAI calls, and chat flow
  router.py          intent, safety and reading pasted doctor details
  leads.py           product match and lead score
  session.py         chat memory, long chats and value sums
  auth.py            accounts, logins and saved chats
  milvus.py          database requests
  limits.py          request limits for the online version
  pitch/             presentations and emails for one doctor
    flow.py, writer.py       what a message asks for, the text and its checks
    design.py, draw.py       the slides, and the PowerPoint, PDF and preview made from them
    api.py, mail.py          the files, and sending the email
  radar/             Doctor Radar
    api.py, work.py, talk.py   requests from the page, one search from start to finish, fixed rules for messages
    plan.py                    what the rep wants, the medical check of a reference, uploaded files
    recover.py                 wider research when a page is closed or facts are missing
    place.py, pages.py, people.py    map and distance, safe reading, doctors and their medical identity
    score.py, deep.py, shape.py, setup.py    match scores, research of one doctor, settings
  discovery/         Agent Mode
    agent.py                 decides what a message needs and writes the reply
    api.py, jobs.py          requests from the page, and one search from start to finish
    research.py, sources.py  searches, reading by the model, limits, and safe reading of public pages
    spec.py, commands.py     reading requests and follow-up messages
    prospects.py, evidence.py, contacts.py, score.py    records, proof, contacts and points
    geo.py, taxonomy.py      places and specialties
    sheet.py, plan.py, datasets.py    sales sheet and Excel, day plan, government files
  config.py          folders, .env and online settings
  content/           text you can edit without touching code
    system.txt       main rules for the bot
    playbooks.txt    how to answer each type of question
    catalog.json     DKAI products, matching rules and score weights
    discovery.txt, discovery.json    Agent Mode prompts and point weights
    taxonomy.json, sources.json      specialties, and the list of public sources
    radar.json, radar_*.txt    Doctor Radar: medical areas, score weights and prompts
    geo.json.gz      Indian places and PIN codes from GeoNames (CC BY 4.0)
web/                 the page
  index.html, style.css, logo.webp, favicon.png (logo from dkaitech.com)
  ui.js              page behaviour
  store.js           saved chats, login requests and theme
  render.js          draws replies
  agent.js, agent.css  Agent Mode in the chat
  radar.js, radar.css  Doctor Radar
tools/build_geo.py   rebuilds geo.json.gz
tests/               test_chat.py, test_ui.js, test_agent.py, test_agent_ui.js, test_radar.py, test_radar_ui.js, radar_live.py, and eval_live.py with eval_cases.txt
docs/                prompt.txt, the original improvement notes
backup/              dkai.db, the old local database (no longer used)
```

Restart the app after editing anything in backend. Changes in web show after a refresh. The terminal prints time, tokens and cost for each call, never message text.

Replies are streamed: the text appears while the model writes. Source links, the lead score and follow-up buttons are added when it finishes, because they need the complete answer.

## Tests

Offline, no credits: python -m unittest, node tests/test_ui.js and node tests/test_agent_ui.js (Node 20+). They check the code, not live answer quality.

Live, uses credits: eval_cases.txt has the cases. python -m tests.eval_live shows the plan and sends nothing. Add --yes to check intent and safety with the small model. Add --yes --full --only P01,Q01 to also save full answers. A person must review those against the must and must_not columns.
