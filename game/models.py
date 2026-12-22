from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto


class Phase(Enum):
    ROUND = auto()
    SHOP = auto()
    GAME_OVER = auto()


@dataclass(frozen=True)
class CharacterDef:
    """Permanent character data shared by every copy of that character.

    CharacterDef objects live in the catalog and owned pool. They should not
    track per-round state, because several drawn copies of the same character
    can exist at different times.
    """

    name: str
    points: int
    money: int
    negative: bool

    # Character identity fields.
    character_class: str = "Guest"
    archetypes: tuple[str, ...] = ()
    ability_name: str = "None"
    ability_description: str = "No special ability."

    # Shop-only fields.
    # Starting characters can leave these at 0.
    cost: int = 0
    max_owned: int = 0


@dataclass
class CharacterInstance:
    """One drawn copy of a CharacterDef during a round.

    This is where temporary state belongs. For example, if one Haunted Knight
    uses Boot, only that drawn instance becomes exhausted; future Haunted
    Knights created from the same CharacterDef can still use their own ability.
    """

    uid: int
    definition: CharacterDef
    station_id: str | None = None
    ability_used: bool = False

    # Temporary safety for the round, doing this so other pacify copies of characters don't get affected
    pacified: bool = False

    @property
    def name(self) -> str:
        return self.definition.name

    @property
    def points(self) -> int:
        return self.definition.points

    @property
    def money(self) -> int:
        return self.definition.money

    @property
    def negative(self) -> bool:
        return self.definition.negative and not self.pacified

    @property
    def cost(self) -> int:
        return self.definition.cost

    @property
    def max_owned(self) -> int:
        return self.definition.max_owned

    @property
    def character_class(self) -> str:
        return self.definition.character_class

    @property
    def archetypes(self) -> tuple[str, ...]:
        return self.definition.archetypes

    @property
    def ability_name(self) -> str:
        return self.definition.ability_name

    @property
    def ability_description(self) -> str:
        return self.definition.ability_description
    

@dataclass
class StationState:
    """A reserved room slot that can hold a matching character for bonuses."""

    station_id: str
    room_name: str
    label: str
    required_archetypes: tuple[str, ...] = ()
    occupied_uid: int | None = None

    # Passive station bonuses.
    point_bonus_percent: int = 0
    money_bonus_percent: int = 0
    bonus_description: str = "No station bonus."


@dataclass
class RoomState:
    """Runtime state for one manor room."""

    name: str
    capacity: int
    unlocked: bool
    exits: list[str] = field(default_factory=list)
    occupants: list[CharacterInstance] = field(default_factory=list)

    # Used to alternate overflow between exits.
    next_exit_index: int = 0

    def current_size(self) -> int:
        return len(self.occupants)

    def has_space(self) -> bool:
        return self.unlocked and len(self.occupants) < self.capacity

    def clear(self) -> None:
        self.occupants.clear()
