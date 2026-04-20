"""
全局热键管理（基于 keyboard 库的低级键盘钩子）
注意：keyboard 库在部分 Windows 系统上需要管理员权限才能注册全局热键。
"""

import json
import os
import threading
from typing import Tuple

CONFIG_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'hotkey_config.json')
DEFAULT_HOTKEY = 'ctrl+shift+a'

_ERR_ADMIN = (
    '热键注册失败，请尝试以管理员身份运行程序。'
    '也可直接点击界面截图按钮使用截图功能。'
)


class HotkeyManager:
    def __init__(self, screenshot_tool):
        self._screenshot = screenshot_tool
        self._hotkey = self._load()
        self._active = False
        self._error = ''
        self._kb = None

    # ── 持久化 ──────────────────────────────────────────────

    def _load(self) -> str:
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                return json.load(f).get('hotkey', DEFAULT_HOTKEY)
        except Exception:
            return DEFAULT_HOTKEY

    def _save(self):
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump({'hotkey': self._hotkey}, f, ensure_ascii=False)

    # ── 公共接口 ─────────────────────────────────────────────

    def get_hotkey(self) -> str:
        return self._hotkey

    def is_active(self) -> bool:
        return self._active

    def get_error(self) -> str:
        return self._error

    def start(self):
        self._error = ''
        try:
            import keyboard as kb
            self._kb = kb
            kb.add_hotkey(self._hotkey, self._on_hotkey)
            self._active = True
            print(f'[Hotkey] registered: {self._hotkey}')
        except Exception as e:
            self._active = False
            err_str = str(e).lower()
            if 'access' in err_str or 'permission' in err_str or 'admin' in err_str:
                self._error = _ERR_ADMIN
            else:
                self._error = f'热键注册失败：{e}。截图功能仍可通过界面按钮使用。'
            print(f'[Hotkey] start failed: {e}')

    def stop(self):
        try:
            if self._kb and self._hotkey:
                self._kb.remove_hotkey(self._hotkey)
        except Exception:
            pass
        self._active = False

    def set_hotkey(self, hotkey: str) -> Tuple[bool, str]:
        self.stop()
        old = self._hotkey
        self._hotkey = hotkey
        self._error = ''
        try:
            import keyboard as kb
            self._kb = kb
            kb.add_hotkey(hotkey, self._on_hotkey)
            self._active = True
            self._save()
            return True, f'快捷键已设置为 {hotkey}'
        except Exception as e:
            self._hotkey = old
            err_str = str(e).lower()
            if 'access' in err_str or 'permission' in err_str or 'admin' in err_str:
                msg = _ERR_ADMIN
            else:
                msg = f'设置失败：{e}'
            self._error = msg
            self.start()
            return False, msg

    def _on_hotkey(self):
        threading.Thread(target=self._screenshot.start_selection, daemon=True).start()
