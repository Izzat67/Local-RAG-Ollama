"""The seeded mock users. DEV ONLY: they share MOCK_OKTA_DEV_PASSWORD."""

from dataclasses import dataclass


@dataclass(frozen=True)
class User:
    sub: str
    email: str
    name: str
    groups: tuple[str, ...]


USERS = (
    User("00u-alice", "alice@example.com", "Alice Admin", ("Admins",)),
    User("00u-bob", "bob@example.com", "Bob User", ("Users",)),
    User("00u-carol", "carol@example.com", "Carol User", ("Users",)),
)
BY_EMAIL = {user.email: user for user in USERS}
BY_SUB = {user.sub: user for user in USERS}
