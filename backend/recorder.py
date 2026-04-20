"""
屏幕录制模块：
- 视频：mss（快速截帧）+ OpenCV VideoWriter → .avi
- 音频：sounddevice（可选，无需 VCBT）→ .wav
两个文件分开保存，路径在状态中返回。
"""

import threading
import time
import os
import datetime

from typing import Optional, Tuple
import numpy as np
import mss
import cv2


class ScreenRecorder:
    def __init__(self):
        self.output_dir = os.path.join(
            os.path.expanduser('~'), 'Videos', '老婆助手录屏'
        )
        os.makedirs(self.output_dir, exist_ok=True)

        self._recording = False
        self._with_mic = False
        self._start_time: Optional[float] = None
        self._video_file: Optional[str] = None
        self._audio_file: Optional[str] = None
        self._video_thread: Optional[threading.Thread] = None
        self._audio_thread: Optional[threading.Thread] = None

    def get_status(self) -> dict:
        elapsed = 0
        if self._recording and self._start_time:
            elapsed = int(time.time() - self._start_time)
        return {
            'recording': self._recording,
            'elapsed': elapsed,
            'video_file': self._video_file,
            'audio_file': self._audio_file,
            'output_dir': self.output_dir,
            'mic': self._with_mic,
        }

    def start(self, with_mic: bool = False) -> Tuple[bool, str]:
        if self._recording:
            return False, '已在录制中'

        ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        self._video_file = os.path.join(self.output_dir, f'录屏_{ts}.avi')
        self._audio_file = os.path.join(self.output_dir, f'录屏_{ts}_音频.wav')
        self._with_mic = with_mic
        self._recording = True
        self._start_time = time.time()

        self._video_thread = threading.Thread(target=self._record_video, daemon=True)
        self._video_thread.start()

        if with_mic:
            self._audio_thread = threading.Thread(target=self._record_audio, daemon=True)
            self._audio_thread.start()

        return True, '录制已开始'

    def stop(self) -> Optional[str]:
        if not self._recording:
            return None
        self._recording = False
        if self._video_thread:
            self._video_thread.join(timeout=5)
        if self._audio_thread:
            self._audio_thread.join(timeout=5)
        return self._video_file

    def _record_video(self):
        fps = 15
        with mss.mss() as sct:
            # monitors[0] 是全屏合并，monitors[1] 是主显示器
            mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            w, h = mon['width'], mon['height']

            out = self._open_writer(w, h, fps)
            frame_duration = 1.0 / fps
            try:
                while self._recording:
                    t0 = time.perf_counter()
                    frame = np.array(sct.grab(mon))
                    frame_bgr = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
                    out.write(frame_bgr)
                    elapsed = time.perf_counter() - t0
                    wait = frame_duration - elapsed
                    if wait > 0:
                        time.sleep(wait)
            finally:
                out.release()

    def _open_writer(self, w: int, h: int, fps: int) -> cv2.VideoWriter:
        # 按优先级尝试编解码器，确保在不同系统上都能录制
        candidates = [
            ('mp4v', self._video_file.replace('.avi', '.mp4')),
            ('avc1', self._video_file.replace('.avi', '.mp4')),
            ('XVID', self._video_file),
            ('MJPG', self._video_file.replace('.avi', '_mjpg.avi')),
        ]
        for fourcc_str, filepath in candidates:
            fourcc = cv2.VideoWriter_fourcc(*fourcc_str)
            writer = cv2.VideoWriter(filepath, fourcc, fps, (w, h))
            if writer.isOpened():
                self._video_file = filepath
                return writer
            writer.release()
        # 最后保底：不指定 fourcc
        writer = cv2.VideoWriter(self._video_file, 0, fps, (w, h))
        return writer

    def _record_audio(self):
        try:
            import sounddevice as sd
            import soundfile as sf

            RATE = 44100
            CHANNELS = 1
            chunks = []

            def callback(indata, _frames, _time, _status):
                chunks.append(indata.copy())

            with sd.InputStream(samplerate=RATE, channels=CHANNELS,
                                dtype='int16', callback=callback):
                while self._recording:
                    time.sleep(0.05)

            if chunks:
                audio = np.concatenate(chunks, axis=0)
                sf.write(self._audio_file, audio, RATE)
        except Exception as e:
            print(f'[Recorder] audio error: {e}')
            self._audio_file = None
