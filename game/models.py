from dataclasses import dataclass, field
from enum import Enum, auto


class Phase(Enum):
    ROUND = auto()
    SHOP = auto()
    GAME_OVER = auto()


@dataclass(frozen=True)
class CharacterDef:
    name: str
    points: int
    money: int
    negative: bool

    # Shop-only fields.
    # Starting characters can leave these at 0.
    cost: int = 0
    max_owned: int = 0


@dataclass
class RoomState:
    name: str
    capacity: int
    unlocked: bool
    exits: list[str] = field(default_factory=list)
    occupants: list[CharacterDef] = field(default_factory=list)

    # Used to alternate overflow between exits.
    next_exit_index: int = 0

    def current_size(self) -> int:
        return len(self.occupants)

    def has_space(self) -> bool:
        return self.unlocked and len(self.occupants) < self.capacity

    def clear(self) -> None:
        self.occupants.clear()