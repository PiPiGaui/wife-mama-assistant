"""
控制 Windows 系统代理（开/关），通过修改注册表实现。
Clash Verge 运行时会监听代理端口，我们只需要切换系统代理的开关即可。
"""

import os
import subprocess
import time
import winreg
import ctypes
import psutil

_REG_PATH = r'Software\Microsoft\Windows\CurrentVersion\Internet Settings'
_INTERNET_OPTION_SETTINGS_CHANGED = 39
_INTERNET_OPTION_REFRESH = 37


def _notify_proxy_change():
    """通知 Windows 代理设置已更改（让浏览器等软件立即生效）"""
    try:
        wininet = ctypes.windll.wininet
        wininet.InternetSetOptionW(None, _INTERNET_OPTION_SETTINGS_CHANGED, None, 0)
        wininet.InternetSetOptionW(None, _INTERNET_OPTION_REFRESH, None, 0)
    except Exception:
        pass


# ── Clash Verge 进程管理 ──────────────────────────────────────

def is_clash_running() -> bool:
    for proc in psutil.process_iter(['name']):
        try:
            if 'clash' in proc.info['name'].lower():
                return True
        except Exception:
            pass
    return False


def find_clash_exe() -> str:
    """自动探测 Clash Verge 常见安装路径"""
    localappdata = os.environ.get('LOCALAPPDATA', '')
    programfiles = os.environ.get('PROGRAMFILES', '')
    candidates = [
        os.path.join(localappdata, 'Programs', 'clash-verge-rev', 'Clash Verge.exe'),
        os.path.join(localappdata, 'Programs', 'clash-verge',     'Clash Verge.exe'),
        os.path.join(localappdata, 'Programs', 'ClashVerge',      'Clash Verge.exe'),
        os.path.join(programfiles, 'Clash Verge', 'Clash Verge.exe'),
        os.path.join(programfiles, 'clash-verge-rev', 'Clash Verge.exe'),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return ''


def launch_clash(exe_path: str) -> bool:
    """启动 Clash Verge，最多等待 8 秒直到进程出现，返回是否成功。"""
    if not exe_path or not os.path.isfile(exe_path):
        return False
    subprocess.Popen([exe_path], shell=False)
    for _ in range(16):          # 最多等 8 秒
        time.sleep(0.5)
        if is_clash_running():
            time.sleep(1.5)      # 再等一点让 Clash 完成监听端口
            return True
    return False


class ClashController:
    def __init__(self):
        self.proxy_server = self._detect_proxy_server()

    def _detect_proxy_server(self) -> str:
        """
        1. 先读注册表里已有的 ProxyServer（Clash Verge 之前设置过的）
        2. 没有则默认 127.0.0.1:7890（Clash 默认混合代理端口）
        """
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_PATH)
            val, _ = winreg.QueryValueEx(key, 'ProxyServer')
            winreg.CloseKey(key)
            if val and ':' in val:
                return val
        except Exception:
            pass
        return '127.0.0.1:7890'

    def is_enabled(self) -> bool:
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_PATH)
            val, _ = winreg.QueryValueEx(key, 'ProxyEnable')
            winreg.CloseKey(key)
            return bool(val)
        except Exception:
            return False

    def enable(self) -> bool:
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, _REG_PATH, 0, winreg.KEY_SET_VALUE
            )
            winreg.SetValueEx(key, 'ProxyEnable', 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(key, 'ProxyServer', 0, winreg.REG_SZ, self.proxy_server)
            # 同时关闭"绕过本地地址"以外的例外（可选）
            winreg.CloseKey(key)
            _notify_proxy_change()
            return True
        except Exception as e:
            print(f'[Clash] enable failed: {e}')
            return False

    def disable(self) -> bool:
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, _REG_PATH, 0, winreg.KEY_SET_VALUE
            )
            winreg.SetValueEx(key, 'ProxyEnable', 0, winreg.REG_DWORD, 0)
            winreg.CloseKey(key)
            _notify_proxy_change()
            return True
        except Exception as e:
            print(f'[Clash] disable failed: {e}')
            return False
