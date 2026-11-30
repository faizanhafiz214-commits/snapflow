"""SnapFlow: same-origin frontend and a constrained TikTok download service."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
import yt_dlp
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

_here = Path(__file__).resolve().parent
ROOT = next(
    (p for p in [_here, _here.parent, Path('/var/task'), Path.cwd()] if (p / 'frontend').exists()),
    _here.parent
)

# A fresh Vercel build generates one secret shared by every instance of that build.
# APP_SECRET is preferred when supplied; local development can use a process key.
try:
    from backend.generated_secret import BUILD_SECRET
except ImportError:
    BUILD_SECRET = ''
SECRET = os.environ.get('APP_SECRET', '').encode() or BUILD_SECRET.encode() or secrets.token_bytes(32)
TTL = 20 * 60
MAX_BYTES = 200 * 1024 * 1024
SLOTS = threading.BoundedSemaphore(int(os.getenv('MAX_CONCURRENT_DOWNLOADS', '2')))
HOSTS = {'tiktok.com', 'www.tiktok.com', 'm.tiktok.com', 'vm.tiktok.com', 'vt.tiktok.com'}
VIDEO_RE = re.compile(r'^/@[\w.\-]+/video/(\d{15,25})/?$', re.ASCII)
SHORT_RE = re.compile(r'^/[A-Za-z0-9]+/?$')
UA = 'Mozilla/5.0 (compatible; SnapFlow/1.0)'
app = FastAPI(title='SnapFlow', docs_url=None, redoc_url=None)
from fastapi.responses import HTMLResponse, Response

try:
    from embedded_frontend import ASSETS
except ImportError:
    try:
        from backend.embedded_frontend import ASSETS
    except ImportError:
        ASSETS = {}



class VideoRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


def validate_url(raw: str):
    try:
        u = urlsplit(raw.strip())
        host = (u.hostname or '').lower()
        if (u.scheme.lower() != 'https' or host not in HOSTS or u.username or u.password
            or u.port not in (None, 443) or u.fragment):
            raise ValueError()
        if host in {'vm.tiktok.com', 'vt.tiktok.com'}:
            if not SHORT_RE.fullmatch(u.path):
                raise ValueError()
        elif not VIDEO_RE.fullmatch(u.path):
            raise ValueError()
        return u
    except ValueError:
        raise HTTPException(400, 'Enter a valid public TikTok video link.')


def canonical_url(raw: str) -> str:
    u = validate_url(raw)
    # Short URLs are resolved only through a small host allowlist, with no automatic redirects.
    for _ in range(5):
        if u.hostname.lower() not in {'vm.tiktok.com', 'vt.tiktok.com'}:
            match = VIDEO_RE.fullmatch(u.path)
            return f'https://www.tiktok.com{u.path.rstrip("/")}'
        try:
            response = requests.get(u.geturl(), headers={'User-Agent': UA}, allow_redirects=False, timeout=8, stream=True)
            location = response.headers.get('Location')
            status = response.status_code
            response.close()
        except requests.RequestException:
            raise HTTPException(502, 'Could not resolve this TikTok link. Please try again.')
        if status not in {301, 302, 303, 307, 308} or not location:
            raise HTTPException(400, 'Could not resolve this short TikTok link.')
        u = validate_url(urljoin(u.geturl(), location))
    raise HTTPException(400, 'Too many redirects in this TikTok link.')


def issue_token(url: str, kind: str) -> str:
    payload = base64.urlsafe_b64encode(json.dumps({'u': url, 'k': kind, 'exp': int(time.time()) + TTL}, separators=(',', ':')).encode()).rstrip(b'=')
    sig = hmac.new(SECRET, payload, hashlib.sha256).digest()
    return (payload + b'.' + base64.urlsafe_b64encode(sig).rstrip(b'=')).decode()


def read_token(token: str, kind: str) -> str:
    try:
        if len(token) > 4096: raise ValueError()
        payload, signature = token.encode().split(b'.')
        sig = base64.urlsafe_b64decode(signature + b'=' * (-len(signature) % 4))
        if not hmac.compare_digest(sig, hmac.new(SECRET, payload, hashlib.sha256).digest()): raise ValueError()
        data = json.loads(base64.urlsafe_b64decode(payload + b'=' * (-len(payload) % 4)))
        if data['k'] != kind or data['exp'] < time.time(): raise ValueError()
        return data['u']
    except (ValueError, KeyError, TypeError):
        raise HTTPException(400, 'Download link expired or invalid. Fetch the video again.')


@app.get('/')
def index():
    if 'index.html' in ASSETS:
        return HTMLResponse(ASSETS['index.html'])
    return FileResponse(ROOT / 'frontend' / 'index.html')

@app.get('/static/{filename:path}')
def static_assets(filename: str):
    if filename in ASSETS:
        mime = (
            'text/css' if filename.endswith('.css') else
            'application/javascript' if filename.endswith('.js') else
            'image/svg+xml' if filename.endswith('.svg') else
            'text/plain'
        )
        return Response(content=ASSETS[filename], media_type=mime)
    frontend_root = (ROOT / 'frontend').resolve()
    file_path = (frontend_root / filename).resolve()
    if file_path.is_relative_to(frontend_root) and file_path.is_file():
        return FileResponse(file_path)
    raise HTTPException(404, 'Not found')


@app.get('/health')
def health():
    return {'status': 'ok'}

@app.post('/api/preview')
def preview(body: VideoRequest):
    url = canonical_url(body.url)
    options = {'quiet': True, 'no_warnings': True, 'skip_download': True, 'noplaylist': True,
               'socket_timeout': 12, 'retries': 1, 'http_headers': {'User-Agent': UA}}
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
        if not info or info.get('_type') in ('playlist', 'multi_video'):
            raise ValueError('Not a single video')
    except Exception:
        raise HTTPException(502, 'Video unavailable. Check that it is public, then try again.')
    return {'title': info.get('title') or 'TikTok video',
            'creator': info.get('uploader') or info.get('channel') or info.get('uploader_id') or 'TikTok creator',
            'duration': info.get('duration'), 'thumbnail': info.get('thumbnail'),
            'video_url': '/api/download/video?token=' + issue_token(url, 'video'),
            'audio_url': '/api/download/audio?token=' + issue_token(url, 'audio')}

@app.get('/api/download/{kind}')
def download(kind: str, token: str):
    if kind not in ('video', 'audio'): raise HTTPException(404, 'Unknown format.')
    url = read_token(token, kind)
    # Validate again even though the URL is signed; the endpoint never accepts arbitrary media URLs.
    u = validate_url(url)
    if u.hostname.lower() != 'www.tiktok.com': raise HTTPException(400, 'Invalid video link.')
    if not SLOTS.acquire(blocking=False): raise HTTPException(503, 'Server is busy. Please try again shortly.')
    folder = tempfile.mkdtemp(prefix='snapflow-')
    try:
        command = [sys.executable, '-m', 'yt_dlp', '--no-playlist', '--no-progress', '--no-warnings', '--no-config',
                   '--socket-timeout', '15', '--retries', '1', '--max-filesize', str(MAX_BYTES),
                   '--restrict-filenames', '-o', str(Path(folder) / 'download.%(ext)s')]
        # imageio-ffmpeg supplies a compatible Linux binary on Vercel, which
        # does not install the Dockerfile's system FFmpeg. Locally use PATH first.
        if not shutil.which('ffmpeg'):
            try:
                import imageio_ffmpeg
                command += ['--ffmpeg-location', imageio_ffmpeg.get_ffmpeg_exe()]
            except (ImportError, RuntimeError):
                raise HTTPException(503, 'FFmpeg is unavailable on this server.')
        if kind == 'video':
            # Prefer a complete MP4; merge separate streams if necessary.
            command += ['-f', 'best[ext=mp4][vcodec!=none][acodec!=none]/bestvideo[ext=mp4]+bestaudio[ext=m4a]/best', '--merge-output-format', 'mp4', '--recode-video', 'mp4']
        else:
            command += ['-f', 'bestaudio/best', '-x', '--audio-format', 'mp3', '--audio-quality', '0']
        command += ['--', url]
        # Preserve the function runtime's module search paths in the child process.
        env = os.environ.copy()
        env['PYTHONPATH'] = os.pathsep.join(path for path in sys.path if path)
        result = subprocess.run(command, capture_output=True, text=True, timeout=180, check=False, env=env)
        ext = 'mp4' if kind == 'video' else 'mp3'
        files = list(Path(folder).glob('download.' + ext))
        if result.returncode or len(files) != 1 or not files[0].stat().st_size or files[0].stat().st_size > MAX_BYTES:
            raise HTTPException(502, 'Download failed or exceeded the 200 MB limit. Try again later.')
        filename = 'snapflow-video.mp4' if kind == 'video' else 'snapflow-audio.mp3'
        def chunks():
            with files[0].open('rb') as stream:
                while chunk := stream.read(64 * 1024):
                    yield chunk
        return StreamingResponse(chunks(), media_type='video/mp4' if kind == 'video' else 'audio/mpeg',
                                 background=BackgroundTask(shutil.rmtree, folder, ignore_errors=True),
                                 headers={'Content-Disposition': f'attachment; filename="{filename}"',
                                          'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
    except subprocess.TimeoutExpired:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(504, 'Download timed out. Please try again.')
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        SLOTS.release()
