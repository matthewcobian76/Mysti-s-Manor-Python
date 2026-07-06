from dataclasses import dataclass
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