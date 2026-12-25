"""Sign-in and sessions. Storage is passed in, so the rules are testable without a database."""
import hashlib
import secrets
from dataclasses import dataclass

from creditmind.auth.passwords import hash_password, verify_password

OFFICER, AUDITOR = "officer", "auditor"
ROLES = (OFFICER, AUDITOR)
MAX_FAILURES, LOCK_MINUTES = 5, 15
SESSION_HOURS, IDLE_MINUTES = 8, 30


@dataclass(frozen=True)
class User:
    name: str
    role: str


def _digest(token: str) -> str:
    # only a hash is stored: a leaked database cannot be used to sign in
    return hashlib.sha256(token.encode()).hexdigest()


class AuthService:

    def __init__(self, store):
        self.store = store
        # checked for unknown names, so response time does not reveal which exist
        self._decoy = hash_password(secrets.token_urlsafe(24))

    def sign_in(self, username: str, password: str) -> tuple[str, User] | None:
        """Returns a session token, or None for any failure."""
        name = username.strip().lower()
        # counts the attempt before checking it, so parallel guesses cannot slip past the limit
        account = self.store.register_attempt(name, MAX_FAILURES, LOCK_MINUTES)
        matches = verify_password(password, account["password_hash"] if account else self._decoy)
        if not (account and matches):
            self.store.record_event(name, "sign_in_failed")
            return None
        token = secrets.token_urlsafe(32)
        self.store.clear_attempts(name)
        self.store.create_session(_digest(token), name, SESSION_HOURS)
        self.store.record_event(name, "signed_in")
        return token, User(name, account["role"])

    def user_for(self, token: str | None) -> User | None:
        if not token:
            return None
        found = self.store.touch_session(_digest(token), IDLE_MINUTES)
        return User(found["username"], found["role"]) if found else None

    def sign_out(self, token: str | None) -> None:
        user = self.user_for(token)
        if user:
            self.store.delete_session(_digest(token))
            self.store.record_event(user.name, "signed_out")
