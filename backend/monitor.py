"""
System monitoring for CPU, RAM, GPU, temperature and fans on Windows.
"""

from __future__ import annotations

import subprocess
import threading
import time

import psutil

_NO_WINDOW = 0x08000000
_PS_PREFIX = ['powershell', '-NonInteractive', '-NoProfile', '-Command']


def _safe_int(value):
    try:
        return int(str(value).strip())
    except Exception:
        return None


def _run_powershell(command: str, timeout: int = 6) -> str:
    try:
        result = subprocess.run(
            _PS_PREFIX + [command],
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=_NO_WINDOW,
        )
        return result.stdout.strip()
    except Exception:
        return ''


class SystemMonitor:
    def __init__(self):
        self._data: dict = {}
        self._lock = threading.Lock()
        threading.Thread(target=self._loop, daemon=True).start()

    def get(self) -> dict:
        with self._lock:
            return dict(self._data)

    def _loop(self):
        try:
            import pythoncom

            pythoncom.CoInitialize()
        except Exception:
            pass

        while True:
            try:
                snapshot = self._collect()
                with self._lock:
                    self._data = snapshot
            except Exception as exc:
                print(f'[Monitor] {exc}')
            time.sleep(2)

    def _collect(self) -> dict:
        return {
            'cpu': self._cpu(),
            'ram': self._ram(),
            'gpu': self._gpu(),
            'fans': self._fans(),
        }

    def _cpu(self) -> dict:
        freq = psutil.cpu_freq()
        return {
            'percent': psutil.cpu_percent(interval=0.4),
            'freq_mhz': int(freq.current) if freq else 0,
            'cores': psutil.cpu_count(logical=True) or 0,
            'temp': self._cpu_temp(),
        }

    def _ram(self) -> dict:
        memory = psutil.virtual_memory()
        return {
            'percent': memory.percent,
            'used_gb': round(memory.used / 1024 ** 3, 1),
            'total_gb': round(memory.total / 1024 ** 3, 1),
        }

    def _cpu_temp(self):
        return (
            self._cpu_temp_via_lhm()
            or self._cpu_temp_via_acpi()
            or self._cpu_temp_via_powershell()
        )

    def _cpu_temp_via_lhm(self):
        for namespace in ('root\\LibreHardwareMonitor', 'root\\OpenHardwareMonitor'):
            try:
                import wmi

                sensors = wmi.WMI(namespace=namespace).Sensor()
                temps = [
                    float(sensor.Value)
                    for sensor in sensors
                    if str(sensor.SensorType) == 'Temperature'
                    and any(
                        key in str(sensor.Name)
                        for key in ('CPU Package', 'Core #0', 'CPU Core', 'CPU CCD1')
                    )
                ]
                if temps:
                    return round(max(temps), 1)
            except Exception:
                continue
        return None

    def _cpu_temp_via_acpi(self):
        try:
            import wmi

            zones = wmi.WMI(namespace='root\\wmi').MSAcpi_ThermalZoneTemperature()
            temps = [
                round((zone.CurrentTemperature / 10) - 273.15, 1)
                for zone in zones
                if zone.CurrentTemperature and zone.CurrentTemperature > 2730
            ]
            return max(temps) if temps else None
        except Exception:
            return None

    def _cpu_temp_via_powershell(self):
        command = (
            "try {"
            "  $samples=(Get-Counter '\\Thermal Zone Information(*)\\High Precision Temperature' "
            "  -ErrorAction Stop).CounterSamples;"
            "  $samples | ForEach-Object { [math]::Round($_.CookedValue / 10 - 273.15, 1) } "
            "  | Where-Object { $_ -gt 0 -and $_ -lt 120 } "
            "  | Sort-Object -Descending | Select-Object -First 1"
            "} catch {}"
        )
        value = _run_powershell(command)
        if not value:
            return None
        try:
            temp = float(value)
            return temp if 0 < temp < 120 else None
        except Exception:
            return None

    def _gpu(self) -> list:
        nvidia = self._gpu_via_nvidia_smi()
        if nvidia:
            return nvidia

        lhm = self._gpu_via_lhm()
        if lhm:
            return lhm

        return self._gpu_via_wmi()

    def _gpu_via_nvidia_smi(self) -> list:
        try:
            result = subprocess.run(
                [
                    'nvidia-smi',
                    '--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,fan.speed',
                    '--format=csv,noheader,nounits',
                ],
                capture_output=True,
                text=True,
                timeout=3,
                creationflags=_NO_WINDOW,
            )
            if result.returncode != 0 or not result.stdout.strip():
                return []

            rows = []
            for line in result.stdout.strip().splitlines():
                parts = [item.strip() for item in line.split(',')]
                if len(parts) < 5:
                    continue
                fan_value = parts[5] if len(parts) > 5 else ''
                rows.append(
                    {
                        'name': parts[0],
                        'usage': _safe_int(parts[1]),
                        'vram_used': _safe_int(parts[2]),
                        'vram_total': _safe_int(parts[3]),
                        'temp': _safe_int(parts[4]),
                        'fan': _safe_int(fan_value) if fan_value and fan_value != '[N/A]' else None,
                        'vendor': 'nvidia',
                    }
                )
            return rows
        except Exception:
            return []

    def _gpu_via_lhm(self) -> list:
        for namespace in ('root\\LibreHardwareMonitor', 'root\\OpenHardwareMonitor'):
            try:
                import wmi

                gpu_map: dict = {}
                for sensor in wmi.WMI(namespace=namespace).Sensor():
                    parent = str(sensor.Parent or '')
                    if 'GPU' not in parent.upper():
                        continue

                    entry = gpu_map.setdefault(
                        parent,
                        {
                            'name': parent,
                            'usage': None,
                            'vram_used': None,
                            'vram_total': None,
                            'temp': None,
                            'fan': None,
                            'vendor': 'unknown',
                        },
                    )

                    sensor_type = str(sensor.SensorType)
                    sensor_name = str(sensor.Name)
                    value = float(sensor.Value or 0)

                    if sensor_type == 'Load' and 'Core' in sensor_name:
                        entry['usage'] = round(value)
                    elif sensor_type == 'Temperature':
                        entry['temp'] = round(value, 1)
                    elif sensor_type == 'Fan':
                        entry['fan'] = round(value)

                if gpu_map:
                    return list(gpu_map.values())
            except Exception:
                continue
        return []

    def _gpu_via_wmi(self) -> list:
        try:
            import wmi

            rows = []
            for gpu in wmi.WMI().Win32_VideoController():
                total = round(int(gpu.AdapterRAM) / 1024 ** 2) if gpu.AdapterRAM else None
                rows.append(
                    {
                        'name': gpu.Name,
                        'usage': None,
                        'vram_used': None,
                        'vram_total': total,
                        'temp': None,
                        'fan': None,
                        'vendor': 'unknown',
                    }
                )
            return rows
        except Exception:
            return []

    def _fans(self) -> list:
        return self._fans_via_lhm() or self._fans_via_wmi() or self._fans_via_powershell()

    def _fans_via_lhm(self) -> list:
        for namespace in ('root\\LibreHardwareMonitor', 'root\\OpenHardwareMonitor'):
            try:
                import wmi

                rows = []
                for sensor in wmi.WMI(namespace=namespace).Sensor():
                    if str(sensor.SensorType) != 'Fan':
                        continue
                    rows.append(
                        {
                            'name': str(sensor.Name),
                            'speed': round(float(sensor.Value or 0)),
                        }
                    )
                if rows:
                    return rows
            except Exception:
                continue
        return []

    def _fans_via_wmi(self) -> list:
        try:
            import wmi

            rows = []
            for fan in wmi.WMI().Win32_Fan():
                if fan.DesiredSpeed is None:
                    continue
                rows.append({'name': fan.Name or 'Fan', 'speed': int(fan.DesiredSpeed)})
            return rows
        except Exception:
            return []

    def _fans_via_powershell(self) -> list:
        command = (
            "try {"
            "  (Get-Counter '\\Fan(*)\\Fan Speed (RPM)' -ErrorAction Stop).CounterSamples "
            "  | Where-Object { $_.CookedValue -gt 0 } "
            "  | ForEach-Object { $_.InstanceName + ':' + [int]$_.CookedValue }"
            "} catch {}"
        )
        output = _run_powershell(command)
        rows = []
        for line in output.splitlines():
            if ':' not in line:
                continue
            name, _, speed = line.partition(':')
            try:
                rows.append({'name': name.strip(), 'speed': int(speed.strip())})
            except Exception:
                continue
        return rows
