/* Choosing the badge, and uploading the show to it. */
import * as api from './api.js';
import {$, $$, ADDRESS_KEY, CONNECTION_KEY, esc, pending, show, showToJSON, state} from './state.js';
import {plan, problems, updateMemory} from './compile.js';
import {setupPopup} from './preview.js';
import {showStatus} from './app.js';

export const savedAddress = () => localStorage.getItem(ADDRESS_KEY) || '';
export const connection = () => localStorage.getItem(CONNECTION_KEY) || 'auto';
export function setConnection(kind, address) {
  localStorage.setItem(CONNECTION_KEY, kind);
  if (address) localStorage.setItem(ADDRESS_KEY, address);
  else if (address === '') localStorage.removeItem(ADDRESS_KEY);
}
export const CONNECTION_NAMES = {auto: 'USB if plugged in, else Bluetooth', usb: 'USB', ble: 'Bluetooth'};
export let nearby = []; // Bluetooth badges that the last search found
export function renderDevices(devices = nearby) {
  nearby = devices;
  const saved = savedAddress(), known = new Set(devices.map(d => d.address));
  const opts = [['auto', 'Automatic', CONNECTION_NAMES.auto], ['usb', 'USB', ''], ['ble', 'Bluetooth', 'The first badge found']];
  devices.forEach(d => opts.push([`ble ${d.address}`, `Bluetooth: ${d.name || 'Badge'}`, `${d.address} · ${d.rssi} dBm`]));
  if (saved && !known.has(saved)) opts.push([`ble ${saved}`, 'Bluetooth: saved badge', saved]);
  const now = connection() === 'ble' && saved ? `ble ${saved}` : connection();
  $('#deviceList').innerHTML = opts.map(([v, name, note]) => `<label class="device"><input type="radio" name="device" value="${esc(v)}" ${v === now ? 'checked' : ''}>
    <span>${esc(name)}${note && `<small>${esc(note)}</small>`}</span></label>`).join('') + '<button class="ghost small" id="addressBtn">Enter a Bluetooth address…</button>';
  updateMemory(); // the upload button names the connection
}
export function setupDevice() {
  setupPopup($('#connectionBtn'), $('#connectionMenu'));
  renderDevices();
  $('#deviceList').addEventListener('change', e => {
    const [kind, address = ''] = e.target.value.split(' ');
    if (kind === 'ble') setConnection('ble', address); // "the first badge found" forgets the saved one
    else setConnection(kind);
    renderDevices();
    $('#deviceList input:checked')?.focus();
  });
  $('#deviceList').addEventListener('click', e => {
    if (!e.target.closest('#addressBtn')) return;
    const v = (prompt('Badge Bluetooth address (e.g. AA:BB:CC:DD:EE:FF):', savedAddress()) || '').trim().toUpperCase();
    if (/^([0-9A-F]{2}:){5}[0-9A-F]{2}$/.test(v)) setConnection('ble', v);
    else if (v) alert('That does not look like a Bluetooth address.');
    renderDevices();
  });
  $('#scanBtn').addEventListener('click', async () => {
    const btn = $('#scanBtn');
    btn.disabled = true;
    showStatus('Searching for 6 s… For Bluetooth, press the button on the badge so it becomes visible.');
    try {
      const found = await api.scan(), n = found.bluetooth.length;
      if (n && !savedAddress()) localStorage.setItem(ADDRESS_KEY, found.bluetooth[0].address);
      renderDevices(found.bluetooth);
      const parts = [];
      if (found.usb) parts.push('a badge on USB');
      if (n) parts.push(`${n} badge${n > 1 ? 's' : ''} over Bluetooth`);
      if (parts.length) showStatus(`Found ${parts.join(' and ')}.`, 'ok', 4000);
      else showStatus(found.bluetoothError || 'No badge found. Plug it in via USB, or press its button and search again.', 'error');
    } catch (err) { showStatus(`Search failed: ${err.message}`, 'error'); } finally { btn.disabled = false; }
  });
}


