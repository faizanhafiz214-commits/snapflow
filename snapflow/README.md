# SnapFlow

A dark glassmorphism web app for downloading public TikTok videos and MP3 audio. Only download videos you own or have permission to use. TikTok's availability, formats and policies can change; watermark-free and HD sources are not guaranteed. Private, restricted or blocked videos may fail. This app does not bypass login or access restrictions.

## Requirements

- Python 3.10+ and FFmpeg (both `ffmpeg` and `ffprobe` on your PATH)
- Internet access to TikTok and its media/CDN hosts

## Run on your laptop

1. Extract the archive and open a terminal inside `snapflow`.
2. Create and activate a virtual environment:
   - Windows: `py -m venv .venv` then `.venv\Scripts\activate`
   - macOS/Linux: `python3 -m venv .venv` then `source .venv/bin/activate`
3. Install: `python -m pip install -r backend/requirements.txt`
4. Install FFmpeg using your system package manager, then check `ffmpeg -version` and `ffprobe -version`.
5. Start: `python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000`
6. Visit http://127.0.0.1:8000. Paste a public video link, fetch it, and try both downloads.

Clipboard read normally requires HTTPS or localhost and user permission. If paste is blocked, paste manually. Download preparation happens on the server and can take time; the browser waits until the file is ready. Download links expire in 20 minutes. The backend re-extracts on download and converts MP3 using FFmpeg. Temporary files are deleted when responses finish; an unexpected process crash may require cleanup of `snapflow-*` temp directories.

## GitHub and Render

1. Create an empty GitHub repository, then from this folder run:
   ```sh
   git init
   git add .
   git commit -m "Initial SnapFlow app"
   git branch -M main
   git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO.git
   git push -u origin main
   ```
2. In Render, select **New → Blueprint** and connect the GitHub repository. The included `render.yaml` selects Docker, installs FFmpeg, creates `APP_SECRET`, and configures `/health`. Review service settings and deploy. Render's offered plans and limits may change; choose a free plan if it is available to your account. After deployment, use the `onrender.com` URL shown in the Render dashboard.
3. Test a public TikTok URL and both downloads against your deployed service. Cloud IPs can be blocked by TikTok. Free instances can sleep, have limited disk/CPU, and may time out. Do not treat deployment alone as proof of reliable extraction.

## Operations and limitations

- Input is restricted to HTTPS TikTok video and TikTok short-link hosts, and short-link redirects are checked before following. Downloads use signed short-lived tokens, not open proxy URLs.
- The size limit is 200 MB as reported by yt-dlp and checked after download, and the default is two simultaneous download preparations per process. Unknown-size inputs can still consume disk before the final check. A production public service should add reverse-proxy rate limiting, network egress controls, per-client quotas, resource monitoring and a stronger hard disk quota. One worker is recommended for this lightweight setup.
- `APP_SECRET` signs download links. Set a long random value in production; if unset, a temporary per-process key is generated and links stop working on restart. Don't commit secrets.
- Format choice prefers complete MP4, falling back to merging/re-encoding when needed; MP3 is transcoded. Extraction is performed again when downloading; resulting files can differ from the preview. Original unwatermarked files may not be exposed for every video. Thumbnail URLs are supplied by the extractor.
- This project is not affiliated with TikTok. Respect applicable terms, copyright and privacy.

## Vercel

See [VERCEL.md](VERCEL.md) for setup, signing-key handling, and platform limitations. The root `requirements.txt` includes an FFmpeg binary package for serverless deployments. `app.py` is the Vercel FastAPI entrypoint.
