"""Folders, and .env read once. Import this before using os.environ."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB, CONTENT = ROOT/'web', ROOT/'backend'/'content'
NAMES = ('PERPLEXITY_API_KEY','PPLX_MODEL','ROUTER_MODEL','PORT','MILVUS_URI','MILVUS_TOKEN')
for line in (ROOT/'.env').read_text(encoding='utf8').splitlines() if (ROOT/'.env').exists() else []:
    name, sep, value = line.strip().partition('=')
    if sep and name in NAMES: os.environ.setdefault(name, value.strip().strip('"').strip("'"))