export const up = {ws: null, timer: null, usb: false};
export function uploadStep(step, failed = false) {
  const order = ['wait', 'send'], idx = order.indexOf(step);
  $$('.steps li').forEach(li => {
    const i = order.indexOf(li.dataset.step);
    li.className = i < idx ? 'done' : i === idx ? (failed ? 'failed' : 'active') : '';
  });
}
export function uploadFinished(kind, message = '') {
  clearInterval(up.timer);
  state.uploading = false;
  updateMemory();
  if (up.ws) { up.ws.onclose = null; up.ws.close(); up.ws = null; }
  $('#uploadModal').hidden = kind !== 'error'; // only a failure needs attention
  if (kind !== 'error') return;
  uploadStep($('.steps li.active')?.dataset.step || 'wait', true);
  $('#uploadCancel').hidden = true;
  $('#uploadClose').hidden = $('#uploadRetry').hidden = $('#uploadError').hidden = false;
  $('#uploadError').textContent = message || 'The upload failed for an unknown reason.';
}
export function uploadNote() {
  const n = plan.parts.length;
  if (n === 1) return showStatus('Uploaded. The badge now plays your show.', 'ok', 6000);
  showStatus(`Uploaded as ${n} badge messages. ` + (show().messages === 'manual' // stays, because there is something to do
    ? 'Press the badge button to switch between them, or until it briefly shows "M1-8" to play them all in a row.'
    : 'Press the badge button until it briefly shows "M1-8": then it plays the whole show in a row.'), 'ok');
}
export async function upload() {
  if (state.uploading) return;
  state.uploading = true;
  updateMemory();
  await pending.promise; // make sure the plan matches the show
  const probs = problems();
  if (probs.length) { state.uploading = false; updateMemory(); return showStatus(probs.join(' '), 'error'); }
  $('#uploadModal').hidden = false;
  $('#uploadError').hidden = true;
  $('#uploadCancel').hidden = false; $('#uploadRetry').hidden = true; $('#uploadClose').hidden = true;
  $('#uploadFill').style.width = '0';
  $('#sendText').textContent = 'Keep the badge close to the computer.';
  $('#statusBar').hidden = true;
  $('#waitText').textContent = 'Looking for the badge…';
  uploadStep('wait');

  const ws = (up.ws = api.uploadSocket());
  ws.onopen = () => ws.send(JSON.stringify({type: 'upload', connection: connection(), address: savedAddress() || null, show: showToJSON()}));
  ws.onmessage = ev => {
    const m = JSON.parse(ev.data);
    if (m.type === 'waiting') {
      let left = m.seconds;
      const intro = m.reason ? `${m.reason} Wait until the badge shows its normal display, then press the button. (Attempt ${m.round} of ${m.rounds})` : 'Press the button on your badge until the Bluetooth symbol appears.';
      uploadStep('wait');
      $('#uploadFill').style.width = '0';
      const tick = () => { $('#waitText').textContent = `${intro} Waiting for the badge… ${left--} s`; };
      tick();
      clearInterval(up.timer);
      up.timer = setInterval(() => { if (left >= 0) tick(); }, 1000);
    } else if (m.type === 'connecting') {
      clearInterval(up.timer);
      up.usb = m.via === 'usb';
      $('#waitText').textContent = up.usb ? 'Badge found on USB.' : `Badge found (${m.address}).`;
      if (!up.usb && !savedAddress()) { localStorage.setItem(ADDRESS_KEY, m.address); renderDevices(); }
      uploadStep('send');
      $('#sendText').textContent = up.usb ? 'Connecting…' : 'Connecting… keep the badge close to the computer.';
    } else if (m.type === 'progress') {
      uploadStep('send');
      $('#uploadFill').style.width = `${(m.sent / m.total) * 100}%`;
      $('#sendText').textContent = `${Math.round((m.sent / m.total) * 100)} % · about ${m.secondsLeft} s left`;
    } else if (m.type === 'done') {
      uploadFinished('done'); uploadNote();
    } else if (m.type === 'cancelled') {
      uploadFinished('cancelled');
    } else if (m.type === 'error') {
      uploadFinished('error', m.message);
    }
  };
  ws.onclose = () => { if (state.uploading) uploadFinished('error', 'Lost the connection to the Badge Studio server. Is it still running?'); };
}
export function setupUpload() {
  $('#uploadBtn').addEventListener('click', upload);
  $('#uploadCancel').addEventListener('click', () => {
    if (up.ws?.readyState === WebSocket.OPEN) up.ws.send(JSON.stringify({type: 'cancel'}));
    uploadFinished('cancelled');
  });
  $('#uploadClose').addEventListener('click', () => { $('#uploadModal').hidden = true; });
  $('#uploadRetry').addEventListener('click', upload);
}
