from collections import Counter
from random import Random
from typing import Optional

from game.catalog import SHOP_CATALOG, STARTING_POOL_PLAN
from game.models import CharacterDef, Phase


class GameState:
    TOTAL_ROUNDS = 10
    STARTING_CAPACITY = 5
    NEGATIVE_LIMIT = 3

    SHOP_OPTION_COUNT = 6
    CAPACITY_UPGRADE_COSTS = [50, 100, 175, 275, 400]

    def __init__(self, seed: Optional[int] = None) -> None:
        self.rng = Random(seed)
        self.start_new_game()

    def start_new_game(self) -> None:
        self.current_round = 1
        self.capacity = self.STARTING_CAPACITY

        self.total_score = 0
        self.spendable_points = 0
        self.money = 0
        self.capacity_upgrades_purchased = 0

        self.bust_count = 0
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

        self.shop_options = self.rng.sample(
            SHOP_CATALOG,
            k=min(self.SHOP_OPTION_COUNT, len(SHOP_CATALOG)),
        )

        self._start_round()

    def _start_round(self) -> None:
        self.phase = Phase.ROUND

        self.round_points = 0
        self.round_money = 0
        self.negative_count = 0

        self.characters_in_space: list[CharacterDef] = []
        self.round_draw_counts = Counter()

        # Limited-copy draw pool for the current round.
        # Each round starts with a fresh copy of the owned pool.
        self.round_draw_pool = list(self.owned_pool)

    def draw_character(self) -> str:
        if self.phase != Phase.ROUND:
            return "You can only draw during a round."

        if len(self.characters_in_space) >= self.capacity:
            return self.bank_round(
                "The space was already full, so the round was banked automatically."
            )

        if not self.round_draw_pool:
            return self.bank_round(
                "No characters remain in the draw pool, so the round was banked automatically."
            )

        index = self.rng.randrange(len(self.round_draw_pool))
        character = self.round_draw_pool.pop(index)

        self.characters_in_space.append(character)
        self.round_points += character.points
        self.round_money += character.money

        self.round_draw_counts[character.name] += 1
        self.run_draw_counts[character.name] += 1

        if character.negative:
            self.negative_count += 1

        if self.negative_count >= self.NEGATIVE_LIMIT:
            return self.bust_round()

        if len(self.characters_in_space) >= self.capacity:
            return self.bank_round(
                "The space reached max capacity, so the round was banked automatically."
            )

        return (
            f"{character.name} entered. "
            f"Current round: {self.round_points} points, ${self.round_money}."
        )

    def bank_round(self, reason: str = "You ended the round safely.") -> str:
        if self.phase != Phase.ROUND:
            return "You can only bank during a round."

        if not self.characters_in_space:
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

    def bust_round(self) -> str:
        self.bust_count += 1

        return self._finish_round(
            "Bust! Three negative characters entered. Temporary rewards were lost."
        )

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

    def upgrade_capacity(self) -> str:
        if self.phase != Phase.SHOP:
            return "You can only upgrade capacity in the shop."

        if self.capacity_upgrades_purchased >= len(self.CAPACITY_UPGRADE_COSTS):
            return "Capacity is already fully upgraded."

        cost = self.CAPACITY_UPGRADE_COSTS[self.capacity_upgrades_purchased]

        if self.money < cost:
            return f"Not enough money. Need ${cost}."

        self.money -= cost
        self.capacity += 1
        self.capacity_upgrades_purchased += 1

        return f"Capacity upgraded to {self.capacity}."

    def pool_counts(self, pool: list[CharacterDef]) -> Counter:
        return Counter(character.name for character in pool)

    def negative_count_in_pool(self, pool: list[CharacterDef]) -> int:
        return sum(1 for character in pool if character.negative)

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

        if self.capacity_upgrades_purchased < len(self.CAPACITY_UPGRADE_COSTS):
            cost = self.CAPACITY_UPGRADE_COSTS[self.capacity_upgrades_purchased]
            lines.append(f"Capacity upgrade cost: ${cost}")
        else:
            lines.append("Capacity fully upgraded.")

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
            f"Space: {len(self.characters_in_space)}/{self.capacity} | "
            f"Negatives: {self.negative_count}/{self.NEGATIVE_LIMIT}"
        )
        lines.append(
            f"Current round rewards: {self.round_points} points, ${self.round_money}"
        )

        if self.characters_in_space:
            names = ", ".join(character.name for character in self.characters_in_space)
        else:
            names = "None"

        lines.append(f"Characters in space: {names}")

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
            f"Final Capacity: {self.capacity}",
            "",
            f"Total Character Copies Owned: {len(self.owned_pool)}",
            f"Negative Copies Owned: {self.negative_count_in_pool(self.owned_pool)}",
            f"Successful Rounds: {self.successful_round_count}",
            f"Busts: {self.bust_count}",
            "",
            f"Best Banked Round: {self.best_round_points} points, ${self.best_round_money}",
            f"Most Drawn Character: {most_drawn_text}",
        ]

        return "\n".join(lines)