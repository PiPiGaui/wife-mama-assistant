"""
Transparent desktop floating widget with quick actions and a performance chart.
"""

from __future__ import annotations

from collections import deque
import threading
import tkinter as tk
from tkinter import colorchooser, messagebox

import backend.config_manager as cfg
from backend.clash import is_clash_running, launch_clash


THEME_PRESETS = {
    'ocean': {
        'label': '深海蓝',
        'bg_color': '#0b1220',
        'panel_color': '#152033',
        'accent_color': '#39a0ff',
        'text_color': '#f5f7ff',
        'subtext_color': '#9fb2d9',
        'border_color': '#27406a',
        'alpha': 1.0,
    },
    'sunset': {
        'label': '日落橙',
        'bg_color': '#22120f',
        'panel_color': '#34201c',
        'accent_color': '#ff8a3d',
        'text_color': '#fff6ef',
        'subtext_color': '#f0baa1',
        'border_color': '#6c3d2f',
        'alpha': 1.0,
    },
    'mint': {
        'label': '薄荷绿',
        'bg_color': '#081915',
        'panel_color': '#102723',
        'accent_color': '#3fd8a4',
        'text_color': '#f2fff9',
        'subtext_color': '#9dd7c6',
        'border_color': '#255f52',
        'alpha': 1.0,
    },
    'rose': {
        'label': '玫瑰红',
        'bg_color': '#1d0b12',
        'panel_color': '#31131f',
        'accent_color': '#ff5d8f',
        'text_color': '#fff2f6',
        'subtext_color': '#efabc0',
        'border_color': '#6a2940',
        'alpha': 1.0,
    },
    'violet': {
        'label': '午夜紫',
        'bg_color': '#12091f',
        'panel_color': '#1e1233',
        'accent_color': '#a568ff',
        'text_color': '#f8f4ff',
        'subtext_color': '#c3b0ea',
        'border_color': '#49306f',
        'alpha': 1.0,
    },
}


