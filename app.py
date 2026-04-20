import ctypes
import os
import sys
import threading
import time
import webbrowser

from flask import Flask, jsonify, request, send_from_directory
from PIL import Image, ImageDraw
import pystray
from pystray import MenuItem as item

from backend.clash import ClashController, find_clash_exe, is_clash_running, launch_clash
import backend.config_manager as cfg
from backend.downloader import ai_search, get_status, open_file, start_download
from backend.extractor import ArchiveExtractor
from backend.floating_widget import FloatingWidget
from backend.hotkey_manager import HotkeyManager
from backend.monitor import SystemMonitor
from backend.recorder import ScreenRecorder
from backend.screenshot import ScreenshotTool

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

if getattr(sys, 'frozen', False):
    BASE_DIR = sys._MEIPASS
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

sys.path.insert(0, BASE_DIR)

PORT = 17777
DIST_DIR = os.path.join(BASE_DIR, 'dist')
LEGACY_FRONTEND_DIR = os.path.join(BASE_DIR, 'frontend')
SERVE_DIR = DIST_DIR if (os.path.isdir(DIST_DIR) and os.listdir(DIST_DIR)) else LEGACY_FRONTEND_DIR

flask_app = Flask(__name__)
clash = ClashController()
recorder = ScreenRecorder()
screenshot = ScreenshotTool()
hotkey_mgr = HotkeyManager(screenshot)
monitor = SystemMonitor()
extractor = ArchiveExtractor()
floating_widget = None
_tray_icon = None


def _ui_url(anchor: str = '') -> str:
    base = f'http://127.0.0.1:{PORT}'
    return f'{base}#{anchor}' if anchor else base


def open_ui(anchor: str = ''):
    webbrowser.open(_ui_url(anchor))


@flask_app.route('/')
def index():
    return send_from_directory(SERVE_DIR, 'index.html')


@flask_app.route('/<path:filename>')
def static_files(filename):
    return send_from_directory(SERVE_DIR, filename)


@flask_app.route('/api/caps')
def capabilities():
    caps = {'mic': False}
    try:
        import sounddevice as sd

        caps['mic'] = len(sd.query_devices()) > 0
    except Exception:
        pass
    return jsonify(caps)


@flask_app.route('/api/clash/status')
def clash_status():
    return jsonify(
        {
            'enabled': clash.is_enabled(),
            'proxy': clash.proxy_server,
            'running': is_clash_running(),
        }
    )


@flask_app.route('/api/clash/toggle', methods=['POST'])
def clash_toggle():
    data = request.json or {}
    enable = data.get('enable', True)

    if enable and not is_clash_running():
        exe_path = cfg.load().get('clash_exe', '')
        if exe_path:
            if not launch_clash(exe_path):
                return jsonify(
                    {
                        'success': False,
                        'enabled': False,
                        'message': 'Clash Verge 启动超时，请手动打开后再试',
                    }
                )
        else:
            return jsonify(
                {
                    'success': False,
                    'enabled': False,
                    'message': '未找到 Clash Verge 路径，请先配置可执行文件路径',
                    'need_config': True,
                }
            )

    success = clash.enable() if enable else clash.disable()
    return jsonify({'success': success, 'enabled': clash.is_enabled()})


@flask_app.route('/api/clash/detect-exe')
def clash_detect_exe():
    path = find_clash_exe()
    if path:
        data = cfg.load()
        data['clash_exe'] = path
        cfg.save(data)
    return jsonify({'path': path})


@flask_app.route('/api/clash/exe', methods=['GET', 'POST'])
def clash_exe():
    data = cfg.load()
    if request.method == 'POST':
        payload = request.json or {}
        data['clash_exe'] = payload.get('path', '').strip()
        cfg.save(data)
    return jsonify({'path': data.get('clash_exe', '')})


@flask_app.route('/api/recorder/status')
def recorder_status():
    return jsonify(recorder.get_status())


@flask_app.route('/api/recorder/start', methods=['POST'])
def recorder_start():
    data = request.json or {}
    success, message = recorder.start(with_mic=data.get('mic', False))
    return jsonify({'success': success, 'message': message})


@flask_app.route('/api/recorder/stop', methods=['POST'])
def recorder_stop():
    filepath = recorder.stop()
    return jsonify({'success': True, 'file': filepath})


@flask_app.route('/api/recorder/open-folder', methods=['POST'])
def recorder_open_folder():
    os.startfile(recorder.output_dir)
    return jsonify({'success': True})


@flask_app.route('/api/hotkey', methods=['GET'])
def get_hotkey():
    return jsonify({
        'hotkey': hotkey_mgr.get_hotkey(),
        'active': hotkey_mgr.is_active(),
        'error': hotkey_mgr.get_error(),
    })


@flask_app.route('/api/hotkey', methods=['POST'])
def set_hotkey():
    data = request.json or {}
    hotkey = data.get('hotkey', '').strip()
    if not hotkey:
        return jsonify({'success': False, 'message': '快捷键不能为空'})
    success, message = hotkey_mgr.set_hotkey(hotkey)
    return jsonify({'success': success, 'message': message, 'hotkey': hotkey_mgr.get_hotkey()})


