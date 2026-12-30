"""Bounded TG1 framing, host reconciliation and non-actuating ESP32 emulator.

Single-owner API: callers serialize tick/feed/connect/disconnect. There is no I/O,
background work, command queue or persisted readiness. See docs/PROTOCOL.md.
"""
from collections import deque
from dataclasses import dataclass
import math
import re
import secrets
import time

LIMIT = 127  # bytes before LF
MAX_SEQUENCE = 2147483647
TOKEN = re.compile(r'[0-9A-F]{16}\Z')
SHAPES = {'HELLO': 3, 'ID': 6, 'SYNC': 4, 'READY': 4,
          'SET': 6, 'ACK': 6, 'PING': 5, 'PONG': 5, 'FAULT': 5}


def parse(line):
    parts = line.split(' ')
    if len(parts) < 3 or parts[0] != 'TG1' or SHAPES.get(parts[1]) != len(parts):
        raise ValueError('invalid_frame')
    kind = parts[1]
    if not TOKEN.fullmatch(parts[2]):
        raise ValueError('invalid_session')
    if kind != 'HELLO' and not TOKEN.fullmatch(parts[3]):
        raise ValueError('invalid_boot')
    if kind == 'ID' and parts[4:] != ['TGESP32-CANDIDATE', 'UNCOMMISSIONED']:
        raise ValueError('unsupported_identity')
    if kind in ('SET', 'ACK', 'PING', 'PONG'):
        number = parts[4]
        if not re.fullmatch(r'[1-9][0-9]{0,9}', number) or int(number) > MAX_SEQUENCE:
            raise ValueError('invalid_sequence')
    if kind in ('SET', 'ACK') and parts[5] not in ('ON', 'OFF'):
        raise ValueError('invalid_command')
    if kind == 'FAULT' and parts[4] != 'WATCHDOG':
        raise ValueError('invalid_fault')
    return tuple(parts)


def encode(*parts):
    line = ' '.join(str(p) for p in ('TG1',) + parts)
    parse(line)
    data = line.encode('ascii')
    if len(data) > LIMIT:
        raise ValueError('frame_too_long')
    return data + b'\n'


class Framer:
    """LF only, printable ASCII; overflow discards through LF, never a tail command.

    At most 4096 input bytes and 32 decoded messages per invocation. Oversize input
    is rejected wholesale and leaves discard-until-LF active for resynchronization.
    """
    def __init__(self):
        self.buffer = bytearray()
        self.discard = False
        self.errors = 0

    def feed(self, data):
        if not isinstance(data, bytes):
            raise TypeError('bytes_required')
        if len(data) > 4096:
            self.buffer.clear()
            self.discard = True
            self.errors = min(MAX_SEQUENCE, self.errors + 1)
            return ()
        messages = []
        for byte in data:
            if byte == 10:
                if not self.discard:
                    try:
                        message = parse(self.buffer.decode('ascii'))
                        if len(messages) < 32:
                            messages.append(message)
                        else:
                            self.errors = min(MAX_SEQUENCE, self.errors + 1)
                    except ValueError:
                        self.errors = min(MAX_SEQUENCE, self.errors + 1)
                self.buffer.clear()
                self.discard = False
            elif self.discard:
                continue
            elif byte < 32 or byte > 126 or len(self.buffer) >= LIMIT:
                self.buffer.clear()
                self.discard = True
                self.errors = min(MAX_SEQUENCE, self.errors + 1)
            else:
                self.buffer.append(byte)
        return tuple(messages)


@dataclass(frozen=True)
class Snapshot:
    state: str
    desired: str
    transmitted: str | None
    acknowledged: str | None
    physical: str = 'unknown'
    native_enabled: bool = False