class FloatingWidget:
    WINDOW_WIDTH = 360
    WINDOW_HEIGHT = 250
    TRANSPARENT_COLOR = '#010101'

    def __init__(self, monitor, clash, extractor, open_ui_callback):
        self._monitor = monitor
        self._clash = clash
        self._extractor = extractor
        self._open_ui = open_ui_callback

        config = cfg.load().get('floating_widget', {})
        self._x = int(config.get('x', 60))
        self._y = int(config.get('y', 160))
        self._pinned = bool(config.get('pinned', True))
        self._locked = bool(config.get('locked', False))
        self._visible = bool(config.get('visible', True))

        self._theme_name = str(config.get('theme_name', 'ocean') or 'ocean')
        self._alpha = self._normalize_alpha(config.get('alpha', 1.0))
        self._bg_color = self._normalize_hex(config.get('bg_color'), '#0b1220')
        self._panel_color = self._normalize_hex(config.get('panel_color'), '#152033')
        self._accent_color = self._normalize_hex(config.get('accent_color'), '#39a0ff')
        self._text_color = self._normalize_hex(config.get('text_color'), '#f5f7ff')
        self._subtext_color = self._normalize_hex(config.get('subtext_color'), '#9fb2d9')
        self._border_color = self._normalize_hex(config.get('border_color'), '#27406a')

        self._root = None
        self._canvas = None
        self._thread = None
        self._widget_ready = threading.Event()
        self._transparent_supported = False

        self._drag_origin = None
        self._pressed_region = None
        self._regions = []
        self._theme_anchor = (0, 0, 0, 0)

        self._cpu_history = deque([0.0] * 36, maxlen=36)
        self._ram_history = deque([0.0] * 36, maxlen=36)
        self._cpu = 0.0
        self._ram = 0.0
        self._cpu_temp = None

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._widget_ready.wait(timeout=3)

    def stop(self):
        if self._root:
            try:
                self._root.after(0, self._root.destroy)
            except Exception:
                pass

    def show(self):
        self._visible = True
        self._save_config()
        self._invoke(self._show_now)

    def hide(self):
        self._visible = False
        self._save_config()
        self._invoke(self._hide_now)

    def toggle_visible(self):
        if self._visible:
            self.hide()
        else:
            self.show()

    def is_visible(self) -> bool:
        return self._visible

    def _invoke(self, fn):
        if self._root:
            try:
                self._root.after(0, fn)
            except Exception:
                pass

    def _run(self):
        self._root = tk.Tk()
        self._root.overrideredirect(True)
        self._root.attributes('-topmost', self._pinned)
        self._setup_window()
        self._clamp_position()
        self._root.geometry(f'{self.WINDOW_WIDTH}x{self.WINDOW_HEIGHT}+{self._x}+{self._y}')

        self._canvas = tk.Canvas(
            self._root,
            width=self.WINDOW_WIDTH,
            height=self.WINDOW_HEIGHT,
            bg=self.TRANSPARENT_COLOR if self._transparent_supported else self._bg_color,
            highlightthickness=0,
            bd=0,
        )
        self._canvas.pack(fill='both', expand=True)
        self._canvas.bind('<ButtonPress-1>', self._on_left_down)
        self._canvas.bind('<B1-Motion>', self._on_drag)
        self._canvas.bind('<ButtonRelease-1>', self._on_left_up)
        self._canvas.bind('<Button-3>', self._show_theme_menu)
        self._canvas.bind('<Motion>', self._on_motion)

        self._redraw()

        if self._visible:
            self._show_now()
        else:
            self._hide_now()

        self._widget_ready.set()
        self._tick()
        self._root.mainloop()

    def _setup_window(self):
        self._root.configure(bg=self.TRANSPARENT_COLOR)
        try:
            self._root.wm_attributes('-transparentcolor', self.TRANSPARENT_COLOR)
            self._transparent_supported = True
        except Exception:
            self._transparent_supported = False
            self._root.configure(bg=self._bg_color)

        try:
            self._root.attributes('-alpha', self._alpha)
        except Exception:
            pass

    def _tick(self):
        if not self._root:
            return

        data = self._monitor.get()
        self._cpu = float((data.get('cpu') or {}).get('percent') or 0)
        self._ram = float((data.get('ram') or {}).get('percent') or 0)
        self._cpu_temp = (data.get('cpu') or {}).get('temp')

        self._cpu_history.append(self._cpu)
        self._ram_history.append(self._ram)
        self._redraw()

        self._root.after(1000, self._tick)

    def _redraw(self):
        if not self._canvas:
            return

        canvas = self._canvas
        canvas.delete('all')
        self._regions = []

        if not self._transparent_supported:
            self._draw_panel(8, 8, self.WINDOW_WIDTH - 8, self.WINDOW_HEIGHT - 8)

        self._draw_header()
        self._draw_stats()
        self._draw_chart()
        self._draw_quick_actions()

    def _draw_header(self):
        title_y = 18
        self._draw_text(18, title_y, '老婆助手', fill=self._text_color, font=('Microsoft YaHei UI', 13, 'bold'))

        right = self.WINDOW_WIDTH - 18
        lock_width = 74
        pin_width = 64
        theme_width = 52
        chip_gap = 8

        lock_box = (right - lock_width, 14, right, 40)
        right = lock_box[0] - chip_gap
        pin_box = (right - pin_width, 14, right, 40)
        right = pin_box[0] - chip_gap
        theme_box = (right - theme_width, 14, right, 40)

        self._theme_anchor = theme_box
        self._draw_chip(theme_box, '主题', self._show_theme_menu, accent=self._accent_color)
        self._draw_chip(pin_box, '置顶开' if self._pinned else '置顶关', self._toggle_pin)
        self._draw_chip(lock_box, '已锁定' if self._locked else '可拖动', self._toggle_lock)

    def _draw_stats(self):
        time_text = self._current_time()
        temp_value = '--' if self._cpu_temp is None else str(self._cpu_temp)
        temp_color = self._mix_colors(self._accent_color, '#6dffc8', 0.35)

        self._draw_text(18, 56, time_text, fill=self._text_color, font=('Consolas', 24, 'bold'))
        self._draw_text(
            self.WINDOW_WIDTH - 18,
            60,
            f'{temp_value}°C',
            fill=temp_color,
            font=('Consolas', 11, 'bold'),
            anchor='ne',
        )
        self._draw_text(
            18,
            92,
            f'CPU {self._cpu:>4.1f}%   RAM {self._ram:>4.1f}%',
            fill=self._subtext_color,
            font=('Consolas', 11),
        )
        self._draw_text(
            18,
            180,
            f'CPU {self._cpu:.1f}%',
            fill=self._mix_colors(self._accent_color, '#5dffcf', 0.35),
            font=('Consolas', 10, 'bold'),
        )
        self._draw_text(
            self.WINDOW_WIDTH - 18,
            180,
            f'RAM {self._ram:.1f}%',
            fill=self._mix_colors(self._accent_color, '#ffffff', 0.25),
            font=('Consolas', 10, 'bold'),
            anchor='ne',
        )

    def _draw_chart(self):
        left = 18
        top = 108
        right = self.WINDOW_WIDTH - 18
        bottom = 168
        width = right - left
        height = bottom - top
        grid_color = self._mix_colors(self._accent_color, self._bg_color, 0.55)
        cpu_color = self._mix_colors(self._accent_color, '#5dffcf', 0.35)
        ram_color = self._mix_colors(self._accent_color, '#ffffff', 0.25)

        for ratio in (0.25, 0.5, 0.75):
            y = top + (height * ratio)
            self._canvas.create_line(left, y, right, y, fill=grid_color, width=1)

        self._canvas.create_line(left, bottom, right, bottom, fill=self._border_color, width=2)

        self._draw_series(left, top, width, height, list(self._cpu_history), cpu_color)
        self._draw_series(left, top, width, height, list(self._ram_history), ram_color)

    def _draw_series(self, left, top, width, height, values, color):
        if len(values) < 2:
            return

        points = []
        step = width / max(len(values) - 1, 1)
        for index, value in enumerate(values):
            x = left + (index * step)
            y = top + height - (max(0, min(100, value)) / 100) * (height - 6) - 3
            points.extend((x, y))

        shadow = self._shadow_color()
        self._canvas.create_line(*points, fill=shadow, width=4, smooth=True)
        self._canvas.create_line(*points, fill=color, width=2.5, smooth=True)

    def _draw_quick_actions(self):
        top = 196
        height = 34
        gap = 8
        left = 18
        total = self.WINDOW_WIDTH - 36
        button_width = int((total - (gap * 2)) / 3)

        vpn_box = (left, top, left + button_width, top + height)
        unzip_box = (vpn_box[2] + gap, top, vpn_box[2] + gap + button_width, top + height)
        search_box = (unzip_box[2] + gap, top, left + total, top + height)

        vpn_color = '#1bb978' if self._clash.is_enabled() else self._accent_color
        vpn_text = '梯子 ON' if self._clash.is_enabled() else '梯子 OFF'
        self._draw_chip(vpn_box, vpn_text, self._toggle_vpn, accent=vpn_color)
        self._draw_chip(unzip_box, '打开解压', self._open_extract)
        self._draw_chip(search_box, '寻找软件', self._open_search)

    def _draw_panel(self, left, top, right, bottom):
        self._canvas.create_rectangle(
            left,
            top,
            right,
            bottom,
            outline=self._border_color,
            fill=self._bg_color,
            width=2,
        )

    def _draw_chip(self, bbox, text, callback, accent=None):
        left, top, right, bottom = bbox
        chip_color = accent or self._border_color
        shadow = self._shadow_color()

        self._canvas.create_rectangle(left, top, right, bottom, outline=shadow, width=4)
        self._canvas.create_rectangle(left, top, right, bottom, outline=chip_color, width=2)
        self._draw_text(
            (left + right) / 2,
            (top + bottom) / 2,
            text,
            fill=self._text_color if accent is None else chip_color,
            font=('Microsoft YaHei UI', 9, 'bold'),
            anchor='center',
        )

        self._regions.append({'bbox': bbox, 'callback': callback})

    def _draw_text(self, x, y, text, fill, font, anchor='nw', shadow_fill=None):
        if shadow_fill is not None:
            self._canvas.create_text(x + 1, y + 1, text=text, fill=shadow_fill, font=font, anchor=anchor)
        self._canvas.create_text(x, y, text=text, fill=fill, font=font, anchor=anchor)

    def _on_left_down(self, event):
        region = self._hit_region(event.x, event.y)
        self._pressed_region = region
        if region is None and not self._locked:
            self._drag_origin = (event.x_root - self._x, event.y_root - self._y)

    def _on_drag(self, event):
        if self._drag_origin is None or self._root is None or self._locked:
            return

        self._x = int(event.x_root - self._drag_origin[0])
        self._y = int(event.y_root - self._drag_origin[1])
        self._clamp_position()
        self._root.geometry(f'+{self._x}+{self._y}')

    def _on_left_up(self, event):
        if self._drag_origin is not None:
            self._save_config()

        region = self._hit_region(event.x, event.y)
        if self._pressed_region and region == self._pressed_region:
            callback = region.get('callback')
            if callback:
                callback()

        self._pressed_region = None
        self._drag_origin = None

    def _on_motion(self, event):
        region = self._hit_region(event.x, event.y)
        self._canvas.config(cursor='hand2' if region else '')

    def _hit_region(self, x, y):
        for region in self._regions:
            left, top, right, bottom = region['bbox']
            if left <= x <= right and top <= y <= bottom:
                return region
        return None

    def _toggle_pin(self):
        self._pinned = not self._pinned
        if self._root:
            self._root.attributes('-topmost', self._pinned)
        self._save_config()
        self._redraw()

    def _toggle_lock(self):
        self._locked = not self._locked
        self._save_config()
        self._redraw()

    def _toggle_vpn(self):
        try:
            enable = not self._clash.is_enabled()
            if enable and not is_clash_running():
                exe_path = cfg.load().get('clash_exe', '')
                if exe_path:
                    if not launch_clash(exe_path):
                        messagebox.showerror('梯子', 'Clash Verge 启动失败，请手动打开后再试')
                        return
                else:
                    messagebox.showwarning('梯子', '请先在主界面配置 Clash Verge 路径')
                    return

            success = self._clash.enable() if enable else self._clash.disable()
            if not success:
                messagebox.showerror('梯子', '代理切换失败')
            self._redraw()
        except Exception as exc:
            messagebox.showerror('梯子', str(exc))

    def _open_extract(self):
        try:
            result = self._extractor.pick_and_extract()
            if not result.get('success') and result.get('message') not in {'未选择压缩包', ''}:
                messagebox.showwarning('解压', result.get('message') or '解压启动失败')
        except Exception as exc:
            messagebox.showerror('解压', str(exc))

    def _open_search(self):
        self._open_ui('download-card')

    def _show_theme_menu(self, event=None):
        if not self._root:
            return

        menu = tk.Menu(
            self._root,
            tearoff=False,
            bg=self._panel_color,
            fg=self._text_color,
            activebackground=self._accent_color,
            activeforeground='#ffffff',
            bd=0,
        )
        preset_menu = tk.Menu(
            menu,
            tearoff=False,
            bg=self._panel_color,
            fg=self._text_color,
            activebackground=self._accent_color,
            activeforeground='#ffffff',
            bd=0,
        )
        opacity_menu = tk.Menu(
            menu,
            tearoff=False,
            bg=self._panel_color,
            fg=self._text_color,
            activebackground=self._accent_color,
            activeforeground='#ffffff',
            bd=0,
        )

        for theme_key, preset in THEME_PRESETS.items():
            suffix = ' ✓' if self._theme_name == theme_key else ''
            preset_menu.add_command(
                label=f"{preset['label']}{suffix}",
                command=lambda key=theme_key: self._apply_preset_theme(key),
            )

        for alpha_value in (1.0, 0.92, 0.84, 0.76):
            suffix = ' ✓' if abs(self._alpha - alpha_value) < 0.01 else ''
            opacity_menu.add_command(
                label=f'{int(alpha_value * 100)}%{suffix}',
                command=lambda value=alpha_value: self._set_alpha(value),
            )

        menu.add_cascade(label='预设主题', menu=preset_menu)
        menu.add_cascade(label='元素透明度', menu=opacity_menu)
        menu.add_separator()
        menu.add_command(label='更换主色', command=self._pick_accent_color)
        menu.add_command(label='更换文字色', command=self._pick_text_color)
        menu.add_command(label='恢复默认', command=self._reset_theme)

        try:
            if event is not None:
                menu.tk_popup(event.x_root, event.y_root)
            else:
                left, top, _, bottom = self._theme_anchor
                root_x = self._root.winfo_rootx() + left
                root_y = self._root.winfo_rooty() + bottom
                menu.tk_popup(root_x, root_y)
        finally:
            menu.grab_release()

    def _apply_preset_theme(self, theme_name):
        preset = THEME_PRESETS.get(theme_name)
        if not preset:
            return

        self._theme_name = theme_name
        self._alpha = self._normalize_alpha(preset.get('alpha', 1.0))
        self._bg_color = preset['bg_color']
        self._panel_color = preset['panel_color']
        self._accent_color = preset['accent_color']
        self._text_color = preset['text_color']
        self._subtext_color = preset['subtext_color']
        self._border_color = preset['border_color']
        self._apply_theme_changes()

    def _pick_accent_color(self):
        _, color = colorchooser.askcolor(color=self._accent_color, parent=self._root, title='选择主色')
        if not color:
            return

        self._theme_name = 'custom'
        self._accent_color = self._normalize_hex(color, self._accent_color)
        self._border_color = self._mix_colors(self._accent_color, self._bg_color, 0.4)
        self._apply_theme_changes()

    def _pick_text_color(self):
        _, color = colorchooser.askcolor(color=self._text_color, parent=self._root, title='选择文字色')
        if not color:
            return

        self._theme_name = 'custom'
        self._text_color = self._normalize_hex(color, self._text_color)
        self._subtext_color = self._mix_colors(self._text_color, self._accent_color, 0.35)
        self._apply_theme_changes()

    def _set_alpha(self, value):
        self._alpha = self._normalize_alpha(value)
        self._apply_theme_changes()

    def _reset_theme(self):
        self._apply_preset_theme('ocean')

    def _apply_theme_changes(self):
        if self._root:
            try:
                self._root.attributes('-alpha', self._alpha)
            except Exception:
                pass
            if not self._transparent_supported:
                self._root.configure(bg=self._bg_color)
                if self._canvas:
                    self._canvas.configure(bg=self._bg_color)
            self._redraw()
        self._save_config()

    def _current_time(self):
        from time import strftime

        return strftime('%H:%M:%S')

    def _show_now(self):
        if not self._root:
            return
        self._clamp_position()
        self._root.deiconify()
        self._root.geometry(f'+{self._x}+{self._y}')
        self._root.attributes('-topmost', self._pinned)
        self._root.lift()

    def _hide_now(self):
        if self._root:
            self._root.withdraw()

    def _save_config(self):
        data = cfg.load()
        widget = data.setdefault('floating_widget', {})
        widget.update(
            {
                'x': self._x,
                'y': self._y,
                'pinned': self._pinned,
                'locked': self._locked,
                'visible': self._visible,
                'theme_name': self._theme_name,
                'alpha': self._alpha,
                'bg_color': self._bg_color,
                'panel_color': self._panel_color,
                'accent_color': self._accent_color,
                'text_color': self._text_color,
                'subtext_color': self._subtext_color,
                'border_color': self._border_color,
            }
        )
        cfg.save(data)

    def _clamp_position(self):
        if not self._root:
            return

        max_x = max(0, int(self._root.winfo_screenwidth()) - self.WINDOW_WIDTH)
        max_y = max(0, int(self._root.winfo_screenheight()) - self.WINDOW_HEIGHT)
        self._x = max(0, min(self._x, max_x))
        self._y = max(0, min(self._y, max_y))

    def _shadow_color(self):
        return '#05070c'

    @staticmethod
    def _normalize_alpha(value):
        try:
            return max(0.55, min(1.0, float(value)))
        except Exception:
            return 1.0

    @staticmethod
    def _normalize_hex(value, fallback):
        if not isinstance(value, str):
            return fallback
        value = value.strip()
        if len(value) == 7 and value.startswith('#'):
            return value.lower()
        return fallback

    @staticmethod
    def _mix_colors(left, right, ratio):
        left_rgb = FloatingWidget._hex_to_rgb(left)
        right_rgb = FloatingWidget._hex_to_rgb(right)
        mix_ratio = max(0.0, min(1.0, float(ratio)))
        mixed = tuple(
            int(round((l * (1 - mix_ratio)) + (r * mix_ratio)))
            for l, r in zip(left_rgb, right_rgb)
        )
        return FloatingWidget._rgb_to_hex(mixed)

    @staticmethod
    def _hex_to_rgb(value):
        value = value.lstrip('#')
        return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))

    @staticmethod
    def _rgb_to_hex(rgb):
        return '#%02x%02x%02x' % rgb
