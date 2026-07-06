from collections import Counter
from random import Random
from typing import Optional

from game.catalog import SHOP_CATALOG, STARTING_POOL_PLAN
from game.models import CharacterDef, Phase, RoomState


class GameState:
    TOTAL_ROUNDS = 10
    NEGATIVE_LIMIT = 3

    SHOP_OPTION_COUNT = 6

    # Kept for older UI compatibility, but now these represent manor upgrades.
    CAPACITY_UPGRADE_COSTS = [50, 75, 100, 125, 125]

    ROOM_UPGRADE_PLAN = [
        {"kind": "unlock", "room": "Kitchen", "cost": 50},
        {"kind": "unlock", "room": "Lounge", "cost": 75},
        {"kind": "expand", "room": "Main Hall", "cost": 100, "amount": 2},
        {"kind": "expand", "room": "Kitchen", "cost": 125, "amount": 2},
        {"kind": "expand", "room": "Lounge", "cost": 125, "amount": 2},
    ]

    ROOM_ORDER = ["Main Hall", "Kitchen", "Lounge"]

    def __init__(self, seed: Optional[int] = None) -> None:
        self.rng = Random(seed)
        self.start_new_game()

    @property
    def characters_in_space(self) -> list[CharacterDef]:
        """Compatibility helper for UI code.

        The game no longer has one shared space, but some UI code still wants
        a single list of all characters currently in the manor.
        """
        return self.all_room_occupants()

    def start_new_game(self) -> None:
        self.current_round = 1

        self.total_score = 0
        self.spendable_points = 0
        self.money = 0
        self.capacity_upgrades_purchased = 0

        self.bust_count = 0
        self.room_clearout_count = 0
        self.successful_round_count = 0
        self.best_round_points = 0
        self.best_round_money = 0

        self.run_draw_counts = Counter()
        self.last_round_draw_counts = Counter()
        self.shop_purchase_counts = Counter()

        self.owned_pool: list[CharacterDef] = []

        for character, count in STARTING_POOL_PLAN:
            for _ in range(count):
                self.owned_pool.append(character)

        self.setup_rooms()

        self.shop_options = self.rng.sample(
            SHOP_CATALOG,
            k=min(self.SHOP_OPTION_COUNT, len(SHOP_CATALOG)),
        )

        self._start_round()

    def expel_room(self, room_name: str) -> str:
        room = self.rooms[room_name]

        expelled_characters = list(room.occupants)

        if not expelled_characters:
            return f"{room.name} reached the danger limit, but no one was there to expel."

        lost_points = sum(character.points for character in expelled_characters)
        lost_money = sum(character.money for character in expelled_characters)

        expelled_count = len(expelled_characters)
        expelled_names = ", ".join(character.name for character in expelled_characters)

        room.clear()

        # Since expelled characters are no longer in the manor,
        # their temporary rewards should no longer be bankable.
        self.round_points = max(0, self.round_points - lost_points)
        self.round_money = max(0, self.round_money - lost_money)

        self.negative_count = self.max_room_negative_count()
        self.room_clearout_count += 1

        return (
            f"Panic in {room.name}! "
            f"{expelled_count} characters were expelled from that room.\n"
            f"Lost temporary rewards from that room: {lost_points} points and ${lost_money}.\n"
            f"Expelled: {expelled_names}"
        )


    def room_negative_count(self, room_name: str) -> int:
        room = self.rooms[room_name]
        return sum(1 for character in room.occupants if character.negative)

    def max_room_negative_count(self) -> int:
        max_count = 0

        for room_name in self.ROOM_ORDER:
            room = self.rooms[room_name]

            if not room.unlocked:
                continue

            max_count = max(max_count, self.room_negative_count(room_name))

        return max_count

    def room_at_negative_limit(self) -> str | None:
        for room_name in self.ROOM_ORDER:
            room = self.rooms[room_name]

            if not room.unlocked:
                continue

            if self.room_negative_count(room_name) >= self.NEGATIVE_LIMIT:
                return room_name

        return None

    # ---------- Room setup and room flow ----------

    def setup_rooms(self) -> None:
        self.rooms: dict[str, RoomState] = {
            "Main Hall": RoomState(
                name="Main Hall",
                capacity=8,
                unlocked=True,
                exits=["Kitchen", "Lounge"],
            ),
            "Kitchen": RoomState(
                name="Kitchen",
                capacity=6,
                unlocked=False,
                exits=[],
            ),
            "Lounge": RoomState(
                name="Lounge",
                capacity=6,
                unlocked=False,
                exits=[],
            ),
        }

        self.update_total_capacity()

    def update_total_capacity(self) -> None:
        self.capacity = sum(
            room.capacity for room in self.rooms.values() if room.unlocked
        )

    def all_room_occupants(self) -> list[CharacterDef]:
        occupants: list[CharacterDef] = []

        for room_name in self.ROOM_ORDER:
            room = self.rooms[room_name]
            if room.unlocked:
                occupants.extend(room.occupants)

        return occupants

    def manor_has_occupants(self) -> bool:
        return any(room.occupants for room in self.rooms.values())

    def can_accept_character(self, room_name: str, visited: Optional[set[str]] = None) -> bool:
        if visited is None:
            visited = set()

        if room_name in visited:
            return False

        visited.add(room_name)

        room = self.rooms[room_name]

        if not room.unlocked:
            return False

        if room.has_space():
            return True

        for exit_name in room.exits:
            if exit_name in self.rooms and self.can_accept_character(exit_name, visited):
                return True

        return False

    def insert_character_into_room(self, room_name: str, character: CharacterDef) -> bool:
        room = self.rooms[room_name]

        if not room.unlocked:
            return False

        # Occupants are stored from entry side to exit side.
        # New characters enter at the front.
        # If the room overflows, the character at the exit side gets pushed out.
        room.occupants.insert(0, character)

        if len(room.occupants) <= room.capacity:
            return True

        pushed_character = room.occupants.pop()

        exit_name = self.choose_overflow_exit(room)

        if exit_name is None:
            # Safety fallback. This should be avoided by can_accept_character().
            room.occupants.append(pushed_character)
            return False

        return self.insert_character_into_room(exit_name, pushed_character)

    def choose_overflow_exit(self, room: RoomState) -> Optional[str]:
        valid_exits = [
            exit_name
            for exit_name in room.exits
            if exit_name in self.rooms and self.can_accept_character(exit_name)
        ]

        if not valid_exits:
            return None

        choice_index = room.next_exit_index % len(valid_exits)
        chosen_exit = valid_exits[choice_index]

        room.next_exit_index = (choice_index + 1) % len(valid_exits)

        return chosen_exit

    def reset_room_occupants_for_round(self) -> None:
        for room in self.rooms.values():
            room.clear()

            # This makes the first overflow direction a 50/50-style choice
            # when two exits are available, then alternates afterward.
            if room.exits:
                room.next_exit_index = self.rng.randrange(len(room.exits))

    # ---------- Round flow ----------

    def _start_round(self) -> None:
        self.phase = Phase.ROUND

        self.round_points = 0
        self.round_money = 0
        self.negative_count = 0

        self.round_draw_counts = Counter()

        self.reset_room_occupants_for_round()

        # Limited-copy draw pool for the current round.
        # Each round starts with a fresh copy of the owned pool.
        self.round_draw_pool = list(self.owned_pool)

        self.update_total_capacity()

    def draw_character(self) -> str:
        if self.phase != Phase.ROUND:
            return "You can only draw during a round."

        if not self.can_accept_character("Main Hall"):
            return self.bank_round(
                "No room in the manor can accept another character, so the round was banked automatically."
            )

        if not self.round_draw_pool:
            return self.bank_round(
                "No characters remain in the draw pool, so the round was banked automatically."
            )

        index = self.rng.randrange(len(self.round_draw_pool))
        character = self.round_draw_pool.pop(index)

        placed_successfully = self.insert_character_into_room("Main Hall", character)

        if not placed_successfully:
            self.round_draw_pool.append(character)
            return self.bank_round(
                "No valid overflow path was available, so the round was banked automatically."
            )

        self.round_points += character.points
        self.round_money += character.money

        self.round_draw_counts[character.name] += 1
        self.run_draw_counts[character.name] += 1

        if character.negative:
            character_message = f"{character.name} entered the manor. They are NEGATIVE."
        else:
            character_message = f"{character.name} entered the manor."

        self.negative_count = self.max_room_negative_count()

        danger_room = self.room_at_negative_limit()
        if danger_room is not None:
            expel_message = self.expel_room(danger_room)

            return (
                character_message
                + "\n"
                + expel_message
                + f"\nCurrent round after expulsion: {self.round_points} points, ${self.round_money}."
            )

        if not self.can_accept_character("Main Hall"):
            return character_message + "\n" + self.bank_round(
                "The manor is full, so the round was banked automatically."
            )

        return (
            f"{character_message} "
            f"Current round: {self.round_points} points, ${self.round_money}."
        )

    def bank_round(self, reason: str = "You ended the round safely.") -> str:
        if self.phase != Phase.ROUND:
            return "You can only bank during a round."

        if not self.manor_has_occupants():
            return "Draw at least one character before banking."

        banked_points = self.round_points
        banked_money = self.round_money

        self.total_score += banked_points
        self.spendable_points += banked_points
        self.money += banked_money

        self.successful_round_count += 1

        if banked_points > self.best_round_points:
            self.best_round_points = banked_points
            self.best_round_money = banked_money

        return self._finish_round(
            f"{reason} Banked {banked_points} points and ${banked_money}."
        )

    def bust_round(self, room_name: str | None = None) -> str:
        self.bust_count += 1

        if room_name is None:
            message = "Bust! Three negative characters entered. Temporary rewards were lost."
        else:
            message = (
                f"Bust! {room_name} reached "
                f"{self.NEGATIVE_LIMIT} negative characters. "
                "Temporary rewards were lost."
            )

        return self._finish_round(message)

    def _finish_round(self, message: str) -> str:
        self.last_round_draw_counts = self.round_draw_counts.copy()
        self.round_draw_pool = []

        if self.current_round >= self.TOTAL_ROUNDS:
            self.phase = Phase.GAME_OVER
            return message + "\nGame over!"

        self.phase = Phase.SHOP
        return message + "\nShop is open."

    def continue_to_next_round(self) -> str:
        if self.phase != Phase.SHOP:
            return "You can only continue from the shop."

        self.current_round += 1
        self._start_round()

        return f"Round {self.current_round} begins."

    # ---------- Shop ----------

    def buy_shop_character(self, shop_index: int) -> str:
        if self.phase != Phase.SHOP:
            return "You can only buy characters in the shop."

        if shop_index < 0 or shop_index >= len(self.shop_options):
            return "Invalid shop option."

        character = self.shop_options[shop_index]
        owned = self.shop_purchase_counts[character.name]

        if owned >= character.max_owned:
            return f"{character.name} is already maxed out."

        if self.spendable_points < character.cost:
            return f"Not enough points to buy {character.name}."

        self.spendable_points -= character.cost
        self.shop_purchase_counts[character.name] += 1
        self.owned_pool.append(character)

        return (
            f"Purchased {character.name}. "
            f"Copies bought: {self.shop_purchase_counts[character.name]} / {character.max_owned}."
        )

    def next_room_upgrade(self) -> Optional[dict]:
        if self.capacity_upgrades_purchased >= len(self.ROOM_UPGRADE_PLAN):
            return None

        return self.ROOM_UPGRADE_PLAN[self.capacity_upgrades_purchased]

    def next_room_upgrade_cost(self) -> Optional[int]:
        upgrade = self.next_room_upgrade()

        if upgrade is None:
            return None

        return int(upgrade["cost"])

    def next_room_upgrade_label(self) -> str:
        upgrade = self.next_room_upgrade()

        if upgrade is None:
            return "Manor fully upgraded"

        room_name = str(upgrade["room"])

        if upgrade["kind"] == "unlock":
            return f"Unlock {room_name}"

        amount = int(upgrade["amount"])
        return f"Expand {room_name} +{amount}"

    def upgrade_capacity(self) -> str:
        if self.phase != Phase.SHOP:
            return "You can only upgrade the manor in the shop."

        upgrade = self.next_room_upgrade()

        if upgrade is None:
            return "The manor is already fully upgraded."

        cost = int(upgrade["cost"])

        if self.money < cost:
            return f"Not enough money. Need ${cost}."

        self.money -= cost
        room_name = str(upgrade["room"])
        room = self.rooms[room_name]

        if upgrade["kind"] == "unlock":
            room.unlocked = True
            message = f"{room_name} unlocked."

        elif upgrade["kind"] == "expand":
            amount = int(upgrade["amount"])
            room.capacity += amount
            message = f"{room_name} expanded by {amount} spaces."

        else:
            message = "Unknown manor upgrade."

        self.capacity_upgrades_purchased += 1
        self.update_total_capacity()

        return f"{message} Total manor capacity is now {self.capacity}."

    # ---------- Reports and helpers ----------

    def pool_counts(self, pool: list[CharacterDef]) -> Counter:
        return Counter(character.name for character in pool)

    def negative_count_in_pool(self, pool: list[CharacterDef]) -> int:
        return sum(1 for character in pool if character.negative)

    def room_report(self) -> str:
        lines: list[str] = []

        lines.append("Rooms:")
        for room_name in self.ROOM_ORDER:
            room = self.rooms[room_name]

            if not room.unlocked:
                lines.append(f"  {room.name}: LOCKED")
                continue

            if room.occupants:
                names = ", ".join(character.name for character in room.occupants)
            else:
                names = "Empty"

            negatives = self.room_negative_count(room_name)

            lines.append(
                f"  {room.name}: {len(room.occupants)}/{room.capacity} | "
                f"Negatives: {negatives}/{self.NEGATIVE_LIMIT} | {names}"
            )

        return "\n".join(lines)

    def pool_report(self) -> str:
        owned_counts = self.pool_counts(self.owned_pool)
        remaining_counts = self.pool_counts(self.round_draw_pool)

        lines: list[str] = []

        lines.append("Character Pool / Odds")
        lines.append("-" * 40)
        lines.append(f"Owned copies: {len(self.owned_pool)}")
        lines.append(f"Owned negative copies: {self.negative_count_in_pool(self.owned_pool)}")

        if self.phase == Phase.ROUND:
            remaining_total = len(self.round_draw_pool)
            remaining_negative = self.negative_count_in_pool(self.round_draw_pool)

            negative_chance = 0.0
            if remaining_total > 0:
                negative_chance = remaining_negative / remaining_total * 100

            lines.append(f"Remaining this round: {remaining_total}")
            lines.append(f"Remaining negative copies: {remaining_negative}")
            lines.append(f"Current negative chance: {negative_chance:.1f}%")
        else:
            starting_negative_chance = (
                self.negative_count_in_pool(self.owned_pool) / len(self.owned_pool) * 100
            )
            lines.append(f"Next round starting negative chance: {starting_negative_chance:.1f}%")

        lines.append("")

        for name in sorted(owned_counts):
            owned = owned_counts[name]
            remaining = remaining_counts.get(name, 0)

            chance_now = 0.0
            if self.phase == Phase.ROUND and len(self.round_draw_pool) > 0:
                chance_now = remaining / len(self.round_draw_pool) * 100

            pulled_this_round = self.round_draw_counts.get(name, 0)
            pulled_last_round = self.last_round_draw_counts.get(name, 0)
            pulled_this_run = self.run_draw_counts.get(name, 0)

            lines.append(
                f"{name}: owned x{owned}, remaining x{remaining}, "
                f"chance now {chance_now:.1f}%"
            )
            lines.append(
                f"  Pulled this round x{pulled_this_round}, "
                f"last round x{pulled_last_round}, run total x{pulled_this_run}"
            )

        return "\n".join(lines)

    def shop_report(self) -> str:
        lines: list[str] = []

        lines.append("Shop")
        lines.append("-" * 40)
        lines.append(f"Spendable Points: {self.spendable_points}")
        lines.append(f"Money: ${self.money}")
        lines.append("")

        for index, character in enumerate(self.shop_options, start=1):
            owned = self.shop_purchase_counts[character.name]
            trait = "NEGATIVE" if character.negative else "SAFE"

            lines.append(
                f"{index}. {character.name} | "
                f"Cost: {character.cost} pts | "
                f"Owned: {owned}/{character.max_owned} | "
                f"+{character.points} pts, +${character.money} | {trait}"
            )

        lines.append("")

        upgrade = self.next_room_upgrade()

        if upgrade is None:
            lines.append("Manor fully upgraded.")
        else:
            lines.append(
                f"Next manor upgrade: {self.next_room_upgrade_label()} | "
                f"Cost: ${self.next_room_upgrade_cost()}"
            )

        return "\n".join(lines)

    def round_report(self) -> str:
        lines: list[str] = []

        lines.append(f"Round {self.current_round}/{self.TOTAL_ROUNDS}")
        lines.append("-" * 40)
        lines.append(
            f"Score: {self.total_score} | "
            f"Points: {self.spendable_points} | "
            f"Money: ${self.money}"
        )
        lines.append(
            f"Total Manor Capacity: {self.capacity} | "
            f"Highest Room Negatives: {self.negative_count}/{self.NEGATIVE_LIMIT}"
        )
        lines.append(
            f"Current round rewards: {self.round_points} points, ${self.round_money}"
        )
        lines.append("")
        lines.append(self.room_report())

        return "\n".join(lines)

    def game_over_report(self) -> str:
        most_drawn = self.run_draw_counts.most_common(1)

        if most_drawn:
            most_drawn_text = f"{most_drawn[0][0]} x{most_drawn[0][1]}"
        else:
            most_drawn_text = "None"

        lines = [
            "Run Complete!",
            "-" * 40,
            f"Final Score: {self.total_score}",
            f"Spendable Points Left: {self.spendable_points}",
            f"Money Left: ${self.money}",
            f"Final Manor Capacity: {self.capacity}",
            "",
            f"Total Character Copies Owned: {len(self.owned_pool)}",
            f"Negative Copies Owned: {self.negative_count_in_pool(self.owned_pool)}",
            f"Successful Rounds: {self.successful_round_count}",
            f"Room Clear-outs: {self.room_clearout_count}",
            f"Full Busts: {self.bust_count}",
            "",
            f"Best Banked Round: {self.best_round_points} points, ${self.best_round_money}",
            f"Most Drawn Character: {most_drawn_text}",
        ]

        return "\n".join(lines)