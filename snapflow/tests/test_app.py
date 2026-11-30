import time
from pathlib import Path
from types import SimpleNamespace
from fastapi.testclient import TestClient
import backend.main as app

client = TestClient(app.app)
URL = 'https://www.tiktok.com/@test.creator/video/1234567890123456789'

def test_pages():
    assert client.get('/').status_code == 200
    assert client.get('/health').json() == {'status':'ok'}
    assert client.get('/static/style.css').status_code == 200

def test_reject_bad_links():
    for url in ['http://www.tiktok.com/@foo/video/1234567890123456789', 'https://www.tiktok.com.evil.test/@a/video/1234567890123456789', 'https://www.tiktok.com@evil.test/@a/video/1234567890123456789', 'https://127.0.0.1/', 'https://www.tiktok.com:8080/@a/video/1234567890123456789', 'https://www.tiktok.com/@a/video/notanid', 'https://vm.tiktok.com/../../internal']:
        assert client.post('/api/preview', json={'url':url}).status_code == 400, url

def test_short_redirect_checked(monkeypatch):
    class Resp:
        status_code=302
        headers={'Location':'http://127.0.0.1:8000/health'}
        def close(self): pass
    monkeypatch.setattr(app.requests, 'get', lambda *args, **kwargs: Resp())
    assert client.post('/api/preview', json={'url':'https://vm.tiktok.com/AbCd12/'}).status_code == 400

def test_preview_and_download(monkeypatch):
    class FakeYDL:
        def __init__(self, options): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def extract_info(self, url, download):
            assert url == URL
            return {'title':'Example', 'uploader':'Creator', 'duration':12, 'thumbnail':'https://example.com/a.jpg'}
    monkeypatch.setattr(app.yt_dlp, 'YoutubeDL', FakeYDL)
    def fake_run(command, **kwargs):
        path = Path(command[command.index('-o')+1])
        ext = 'mp3' if '--audio-format' in command else 'mp4'
        Path(str(path).replace('%(ext)s', ext)).write_bytes(b'test-media')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(app.subprocess, 'run', fake_run)
    data = client.post('/api/preview', json={'url':URL+'?share=1'}).json()
    assert data['title'] == 'Example' and data['creator'] == 'Creator'
    for kind in ('video', 'audio'):
        response = client.get(data[kind + '_url'])
        assert response.status_code == 200 and response.content == b'test-media'
        assert 'attachment;' in response.headers['content-disposition']
    assert client.get(data['video_url'].replace('/video?', '/audio?')).status_code == 400
    assert client.get('/api/download/video?token=bad').status_code == 400

def test_expired_token(monkeypatch):
    now = time.time()
    token = app.issue_token(URL, 'video')
    monkeypatch.setattr(app.time, 'time', lambda: now + app.TTL + 10)
    assert client.get('/api/download/video', params={'token':token}).status_code == 400

def test_static_cannot_read_outside_frontend():
    response = client.get('/static/%2e%2e%2fbackend%2fmain.py')
    assert response.status_code == 404
    assert client.get('/static/favicon.svg').status_code == 200
