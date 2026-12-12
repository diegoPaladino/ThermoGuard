"""Finalize one report and verify native Explorer delivery in the operator context."""
import argparse
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time
import uuid


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def report_path(root, name):
    if not name or Path(name).name != name or '/' in name or '\\' in name:
        raise ValueError('Report must be a single filename')
    path = root / 'FEEDBACK_ATUAL' / name
    if not path.is_file():
        raise ValueError('Requested report is missing')
    return path


def complete(state):
    return all(state.get(key) is True for key in (
        'window_confirmed', 'directory_confirmed', 'selection_confirmed', 'foreground_confirmed'))


def unique_run(parent):
    stamp = datetime.now(timezone.utc).strftime('delivery_%Y%m%dT%H%M%S_%fZ')
    path = parent / (stamp + '_' + uuid.uuid4().hex)
    path.mkdir(parents=True, exist_ok=False)
    return path


def deliver(folder, report):
    # These imports and all UI activity occur only during explicit finalization.
    import pythoncom
    import win32com.client
    import win32gui
    state = dict(native_selection_attempted=False, native_hresult=None,
                 fallback_attempted=False, window_confirmed=False,
                 directory_confirmed=False, selection_confirmed=False,
                 foreground_attempted=False, foreground_confirmed=False,
                 folder_sort_confirmed=False, taskbar_fallback_requested=False, errors=[])
    pythoncom.CoInitialize()
    shell32, ole32 = ctypes.WinDLL('shell32'), ctypes.WinDLL('ole32')
    parse = shell32.SHParseDisplayName
    parse.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
                      wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    parse.restype = ctypes.c_long
    last = shell32.ILFindLastID
    last.argtypes, last.restype = [ctypes.c_void_p], ctypes.c_void_p
    select = shell32.SHOpenFolderAndSelectItems
    select.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), wintypes.DWORD]
    select.restype = ctypes.c_long
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    folder_id, file_id, attrs = ctypes.c_void_p(), ctypes.c_void_p(), wintypes.DWORD()
    try:
        state['native_selection_attempted'] = True
        state['native_phase'] = 'parse_folder'
        hr = parse(str(folder), None, ctypes.byref(folder_id), 0, ctypes.byref(attrs))
        if hr >= 0:
            state['native_phase'] = 'parse_file'
            hr = parse(str(report), None, ctypes.byref(file_id), 0, ctypes.byref(attrs))
        if hr >= 0:
            state['native_phase'] = 'open_and_select'
            hr = select(folder_id, 1, (ctypes.c_void_p * 1)(last(file_id)), 0)
        state['native_hresult'] = hr
    except Exception as exc:
        state['errors'].append('Native selection: ' + repr(exc))
    finally:
        if folder_id: ole32.CoTaskMemFree(folder_id)
        if file_id: ole32.CoTaskMemFree(file_id)
    if state['native_hresult'] is None or state['native_hresult'] < 0:
        try:
            state['fallback_attempted'] = True
            child = subprocess.Popen(['explorer.exe', '/select,' + str(report)])
            state['fallback_pid'] = child.pid  # Launch is never treated as visual proof.
        except Exception as exc:
            state['errors'].append('Explorer fallback: ' + repr(exc))
    try:
        shell = win32com.client.Dispatch('Shell.Application')
        window = None
        for _ in range(12):
            for candidate in shell.Windows():
                try:
                    if Path(str(candidate.Document.Folder.Self.Path)) == folder:
                        window = candidate
                        break
                except Exception:
                    continue
            if window is not None:
                break
            time.sleep(.25)
        if window is not None:
            hwnd = int(window.HWND)
            state['window_hwnd'] = hwnd
            state['window_confirmed'] = bool(win32gui.IsWindow(hwnd) and
                win32gui.GetClassName(hwnd) in ('CabinetWClass', 'ExploreWClass'))
            state['observed_directory'] = str(window.Document.Folder.Self.Path)
            state['directory_confirmed'] = Path(state['observed_directory']) == folder
            try:
                window.Document.SortColumns = 'prop:-System.DateModified;'
                state['folder_sort_confirmed'] = '-System.DateModified' in window.Document.SortColumns
            except Exception as exc:
                state['errors'].append('Folder-only sorting unsupported: ' + repr(exc))
            state['observed_selection'] = [str(item.Path) for item in window.Document.SelectedItems()]
            state['selection_confirmed'] = state['observed_selection'] == [str(report)]
            state['foreground_attempted'] = True
            try:
                win32gui.SetForegroundWindow(hwnd)
            except Exception as exc:
                state['errors'].append('Foreground request: ' + repr(exc))
            state['observed_foreground_hwnd'] = win32gui.GetForegroundWindow()
            state['foreground_confirmed'] = state['observed_foreground_hwnd'] == hwnd
            if not state['foreground_confirmed']:
                try:
                    win32gui.FlashWindow(hwnd, True)
                    state['taskbar_fallback_requested'] = True
                except Exception as exc:
                    state['errors'].append('Taskbar indication: ' + repr(exc))
        else:
            state['errors'].append('Requested Explorer folder window not observed within 3 seconds')
    except Exception as exc:
        state['errors'].append('Explorer verification: ' + repr(exc))
    finally:
        pythoncom.CoUninitialize()
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', default='THERMOGUARD_INCREMENT_01_REPORT.md')
    parser.add_argument('--increment', required=True)
    parser.add_argument('--expected-sha256', required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    identity = json.loads((root / '.aiad/project.json').read_text(encoding='utf-8-sig'))
    if Path(identity['PROJECT_ROOT']) != root:
        raise ValueError('Project identity mismatch')
    report = report_path(root, args.report)
    if sha256(report) != args.expected_sha256.lower():
        raise ValueError('Report changed since final review')
    if list(report.parent.iterdir()) != [report]:
        raise ValueError('FEEDBACK_ATUAL must contain only the requested report')
    if sha256(root / identity['entry_point']) != identity['source_sha256']:
        raise ValueError('Legacy source changed')
    run = unique_run(root / 'FEEDBACK_EVIDENCIAS')
    before = report.read_bytes()
    (run / 'report_before.md').write_bytes(before)
    context = dict(timestamp_utc=datetime.now(timezone.utc).isoformat(),
                   increment=args.increment, report_sha256_before=sha256(report),
                   report_modified_utc=datetime.fromtimestamp(report.stat().st_mtime, timezone.utc).isoformat())
    process = subprocess.run(['whoami'], capture_output=True, text=True)
    context['identity'] = process.stdout.strip()
    context['identity_exit_code'] = process.returncode
    (run / 'context.json').write_text(json.dumps(context, indent=2), encoding='utf-8')
    # Native delivery is the last operational stage; only evidence writes follow.
    try:
        state = deliver(report.parent, report)
    except Exception as exc:
        state = dict(errors=[repr(exc)], window_confirmed=False, directory_confirmed=False,
                     selection_confirmed=False, foreground_confirmed=False)
    exit_code = 0 if complete(state) else 2
    state['exit_code'] = exit_code
    (run / 'delivery.json').write_text(json.dumps(state, indent=2), encoding='utf-8')
    with report.open('ab') as stream:
        summary = f'\n\n### Increment {args.increment} — native delivery result\n\n'
        summary += f'UTC: {context["timestamp_utc"]}. Finalizer exit code: {exit_code}.\n\n'
        for key in ('native_selection_attempted', 'native_hresult', 'fallback_attempted',
                    'window_confirmed', 'directory_confirmed', 'selection_confirmed',
                    'foreground_attempted', 'foreground_confirmed', 'folder_sort_confirmed',
                    'taskbar_fallback_requested'):
            summary += f'- {key}: {state.get(key, "unavailable")}.\n'
        summary += '\nNative/API return alone is not delivery proof. Detailed original errors and observed '
        summary += 'paths/handles are retained privately in FEEDBACK_EVIDENCIAS/' + run.name + '/.\n'
        stream.write(summary.encode('utf-8'))
    if not report.read_bytes().startswith(before):
        raise RuntimeError('Original report prefix was not preserved')
    manifest = {p.name: sha256(p) for p in run.iterdir() if p.is_file()}
    manifest['FEEDBACK_ATUAL/' + report.name] = sha256(report)
    (run / 'manifest_sha256.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(json.dumps(dict(exit_code=exit_code, delivery=state, report_sha256=sha256(report)), indent=2))
    return exit_code


if __name__ == '__main__':
    raise SystemExit(main())
