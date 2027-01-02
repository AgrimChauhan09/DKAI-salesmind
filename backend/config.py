"""Folders, and .env read once. Import this before using os.environ."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB, CONTENT = ROOT/'web', ROOT/'backend'/'content'
NAMES = ('PERPLEXITY_API_KEY','PORT','MILVUS_URI','MILVUS_TOKEN','INVITE_CODE','GUEST_MESSAGES','GUEST_TOTAL',
    'LEAD_MAX_CALLS','LEAD_MAX_COST','LEAD_MAX_SECONDS','LEAD_CONCURRENCY','LEAD_MAX_CANDIDATES','LEAD_MAX_CHECKED','LEAD_MAX_PAGES','LEAD_CALL_SECONDS','LEAD_RETRIES','LEAD_JOBS_PER_DAY','GOV_DATASETS','OPENAI_API_KEY','OPENAI_MODEL','OPENAI_CHAT_MODEL','GOOGLE_PLACES_KEY','SMTP_HOST','SMTP_PORT','SMTP_USER','SMTP_PASSWORD','MAIL_FROM','MAILS_PER_DAY','SENDER_NAME','SENDER_TITLE','SENDER_PHONE','SENDER_EMAIL','PLACES_PER_DAY',
    'PPLX_MODEL','RADAR_MODEL','RADAR_MAX_CALLS','RADAR_MAX_COST','RADAR_MAX_SECONDS','RADAR_RESULTS','RADAR_RECOVER_ROUNDS','RADAR_RECOVER_STEPS','RADAR_RECOVER_SECONDS','RADAR_RECOVER_COST','RADAR_CACHE_MINUTES','RADAR_GEOCODER','RADAR_MAP_DATA')
for line in (ROOT/'.env').read_text(encoding='utf8').splitlines() if (ROOT/'.env').exists() else []:
    name, sep, value = line.strip().partition('=')
    if sep and name in NAMES: os.environ.setdefault(name, value.strip().strip('"').strip("'"))

# Render sets RENDER_EXTERNAL_HOSTNAME by itself. PUBLIC_HOSTS adds your own domains, separated by commas.
HOSTS = {h.strip().lower() for h in (os.getenv('RENDER_EXTERNAL_HOSTNAME','')+','+os.getenv('PUBLIC_HOSTS','')).split(',') if h.strip()}
PUBLIC = bool(HOSTS)
INVITE = os.getenv('INVITE_CODE','').strip()
# The salesperson shown in presentations and emails. Empty means that only the company's own contact details appear.
SENDER = {k:os.getenv('SENDER_'+k.upper(),'').strip()[:80] for k in ('name','title','phone','email')}
# Guests have no limit unless these are set. Both count 24 hours and apply only online.
GUEST_MESSAGES = int(os.getenv('GUEST_MESSAGES') or 0) or None   # per visitor
GUEST_TOTAL = int(os.getenv('GUEST_TOTAL') or 0) or None         # all guests together
