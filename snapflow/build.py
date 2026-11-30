"""Generate a per-deployment secret, shared by all function instances in this build."""
from pathlib import Path
from secrets import token_urlsafe

path = Path(__file__).resolve().parent / 'backend' / 'generated_secret.py'
path.write_text('BUILD_SECRET = ' + repr(token_urlsafe(48)) + '\n', encoding='utf-8')
