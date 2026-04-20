"""
Area screenshot tool that copies the result to the Windows clipboard.
"""

import io
import threading
import tkinter as tk

from PIL import Image, ImageGrab, ImageTk
import win32clipboard
import win32con


class ScreenshotTool:
    def __init__(self):
        self._active = False

    def start_selection(self):
        if self._active:
            return
        self._active = True
        threading.Thread(target=self._run_overlay, daemon=True).start()

    def _run_overlay(self):
        try:
            self._show_overlay()
        finally:
            self._active = False

    def _show_overlay(self):
        screenshot = ImageGrab.grab()
        width, height = screenshot.width, screenshot.height

        root = tk.Tk()
        root.overrideredirect(True)
        root.attributes('-topmost', True)
        root.geometry(f'{width}x{height}+0+0')
        root.configure(cursor='crosshair')

        dimmed = screenshot.convert('RGBA')
        dimmed = Image.alpha_composite(dimmed, Image.new('RGBA', (width, height), (0, 0, 0, 120)))
        bg_image = ImageTk.PhotoImage(dimmed)

        canvas = tk.Canvas(root, highlightthickness=0, cursor='crosshair')
        canvas.pack(fill='both', expand=True)
        canvas.create_image(0, 0, anchor='nw', image=bg_image)
        canvas.create_text(
            width // 2,
            30,
            text='拖动鼠标选择截图区域 | ESC 取消',
            fill='white',
            font=('Microsoft YaHei', 14),
        )

        state = {'x0': 0, 'y0': 0, 'rect': None}

        def on_press(event):
            state['x0'], state['y0'] = event.x, event.y
            if state['rect']:
                canvas.delete(state['rect'])

        def on_drag(event):
            if state['rect']:
                canvas.delete(state['rect'])
            state['rect'] = canvas.create_rectangle(
                state['x0'],
                state['y0'],
                event.x,
                event.y,
                outline='#ff4757',
                width=2,
            )

        def on_release(event):
            x1 = min(state['x0'], event.x)
            y1 = min(state['y0'], event.y)
            x2 = max(state['x0'], event.x)
            y2 = max(state['y0'], event.y)
            root.destroy()
            if x2 - x1 > 4 and y2 - y1 > 4:
                _copy_image_to_clipboard(screenshot.crop((x1, y1, x2, y2)))

        canvas.bind('<ButtonPress-1>', on_press)
        canvas.bind('<B1-Motion>', on_drag)
        canvas.bind('<ButtonRelease-1>', on_release)
        root.bind('<Escape>', lambda _event: root.destroy())
        root.mainloop()


def _copy_image_to_clipboard(image: Image.Image):
    output = io.BytesIO()
    image.convert('RGB').save(output, 'BMP')
    bmp_data = output.getvalue()
    output.close()
    dib_data = bmp_data[14:]

    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_DIB, dib_data)
    finally:
        win32clipboard.CloseClipboard()
