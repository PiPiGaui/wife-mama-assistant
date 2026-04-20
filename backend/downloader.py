"""
Software download lookup and background download worker.
"""

from __future__ import annotations

import json
import os
import re
import threading
import uuid

import requests

from . import config_manager as cfg

_SYSTEM = '你是一个帮助用户找软件官方下载地址的助手，只返回 JSON。'
_USER_TEMPLATE = """{app} 的官方下载地址是什么？只返回 JSON。
如果不确定，返回：
{{"error":"no idea"}}

如果知道，返回：
{{
  "app": "微信",
  "official_website": "https://weixin.qq.com/",
  "download_url": "https://weixin.qq.com/cgi-bin/readtemplate?lang=zh_CN&t=win_weixin"
}}"""

DOWNLOAD_DIR = os.path.join(os.path.expanduser('~'), 'Downloads', '老婆助手下载')
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

_BAD_CONTENT_TYPES = ('text/html', 'text/plain', 'application/xhtml', 'text/xml')
_tasks: dict[str, dict] = {}


def ai_search(app_name: str) -> dict:
    ai_conf = cfg.load().get('ai', {})
    key = ai_conf.get('key', '').strip()
    url = ai_conf.get('url', '').strip()
    model = ai_conf.get('model', '').strip()

    if not key:
        return {'error': '未配置 AI Key，请在设置页面填写'}
    if not url:
        return {'error': '未配置 AI 接口地址，请在设置页面填写'}

    payload = {
        'model': model or 'gpt-4o-mini',
        'messages': [
            {'role': 'system', 'content': _SYSTEM},
            {'role': 'user', 'content': _USER_TEMPLATE.format(app=app_name)},
        ],
        'max_tokens': 512,
        'temperature': 0.2,
    }
    headers = {
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {key}',
    }

    response = requests.post(url, json=payload, headers=headers, timeout=30)
    response.raise_for_status()
    content = response.json()['choices'][0]['message']['content']

    match = re.search(r'\{[\s\S]*\}', content)
    if not match:
        return {'error': 'parse_failed'}

    result = json.loads(match.group())
    result['direct'] = bool(result.get('download_url'))
    return result


def start_download(url: str, app_name: str = '') -> str:
    task_id = uuid.uuid4().hex[:8]
    filename = _guess_filename(url, app_name)
    filepath = os.path.join(DOWNLOAD_DIR, filename)

    _tasks[task_id] = {
        'status': 'downloading',
        'progress': 0,
        'total': 0,
        'percent': 0,
        'filename': filename,
        'filepath': filepath,
        'error': None,
    }

    threading.Thread(target=_download_worker, args=(task_id, url, filepath), daemon=True).start()
    return task_id


def get_status(task_id: str) -> dict:
    return _tasks.get(task_id, {'status': 'not_found'})


def open_file(filepath: str) -> bool:
    real_path = os.path.realpath(filepath)
    base_dir = os.path.realpath(DOWNLOAD_DIR)
    if not real_path.startswith(base_dir):
        return False
    if not os.path.isfile(real_path):
        return False
    os.startfile(real_path)
    return True


def _guess_filename(url: str, app_name: str) -> str:
    path = url.split('?')[0]
    name = path.rstrip('/').split('/')[-1]
    if name and '.' in name:
        return name
    if app_name:
        return f'{app_name}_安装程序.exe'
    return f'安装程序_{uuid.uuid4().hex[:6]}.exe'


def _download_worker(task_id: str, url: str, filepath: str):
    try:
        headers = {
            'User-Agent': (
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                'AppleWebKit/537.36 (KHTML, like Gecko) '
                'Chrome/124.0 Safari/537.36'
            )
        }
        with requests.get(url, stream=True, headers=headers, timeout=60, allow_redirects=True) as response:
            response.raise_for_status()

            content_type = response.headers.get('content-type', '').lower()
            if any(item in content_type for item in _BAD_CONTENT_TYPES):
                _tasks[task_id]['status'] = 'error'
                _tasks[task_id]['error'] = (
                    f'获取到的是网页内容（{content_type}），不是安装包。\n'
                    '请改用“浏览器打开”，在官网手动下载。'
                )
                return

            disposition = response.headers.get('content-disposition', '')
            if 'filename=' in disposition:
                match = re.search(r'filename[^;=\n]*=(["\']?)([^"\'\n;]+)\1', disposition)
                if match:
                    filename = match.group(2).strip()
                    filepath = os.path.join(DOWNLOAD_DIR, filename)
                    _tasks[task_id]['filename'] = filename
                    _tasks[task_id]['filepath'] = filepath

            total = int(response.headers.get('content-length', 0))
            _tasks[task_id]['total'] = total

            downloaded = 0
            with open(filepath, 'wb') as file_obj:
                for chunk in response.iter_content(chunk_size=65536):
                    if not chunk:
                        continue
                    file_obj.write(chunk)
                    downloaded += len(chunk)
                    _tasks[task_id]['progress'] = downloaded
                    _tasks[task_id]['percent'] = int(downloaded / total * 100) if total else 0

        _tasks[task_id]['status'] = 'done'
        _tasks[task_id]['percent'] = 100
    except Exception as exc:
        _tasks[task_id]['status'] = 'error'
        _tasks[task_id]['error'] = str(exc)
