from game.models import CharacterDef


# Starting pool:
# 10 total copies
# 6 safe copies
# 4 negative copies
STARTING_POOL_PLAN = [
    (CharacterDef("Polite Guest", 10, 5, False), 2),
    (CharacterDef("Curious Tourist", 5, 15, False), 2),
    (CharacterDef("House Musician", 15, 8, False), 2),
    (CharacterDef("Mischief Goblin", 25, 10, True), 2),
    (CharacterDef("Cursed Doll", 35, 0, True), 2),
]


SHOP_CATALOG = [
    CharacterDef("Noble Guest", 40, 25, False, cost=80, max_owned=8),
    CharacterDef("Coin Collector", 10, 60, False, cost=100, max_owned=6),
    CharacterDef("Haunted Knight", 90, 50, True, cost=75, max_owned=4),
    CharacterDef("Manor Butler", 25, 20, False, cost=60, max_owned=10),
    CharacterDef("Treasure Hunter", 20, 80, False, cost=120, max_owned=5),
    CharacterDef("Ghost Child", 55, 5, True, cost=45, max_owned=5),
    CharacterDef("Royal Heir", 100, 20, False, cost=150, max_owned=3),
    CharacterDef("Cursed Merchant", 35, 100, True, cost=90, max_owned=3),
    CharacterDef("Mirror Twins", 30, 30, False, cost=95, max_owned=6),
    CharacterDef("Cursed Chef", 70, 20, True, cost=65, max_owned=4),
    CharacterDef("Quiet Librarian", 20, 10, False, cost=40, max_owned=10),
    CharacterDef("Gem Appraiser", 15, 90, False, cost=130, max_owned=4),
    CharacterDef("Possessed Painter", 85, 35, True, cost=100, max_owned=3),
    CharacterDef("Old Friend", 5, 5, False, cost=25, max_owned=12),
]