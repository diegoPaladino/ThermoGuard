"""Local OHM WMI SELECT queries only; COM objects stay on the calling worker."""
from dataclasses import dataclass
import math
import sys

NAMESPACE = r"root\OpenHardwareMonitor"
SOURCE = "OpenHardwareMonitor / WMI / " + NAMESPACE
HARDWARE_QUERY = "SELECT Identifier, Name FROM Hardware WHERE HardwareType = 'CPU'"
SENSOR_QUERY = "SELECT Identifier, Name, Parent, Value FROM Sensor WHERE SensorType = 'Temperature'"
ROW_LIMIT = 256


class TelemetryError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class Sensor:
    identifier: str
    name: str
    parent: str
    hardware_name: str
    celsius: float | None
    source: str = SOURCE


def classify_error(error):
    """Inspect only HRESULTs; never retain raw COM text, paths or machine names."""
    codes = [getattr(error, 'hresult', 0)]
    detail = getattr(error, 'excepinfo', None)
    if isinstance(detail, tuple) and len(detail) > 5:
        codes.append(detail[5])
    codes = {code & 0xFFFFFFFF for code in codes if isinstance(code, int)}
    if codes & {0x80070005, 0x80041003}:
        return "permission_denied"
    if 0x8004100E in codes:
        return "namespace_unavailable"
    if 0x80041010 in codes:
        return "provider_unavailable"
    return "query_failed"


def _text(value):
    if not isinstance(value, str) or not value or len(value) > 256:
        raise TelemetryError("invalid_inventory")
    cleaned = ''.join(char for char in value if char.isprintable())
    if not cleaned:
        raise TelemetryError("invalid_inventory")
    return cleaned


def cpu_sensors(hardware, readings):
    """Join by exact parent identifier; never guess CPU from a display name."""
    cpus = {}
    for index, row in enumerate(hardware):
        if index >= ROW_LIMIT:
            raise TelemetryError("inventory_limit")
        identifier, name = _text(row['Identifier']), _text(row['Name'])
        if identifier in cpus:
            raise TelemetryError("invalid_inventory")
        cpus[identifier] = name
    result, identifiers = [], set()
    for index, row in enumerate(readings):
        if index >= ROW_LIMIT:
            raise TelemetryError("inventory_limit")
        if row['Parent'] not in cpus:
            continue
        identifier, name = _text(row['Identifier']), _text(row['Name'])
        if identifier in identifiers:
            raise TelemetryError("invalid_inventory")
        identifiers.add(identifier)
        value = row['Value']
        try:
            valid = (not isinstance(value, bool) and isinstance(value, (int, float))
                     and math.isfinite(value) and 0 <= value <= 150)
        except OverflowError:
            valid = False
        result.append(Sensor(identifier, name, row['Parent'], cpus[row['Parent']],
                             float(value) if valid else None))
    return tuple(sorted(result, key=lambda sensor: sensor.identifier))


class OHMReader:
    """One read-only poll; call outside GUI. COM/RPC may block beyond application budgets.

    No OHM launch, service start, security change, WMI method call or write is used.
    An absent namespace cannot distinguish OHM absent from closed/unregistered.
    """
    def __init__(self, connect=None, initialize=None, uninitialize=None):
        self._connect, self._initialize, self._uninitialize = connect, initialize, uninitialize

    def __call__(self):
        if self._connect is None:
            if sys.platform != 'win32':
                raise TelemetryError("unsupported_platform")
            try:
                import pythoncom
                from win32com.client import Dispatch
            except ImportError:
                raise TelemetryError("dependency_missing") from None
            initialize, uninitialize = pythoncom.CoInitialize, pythoncom.CoUninitialize

            def connect():
                # Local namespace only. 0x80 requests WMI's max-wait connection policy;
                # it is NOT a short end-to-end timeout for enumeration or provider RPC.
                return Dispatch('WbemScripting.SWbemLocator').ConnectServer(
                    '.', NAMESPACE, '', '', '', '', 0x80, None)
        else:
            connect = self._connect
            initialize = self._initialize or (lambda: None)
            uninitialize = self._uninitialize or (lambda: None)
        initialized = False
        service = None
        try:
            initialize()
            initialized = True
            service = connect()

            def rows(query, fields):
                collection = service.ExecQuery(query, 'WQL', 48)
                try:
                    for index, item in enumerate(collection):
                        if index >= ROW_LIMIT:
                            raise TelemetryError("inventory_limit")
                        yield {field: item.Properties_(field).Value for field in fields}
                finally:
                    collection = None

            hardware = list(rows(HARDWARE_QUERY, ('Identifier', 'Name')))
            return cpu_sensors(hardware, rows(SENSOR_QUERY, ('Identifier', 'Name', 'Parent', 'Value')))
        except TelemetryError:
            raise
        except Exception as error:
            raise TelemetryError(classify_error(error)) from None
        finally:
            service = None
            if initialized:
                uninitialize()
