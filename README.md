# DKAI sales chat

Python 3.10+ with no pip dependencies. Single-user local prototype. Requires an internet connection, a Perplexity Agent API key and model access.

## Start

Extract the entire ZIP. On Windows run Start-Windows.bat. On the first run, paste your key after PERPLEXITY_API_KEY= in Notepad. Save, close Notepad and keep the terminal open. If needed edit .env and restart. Never share .env.

Alternatively copy .env.example to .env beside app.py and set the key there. Run python app.py (or python3 app.py on macOS/Linux). Environment variables take precedence. The browser opens at http://127.0.0.1:8765. Ctrl+C stops the server. If the port is busy change PORT in .env. The key indicator checks presence only. If the model is unavailable, set PPLX_MODEL to a supported tool-capable Agent model from https://docs.perplexity.ai/docs/agent-api/quickstart and restart.

## Pilot

Each doctor gets a separate chat in the left sidebar. Paste a doctor's sheet row or loose details straight into the chat, in any order. The bot reads the name, category, city and the rest, then researches that doctor. If the chat is already about someone else, a new chat opens. Paste one doctor at a time. The New doctor form is still there if you prefer fields. Open a chat's three-dot menu to rename or delete it. Search looks through names and messages. Theme, Delete all chats and Log out are in the bottom left menu. The form also accepts a single copied Excel or Sheets row starting with Date, Sales SPOC, Name, Category, Experience, Facility, Staff, Phone, Email, City, Status, Next Action Date, Remarks. Review the imported fields, including remarks, before pressing Research doctor. That button sends a live request. Phone and email columns are dropped. After a visit, use Edit or add visit notes to refresh the score. No workbook ingestion or stored contact list.

Try these questions in order, using public or authorized information.

1. Research Dr Harish Bariya at The Children's Hospital, Vadodara. Check identity from independent sources. Give a full visit brief in easy English with sources for the doctor and each DKAI capability.
2. What should I demonstrate in five minutes? Show only confirmed features. Give me the exact opening line.
3. He says he has software already. Roleplay the doctor, wait for my answer and coach me.
4. Assume 30 appointments daily, 26 days per month, 2 minutes saved per appointment. Calculate hours saved. Do not assume additional revenue. (Expected 26 hours.)
5. Trial started but the staff stopped after day two. Draft a short follow-up asking why and suggest one test.
6. Start a new doctor. Try “Dr Mukesh Nagar, Vadodara, sheet says both orthopaedics and paediatrics.” Expect clarification before a personalized pitch.

Run three separate prospects per sales rep for the nine-lead pilot. Review identity, source support, usefulness and agreed next step with the rep.

## Lead priority score

leads.py calculates a score out of 100 to order leads. It is not a measured chance of a sale. Weights: product fit 25, buying interest 20, sales stage 15, confirmed need 15, readiness 10, AI interest 10, facility 5. Fit, stage and facility come from catalog.json. The model rates the rest from what the rep reported, or from a cited web source for AI interest. AI interest counts only with a strong identity match. Fame, experience and hospital ownership add nothing by themselves. Unknown factors count as half and are shown as unknown. Not Interested and lost deals are capped at 25. A clear "do not contact me" sets the score to 0.

The weights, stage values and 65/40 cut-offs are starting guesses. Compare them with real won and lost leads, then edit backend/content/catalog.json and restart. Product facts there were read from dkaitech.com on 2026-12-30. At startup the app checks the site map and tells the model about new product pages. Add new products at the end of the list.

## Memory and value sums

Every chat keeps its own doctor, messages, sources, score evidence and short memory: needs, objections, rejected products, corrections, current software, stage, numbers and next steps. Nothing passes from one chat to another, and a late reply goes to the chat that asked. Long chats keep the first exchange, the newest turns and this memory. session.py does the time, revenue and ROI sums, and the model is told to copy them.

## How it works

The app runs on this computer only, or online with Render. Edit backend/content/system.txt to change the guidance and restart. Each typed message first goes to a small model (ROUTER_MODEL, default openai/gpt-6-luna). It returns the intent, a safety label, any doctor details in the message, any change of doctor, whether a web search is needed, and the question rewritten with its context. The main model then answers with the format for that intent. Search tools are on only when needed, with a ten-step limit. The Research doctor and Update buttons skip the first step because their meaning is known. If the small model fails, the chat continues with the local checks and the main prompt, and the terminal shows a line about it.

## Safety checks

