"""Worker-only local metadata queries. No serial port opening or WMI mutation."""
import subprocess
import sys

from thermoguard_telemetry.ohm import TelemetryError, classify_error


def cim_rows(query, fields):
    if sys.platform != 'win32':
        raise TelemetryError('unsupported_platform')
    try:
        import pythoncom
        from win32com.client import Dispatch
    except ImportError:
        raise TelemetryError('dependency_missing') from None
    service = collection = None
    initialized = False
    try:
        pythoncom.CoInitialize()
        initialized = True
        service = Dispatch('WbemScripting.SWbemLocator').ConnectServer('.', r'root\cimv2', '', '', '', '', 0x80, None)
        collection = service.ExecQuery(query, 'WQL', 48)
        result = []
        for index, item in enumerate(collection):
            if index >= 256:
                raise TelemetryError('inventory_limit')
            result.append({field: item.Properties_(field).Value for field in fields})
        item = None
        return result
    except TelemetryError:
        raise
    except Exception as error:
        raise TelemetryError(classify_error(error)) from None
    finally:
        collection = service = None
        if initialized:
            pythoncom.CoUninitialize()


def processor_cores():
    rows = cim_rows('SELECT NumberOfCores FROM Win32_Processor', ('NumberOfCores',))
    if len(rows) != 1 or type(rows[0]['NumberOfCores']) is not int or not 1 <= rows[0]['NumberOfCores'] <= 256:
        raise TelemetryError('ambiguous_cpu_topology')
    return rows[0]['NumberOfCores']


def ohm_processes():
    rows = cim_rows("SELECT ProcessId, ExecutablePath FROM Win32_Process WHERE Name = 'OpenHardwareMonitor.exe'",
                    ('ProcessId', 'ExecutablePath'))
    for row in rows:
        if not row['ExecutablePath']:
            row['ExecutablePath'] = process_path(row['ProcessId'])
    return rows


def process_path(pid):
    """Limited read rights only. Failure remains explicit; never enable SeDebugPrivilege."""
    if sys.platform != 'win32' or type(pid) is not int or pid <= 0:
        return None
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                                wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    try:
        buffer = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(buffer))
        return buffer.value if kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)) else None
    finally:
        kernel.CloseHandle(handle)


def launch_ohm(path):
    # No shell, credentials, runas or UAC manipulation. Never terminate an existing OHM.
    return subprocess.Popen([str(path)], cwd=str(path.parent), close_fds=True)


def process_alive(pid):
    """Read-only liveness. Uncertain access must never authorize a duplicate launch."""
    if sys.platform != 'win32' or type(pid) is not int or pid <= 0:
        return None
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return False if ctypes.get_last_error() == 87 else None
    try:
        code = wintypes.DWORD()
        return code.value == 259 if kernel.GetExitCodeProcess(handle, ctypes.byref(code)) else None
    finally:
        kernel.CloseHandle(handle)


def serial_metadata():
    try:
        from serial.tools.list_ports import comports
    except ImportError:
        raise TelemetryError('serial_dependency_missing') from None
    from thermoguard_serial import Device
    result = []
    for index, port in enumerate(comports()):
        if index >= 128:
            raise TelemetryError('inventory_limit')
        if port.vid is not None and port.pid is not None:
            result.append(Device(port.device, port.vid, port.pid, port.serial_number, port.interface))
    return tuple(result)