class Host:
    """Stop-and-wait host; one outstanding operation, no obsolete retransmission.

    Timing constants are software candidates, never commissioned safety settings.
    A lost response or changed pending demand invalidates the entire session.
    """
    def __init__(self, clock=time.monotonic, token_factory=None):
        self.clock = clock
        self.token_factory = token_factory or (lambda: secrets.token_hex(8).upper())
        self.events = deque(maxlen=128)
        self.connected = False
        self.state = 'disconnected'
        self.desired = 'ON'
        self.transmitted = self.acknowledged = None
        self.session = self.boot = None
        self.sequence = 0
        self.pending = None
        self.next_attempt = 0.
        self.last_activity = 0.
        self.last_clock = -math.inf
        self.framer = Framer()

    def _now(self):
        now = self.clock()
        if not isinstance(now, (int, float)) or not math.isfinite(now) or now < self.last_clock:
            self.disconnect()
            raise ValueError('invalid_monotonic_clock')
        self.last_clock = now
        return now

    def _invalidate(self, code, now):
        self.state = code
        self.events.append(code)
        self.pending = None
        self.session = self.boot = None
        self.acknowledged = self.transmitted = None
        self.next_attempt = now + 1
        self.framer = Framer()

    def connect(self):
        self.disconnect()
        self.connected = True
        self.next_attempt = self._now()
        self.state = 'reconciling'

    def disconnect(self):
        self.connected = False
        self._invalidate('disconnected', self.last_clock if math.isfinite(self.last_clock) else 0)

    def snapshot(self):
        return Snapshot(self.state, self.desired, self.transmitted, self.acknowledged)

    def tick(self, desired):
        if desired not in ('ON', 'OFF'):
            raise ValueError('invalid_demand')
        now = self._now()
        changed = desired != self.desired
        self.desired = desired
        if not self.connected:
            return b''
        if changed and self.pending and self.pending[0] == 'SET':
            self._invalidate('demand_changed_pending', now)
        if self.pending:
            if now >= self.pending[-1]:
                self._invalidate('response_timeout', now)
            return b''
        if self.session is None:
            if now < self.next_attempt:
                return b''
            session = self.token_factory()
            if not isinstance(session, str) or not TOKEN.fullmatch(session):
                raise ValueError('invalid_session_factory')
            self.session = session
            self.sequence = 0
            self.state = 'identifying'
            self.pending = ('HELLO', None, now + 1)
            return encode('HELLO', session)
        if self.state == 'identified':
            self.pending = ('SYNC', None, now + 1)
            self.state = 'reconciling'
            return encode('SYNC', self.session, self.boot)
        if self.state != 'ready':
            return b''
        kind = 'SET' if self.acknowledged != desired else 'PING'
        if kind == 'PING' and now - self.last_activity < .5:
            return b''
        if self.sequence == MAX_SEQUENCE:
            self._invalidate('sequence_exhausted', now)
            return b''
        self.sequence += 1
        self.pending = (kind, (self.sequence, desired), now + 1)
        if kind == 'SET':
            self.transmitted = desired  # emitted bytes only, not physical confirmation
            self.acknowledged = None
            return encode(kind, self.session, self.boot, self.sequence, desired)
        return encode(kind, self.session, self.boot, self.sequence)

    def feed(self, data):
        now = self._now()
        if not self.connected:
            return
        for p in self.framer.feed(data):
            if p[1] not in ('ID', 'READY', 'ACK', 'PONG', 'FAULT'):
                continue
            if p[2] != self.session:
                continue
            kind = p[1]
            if kind == 'FAULT' and p[3] == self.boot:
                self._invalidate('device_watchdog', now)
                break
            if not self.pending:
                continue
            if now >= self.pending[-1]:
                self._invalidate('late_response', now)
                break
            request, detail, _deadline = self.pending
            accepted = False
            if request == 'HELLO' and kind == 'ID':
                self.boot = p[3]
                self.state = 'identified'
                accepted = True
            elif p[3] == self.boot:
                if request == 'SYNC' and kind == 'READY':
                    self.state = 'ready'
                    accepted = True
                elif request == 'SET' and kind == 'ACK' and (int(p[4]), p[5]) == detail:
                    self.acknowledged = p[5]
                    accepted = True
                elif request == 'PING' and kind == 'PONG' and int(p[4]) == detail[0]:
                    accepted = True
            if accepted:
                self.pending = None
                self.last_activity = now
                self.events.append('accepted_' + kind.lower())


class Emulator:
    """Candidate peer: logical command acceptance ONLY, no GPIO/physical model.

    Software watchdog is 3 seconds. Reset requires a fresh boot identifier supplied
    by the caller (random by default). HELLO always invalidates previous command.
    """
    def __init__(self, clock=time.monotonic, boot_factory=None):
        self.clock = clock
        self.boot_factory = boot_factory or (lambda: secrets.token_hex(8).upper())
        self.reset()

    def reset(self):
        self.boot = self.boot_factory()
        if not TOKEN.fullmatch(self.boot):
            raise ValueError('invalid_boot_factory')
        self.session = None
        self.ready = False
        self.logical = 'ON'
        self.sequence = 0
        self.last_kind = self.last_command = None
        self.last_activity = self.clock()
        self.framer = Framer()

    def tick(self):
        if self.ready and self.clock() - self.last_activity >= 3:
            fault = encode('FAULT', self.session, self.boot, 'WATCHDOG')
            self.session = None
            self.ready = False
            self.logical = 'ON'
            return fault
        return b''

    def feed(self, data):
        # Expiration is evaluated BEFORE accepting any buffered command.
        reply = bytearray(self.tick())
        for p in self.framer.feed(data):
            kind = p[1]
            if kind == 'HELLO':
                self.session, self.ready, self.sequence = p[2], False, 0
                self.logical = 'ON'
                self.last_kind = self.last_command = None
                reply.extend(encode('ID', self.session, self.boot, 'TGESP32-CANDIDATE', 'UNCOMMISSIONED'))
            elif p[2] == self.session and p[3] == self.boot:
                if kind == 'SYNC' and not self.ready:
                    self.ready = True
                    self.last_activity = self.clock()
                    reply.extend(encode('READY', self.session, self.boot))
                elif kind in ('SET', 'PING') and self.ready:
                    sequence = int(p[4])
                    if sequence <= self.sequence:
                        # Identical latest SET can be acknowledged, but cannot renew lease.
                        if (sequence == self.sequence and kind == self.last_kind == 'SET'
                                and p[5] == self.last_command):
                            reply.extend(encode('ACK', self.session, self.boot, sequence, p[5]))
                        continue
                    self.sequence = sequence
                    self.last_kind = kind
                    self.last_activity = self.clock()
                    if kind == 'SET':
                        self.logical = self.last_command = p[5]
                        reply.extend(encode('ACK', self.session, self.boot, sequence, p[5]))
                    else:
                        reply.extend(encode('PONG', self.session, self.boot, sequence))
        return bytes(reply)
