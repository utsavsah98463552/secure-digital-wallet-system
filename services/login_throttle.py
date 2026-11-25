import math
import threading
import time


class LoginThrottle:
    """Per-account brute-force protection (Week 8 security hardening).

    Failed password and OTP attempts are counted per (lower-cased) username.
    After `max_attempts` failures within `window_seconds` the account is locked
    for `lockout_seconds`. Usernames that do not exist are throttled the same
    way, so a lockout never reveals whether an account exists.

    State is held in process memory: suitable for this single-process
    prototype. A multi-instance deployment would move it to Redis or the DB.
    """

    def __init__(self, max_attempts=5, window_seconds=900, lockout_seconds=900, clock=time.time):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.lockout_seconds = lockout_seconds
        self._clock = clock
        self._failures = {}       # key -> list[timestamp]
        self._locked_until = {}   # key -> timestamp
        self._lock = threading.Lock()

    @staticmethod
    def _key(username):
        return (username or '').strip().lower()

    def seconds_remaining(self, username):
        """Seconds left on an active lockout, or 0 if the account is not locked."""
        key = self._key(username)
        with self._lock:
            until = self._locked_until.get(key, 0)
            remaining = until - self._clock()
            if remaining <= 0:
                self._locked_until.pop(key, None)
                return 0
            return math.ceil(remaining)

    def is_locked(self, username):
        return self.seconds_remaining(username) > 0

    def record_failure(self, username):
        """Register a failed attempt. Returns True if this failure triggered a lockout."""
        key = self._key(username)
        now = self._clock()
        with self._lock:
            recent = [t for t in self._failures.get(key, []) if now - t < self.window_seconds]
            recent.append(now)
            if len(recent) >= self.max_attempts:
                self._locked_until[key] = now + self.lockout_seconds
                self._failures.pop(key, None)
                return True
            self._failures[key] = recent
            return False

    def record_success(self, username):
        key = self._key(username)
        with self._lock:
            self._failures.pop(key, None)
            self._locked_until.pop(key, None)
