const form = document.querySelector('#form');
const input = document.querySelector('#url');
const paste = document.querySelector('#paste');
const submit = document.querySelector('#submit');
const status = document.querySelector('#status');
const result = document.querySelector('#result');
let busy = false;
function showError(message) { status.className = ''; status.textContent = message; }
function duration(seconds) { if (!Number.isFinite(Number(seconds)) || seconds == null) return ''; const s = Math.floor(Number(seconds)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; }
async function fetchVideo() {
  if (busy) return;
  const url = input.value.trim();
  if (!url) { showError('Paste a TikTok video link to get started.'); input.focus(); return; }
  busy = true; submit.disabled = true; paste.disabled = true; result.hidden = true;
  status.className = 'loading'; status.innerHTML = '<span class="spinner" aria-hidden="true"></span> Finding your video...';
  try {
    const response = await fetch('/api/preview', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({url})});
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Please enter a valid video link.');
    document.querySelector('#creator').textContent = data.creator.startsWith('@') ? data.creator : '@' + data.creator;
    document.querySelector('#title').textContent = data.title;
    const image = document.querySelector('#thumbnail');
    image.removeAttribute('src');
    if (data.thumbnail && /^https:\/\//i.test(data.thumbnail)) image.src = data.thumbnail;
    const time = document.querySelector('#duration'); time.textContent = duration(data.duration); time.hidden = !time.textContent;
    document.querySelector('#video').href = data.video_url; document.querySelector('#audio').href = data.audio_url;
    result.hidden = false; status.textContent = '';
  } catch (error) { showError(error.message || 'Could not connect to the server. Please try again.'); }
  finally { busy = false; submit.disabled = false; paste.disabled = false; }
}
form.addEventListener('submit', event => { event.preventDefault(); fetchVideo(); });
paste.addEventListener('click', async () => { try { input.value = await navigator.clipboard.readText(); fetchVideo(); } catch (_) { showError('Clipboard access was not available. Please paste the link manually.'); input.focus(); } });