@flask_app.route('/api/screenshot/trigger', methods=['POST'])
def trigger_screenshot():
    threading.Thread(target=screenshot.start_selection, daemon=True).start()
    return jsonify({'success': True})


@flask_app.route('/api/monitor')
def monitor_stats():
    return jsonify(monitor.get())


@flask_app.route('/api/links', methods=['GET'])
def get_links():
    return jsonify(cfg.load().get('links', []))


@flask_app.route('/api/links', methods=['POST'])
def save_links():
    data = request.json or {}
    config = cfg.load()
    config['links'] = data.get('links', [])
    cfg.save(config)
    return jsonify({'success': True})


@flask_app.route('/api/ai-config', methods=['GET', 'POST'])
def ai_config():
    data = cfg.load()
    if request.method == 'POST':
        payload = request.json or {}
        data['ai'] = {
            'key': payload.get('key', '').strip(),
            'url': payload.get('url', '').strip(),
            'model': payload.get('model', '').strip(),
        }
        cfg.save(data)
    ai = data.get('ai', {})
    return jsonify({
        'key': ai.get('key', ''),
        'url': ai.get('url', ''),
        'model': ai.get('model', ''),
        'configured': bool(ai.get('key', '').strip()),
    })


@flask_app.route('/api/download/search', methods=['POST'])
def download_search():
    data = request.json or {}
    app_name = data.get('app', '').strip()
    if not app_name:
        return jsonify({'error': '请输入软件名称'})
    try:
        return jsonify(ai_search(app_name))
    except Exception as exc:
        return jsonify({'error': str(exc)})


@flask_app.route('/api/download/start', methods=['POST'])
def download_start():
    data = request.json or {}
    url = data.get('url', '').strip()
    app_name = data.get('app', '').strip()
    if not url:
        return jsonify({'error': '缺少下载地址'})
    return jsonify({'id': start_download(url, app_name)})


@flask_app.route('/api/download/status/<dl_id>')
def download_status_route(dl_id):
    return jsonify(get_status(dl_id))


@flask_app.route('/api/download/open', methods=['POST'])
def download_open():
    data = request.json or {}
    filepath = data.get('filepath', '')
    ok = open_file(filepath)
    return jsonify({'success': ok, 'message': '' if ok else '文件不存在或路径异常'})


@flask_app.route('/api/archive/info')
def archive_info():
    return jsonify(extractor.info())


@flask_app.route('/api/archive/pick-and-extract', methods=['POST'])
def archive_pick_and_extract():
    try:
        return jsonify(extractor.pick_and_extract())
    except Exception as exc:
        return jsonify({'success': False, 'message': str(exc), 'tasks': []})


@flask_app.route('/api/archive/status/<task_id>')
def archive_status(task_id):
    return jsonify(extractor.get_status(task_id))


@flask_app.route('/api/archive/open-folder', methods=['POST'])
def archive_open_folder():
    data = request.json or {}
    success, message = extractor.open_output_folder(data.get('id', '').strip())
    return jsonify({'success': success, 'message': message})


def _make_icon():
    size = 64
    image = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse([0, 0, size - 1, size - 1], fill='#c44dff')
    draw.ellipse([5, 5, size - 6, size - 6], fill='#9b2de8')
    draw.line([(13, 18), (21, 46), (32, 28), (43, 46), (51, 18)], fill='white', width=5)
    return image


def _open_ui_from_tray(_=None):
    open_ui()


def _show_widget(_=None):
    if floating_widget:
        floating_widget.show()


def _hide_widget(_=None):
    if floating_widget:
        floating_widget.hide()


def _quit(icon, _=None):
    recorder.stop()
    hotkey_mgr.stop()
    if floating_widget:
        floating_widget.stop()
    icon.stop()
    os._exit(0)


def run_tray():
    global _tray_icon
    menu = pystray.Menu(
        item('打开界面', _open_ui_from_tray, default=True),
        item('显示悬浮窗', _show_widget),
        item('隐藏悬浮窗', _hide_widget),
        pystray.Menu.SEPARATOR,
        item('退出', _quit),
    )
    _tray_icon = pystray.Icon('老婆助手', _make_icon(), '老婆助手', menu)
    _tray_icon.run()


def main():
    global floating_widget

    server_thread = threading.Thread(
        target=lambda: flask_app.run(host='127.0.0.1', port=PORT, debug=False, use_reloader=False),
        daemon=True,
    )
    server_thread.start()
    time.sleep(0.8)

    hotkey_mgr.start()

    floating_widget = FloatingWidget(
        monitor=monitor,
        clash=clash,
        extractor=extractor,
        open_ui_callback=open_ui,
    )
    floating_widget.start()

    open_ui()
    run_tray()


if __name__ == '__main__':
    main()
