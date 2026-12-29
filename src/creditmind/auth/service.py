"""Sign-in, sessions and account security. Storage is passed in, so the rules are testable."""
import hashlib
import secrets
import time
from dataclasses import dataclass

from creditmind.auth.passwords import hash_password, verify_password
from creditmind.auth.roles import AUDITOR, OFFICER, ROLES  # noqa: F401 (re-exported)
from creditmind.auth.totp import matching_step, new_secret

MAX_FAILURES, LOCK_MINUTES = 5, 15
SESSION_HOURS, IDLE_MINUTES = 8, 30
RECOVERY_CODES = 8


@dataclass(frozen=True)
class User:
    name: str
    role: str
    two_step: bool = False
    must_change: bool = False  # someone else chose the password


class CodeRequired(Exception):
    """The password was right; a two-step code is also needed."""


def _digest(value: str) -> str:
    # only hashes of tokens and recovery codes are stored: a leaked database cannot use them
    return hashlib.sha256(value.encode()).hexdigest()


def _tidy(code: str) -> str:
    return code.replace(" ", "").replace("-", "").lower()


class AuthService:

    def __init__(self, store, clock=time.time):
        self.store = store
        self.clock = clock
        # checked for unknown names, so response time does not reveal which exist
        self._decoy = hash_password(secrets.token_urlsafe(24))

    def _verify(self, name: str, password: str) -> dict | None:
        """The account if the password is right. Every call counts as an attempt."""
        # counted before checking, so parallel guesses cannot slip past the limit
        account = self.store.register_attempt(name, MAX_FAILURES, LOCK_MINUTES)
        matches = verify_password(password, account["password_hash"] if account else self._decoy)
        return account if account and matches else None

    def _use_code(self, name: str, account: dict, code: str) -> bool:
        code = _tidy(code)
        if code.isascii() and code.isdigit() and len(code) == 6:
            step = matching_step(account["totp_secret"], code, self.clock())
            # each code works once, even within its 30 seconds
            return step is not None and self.store.use_totp_step(name, step)
        if self.store.use_recovery_code(name, _digest(code)):
            self.store.record_event(name, "recovery_code_used")
            return True
        return False

    def sign_in(self, username: str, password: str, code: str | None = None) -> tuple[str, User] | None:
        """A session token, or None for any failure. Raises CodeRequired."""
        name = username.strip().lower()
        account = self._verify(name, password)
        if account and account["totp_enabled"]:
            if not code:
                raise CodeRequired
            if not self._use_code(name, account, code):
                account = None
        if not account:
            self.store.record_event(name, "sign_in_failed")
            return None
        token = secrets.token_urlsafe(32)
        self.store.clear_attempts(name)
        self.store.create_session(_digest(token), name, SESSION_HOURS)
        self.store.record_event(name, "signed_in")
        return token, User(name, account["role"], account["totp_enabled"],
                           account.get("must_change_password", False))

    def user_for(self, token: str | None) -> User | None:
        if not token:
            return None
        found = self.store.touch_session(_digest(token), IDLE_MINUTES)
        if not found:
            return None
        return User(found["username"], found["role"], found["totp_enabled"],
                    found.get("must_change_password", False))

    def sign_out(self, token: str | None) -> None:
        user = self.user_for(token)
        if user:
            self.store.delete_session(_digest(token))
            self.store.record_event(user.name, "signed_out")

    # changes to one's own account: each asks for the password again

    def _confirm(self, name: str, password: str) -> dict | None:
        account = self._verify(name, password)
        if account:
            self.store.clear_attempts(name)
        return account

    def _secured(self, name: str, token: str, event: str) -> None:
        # anyone else signed in as this user is signed out
        self.store.delete_other_sessions(name, _digest(token))
        self.store.record_event(name, event)

    def change_password(self, user: User, token: str, current: str, new: str) -> bool:
        if current == new:
            raise ValueError("Choose a password different from the current one.")
        hashed = hash_password(new)  # raises ValueError if too short
        if not self._confirm(user.name, current):
            return False
        self.store.set_password(user.name, hashed)
        self._secured(user.name, token, "password_changed")
        return True

    def start_two_step(self, user: User, password: str) -> str | None:
        """A new secret to add to an authenticator app; not active until confirmed."""
        if user.two_step:
            raise ValueError("Two-step sign-in is already on.")
        if not self._confirm(user.name, password):
            return None
        secret = new_secret()
        self.store.set_totp(user.name, secret, False, [])
        return secret

    def enable_two_step(self, user: User, token: str, code: str) -> list[str] | None:
        """Turns it on once a code proves the app is set up. Returns recovery codes, once."""
        secret = self.store.pending_totp(user.name)
        step = secret and matching_step(secret, _tidy(code), self.clock())
        if step is None or not secret:
            return None
        codes = [secrets.token_hex(5) for _ in range(RECOVERY_CODES)]
        self.store.set_totp(user.name, secret, True, [_digest(c) for c in codes])
        self.store.use_totp_step(user.name, step)
        self._secured(user.name, token, "two_step_enabled")
        return [f"{c[:5]}-{c[5:]}" for c in codes]

    def disable_two_step(self, user: User, token: str, password: str) -> bool:
        if not self._confirm(user.name, password):
            return False
        self.store.set_totp(user.name, None, False, [])
        self._secured(user.name, token, "two_step_disabled")
        return True
