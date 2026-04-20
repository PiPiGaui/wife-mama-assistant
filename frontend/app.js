'use strict';

// ── 工具函数 ──────────────────────────────────────────────────

async function api(path, method = 'GET', body = null) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (body !== null) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  return res.json();
}

function setBadge(id, text, cls) {
  const el = document.getElementById(id);
  el.textContent = text;
  el.className = 'status-badge ' + (cls || '');
}

// ── VPN 代理 ──────────────────────────────────────────────────

async function vpnRefresh() {
  try {
    const d = await api('/api/clash/status');
    if (d.enabled) {
      setBadge('vpn-badge', '✅ 已开启', 'on');
    } else {
      setBadge('vpn-badge', '⭕ 已关闭', 'off');
    }
    document.getElementById('vpn-proxy').textContent =
      '代理地址：' + (d.proxy || '-');
  } catch {
    setBadge('vpn-badge', '⚠️ 无法连接', '');
  }
}

async function vpnToggle(enable) {
  const btn = document.getElementById(enable ? 'vpn-on' : 'vpn-off');
  btn.disabled = true;
  try {
    const d = await api('/api/clash/toggle', 'POST', { enable });
    if (!d.success) alert('操作失败，请检查 Clash Verge 是否正在运行');
  } catch {
    alert('请求失败');
  }
  btn.disabled = false;
  await vpnRefresh();
}

// ── 录屏 ──────────────────────────────────────────────────────

let recInterval = null;

function fmtTime(secs) {
  const m = String(Math.floor(secs / 60)).padStart(2, '0');
  const s = String(secs % 60).padStart(2, '0');
  return `${m}:${s}`;
}

async function recRefresh() {
  try {
    const d = await api('/api/recorder/status');
    const timer = document.getElementById('rec-timer');
    const startBtn = document.getElementById('rec-start');
    const stopBtn = document.getElementById('rec-stop');
    const fileInfo = document.getElementById('rec-file');
    const folder = document.getElementById('open-folder');

    if (d.recording) {
      setBadge('rec-badge', '🔴 录制中', 'off');
      timer.style.display = 'flex';
      document.getElementById('rec-time').textContent = fmtTime(d.elapsed);
      startBtn.disabled = true;
      stopBtn.disabled = false;
      document.getElementById('mic-row').style.opacity = '0.4';
      document.getElementById('mic-row').style.pointerEvents = 'none';
    } else {
      setBadge('rec-badge', '⭕ 未录制', '');
      timer.style.display = 'none';
      startBtn.disabled = false;
      stopBtn.disabled = true;
      document.getElementById('mic-row').style.opacity = '1';
      document.getElementById('mic-row').style.pointerEvents = 'auto';

      if (d.video_file) {
        fileInfo.textContent = '上次录制：' + d.video_file;
        if (d.audio_file) fileInfo.textContent += '\n音频：' + d.audio_file;
        folder.style.display = 'inline-block';
      }
    }
  } catch { /* ignore */ }
}

async function recStart() {
  const mic = document.getElementById('mic-check').checked;
  const d = await api('/api/recorder/start', 'POST', { mic });
  if (!d.success) { alert(d.message || '启动录制失败'); return; }
  if (recInterval) clearInterval(recInterval);
  recInterval = setInterval(recRefresh, 1000);
  await recRefresh();
}

async function recStop() {
  await api('/api/recorder/stop', 'POST');
  if (recInterval) { clearInterval(recInterval); recInterval = null; }
  await recRefresh();
}

function recOpenFolder() {
  api('/api/recorder/open-folder', 'POST');
}

// ── 截图热键 ──────────────────────────────────────────────────

let pendingHotkey = '';

async function hkRefresh() {
  try {
    const d = await api('/api/hotkey');
    document.getElementById('hk-display').textContent =
      d.hotkey.toUpperCase().replace(/\+/g, ' + ');
    setBadge('hk-badge', d.active ? '✅ 已激活' : '⚠️ 未激活', d.active ? 'on' : '');
  } catch {
    setBadge('hk-badge', '⚠️ 出错', '');
  }
}

function hkEdit() {
  pendingHotkey = '';
  document.getElementById('hk-edit-area').style.display = 'flex';
  document.getElementById('hk-actions').style.display = 'none';
  document.getElementById('hk-input').value = '';
  document.getElementById('hk-input').focus();
}

function hkCancel() {
  document.getElementById('hk-edit-area').style.display = 'none';
  document.getElementById('hk-actions').style.display = 'flex';
  pendingHotkey = '';
}

async function hkSave() {
  if (!pendingHotkey) { alert('请先按下快捷键组合'); return; }
  const d = await api('/api/hotkey', 'POST', { hotkey: pendingHotkey });
  if (d.success) {
    hkCancel();
    await hkRefresh();
  } else {
    alert('设置失败：' + d.message);
  }
}

function ssTest() {
  api('/api/screenshot/trigger', 'POST');
}

// ── 热键输入捕获 ───────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
  const hkInput = document.getElementById('hk-input');

  hkInput.addEventListener('keydown', (e) => {
    e.preventDefault();
    const parts = [];
    if (e.ctrlKey)  parts.push('ctrl');
    if (e.altKey)   parts.push('alt');
    if (e.shiftKey) parts.push('shift');

    const key = e.key;
    if (key !== 'Control' && key !== 'Alt' && key !== 'Shift') {
      parts.push(key.toLowerCase());
    }
    if (parts.length > 0) {
      pendingHotkey = parts.join('+');
      hkInput.value = pendingHotkey.toUpperCase().replace(/\+/g, ' + ');
    }
  });

  // 检测麦克风可用性
  api('/api/caps').then(caps => {
    const micRow = document.getElementById('mic-row');
    if (!caps.mic) {
      micRow.style.opacity = '0.4';
      micRow.title = '未检测到麦克风';
      document.getElementById('mic-check').disabled = true;
    }
  });

  // 初始化
  vpnRefresh();
  recRefresh();
  hkRefresh();

  // 定时刷新 VPN 状态（2s）
  setInterval(vpnRefresh, 2000);
  // 定时刷新录制状态（当没有录制时降频到5s）
  setInterval(() => { if (!recInterval) recRefresh(); }, 5000);
});
