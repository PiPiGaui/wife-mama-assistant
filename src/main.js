import './style.css'
import { gsap } from 'gsap'
import { initBg } from './bg.js'

initBg()

gsap.from('.hdr', { y: -42, opacity: 0, duration: 0.85, ease: 'power3.out' })
gsap.from('.card', {
  y: 40,
  opacity: 0,
  duration: 0.8,
  stagger: 0.07,
  ease: 'power3.out',
  delay: 0.12,
})

document.addEventListener('mouseover', event => {
  const button = event.target.closest('.btn:not([disabled])')
  if (button) gsap.to(button, { scale: 1.04, duration: 0.12, ease: 'power1.out' })
})

document.addEventListener('mouseout', event => {
  const button = event.target.closest('.btn')
  if (button) gsap.to(button, { scale: 1, duration: 0.15, ease: 'power1.in' })
})

async function api(path, method = 'GET', body = null) {
  const options = { method, headers: { 'Content-Type': 'application/json' } }
  if (body !== null) options.body = JSON.stringify(body)

  const response = await fetch(path, options)
  const text = await response.text()

  let data = {}
  try {
    data = text ? JSON.parse(text) : {}
  } catch {
    throw new Error(text || `请求失败：${response.status}`)
  }

  if (!response.ok) {
    throw new Error(data.message || `请求失败：${response.status}`)
  }

  return data
}

function setBadge(id, text, variant = '') {
  const element = document.getElementById(id)
  if (!element) return
  element.textContent = text
  element.className = `badge ${variant}`.trim()
}

function escapeHtml(value) {
  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;')
}

