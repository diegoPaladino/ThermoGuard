"""Deterministic in-memory commissioning rehearsal; no device access."""
from .link import Host, Emulator, encode


def rehearse():
    """Return fixed diagnostic outcomes or raise on a failed software invariant."""
    now = [10.]
    serial = [0]
    def token():
        serial[0] += 1
        return f'{serial[0]:016X}'
    clock = lambda: now[0]
    host, device = Host(clock, token), Emulator(clock, token)
    results = []
    def check(condition, code):
        if not condition:
            raise AssertionError(code)
        results.append(code)
    def exchange(demand='ON', cycles=4):
        for _ in range(cycles):
            host.feed(device.feed(host.tick(demand)))
            now[0] += .1
    host.connect()
    exchange()
    check(host.snapshot().acknowledged == 'ON', 'identity_session_ack')
    check(host.snapshot().physical == 'unknown', 'physical_unknown')
    exchange('OFF')
    old = encode('SET', host.session, host.boot, host.sequence, 'OFF')
    exchange('ON')
    device.feed(old)
    check(device.logical == 'ON', 'obsolete_command_rejected')
    host.disconnect()
    now[0] += 3.1
    device.tick()
    check(not device.ready and device.logical == 'ON', 'watchdog_expired')
    host.connect()
    exchange()
    check(host.acknowledged == 'ON', 'interruption_recovered')
    device.reset()
    now[0] += .6
    host.tick('ON')  # PING lost at reset
    now[0] += 1.1
    host.tick('ON')
    now[0] += 1.1
    exchange()
    check(host.acknowledged == 'ON', 'reset_reconciled')
    packet = host.tick('OFF')
    device.feed(packet)  # deliberately lose ACK
    now[0] += 1.1
    host.tick('ON')
    check(host.acknowledged is None, 'missing_ack_unknown')
    now[0] += 1.1
    exchange()
    check(host.acknowledged == 'ON', 'current_demand_recovered')
    device.feed(b'X' * 200 + b'\nON\nTG9 BAD\n')
    check(device.framer.errors >= 3 and device.logical == 'ON', 'malformed_rejected')
    check(not host.snapshot().native_enabled, 'native_activation_blocked')
    return tuple(results)


if __name__ == '__main__':
    for result in rehearse():
        print('PASS:', result)
    print('Memory rehearsal only; physical state unknown; native serial blocked.')