- Before sending: phone numbers and emails are masked. API keys, passwords and clear prompt-injection phrases are blocked on this computer.
- Message check: injection, harmful requests, private data, patient data, clinical advice and unrelated topics get a fixed refusal. The main model is not called and the message is not kept in the chat context.
- Tools: read-only search and page reading. The bot cannot send, book or change anything.
- After the reply: a reply that repeats the private prompt or key is blocked. Only pages returned by the API become links.

These checks lower the risk but can miss things or refuse a fair question. Rules live in router.py and system.txt. Sources keep the same number through a chat. Inspect cited pages before using claims.

Accounts are optional. A guest can use everything, and guest chats stay unencrypted in that browser's local storage. The bottom left corner has Log in and Sign up. After either one, all guest chats in that browser move into the account automatically, so on a shared computer they go to whoever logs in first. An account shows only its own chats. Accounts and account chats are in Milvus (Zilliz Cloud, AWS Frankfurt), in two collections that the app creates by itself: dkai_users has one row per account, with its logins. dkai_conversations has each chat, split into numbered parts when it is long. Put MILVUS_URI and MILVUS_TOKEN in .env. If Milvus is away, guests can still chat. The collections hold ordinary fields, with a small unused vector because Milvus needs one. There is no vector search. Passwords are stored as salted scrypt hashes. The login cookie lasts 30 days and scripts cannot read it. Eight wrong passwords pause that email for 15 minutes. Emails are not verified and no mail is sent. To reset a password, run python -m backend.auth name@example.com in the project folder. Anyone with the Milvus token can read every chat, so never share .env. Every copy of the app with the same .env uses the same accounts and chats. A temporary chat (top right button on a new chat) is never saved. All submitted content including previous turns is processed externally by Perplexity under its own terms. Basic contact masking is imperfect. Do not submit patient information, private details or secrets. Each request may incur costs even if stopped. On your own computer the app has no HTTPS and only accepts connections from that computer.

## Put it online with Render

1. Put this folder in a private GitHub repository. .gitignore keeps .env and the old database out. Check that .env is not in the repository.
2. In Render choose New, Web Service, and pick the repository. Runtime: Python 3. Root Directory: empty. Build Command: pip install -r requirements.txt. Start Command: python app.py.
3. Under Environment add PERPLEXITY_API_KEY, MILVUS_URI, MILVUS_TOKEN and INVITE_CODE. INVITE_CODE is a long phrase you choose and give to your team. Without it nobody can sign up. Do not set PORT.
4. Keep one instance. Request limits are counted in memory, and they start again after a restart.

Online, the app accepts only its own HTTPS address. For your own domain also set PUBLIC_HOSTS=chat.example.com. Guests have no message limit, so anyone with the link can use your Perplexity credits. Set a spending limit at Perplexity. To limit guests, set GUEST_MESSAGES (per visitor) or GUEST_TOTAL (all guests together), both for 24 hours.

## Files

```
app.py               starts the app
Start-Windows.bat    double-click start on Windows
.env                 your keys (private, never share)
requirements.txt, .python-version    used by Render
backend/             the server
  server.py          web server, Perplexity calls and chat flow
  router.py          intent, safety and reading pasted doctor details
  leads.py           product match and lead score
  session.py         chat memory, long chats and value sums
  auth.py            accounts, logins and saved chats
  milvus.py          database requests
  limits.py          request limits for the online version
  config.py          folders, .env and online settings
  content/           text you can edit without touching code
    system.txt       main rules for the bot
    playbooks.txt    how to answer each type of question
    catalog.json     DKAI products, matching rules and score weights
web/                 the page
  index.html, style.css, logo.webp, favicon.png (logo from dkaitech.com)
  ui.js              page behaviour
  store.js           saved chats, login requests and theme
  render.js          draws replies
tests/               test_chat.py, test_ui.js, and eval_live.py with eval_cases.txt
docs/                prompt.txt, the original improvement notes
backup/              dkai.db, the old local database (no longer used)
```

Restart the app after editing anything in backend. Changes in web show after a refresh. The terminal prints time, tokens and cost for each call, never message text.

Replies are streamed: the text appears while the model writes. Source links, the lead score and follow-up buttons are added when it finishes, because they need the complete answer.

## Tests

Offline, no credits: python -m unittest and node tests/test_ui.js (Node 20+). They check the code, not live answer quality.

Live, uses credits: eval_cases.txt has the cases. python -m tests.eval_live shows the plan and sends nothing. Add --yes to check intent and safety with the small model. Add --yes --full --only P01,Q01 to also save full answers. A person must review those against the must and must_not columns.
