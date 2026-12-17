"""Deterministic conservative demand policy, independent of physical actuation."""
from dataclasses import dataclass
from enum import Enum
import math
import time
from typing import Callable


def _finite_number(value):
    try:
        return (not isinstance(value, bool) and isinstance(value, (int, float))
                and math.isfinite(value))
    except OverflowError:
        return False


class ThermalState(str, Enum):
    FAIL_ON = "fail_on"
    ON = "on"
    OFF_PENDING = "off_pending"
    OFF = "off"


@dataclass(frozen=True)
class Sample:
    celsius: float
    timestamp: float  # Same monotonic time domain as the engine.


@dataclass(frozen=True)
class Policy:
    on_c: float = 70.0
    off_factor: float = 0.714
    off_c: float | None = None
    off_delay: float = 60.0
    freshness_timeout: float = 5.0
    minimum_c: float = 0.0
    maximum_c: float = 150.0

    @property
    def off_threshold(self):
        return self.on_c * self.off_factor if self.off_c is None else self.off_c

    def __post_init__(self):
        values = (self.on_c, self.off_factor, self.off_delay, self.freshness_timeout,
                  self.minimum_c, self.maximum_c)
        if self.off_c is not None:
            values += (self.off_c,)
        if any(not _finite_number(x) for x in values):
            raise ValueError("Policy values must be finite numbers")
        if not (0 < self.off_factor < 1 and self.off_delay > 0 and self.freshness_timeout > 0
                and self.minimum_c <= self.off_threshold < self.on_c <= self.maximum_c):
            raise ValueError("Invalid thresholds, delay or freshness timeout")


@dataclass(frozen=True)
class DemandSnapshot:
    sample: Sample | None
    validity: str
    state: ThermalState
    desired_command: str
    revision: int
    session: int
    ready: bool
    below_since: float | None
    reason: str


class DemandEngine:
    """Single-worker evaluator. Provider failures are sanitized and fail ON.

    Continuity means observed fresh samples at gaps <= freshness_timeout;
    this cannot prove temperatures between samples or physical safety.
    """
    def __init__(self, provider: Callable[[], Sample | None], *,
                 policy: Policy = Policy(), clock: Callable[[], float] = time.monotonic):
        self.provider, self.policy, self.clock = provider, policy, clock
        self._revision = self._configuration = 0
        self._context = None
        self._last_now = self._last_sample_time = self._last_valid_at = None
        self._below_since = None
        self._desired = "ON"
        self._snapshot = DemandSnapshot(None, "missing", ThermalState.FAIL_ON, "ON", 0,
                                        0, False, None, "startup")

    def snapshot(self):
        return self._snapshot

    def configure(self, policy: Policy):
        if not isinstance(policy, Policy):
            raise TypeError("Expected a validated Policy")
        self.policy = policy
        self._configuration += 1
        self._revision += 1
        self._below_since = self._last_valid_at = None
        self._desired = "ON"
        old = self._snapshot
        self._snapshot = DemandSnapshot(old.sample, "reevaluation_required", ThermalState.FAIL_ON,
                                        "ON", self._revision, old.session, False, None,
                                        "configuration_changed")

    def evaluate(self, *, ready: bool, session: int) -> DemandSnapshot:
        now = self.clock()
        clock_ok = _finite_number(now) and (self._last_now is None or now >= self._last_now)
        sample = None
        validity = "valid"
        try:
            sample = self.provider()
        except Exception:
            validity = "provider_error"
        if validity == "valid":
            if sample is None:
                validity = "missing"
            elif (not isinstance(sample, Sample)
                  or any(not _finite_number(v) for v in (sample.celsius, sample.timestamp))
                  or not self.policy.minimum_c <= sample.celsius <= self.policy.maximum_c):
                validity = "invalid"
                sample = None
            elif not clock_ok:
                validity = "clock_inconsistent"
            elif sample.timestamp > now:
                validity = "future_sample"
            elif now - sample.timestamp > self.policy.freshness_timeout:
                validity = "stale"
            elif self._last_sample_time is not None and sample.timestamp < self._last_sample_time:
                validity = "out_of_order"
        if not clock_ok:
            validity = "clock_inconsistent"
        else:
            self._last_now = now
        valid = validity == "valid"
        context = (ready, session, self._configuration, valid)
        changed = context != self._context
        gap = (valid and self._last_valid_at is not None
               and now - self._last_valid_at > self.policy.freshness_timeout)
        if changed or gap:
            self._below_since = None
            self._desired = "ON"
        if valid:
            self._last_sample_time = sample.timestamp
            self._last_valid_at = now
        else:
            self._last_valid_at = None
        desired = self._desired
        if not valid or not ready:
            desired = "ON"
            state = ThermalState.FAIL_ON
            reason = validity if not valid else "session_unready"
            self._below_since = None
        elif sample.celsius >= self.policy.on_c:
            desired, state, reason = "ON", ThermalState.ON, "hot"
            self._below_since = None
        elif sample.celsius <= self.policy.off_threshold:
            if desired == "OFF":
                state, reason = ThermalState.OFF, "below_threshold"
            else:
                if self._below_since is None:
                    self._below_since = now
                if now - self._below_since >= self.policy.off_delay:
                    desired, state, reason = "OFF", ThermalState.OFF, "continuous_cold"
                else:
                    desired, state, reason = "ON", ThermalState.OFF_PENDING, "cold_countdown"
        else:
            self._below_since = None
            state = ThermalState.OFF if desired == "OFF" else ThermalState.ON
            reason = "hysteresis_band"
        if changed or desired != self._snapshot.desired_command or gap:
            self._revision += 1
        self._desired, self._context = desired, context
        self._snapshot = DemandSnapshot(sample, validity, state, desired, self._revision,
                                        session, ready, self._below_since, reason)
        return self._snapshot
