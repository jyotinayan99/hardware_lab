from dataclasses import dataclass
from enum import Enum, auto


class DomainError(ValueError):
    pass


class InvalidQuantity(DomainError):
    pass


class Unauthorised(DomainError):
    pass


def require_text(value: str, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise DomainError(f"{field} must be nonblank text")


def quantity(value: int, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise InvalidQuantity(f"Expected an integer of at least {minimum}")
    return value


@dataclass(frozen=True)
class ItemType:
    item_id: str
    display_name: str

    def __post_init__(self):
        require_text(self.item_id, "Item ID")
        require_text(self.display_name, "Display name")


class UserRole(Enum):
    CUSTOMER = auto()
    OPERATOR = auto()


@dataclass(frozen=True)
class UserIdentity:
    user_id: str
    role: UserRole

    def __post_init__(self):
        require_text(self.user_id, "User ID")
        if not isinstance(self.role, UserRole):
            raise Unauthorised("Unknown role")


def require_role(user: UserIdentity, role: UserRole) -> None:
    if not isinstance(user, UserIdentity) or user.role is not role:
        raise Unauthorised(f"Requires {role.name} role")
