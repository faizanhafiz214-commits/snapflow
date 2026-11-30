"""Generate a per-deployment secret and bundle frontend assets for Vercel."""
import json
from pathlib import Path
from secrets import token_urlsafe

root = Path(__file__).resolve().parent
backend = root / 'backend'
frontend = root / 'frontend'

# 1. Per-deployment secret
(backend / 'generated_secret.py').write_text(
    'BUILD_SECRET = ' + repr(token_urlsafe(48)) + '\n',
    encoding='utf-8'
)

# 2. Bundle frontend files into Python module
assets = {}
if frontend.exists():
    for f in frontend.iterdir():
        if f.is_file():
            assets[f.name] = f.read_text(encoding='utf-8')

(backend / 'embedded_frontend.py').write_text(
    'ASSETS = ' + json.dumps(assets) + '\n',
    encoding='utf-8'
)
