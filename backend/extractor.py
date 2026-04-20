"""
Archive extraction helpers backed by 7-Zip on Windows.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from tkinter import Tk, filedialog

_NO_WINDOW = 0x08000000
_ARCHIVE_FILETYPES = [
    (
        'Archives',
        '*.7z *.zip *.rar *.001 *.z01 *.z001 *.part1.rar *.part01.rar *.r00 *.r01',
    ),
    ('All Files', '*.*'),
]


def _runtime_base_dir() -> Path:
    if getattr(sys, 'frozen', False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


class ArchiveExtractor:
    def __init__(self):
        self._tasks: dict[str, dict] = {}
        self._lock = threading.Lock()

    def info(self) -> dict:
        tool_path = self._find_7z()
        return {
            'available': bool(tool_path),
            'tool_path': tool_path,
            'supported': ['7z', 'zip', 'rar', '7z.001', 'part1.rar', 'z01'],
        }

    def pick_and_extract(self) -> dict:
        archives = self.pick_archives()
        if not archives:
            return {'success': False, 'message': '未选择压缩包', 'tasks': []}

        tasks = self.start_extract([item['path'] for item in archives])
        return {'success': True, 'message': f'已开始解压 {len(tasks)} 个压缩包', 'tasks': tasks}

    def pick_archives(self) -> list[dict]:
        root = Tk()
        root.withdraw()
        root.attributes('-topmost', True)
        try:
            selected = filedialog.askopenfilenames(
                title='选择压缩包',
                filetypes=_ARCHIVE_FILETYPES,
            )
        finally:
            root.destroy()

        seen = set()
        archives = []
        for raw_path in selected:
            normalized = self._normalize_archive_path(raw_path)
            if not normalized or not os.path.isfile(normalized):
                continue
            key = os.path.normcase(os.path.abspath(normalized))
            if key in seen:
                continue
            seen.add(key)
            archives.append(
                {
                    'path': normalized,
                    'name': os.path.basename(normalized),
                    'output_dir': self._build_output_dir(normalized),
                }
            )
        return archives

    def start_extract(self, archives: list[str]) -> list[dict]:
        tool_path = self._find_7z()
        if not tool_path:
            raise RuntimeError('未找到 7-Zip，请先安装 7-Zip')

        tasks = []
        for archive in archives:
            normalized = self._normalize_archive_path(archive)
            if not normalized or not os.path.isfile(normalized):
                continue

            task_id = uuid.uuid4().hex[:8]
            output_dir = self._build_output_dir(normalized)
            task = {
                'id': task_id,
                'archive': normalized,
                'name': os.path.basename(normalized),
                'output_dir': output_dir,
                'status': 'queued',
                'message': '等待解压',
                'error': None,
            }
            with self._lock:
                self._tasks[task_id] = task

            threading.Thread(
                target=self._extract_worker,
                args=(task_id, tool_path, normalized, output_dir),
                daemon=True,
            ).start()
            tasks.append(dict(task))

        return tasks

    def get_status(self, task_id: str) -> dict:
        with self._lock:
            task = self._tasks.get(task_id)
            return dict(task) if task else {'status': 'not_found'}

    def open_output_folder(self, task_id: str):
        with self._lock:
            task = self._tasks.get(task_id)
            if not task:
                return False, '任务不存在'
            output_dir = task['output_dir']

        if not os.path.isdir(output_dir):
            return False, '解压目录不存在'

        os.startfile(output_dir)
        return True, ''

    def _extract_worker(self, task_id: str, tool_path: str, archive: str, output_dir: str):
        self._update(task_id, status='running', message='正在解压...')
        os.makedirs(output_dir, exist_ok=True)

        process = subprocess.Popen(
            [tool_path, 'x', archive, f'-o{output_dir}', '-y', '-bso1', '-bse1', '-bsp1'],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding='utf-8',
            errors='ignore',
            creationflags=_NO_WINDOW,
        )

        last_line = '正在解压...'
        try:
            if process.stdout:
                for line in process.stdout:
                    text = line.strip()
                    if not text:
                        continue
                    if text.startswith('Extracting') or text.startswith('Testing'):
                        last_line = text
                        self._update(task_id, message=text)
            return_code = process.wait()
        except Exception as exc:
            process.kill()
            self._update(task_id, status='error', error=str(exc), message='解压失败')
            return

        if return_code == 0:
            self._update(task_id, status='done', message=last_line or '解压完成', error=None)
        else:
            self._update(
                task_id,
                status='error',
                message='解压失败',
                error=last_line or f'7-Zip 返回错误代码 {return_code}',
            )

    def _update(self, task_id: str, **changes):
        with self._lock:
            task = self._tasks.get(task_id)
            if not task:
                return
            task.update(changes)

    def _find_7z(self) -> str:
        runtime_base = _runtime_base_dir()
        candidates = [
            runtime_base / 'tools' / '7zip' / '7z.exe',
            runtime_base / '7zip' / '7z.exe',
            shutil.which('7z'),
            shutil.which('7za'),
            r'C:\Program Files\7-Zip\7z.exe',
            r'C:\Program Files (x86)\7-Zip\7z.exe',
        ]
        for candidate in candidates:
            if candidate and os.path.isfile(candidate):
                return str(candidate)
        return ''

    def _normalize_archive_path(self, archive_path: str) -> str:
        path = Path(archive_path)
        if not path.exists():
            return ''

        name = path.name
        lower_name = name.lower()

        part_rar = re.search(r'^(?P<base>.+)\.part(?P<num>\d+)\.rar$', lower_name)
        if part_rar:
            width = len(part_rar.group('num'))
            first_name = f'{part_rar.group("base")}.part{"1".zfill(width)}.rar'
            return str(path.with_name(first_name))

        old_rar = re.search(r'^(?P<base>.+)\.r\d+$', lower_name)
        if old_rar:
            rar_path = path.with_name(f'{old_rar.group("base")}.rar')
            if rar_path.exists():
                return str(rar_path)

        multi_ext = re.search(r'^(?P<base>.+)\.(?P<kind>7z|zip)\.(?P<num>\d+)$', lower_name)
        if multi_ext:
            width = len(multi_ext.group('num'))
            first_name = f'{multi_ext.group("base")}.{multi_ext.group("kind")}.{"1".zfill(width)}'
            return str(path.with_name(first_name))

        z_split = re.search(r'^(?P<base>.+)\.z\d+$', lower_name)
        if z_split:
            zip_path = path.with_name(f'{z_split.group("base")}.zip')
            if zip_path.exists():
                return str(zip_path)

        generic = re.search(r'^(?P<base>.+)\.(?P<num>\d{3})$', lower_name)
        if generic and generic.group('num') != '001':
            first_name = f'{generic.group("base")}.001'
            first_path = path.with_name(first_name)
            if first_path.exists():
                return str(first_path)

        return str(path)

    def _build_output_dir(self, archive_path: str) -> str:
        archive = Path(archive_path)
        folder_name = self._archive_stem(archive.name)
        candidate = archive.parent / folder_name
        suffix = 1
        while candidate.exists():
            if not candidate.is_dir() or any(candidate.iterdir()):
                candidate = archive.parent / f'{folder_name} ({suffix})'
                suffix += 1
                continue
            break
        return str(candidate)

    def _archive_stem(self, filename: str) -> str:
        lower_name = filename.lower()

        patterns = [
            r'^(?P<base>.+)\.part\d+\.rar$',
            r'^(?P<base>.+)\.(?:7z|zip)\.\d+$',
            r'^(?P<base>.+)\.z\d+$',
            r'^(?P<base>.+)\.r\d+$',
            r'^(?P<base>.+)\.(?:7z|zip|rar)$',
        ]

        for pattern in patterns:
            match = re.match(pattern, lower_name)
            if match:
                length = len(match.group('base'))
                return filename[:length]

        return Path(filename).stem