function formatBytes(value) {
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`
  if (value < 1024 ** 3) return `${(value / 1024 / 1024).toFixed(1)} MB`
  return `${(value / 1024 ** 3).toFixed(2)} GB`
}

function formatTime(totalSeconds) {
  const minutes = String(Math.floor(totalSeconds / 60)).padStart(2, '0')
  const seconds = String(totalSeconds % 60).padStart(2, '0')
  return `${minutes}:${seconds}`
}

function joinHotkey(parts) {
  return parts.join('+').toUpperCase().replaceAll('+', ' + ')
}

const downloadState = {
  id: null,
  url: '',
  filepath: '',
  appName: '',
  tick: null,
}

const archiveState = {
  tasks: new Map(),
  latestDoneTaskId: '',
  pollTimer: null,
  infoLoaded: false,
}

let recTick = null
let pendingHotkey = ''
let links = []

async function vpnRefresh() {
  try {
    const data = await api('/api/clash/status')
    setBadge('vpn-badge', data.enabled ? '已开启' : '已关闭', data.enabled ? 'on' : 'off')
    document.getElementById('vpn-addr').textContent = `代理地址：${data.proxy || '-'}`

    const dot = document.getElementById('clash-dot')
    const label = document.getElementById('clash-run-label')
    if (data.running) {
      dot.className = 'clash-dot running'
      label.textContent = 'Clash Verge 运行中'
    } else {
      dot.className = 'clash-dot stopped'
      label.textContent = 'Clash Verge 未运行'
    }
  } catch {
    setBadge('vpn-badge', '连接失败')
  }
}

async function vpnToggle(enable) {
  const button = document.getElementById(enable ? 'btn-vpn-on' : 'btn-vpn-off')
  button.disabled = true
  const originalText = button.textContent
  button.textContent = enable ? '处理中...' : '处理中...'

  try {
    const data = await api('/api/clash/toggle', 'POST', { enable })
    if (!data.success) {
      if (data.need_config) {
        document.getElementById('clash-settings-area').style.display = 'block'
        const detected = await api('/api/clash/detect-exe')
        document.getElementById('clash-exe-input').value = detected.path || ''
      }
      alert(data.message || '代理切换失败')
    }
  } catch (error) {
    alert(error.message || '代理切换失败')
  } finally {
    button.disabled = false
    button.textContent = originalText
    vpnRefresh()
  }
}

async function toggleClashSettings() {
  const area = document.getElementById('clash-settings-area')
  const isOpening = area.style.display === 'none'
  area.style.display = isOpening ? 'block' : 'none'
  if (!isOpening) return
  const data = await api('/api/clash/exe')
  document.getElementById('clash-exe-input').value = data.path || ''
}

async function detectClashExe() {
  const button = document.getElementById('btn-clash-detect')
  button.disabled = true
  button.textContent = '检测中...'
  try {
    const data = await api('/api/clash/detect-exe')
    document.getElementById('clash-exe-input').value = data.path || ''
    if (!data.path) alert('未找到 Clash Verge，请手动填写路径')
  } finally {
    button.disabled = false
    button.textContent = '自动检测'
  }
}

async function saveClashExe() {
  const path = document.getElementById('clash-exe-input').value.trim()
  await api('/api/clash/exe', 'POST', { path })
  document.getElementById('clash-settings-area').style.display = 'none'
  setBadge('vpn-badge', '路径已保存', 'ok')
  setTimeout(vpnRefresh, 500)
}

async function recorderRefresh() {
  try {
    const data = await api('/api/recorder/status')
    const timer = document.getElementById('rec-timer')
    const startButton = document.getElementById('btn-rec-start')
    const stopButton = document.getElementById('btn-rec-stop')
    const micRow = document.getElementById('mic-row')
    const info = document.getElementById('rec-file')
    const folderButton = document.getElementById('btn-folder')

    if (data.recording) {
      setBadge('rec-badge', '录制中', 'off')
      timer.classList.add('show')
      document.getElementById('rec-time').textContent = formatTime(data.elapsed)
      startButton.disabled = true
      stopButton.disabled = false
      micRow.style.cssText = 'opacity:.35;pointer-events:none'
    } else {
      setBadge('rec-badge', data.video_file ? '已完成' : '未录制', data.video_file ? 'ok' : '')
      timer.classList.remove('show')
      startButton.disabled = false
      stopButton.disabled = true
      micRow.style.cssText = ''

      if (data.video_file) {
        let text = `视频：${data.video_file}`
        if (data.audio_file) text += `\n音频：${data.audio_file}`
        info.textContent = text
        folderButton.style.display = 'inline-flex'
      } else {
        info.textContent = ''
        folderButton.style.display = 'none'
      }

      if (recTick) {
        clearInterval(recTick)
        recTick = null
      }
    }
  } catch {
    setBadge('rec-badge', '不可用')
  }
}

async function recorderStart() {
  const mic = document.getElementById('mic-ck').checked
  const data = await api('/api/recorder/start', 'POST', { mic })
  if (!data.success) {
    alert(data.message || '启动录制失败')
    return
  }
  recTick = setInterval(recorderRefresh, 1000)
  recorderRefresh()
}

async function recorderStop() {
  await api('/api/recorder/stop', 'POST')
  recorderRefresh()
}

async function hotkeyRefresh() {
  try {
    const data = await api('/api/hotkey')
    document.getElementById('hk-chip').textContent = joinHotkey(data.hotkey.split('+'))
    setBadge('hk-badge', data.active ? '已激活' : '未激活', data.active ? 'on' : '')
  } catch {
    setBadge('hk-badge', '出错')
  }
}

function beginHotkeyEdit() {
  pendingHotkey = ''
  document.getElementById('hk-editor').style.display = 'flex'
  document.getElementById('hk-btns').style.display = 'none'
  document.getElementById('hk-in').value = ''
  document.getElementById('hk-in').focus()
}

function cancelHotkeyEdit() {
  document.getElementById('hk-editor').style.display = 'none'
  document.getElementById('hk-btns').style.display = 'flex'
}

async function saveHotkey() {
  if (!pendingHotkey) {
    alert('请先按下新的快捷键组合')
    return
  }
  const data = await api('/api/hotkey', 'POST', { hotkey: pendingHotkey })
  if (!data.success) {
    alert(data.message || '设置失败')
    return
  }
  cancelHotkeyEdit()
  hotkeyRefresh()
}

function tempColor(temp) {
  if (temp === null || temp === undefined) return '#8b6aaa'
  if (temp < 70) return '#00d68f'
  if (temp < 85) return '#ffa502'
  return '#ff4757'
}

function usageColor(percent) {
  if (percent < 60) return '#00d68f'
  if (percent < 80) return '#ffa502'
  return '#ff4757'
}

function setMeter(fillId, percent) {
  const fill = document.getElementById(fillId)
  if (!fill) return
  const clamped = Math.min(100, Math.max(0, percent || 0))
  fill.style.width = `${clamped}%`
  fill.style.background = `linear-gradient(90deg, ${usageColor(clamped)}, ${usageColor(clamped)}aa)`
  fill.style.boxShadow = `0 0 12px ${usageColor(clamped)}55`
}

function setTemp(elementId, value) {
  const element = document.getElementById(elementId)
  if (!element) return
  element.textContent = value != null ? `${value}°C` : ''
  element.style.color = tempColor(value)
}

async function monitorRefresh() {
  try {
    const data = await api('/api/monitor')
    if (!data.cpu || !data.ram) return

    const cpu = data.cpu
    setMeter('cpu-fill', cpu.percent)
    document.getElementById('cpu-pct').textContent = `${cpu.percent}%`
    document.getElementById('cpu-meta').textContent = cpu.freq_mhz
      ? `${(cpu.freq_mhz / 1000).toFixed(2)} GHz · ${cpu.cores} 线程`
      : `${cpu.cores} 线程`
    setTemp('cpu-temp', cpu.temp)

    const ram = data.ram
    setMeter('ram-fill', ram.percent)
    document.getElementById('ram-pct').textContent = `${ram.percent}%`
    document.getElementById('ram-meta').textContent = `${ram.used_gb} / ${ram.total_gb} GB`

    const gpus = data.gpu || []
    if (gpus.length > 0) {
      const gpu = gpus[0]
      document.getElementById('gpu-block').style.display = 'flex'
      document.getElementById('gpu-meta').textContent = gpu.name || '-'
      document.getElementById('gpu-pct').textContent = gpu.usage != null ? `${gpu.usage}%` : 'N/A'
      if (gpu.usage != null) setMeter('gpu-fill', gpu.usage)
      setTemp('gpu-temp', gpu.temp)
      document.getElementById('gpu-vram').textContent =
        gpu.vram_used != null && gpu.vram_total != null
          ? `显存：${gpu.vram_used} / ${gpu.vram_total} MB`
          : ''
    } else {
      document.getElementById('gpu-block').style.display = 'none'
    }

    const fans = data.fans || []
    const maxTemp = Math.max(cpu.temp ?? 0, ...gpus.map(gpu => gpu.temp ?? 0))
    const thermal = document.getElementById('mon-thermal')
    if (fans.length > 0) {
      thermal.textContent = fans.map(fan => `${fan.name}: ${fan.speed ?? '-'} RPM`).join(' · ')
    } else if (maxTemp > 0) {
      thermal.textContent = maxTemp < 70
        ? '温度正常'
        : maxTemp < 85
          ? '温度偏高，注意散热'
          : '温度过高，请检查风扇和散热'
    } else {
      thermal.textContent = '当前设备没有可读取的风扇或温度数据'
    }
    thermal.style.color = maxTemp > 85 ? '#ff4757' : maxTemp > 70 ? '#ffa502' : '#8b6aaa'

    const warn = maxTemp > 85 || cpu.percent > 90 || ram.percent > 90
    setBadge('mon-badge', warn ? '注意' : '正常', warn ? 'off' : 'ok')

    const showTip = cpu.temp == null && fans.length === 0
    document.getElementById('mon-lhm-tip').style.display = showTip ? 'block' : 'none'
  } catch {
    setBadge('mon-badge', '不可用')
  }
}

function renderLinks() {
  const grid = document.getElementById('links-grid')
  grid.innerHTML = ''
  links.forEach((link, index) => {
    const button = document.createElement('button')
    button.className = 'link-chip'
    button.innerHTML = `
      <span>${escapeHtml(link.emoji || '🔗')}</span>
      <span>${escapeHtml(link.name)}</span>
      <span class="link-del" data-index="${index}" title="删除">×</span>
    `
    button.addEventListener('click', event => {
      if (event.target.closest('.link-del')) return
      window.open(link.url, '_blank')
    })
    button.querySelector('.link-del').addEventListener('click', async event => {
      event.stopPropagation()
      links.splice(index, 1)
      await saveLinks()
    })
    grid.appendChild(button)
  })
}

async function saveLinks() {
  await api('/api/links', 'POST', { links })
  renderLinks()
}

async function initLinks() {
  links = await api('/api/links')
  renderLinks()
}

function showDownloadPhase(name) {
  for (const phase of ['confirm', 'progress', 'done', 'error']) {
    document.getElementById(`dl-phase-${phase}`).style.display = phase === name ? 'block' : 'none'
  }
}

function showDownloadModal() {
  document.getElementById('dl-modal').style.display = 'flex'
  gsap.fromTo('.modal', { scale: 0.9, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.24, ease: 'back.out(1.5)' })
}

function hideDownloadModal() {
  gsap.to('.modal', {
    scale: 0.92,
    opacity: 0,
    duration: 0.18,
    ease: 'power2.in',
    onComplete: () => {
      document.getElementById('dl-modal').style.display = 'none'
    },
  })
  if (downloadState.tick) {
    clearInterval(downloadState.tick)
    downloadState.tick = null
  }
}

async function searchDownload() {
  const appName = document.getElementById('dl-input').value.trim()
  if (!appName) {
    document.getElementById('dl-input').focus()
    return
  }

  const button = document.getElementById('btn-dl-search')
  const buttonText = document.getElementById('dl-search-txt')
  button.disabled = true
  buttonText.textContent = '搜索中...'
  setBadge('dl-badge', '查询中')
  document.getElementById('dl-result-area').innerHTML = ''

  try {
    const data = await api('/api/download/search', 'POST', { app: appName })
    if (data.error) {
      setBadge('dl-badge', '未找到')
      document.getElementById('dl-result-area').innerHTML =
        `<div class="dl-not-found">没找到 <b>${escapeHtml(appName)}</b> 的官方下载地址，建议手动搜索官网。</div>`
      return
    }

    downloadState.appName = data.app || appName
    downloadState.url = data.download_url || data.official_website || ''
    setBadge('dl-badge', '已找到', 'ok')

    document.getElementById('dl-modal-title').textContent = `软件下载 · ${downloadState.appName}`
    document.getElementById('dl-url-text').href = downloadState.url
    document.getElementById('dl-url-text').textContent = downloadState.url || '-'
    document.getElementById('dl-meta').innerHTML = data.official_website
      ? `官网：<a href="${escapeHtml(data.official_website)}" target="_blank" class="dl-link">${escapeHtml(data.official_website)}</a>`
      : '未提供官网信息'

    document.getElementById('btn-dl-direct').style.display = downloadState.url ? 'inline-flex' : 'none'
    document.getElementById('dl-result-area').innerHTML =
      `<div class="dl-found-hint">已找到 <b>${escapeHtml(downloadState.appName)}</b> 的下载入口，弹窗已打开。</div>`

    showDownloadPhase('confirm')
    showDownloadModal()
  } catch (error) {
    setBadge('dl-badge', '查询失败')
    document.getElementById('dl-result-area').innerHTML =
      `<div class="dl-not-found">查询失败：${escapeHtml(error.message)}</div>`
  } finally {
    button.disabled = false
    buttonText.textContent = '搜索'
  }
}

async function startDirectDownload() {
  const data = await api('/api/download/start', 'POST', {
    url: downloadState.url,
    app: downloadState.appName,
  })
  if (data.error) {
    alert(data.error)
    return
  }

  downloadState.id = data.id
  showDownloadPhase('progress')
  document.getElementById('dl-filename').textContent = '正在下载，请稍候...'

  downloadState.tick = setInterval(async () => {
    const status = await api(`/api/download/status/${downloadState.id}`)

    if (status.status === 'downloading') {
      const percent = status.total ? status.percent : 0
      document.getElementById('dl-fill').style.width = `${percent}%`
      document.getElementById('dl-pct').textContent = status.total ? `${percent}%` : '下载中'
      document.getElementById('dl-size').textContent = status.total
        ? `${formatBytes(status.progress)} / ${formatBytes(status.total)}`
        : `已下载 ${formatBytes(status.progress)}`
      document.getElementById('dl-filename').textContent = status.filename
    }

    if (status.status === 'done') {
      clearInterval(downloadState.tick)
      downloadState.tick = null
      downloadState.filepath = status.filepath
      document.getElementById('dl-fill').style.width = '100%'
      document.getElementById('dl-done-path').textContent = `文件位置：${status.filepath}`
      showDownloadPhase('done')
    }

    if (status.status === 'error') {
      clearInterval(downloadState.tick)
      downloadState.tick = null
      document.getElementById('dl-error-msg').textContent = `下载失败：${status.error || '未知错误'}`
      showDownloadPhase('error')
    }
  }, 800)
}

function renderArchiveTasks() {
  const list = document.getElementById('archive-list')
  if (archiveState.tasks.size === 0) {
    list.innerHTML = '<div class="archive-empty">还没有开始解压任务。</div>'
    return
  }

  const items = [...archiveState.tasks.values()]
    .map(task => {
      const variant = task.status === 'done' ? 'archive-task ok' : task.status === 'error' ? 'archive-task error' : 'archive-task'
      const action = task.status === 'done'
        ? `<button class="archive-open-btn" data-id="${task.id}">打开目录</button>`
        : ''
      const detail = task.error || task.message || ''
      return `
        <div class="${variant}">
          <div class="archive-task-head">
            <span class="archive-task-name">${escapeHtml(task.name || '压缩包')}</span>
            <span class="archive-task-status">${escapeHtml(task.status)}</span>
          </div>
          <div class="archive-task-detail">${escapeHtml(detail)}</div>
          <div class="archive-task-path">${escapeHtml(task.output_dir || '')}</div>
          ${action}
        </div>
      `
    })
    .join('')

  list.innerHTML = items
  list.querySelectorAll('.archive-open-btn').forEach(button => {
    button.addEventListener('click', () => openArchiveFolder(button.dataset.id))
  })
}

function updateArchiveControls() {
  const openButton = document.getElementById('btn-archive-open')
  openButton.disabled = !archiveState.latestDoneTaskId
}

async function loadArchiveInfo() {
  try {
    const info = await api('/api/archive/info')
    archiveState.infoLoaded = true
    if (info.available) {
      setBadge('archive-badge', '可用', 'ok')
      document.getElementById('archive-summary').textContent = `已检测到 7-Zip：${info.tool_path}`
    } else {
      setBadge('archive-badge', '缺少 7-Zip', 'off')
      document.getElementById('archive-summary').textContent = '未检测到 7-Zip，解压功能不可用。'
    }
  } catch {
    setBadge('archive-badge', '不可用', 'off')
    document.getElementById('archive-summary').textContent = '无法获取解压能力状态。'
  }
}

async function openArchiveFolder(taskId = archiveState.latestDoneTaskId) {
  if (!taskId) return
  const data = await api('/api/archive/open-folder', 'POST', { id: taskId })
  if (!data.success) alert(data.message || '无法打开目录')
}

function ensureArchivePolling() {
  if (archiveState.pollTimer) return
  archiveState.pollTimer = setInterval(async () => {
    const running = []
    for (const [taskId, task] of archiveState.tasks.entries()) {
      if (task.status !== 'queued' && task.status !== 'running') continue
      running.push(taskId)
    }

    if (running.length === 0) {
      clearInterval(archiveState.pollTimer)
      archiveState.pollTimer = null
      return
    }

    for (const taskId of running) {
      try {
        const latest = await api(`/api/archive/status/${taskId}`)
        archiveState.tasks.set(taskId, latest)
        if (latest.status === 'done') archiveState.latestDoneTaskId = latest.id
      } catch {
        // Keep previous task state if polling fails once.
      }
    }

    const hasError = [...archiveState.tasks.values()].some(task => task.status === 'error')
    const hasRunning = [...archiveState.tasks.values()].some(task => task.status === 'queued' || task.status === 'running')
    setBadge('archive-badge', hasRunning ? '解压中' : hasError ? '有失败' : '已完成', hasRunning ? '' : hasError ? 'off' : 'ok')
    renderArchiveTasks()
    updateArchiveControls()
  }, 1000)
}

async function pickAndExtractArchives() {
  try {
    const data = await api('/api/archive/pick-and-extract', 'POST', {})
    if (!data.success) {
      if (data.message && data.message !== '未选择压缩包') alert(data.message)
      return
    }

    for (const task of data.tasks || []) {
      archiveState.tasks.set(task.id, task)
    }
    if (data.tasks?.length) {
      setBadge('archive-badge', '解压中')
      renderArchiveTasks()
      ensureArchivePolling()
    }
  } catch (error) {
    alert(error.message || '启动解压失败')
  }
}

function setupContextMenu() {
  const menu = document.getElementById('app-context-menu')

  function hideMenu() {
    menu.style.display = 'none'
  }

  document.addEventListener('contextmenu', event => {
    if (event.target.closest('input, textarea')) return
    event.preventDefault()
    menu.style.display = 'flex'
    menu.style.left = `${Math.min(event.pageX, window.innerWidth - 220)}px`
    menu.style.top = `${Math.min(event.pageY, window.innerHeight - 80)}px`
  })

  document.addEventListener('click', hideMenu)
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') hideMenu()
  })
  window.addEventListener('resize', hideMenu)

  document.getElementById('ctx-open-archive').addEventListener('click', () => {
    hideMenu()
    pickAndExtractArchives()
  })
}

async function initPage() {
  document.getElementById('btn-vpn-on').onclick = () => vpnToggle(true)
  document.getElementById('btn-vpn-off').onclick = () => vpnToggle(false)
  document.getElementById('btn-clash-settings').onclick = toggleClashSettings
  document.getElementById('btn-clash-detect').onclick = detectClashExe
  document.getElementById('btn-clash-save-exe').onclick = saveClashExe

  document.getElementById('btn-rec-start').onclick = recorderStart
  document.getElementById('btn-rec-stop').onclick = recorderStop
  document.getElementById('btn-folder').onclick = () => api('/api/recorder/open-folder', 'POST')

  document.getElementById('btn-hk-edit').onclick = beginHotkeyEdit
  document.getElementById('btn-hk-cancel').onclick = cancelHotkeyEdit
  document.getElementById('btn-hk-save').onclick = saveHotkey
  document.getElementById('btn-ss-test').onclick = () => api('/api/screenshot/trigger', 'POST')
  document.getElementById('hk-in').addEventListener('keydown', event => {
    event.preventDefault()
    const parts = []
    if (event.ctrlKey) parts.push('ctrl')
    if (event.altKey) parts.push('alt')
    if (event.shiftKey) parts.push('shift')
    if (!['Control', 'Alt', 'Shift'].includes(event.key)) parts.push(event.key.toLowerCase())
    if (!parts.length) return
    pendingHotkey = parts.join('+')
    event.target.value = joinHotkey(parts)
  })

  document.getElementById('btn-link-add-toggle').onclick = () => {
    const form = document.getElementById('link-add-form')
    form.style.display = form.style.display === 'none' ? 'flex' : 'none'
  }
  document.getElementById('btn-link-form-cancel').onclick = () => {
    document.getElementById('link-add-form').style.display = 'none'
  }
  document.getElementById('btn-link-confirm').onclick = async () => {
    const emoji = document.getElementById('lf-emoji').value.trim() || '🔗'
    const name = document.getElementById('lf-name').value.trim()
    const url = document.getElementById('lf-url').value.trim()
    if (!name || !url) {
      alert('名称和链接不能为空')
      return
    }
    links.push({ emoji, name, url })
    await saveLinks()
    document.getElementById('link-add-form').style.display = 'none'
    document.getElementById('lf-emoji').value = ''
    document.getElementById('lf-name').value = ''
    document.getElementById('lf-url').value = ''
  }

  document.getElementById('btn-dl-search').onclick = searchDownload
  document.getElementById('dl-input').addEventListener('keydown', event => {
    if (event.key === 'Enter') searchDownload()
  })
  document.getElementById('btn-dl-direct').onclick = startDirectDownload
  document.getElementById('btn-dl-browser').onclick = () => {
    window.open(downloadState.url, '_blank')
    hideDownloadModal()
  }
  document.getElementById('btn-dl-install').onclick = async () => {
    const result = await api('/api/download/open', 'POST', { filepath: downloadState.filepath })
    if (!result.success) alert(result.message || '无法打开安装包')
    hideDownloadModal()
  }
  document.getElementById('btn-dl-later').onclick = hideDownloadModal
  document.getElementById('btn-dl-retry-browser').onclick = () => {
    window.open(downloadState.url, '_blank')
    hideDownloadModal()
  }
  document.getElementById('dl-modal-close').onclick = hideDownloadModal
  document.getElementById('dl-modal').addEventListener('click', event => {
    if (event.target === document.getElementById('dl-modal')) hideDownloadModal()
  })

  document.getElementById('btn-archive-pick').onclick = pickAndExtractArchives
  document.getElementById('btn-archive-open').onclick = () => openArchiveFolder()
  setupContextMenu()

  try {
    const caps = await api('/api/caps')
    if (!caps.mic) {
      const row = document.getElementById('mic-row')
      row.style.cssText = 'opacity:.35;pointer-events:none'
      row.title = '未检测到麦克风'
      document.getElementById('mic-ck').disabled = true
    }
  } catch {
    // Ignore device probe failure.
  }

  await Promise.allSettled([
    vpnRefresh(),
    recorderRefresh(),
    hotkeyRefresh(),
    initLinks(),
    monitorRefresh(),
    loadArchiveInfo(),
  ])

  setInterval(vpnRefresh, 2500)
  setInterval(() => {
    if (!recTick) recorderRefresh()
  }, 5000)
  setInterval(monitorRefresh, 2500)
}

initPage()
