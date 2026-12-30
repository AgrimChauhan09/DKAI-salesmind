"""Folders, and .env read once. Import this before using os.environ."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB, CONTENT = ROOT/'web', ROOT/'backend'/'content'
NAMES = ('PERPLEXITY_API_KEY','PPLX_MODEL','ROUTER_MODEL','PORT','MILVUS_URI','MILVUS_TOKEN','INVITE_CODE','GUEST_MESSAGES','GUEST_TOTAL')
for line in (ROOT/'.env').read_text(encoding='utf8').splitlines() if (ROOT/'.env').exists() else []:
    name, sep, value = line.strip().partition('=')
    if sep and name in NAMES: os.environ.setdefault(name, value.strip().strip('"').strip("'"))

# Render sets RENDER_EXTERNAL_HOSTNAME by itself. PUBLIC_HOSTS adds your own domains, separated by commas.
HOSTS = {h.strip().lower() for h in (os.getenv('RENDER_EXTERNAL_HOSTNAME','')+','+os.getenv('PUBLIC_HOSTS','')).split(',') if h.strip()}
PUBLIC = bool(HOSTS)
INVITE = os.getenv('INVITE_CODE','').strip()
# Guests have no limit unless these are set. Both count 24 hours and apply only online.
GUEST_MESSAGES = int(os.getenv('GUEST_MESSAGES') or 0) or None   # per visitor
GUEST_TOTAL = int(os.getenv('GUEST_TOTAL') or 0) or None         # all guests together
