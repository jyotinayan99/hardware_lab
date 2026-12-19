from collections.abc import Callable

from hardwarelab.domain.models import Unauthorised, UserIdentity


class AuthenticationService:
    def __init__(self, lookup: Callable[[str], UserIdentity | None]):
        self._lookup = lookup

    def authenticate(self, credential: str) -> UserIdentity:
        if not isinstance(credential, str) or not credential.strip():
            raise Unauthorised("Missing credential")
        identity = self._lookup(credential)
        if not isinstance(identity, UserIdentity):
            raise Unauthorised("Unrecognised credential")
        return identity
