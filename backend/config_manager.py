"""
Persistent app configuration stored in app_config.json.
"""

from __future__ import annotations

import copy
import json
import os

_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'app_config.json')

_DEFAULTS = {
    'clash_exe': '',
    'ai': {
        'key': '',
        'url': 'https://api.openai.com/v1/chat/completions',
        'model': 'gpt-4o-mini',
    },
    'links': [
        {'name': 'X', 'url': 'https://x.com', 'emoji': '🐦'},
        {'name': 'YouTube', 'url': 'https://www.youtube.com', 'emoji': '▶️'},
        {'name': 'Google', 'url': 'https://www.google.com', 'emoji': '🔍'},
        {'name': 'GitHub', 'url': 'https://github.com', 'emoji': '🐙'},
        {'name': 'Netflix', 'url': 'https://www.netflix.com', 'emoji': '🎬'},
        {'name': 'Instagram', 'url': 'https://www.instagram.com', 'emoji': '📷'},
        {'name': 'Reddit', 'url': 'https://www.reddit.com', 'emoji': '👽'},
        {'name': 'Twitch', 'url': 'https://www.twitch.tv', 'emoji': '🎮'},
    ],
    'floating_widget': {
        'x': 60,
        'y': 160,
        'pinned': True,
        'locked': False,
        'visible': True,
        'theme_name': 'ocean',
        'alpha': 1.0,
        'bg_color': '#0b1220',
        'panel_color': '#152033',
        'accent_color': '#39a0ff',
        'text_color': '#f5f7ff',
        'subtext_color': '#9fb2d9',
        'border_color': '#27406a',
    },
}


def _merge_defaults(data: dict, defaults: dict) -> dict:
    merged = copy.deepcopy(defaults)
    for key, value in data.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge_defaults(value, merged[key])
        else:
            merged[key] = value
    return merged


def load() -> dict:
    try:
        with open(_FILE, 'r', encoding='utf-8') as file_obj:
            data = json.load(file_obj)
        return _merge_defaults(data, _DEFAULTS)
    except Exception:
        return copy.deepcopy(_DEFAULTS)


def save(data: dict):
    with open(_FILE, 'w', encoding='utf-8') as file_obj:
        json.dump(data, file_obj, ensure_ascii=False, indent=2)
