"""Whether a judge may be the parent of a member: the judge compared with the member's emergency contacts and payers
(plans/parent-judge-statistics.md, phase 2). Those are typed freely and can be a grandparent or a neighbour: only a
suggestion, an admin confirms it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

from domain.members.emergency_contacts import phone_digits
from domain.utils import normalize_name

# phone, email: strong matches; name: a weak one
Match = Literal["phone", "email", "name"]
MATCHES_BY_STRENGTH: tuple[Match, ...] = ("phone", "email", "name")


@dataclass(frozen=True)
class PersonKeys:
    """What identifies a person, ready to compare; "" when not known."""
    phone: str
    email: str
    name: str


def person_keys(name: str, phone: str, email: str) -> PersonKeys:
    """The same keys whatever the phone format (+33, 0033, 0) and the order, case and accents of the names."""
    return PersonKeys(phone=phone_digits(phone), email=email.strip().casefold(), name=" ".join(sorted(normalize_name(name).split())))


def strongest_match(person: PersonKeys, other: PersonKeys) -> Optional[Match]:
    """How both look like the same person, None when they don't. Something not known never matches."""
    return next((match for match in MATCHES_BY_STRENGTH if getattr(person, match) and getattr(person, match) == getattr(other, match)), None)
