from collections import Counter
from email.mime import message
from operator import index
from random import Random
from typing import Optional

from game.catalog import SHOP_CATALOG, STARTING_POOL_PLAN
from game.models import CharacterDef, CharacterInstance, Phase, RoomState, StationState


class GameState:
    """Owns the gameplay rules and round state for Mysti's Manor.

    The Pygame layer should ask GameState what is legal, then call one of the
    action methods here. Keeping the rules in this class prevents the UI from
    becoming the source of truth for draw flow, room capacity, stations, and
    active abilities.
    """

    TOTAL_ROUNDS = 10
    NEGATIVE_LIMIT = 3
    MOVE_DRAW_INTERVAL = 5
    MOVE_TOKENS_PER_OPPORTUNITY = 2

    # Only names in this set are clickable. Catalog entries can mention future
    # abilities without enabling unfinished UI/gameplay.
    IMPLEMENTED_ACTIVE_ABILITIES = {"Boot", "Pacify", "Purify"}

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

    ROOM_BONUSES = {
        "Main Hall": {
            "description": "Neutral room. No bonus.",
            "point_archetypes": (),
            "point_bonus_percent": 0,
            "money_archetypes": (),
            "money_bonus_percent": 0,
        },
        "Kitchen": {
            "description": "Food, Helpful, and Greedy characters earn +25% money.",
            "point_archetypes": (),
            "point_bonus_percent": 0,
            "money_archetypes": ("Food", "Helpful", "Greedy"),
            "money_bonus_percent": 25,
        },
        "Lounge": {
            "description": "Social, Artistic, and Friendly characters earn +20% points.",
            "point_archetypes": ("Social", "Artistic", "Friendly"),
            "point_bonus_percent": 20,
            "money_archetypes": (),
            "money_bonus_percent": 0,
        },
    }

    STATION_PLAN = {
        "main_hall_greeter_1": {
            "room_name": "Main Hall",
            "label": "Greeter",
            "required_archetypes": ("Social", "Friendly", "Helpful"),
            "point_bonus_percent": 10,
            "money_bonus_percent": 0,
            "bonus_description": "Stationed Social, Friendly, or Helpful characters earn +10% points.",
        },
        "main_hall_arcane_1": {
            "room_name": "Main Hall",
            "label": "Arcane Spot",
            "required_archetypes": ("Magical", "Spooky", "Curious"),
            "point_bonus_percent": 0,
            "money_bonus_percent": 10,
            "bonus_description": "Stationed Magical, Spooky, or Curious characters earn +10% money.",
        },
        "kitchen_counter_1": {
            "room_name": "Kitchen",
            "label": "Counter",
            "required_archetypes": ("Food", "Helpful", "Greedy"),
            "point_bonus_percent": 0,
            "money_bonus_percent": 15,
            "bonus_description": "Stationed Food, Helpful, or Greedy characters earn +15% money.",
        },
        "lounge_stage_1": {
            "room_name": "Lounge",
            "label": "Stage",
            "required_archetypes": ("Social", "Artistic", "Friendly"),
            "point_bonus_percent": 15,
            "money_bonus_percent": 0,
            "bonus_description": "Stationed Social, Artistic, or Friendly characters earn +15% points.",
        },
    }




    def __init__(self, seed: Optional[int] = None) -> None:
        self.rng = Random(seed)
        self.start_new_game()

    @property
    def characters_in_space(self) -> list[CharacterInstance]:
        """Compatibility helper for UI code.

        The game no longer has one shared space, but some UI code still wants
        a single list of all characters currently in the manor.
        """
        return self.all_room_occupants()
    
    def create_character_instance(self, character_def: CharacterDef) -> CharacterInstance:
        """Create one unique drawn copy of a catalog character."""

        instance = CharacterInstance(
            uid=self.next_character_uid,
            definition=character_def,
        )
        self.next_character_uid += 1
        return instance

    def start_new_game(self) -> None:
        self.current_round = 1

        self.total_score = 0
        self.spendable_points = 0
        self.money = 0
        self.capacity_upgrades_purchased = 0
        self.next_character_uid = 1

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
        self.setup_stations()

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

        lost_points = 0
        lost_money = 0

        for character in expelled_characters:
            points, money = self.effective_character_rewards(character, room_name)
            lost_points += points
            lost_money += money

        expelled_count = len(expelled_characters)
        expelled_names = ", ".join(character.name for character in expelled_characters)

        for character in expelled_characters:
            self.release_station_for_character(character)

        room.clear()

        self.update_round_rewards_from_rooms()
        self.negative_count = self.max_room_negative_count()
        self.room_clearout_count += 1

        return (
            f"Panic in {room.name}! "
            f"{expelled_count} characters were expelled from that room.\n"
            f"Lost temporary rewards from that room: {lost_points} points and ${lost_money}.\n"
            f"Expelled: {expelled_names}"
        )

    def record_successful_draw_for_move_opportunity(self) -> str:
        self.draws_this_round += 1

        # If the player already has a rearrange opportunity waiting,
        # do not build toward another one yet.
        if self.move_opportunity_available:
            return ""

        self.draws_since_move_opportunity += 1

        if self.draws_since_move_opportunity >= self.MOVE_DRAW_INTERVAL:
            self.draws_since_move_opportunity = 0
            self.move_opportunity_available = True
            self.moves_remaining = self.MOVE_TOKENS_PER_OPPORTUNITY

            return (
                f"\nRearrange opportunity available! "
                f"You may move up to {self.moves_remaining} characters."
            )

        return ""

    def draws_until_move_opportunity(self) -> int:
        if self.move_opportunity_available:
            return 0

        return max(
            0,
            self.MOVE_DRAW_INTERVAL - self.draws_since_move_opportunity,
        )

    def movable_character_locations(self) -> list[tuple[str, int, CharacterInstance]]:
        locations: list[tuple[str, int, CharacterInstance]] = []

        for room_name in self.ROOM_ORDER:
            room = self.rooms[room_name]

            if not room.unlocked:
                continue

            for index, character in enumerate(room.occupants):
                locations.append((room_name, index, character))

        return locations
    
    def can_move_character_to_station(
        self,
        source_room_name: str,
        source_index: int,
        station_id: str,
    ) -> bool:
        if self.phase != Phase.ROUND:
            return False

        if not self.move_opportunity_available or self.moves_remaining <= 0:
            return False

        if station_id not in self.stations:
            return False

        if source_room_name not in self.rooms:
            return False

        station = self.stations[station_id]

        if station.room_name not in self.rooms:
            return False

        source_room = self.rooms[source_room_name]
        destination_room = self.rooms[station.room_name]

        if not source_room.unlocked or not destination_room.unlocked:
            return False

        if source_index < 0 or source_index >= len(source_room.occupants):
            return False

        character = source_room.occupants[source_index]

        if character.station_id == station_id:
            return False

        if station.occupied_uid is not None and station.occupied_uid != character.uid:
            return False

        if not self.character_can_use_station(character, station):
            return False

        # Moving within the same room does not need extra capacity.
        # Moving from another room into a station still counts against that
        # room's total capacity, but it does not need a normal slot.
        if source_room_name != station.room_name and len(destination_room.occupants) >= destination_room.capacity:
            return False

        return True
    

    def character_has_usable_ability(self, character) -> bool:
        """Return True if this drawn character has an unused active ability."""

        if character is None:
            return False

        ability_name = self.ability_name_for_character(character)

        return (
            ability_name in self.IMPLEMENTED_ACTIVE_ABILITIES
            and not getattr(character, "ability_used", False)
        )
    
    def can_use_boot_ability(self, user_uid: int, target_uid: int) -> bool:
        """Boot removes a different character from the manor for this round."""

        if self.phase != Phase.ROUND:
            return False

        if user_uid == target_uid:
            return False

        user = self.character_by_uid(user_uid)
        target = self.character_by_uid(target_uid)

        if user is None or target is None:
            return False

        if self.ability_name_for_character(user) != "Boot":
            return False

        if user.ability_used:
            return False

        return True


    def use_boot_ability(self, user_uid: int, target_uid: int) -> str:
        if not self.can_use_boot_ability(user_uid, target_uid):
            return "Boot cannot be used on that target."

        user = self.character_by_uid(user_uid)
        removed = self.remove_character_from_manor_by_uid(target_uid)

        if user is None or removed is None:
            return "Boot failed because the character could not be found."

        target_room_name, target = removed

        user.ability_used = True

        self.update_round_rewards_from_rooms()
        self.negative_count = self.max_room_negative_count()

        return (
            f"{user.name} used Boot on {target.name} in {target_room_name}.\n"
            f"{target.name} was kicked out of the manor and will not return to the draw pool."
        )

    def can_use_pacify_ability(
        self,
        user_uid: int,
        target_uid: int,
    ) -> bool:
        # Abilities can only be used during an active round.
        if self.phase != Phase.ROUND or user_uid == target_uid:
            return False

        user = self.character_by_uid(user_uid)
        target = self.character_by_uid(target_uid)

        if user is None or target is None:
            return False

        # The target must currently contribute to danger. Meaning you can't waste it on a character that isn't negative
        return (
            self.ability_name_for_character(user) == "Pacify"
            and self.character_has_usable_ability(user)
            and target.negative
        )

    def use_pacify_ability(
        self,
        user_uid: int,
        target_uid: int,
    ) -> str:
        if not self.can_use_pacify_ability(user_uid, target_uid):
            return "Pacify requires another negative character."

        user = self.character_by_uid(user_uid)
        target = self.character_by_uid(target_uid)

        # Temporarily remove the target's negative status.
        target.pacified = True

        # Exhaust only this instance of the ability user.
        user.ability_used = True

        # Refresh the manor's rewards and danger information.
        self.update_round_rewards_from_rooms()
        self.negative_count = self.max_room_negative_count()

        return (
            f"{user.name} pacified {target.name}.\n"
            f"{target.name} is safe for the rest of this round."
        )

    def purify_targets(
        self,
        user_uid: int,
    ) -> list[CharacterInstance]:
        """Find all negative occupants in the Purifier's room."""

        if self.phase != Phase.ROUND:
            return []

        location = self.character_location_by_uid(user_uid)

        if location is None:
            return []

        room_name, _, user = location

        if self.ability_name_for_character(user) != "Purify":
            return []

        if not self.character_has_usable_ability(user):
            return []

        room = self.rooms[room_name]

        return [
            character
            for character in room.occupants
            if character.negative
        ]

    def can_use_purify_ability(self, user_uid: int) -> bool:
        """Purify requires at least one negative occupant."""

        return bool(self.purify_targets(user_uid))

    def use_purify_ability(self, user_uid: int) -> str:
        """Pacify every negative character in the user's room."""

        targets = self.purify_targets(user_uid)

        if not targets:
            return (
                "Purify is unavailable. "
                "The room must contain a negative character "
                "and the ability must be unused."
            )

        location = self.character_location_by_uid(user_uid)

        if location is None:
            return "Purifier is no longer in the manor."

        room_name, _, user = location

        # Pacify each negative character in this room.
        for character in targets:
            character.pacified = True

        # Exhaust the ability only after successful activation.
        user.ability_used = True

        # Update rewards and danger counts.
        self.update_round_rewards_from_rooms()
        self.negative_count = self.max_room_negative_count()

        return (
            f"{user.name} purified {len(targets)} "
            f"character(s) in {room_name}.\n"
            "Affected characters are safe for the rest of this round."
        )

    def can_target_active_ability(
        self,
        user_uid: int,
        target_uid: int,
    ) -> bool:
        user = self.character_by_uid(user_uid)
        ability_name = self.ability_name_for_character(user)

        if ability_name == "Boot":
            return self.can_use_boot_ability(user_uid, target_uid)

        if ability_name == "Pacify":
            return self.can_use_pacify_ability(user_uid, target_uid)

        return False

    def use_active_ability(
        self,
        user_uid: int,
        target_uid: int | None = None,
    ) -> str:
        """Dispatch targeted and untargeted active abilities."""

        user = self.character_by_uid(user_uid)

        if user is None:
            return "That ability user is no longer in the manor."

        ability_name = self.ability_name_for_character(user)

        # Abilities that do not require a selected target.
        if ability_name == "Purify":

            if target_uid is not None:
                return "Purify does not require a selected target."

            if not self.can_use_purify_ability(user_uid):
                return "Purify has no valid targets or is exhausted."

            message = self.use_purify_ability(user_uid)

        # Abilities that require a selected character.
        elif ability_name in {"Boot", "Pacify"}:

            if target_uid is None:
                return "This ability requires a target."

            if not self.can_target_active_ability(
                user_uid,
                target_uid,
            ):
                return "Invalid target for this ability."

            if ability_name == "Boot":
                message = self.use_boot_ability(user_uid, target_uid)

            else:
                message = self.use_pacify_ability(user_uid, target_uid)

        else:
            return f"{ability_name} has not been implemented yet."

        # Recheck round-ending conditions after successful ability usage.
        ending = self.resolve_round_if_blocked()

        return message + ("\n" + ending if ending else "")


    def has_usable_abilities(self) -> bool:
        """Determine whether any active ability can actually be used."""

        if self.phase != Phase.ROUND:
            return False

        occupants = self.all_room_occupants()

        for user in occupants:

            if not self.character_has_usable_ability(user):
                continue

            ability_name = self.ability_name_for_character(user)

            # Untargeted abilities.
            if ability_name == "Purify":

                if self.can_use_purify_ability(user.uid):
                    return True

            # Targeted abilities.
            elif ability_name in {"Boot", "Pacify"}:

                for target in occupants:

                    if self.can_target_active_ability(
                        user.uid,
                        target.uid,
                    ):
                        return True

        return False


    def character_location_by_uid(
        self,
        uid: int,
    ) -> tuple[str, int, CharacterInstance] | None:
        for room_name in self.ROOM_ORDER:
            room = self.rooms[room_name]

            if not room.unlocked:
                continue

            for index, character in enumerate(room.occupants):
                if character.uid == uid:
                    return room_name, index, character

        return None


    def can_move_character_to_room(
        self,
        source_room_name: str,
        source_index: int,
        destination_room_name: str,
    ) -> bool:
        if self.phase != Phase.ROUND:
            return False

        if not self.move_opportunity_available or self.moves_remaining <= 0:
            return False

        if source_room_name == destination_room_name:
            source_room = self.rooms[source_room_name]

            if source_index < 0 or source_index >= len(source_room.occupants):
                return False

            character = source_room.occupants[source_index]

            # Allow dropping a stationed character back onto its own room
            # to free it from the station.
            if character.station_id is None:
                return False
            
            # You can only pull someone out of a station into the same room
            # if the room has a normal slot available.
            if not self.room_has_normal_space(source_room_name):
                return False

        if source_room_name not in self.rooms or destination_room_name not in self.rooms:
            return False

        source_room = self.rooms[source_room_name]
        destination_room = self.rooms[destination_room_name]

        if not source_room.unlocked or not destination_room.unlocked:
            return False

        if source_index < 0 or source_index >= len(source_room.occupants):
            return False

        # Dropping onto the room itself means "place this in a normal slot."
        # Stations are separate reserved slots, so they are not counted here.
        if source_room_name != destination_room_name and not self.room_has_normal_space(destination_room_name):
            return False

        return True
    
    def move_character_to_station(
        self,
        source_room_name: str,
        source_index: int,
        station_id: str,
    ) -> str:
        if not self.can_move_character_to_station(
            source_room_name,
            source_index,
            station_id,
        ):
            return "That character cannot use that station."

        station = self.stations[station_id]
        source_room = self.rooms[source_room_name]
        destination_room = self.rooms[station.room_name]

        character = source_room.occupants[source_index]

        # If the character is moving to a station in another room,
        # remove them from the old room and append them to the station's room.
        if source_room_name != station.room_name:
            character = source_room.occupants.pop(source_index)
            destination_room.occupants.append(character)

        # Clear any old station assignment before assigning the new one.
        self.release_station_for_character(character)

        character.station_id = station.station_id
        station.occupied_uid = character.uid

        self.moves_remaining -= 1

        if self.moves_remaining <= 0:
            self.move_opportunity_available = False
            self.moves_remaining = 0

        self.update_round_rewards_from_rooms()
        self.negative_count = self.max_room_negative_count()

        message = (
            f"Stationed {character.name} at {station.label} "
            f"in {destination_room.name}."
        )

        danger_room = self.room_at_negative_limit()
        if danger_room is not None:
            message += "\n" + self.expel_room(danger_room)

        if self.move_opportunity_available:
            message += f"\nMoves remaining: {self.moves_remaining}."
        else:
            message += "\nRearrange opportunity finished."

        ending = self.resolve_round_if_blocked()

        return message + ("\n" + ending if ending else "")

    def move_character_to_room(
        self,
        source_room_name: str,
        source_index: int,
        destination_room_name: str,
    ) -> str:
        if not self.can_move_character_to_room(
            source_room_name,
            source_index,
            destination_room_name,
        ):
            return "That move is not allowed."

        source_room = self.rooms[source_room_name]
        destination_room = self.rooms[destination_room_name]

        character = source_room.occupants[source_index]
        was_stationed = character.station_id is not None

        self.release_station_for_character(character)

        if source_room_name != destination_room_name:
            character = source_room.occupants.pop(source_index)

            # Manual moves fill the next open slot in the destination room.
            destination_room.occupants.append(character)

            message = (
                f"Moved {character.name} from "
                f"{source_room.name} to {destination_room.name}."
            )
        else:
            message = f"Moved {character.name} out of their station in {source_room.name}."

            if not was_stationed:
                message = "That move is not allowed."
                return message

        self.moves_remaining -= 1

        if self.moves_remaining <= 0:
            self.move_opportunity_available = False
            self.moves_remaining = 0

        self.update_round_rewards_from_rooms()
        self.negative_count = self.max_room_negative_count()

        danger_room = self.room_at_negative_limit()
        if danger_room is not None:
            message += "\n" + self.expel_room(danger_room)

        if self.move_opportunity_available:
            message += f"\nMoves remaining: {self.moves_remaining}."
        else:
            message += "\nRearrange opportunity finished."

        ending = self.resolve_round_if_blocked()

        return message + ("\n" + ending if ending else "")

    def skip_move_opportunity(self) -> str:
        if not self.move_opportunity_available:
            return "No rearrange opportunity is currently available."

        self.move_opportunity_available = False
        self.moves_remaining = 0

        return "Rearrange opportunity skipped."
    
    
    def character_matches_any_archetype(
        self,
        character: CharacterDef | CharacterInstance,
        archetypes: tuple[str, ...],
    ) -> bool:
        return any(archetype in character.archetypes for archetype in archetypes)
    

    def character_gets_station_bonus(self, character, room_name: str) -> bool:
        station_id = getattr(character, "station_id", None)

        if station_id is None:
            return False

        station = self.stations.get(station_id)

        if station is None:
            return False

        if station.room_name != room_name:
            return False

        if not self.character_can_use_station(character, station):
            return False

        return station.point_bonus_percent > 0 or station.money_bonus_percent > 0


    def station_bonus_description(self, station_id: str) -> str:
        station = self.stations.get(station_id)

        if station is None:
            return "Unknown station."

        return station.bonus_description
    
    def station_ids_for_room(self, room_name: str) -> list[str]:
        """Return station ids that reserve capacity inside a room."""

        return [
            station_id
            for station_id, station in self.stations.items()
            if station.room_name == room_name
        ]


    def station_count_for_room(self, room_name: str) -> int:
        return len(self.station_ids_for_room(room_name))


    def normal_slot_capacity(self, room_name: str) -> int:
        """Room capacity minus reserved station slots."""

        room = self.rooms[room_name]
        return max(0, room.capacity - self.station_count_for_room(room_name))


    def normal_occupants_in_room(self, room_name: str) -> list[CharacterInstance]:
        room = self.rooms[room_name]

        return [
            character
            for character in room.occupants
            if character.station_id is None
        ]


    def normal_occupant_count(self, room_name: str) -> int:
        return len(self.normal_occupants_in_room(room_name))


    def room_has_normal_space(self, room_name: str) -> bool:
        return self.normal_occupant_count(room_name) < self.normal_slot_capacity(room_name)

    def effective_character_rewards(
        self,
        character,
        room_name: str,
    ) -> tuple[int, int]:
        base_points = character.points
        base_money = character.money

        points = base_points
        money = base_money

        # First apply room bonus.
        room_bonus = self.ROOM_BONUSES.get(room_name)

        if room_bonus is not None:
            point_archetypes = tuple(room_bonus["point_archetypes"])
            money_archetypes = tuple(room_bonus["money_archetypes"])

            if self.character_matches_any_archetype(character, point_archetypes):
                percent = int(room_bonus["point_bonus_percent"])
                points = round(points * (1 + percent / 100))

            if self.character_matches_any_archetype(character, money_archetypes):
                percent = int(room_bonus["money_bonus_percent"])
                money = round(money * (1 + percent / 100))

        # Then apply station bonus, if the character is stationed.
        station_id = getattr(character, "station_id", None)

        if station_id is not None:
            station = self.stations.get(station_id)

            if (
                station is not None
                and station.room_name == room_name
                and self.character_can_use_station(character, station)
            ):
                if station.point_bonus_percent > 0:
                    points = round(points * (1 + station.point_bonus_percent / 100))

                if station.money_bonus_percent > 0:
                    money = round(money * (1 + station.money_bonus_percent / 100))

        return points, money
    
    def first_available_station_for_character(
        self,
        room_name: str,
        character: CharacterDef | CharacterInstance,
    ) -> StationState | None:
        for station_id in self.station_ids_for_room(room_name):
            station = self.stations[station_id]

            if station.occupied_uid is not None:
                continue

            if self.character_can_use_station(character, station):
                return station

        return None


    def auto_station_character_if_possible(
        self,
        room_name: str,
        character: CharacterInstance,
    ) -> bool:
        """Place a newly-entered character into the first matching open station."""

        if character.station_id is not None:
            return False

        station = self.first_available_station_for_character(room_name, character)

        if station is None:
            return False

        character.station_id = station.station_id
        station.occupied_uid = character.uid

        return True


    def character_can_fit_in_room(
        self,
        room_name: str,
        character: CharacterDef |CharacterInstance,
    ) -> bool:
        if room_name not in self.rooms:
            return False

        room = self.rooms[room_name]

        if not room.unlocked:
            return False

        # A character can fit if there is a normal room slot available.
        if self.room_has_normal_space(room_name):
            return True

        # Or if there is an empty station that this character can use.
        station = self.first_available_station_for_character(room_name, character)
        return station is not None

    def character_gets_room_bonus(self, character: CharacterDef | CharacterInstance, room_name: str) -> bool:
        bonus = self.ROOM_BONUSES.get(room_name)

        if bonus is None:
            return False

        point_archetypes = tuple(bonus["point_archetypes"])
        money_archetypes = tuple(bonus["money_archetypes"])

        return (
            self.character_matches_any_archetype(character, point_archetypes)
            or self.character_matches_any_archetype(character, money_archetypes)
        )

    def calculate_current_round_rewards(self) -> tuple[int, int]:
        total_points = 0
        total_money = 0

        for room_name in self.ROOM_ORDER:
            room = self.rooms[room_name]

            if not room.unlocked:
                continue

            for character in room.occupants:
                points, money = self.effective_character_rewards(character, room_name)
                total_points += points
                total_money += money

        return total_points, total_money
    
    def pop_exit_character_from_room(self, room_name: str) -> CharacterInstance | None:
        room = self.rooms[room_name]

        # Prefer pushing out a normal, non-stationed character from the exit side.
        for index in range(len(room.occupants) - 1, -1, -1):
            character = room.occupants[index]

            if character.station_id is None:
                return room.occupants.pop(index)

        # Safety fallback: if everyone is stationed, push the last character.
        if room.occupants:
            character = room.occupants.pop()
            self.release_station_for_character(character)
            return character

        return None

    def room_needs_overflow(self, room_name: str) -> bool:
        """Return True if total capacity or normal-slot capacity is exceeded."""

        room = self.rooms[room_name]

        if len(room.occupants) > room.capacity:
            return True

        if self.normal_occupant_count(room_name) > self.normal_slot_capacity(room_name):
            return True

        return False


    def update_round_rewards_from_rooms(self) -> None:
        self.round_points, self.round_money = self.calculate_current_round_rewards()

    def room_bonus_description(self, room_name: str) -> str:
        bonus = self.ROOM_BONUSES.get(room_name)

        if bonus is None:
            return "No room bonus."

        return str(bonus["description"])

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
    
    def setup_stations(self) -> None:
        self.stations: dict[str, StationState] = {}

        for station_id, data in self.STATION_PLAN.items():
            self.stations[station_id] = StationState(
                station_id=station_id,
                room_name=str(data["room_name"]),
                label=str(data["label"]),
                required_archetypes=tuple(data["required_archetypes"]),
                point_bonus_percent=int(data.get("point_bonus_percent", 0)),
                money_bonus_percent=int(data.get("money_bonus_percent", 0)),
                bonus_description=str(data.get("bonus_description", "No station bonus.")),
            )

    def reset_stations(self) -> None:
        for station in self.stations.values():
            station.occupied_uid = None

    def release_station_for_character(self, character: CharacterInstance) -> None:
        if character.station_id is None:
            return

        station = self.stations.get(character.station_id)

        if station is not None and station.occupied_uid == character.uid:
            station.occupied_uid = None

        character.station_id = None

    def character_by_uid(self, uid: int) -> CharacterInstance | None:
        location = self.character_location_by_uid(uid)

        if location is None:
            return None

        return location[2]

    def station_occupant(self, station_id: str) -> CharacterInstance | None:
        station = self.stations.get(station_id)

        if station is None or station.occupied_uid is None:
            return None

        return self.character_by_uid(station.occupied_uid)

    def character_can_use_station(
        self,
        character: CharacterDef |CharacterInstance,
        station: StationState,
    ) -> bool:
        if not station.required_archetypes:
            return True

        return self.character_matches_any_archetype(
            character,
            station.required_archetypes,
        )

    def character_index_in_room_by_uid(self, room_name: str, uid: int) -> int | None:
        if room_name not in self.rooms:
            return None

        room = self.rooms[room_name]

        for index, character in enumerate(room.occupants):
            if character.uid == uid:
                return index

        return None

    # How the room setup is and the room flow 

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

    def all_room_occupants(self) -> list[CharacterInstance]:
        occupants: list[CharacterInstance] = []

        for room_name in self.ROOM_ORDER:
            room = self.rooms[room_name]
            if room.unlocked:
                occupants.extend(room.occupants)

        return occupants

    def manor_has_occupants(self) -> bool:
        return any(room.occupants for room in self.rooms.values())

    def can_accept_character(
        self,
        room_name: str,
        character: CharacterDef | CharacterInstance | None = None,
        visited: Optional[set[str]] = None,
    ) -> bool:
        """Check a possible entry without changing rooms or stations."""

        # Without a specific guest, check whether any remaining guest can enter.
        if character is None:
            return any(
                self.can_accept_character(room_name, candidate, visited)
                for candidate in self.round_draw_pool
            )

        # Prevent repeatedly checking the same room along one path.
        visited = set() if visited is None else set(visited)

        room = self.rooms.get(room_name)

        if room is None or not room.unlocked or room_name in visited:
            return False

        visited.add(room_name)

        # Check ordinary spaces and eligible stations.
        if self.character_can_fit_in_room(room_name, character):
            return True

        # The guest at the exit side gets pushed into another room,
        # not necessarily the newly drawn character.
        normal = self.normal_occupants_in_room(room_name)
        pushed = normal[-1] if normal else character

        return any(
            self.can_accept_character(exit_name, pushed, visited)
            for exit_name in room.exits
        )

    def insert_character_into_room(
        self,
        room_name: str,
        character: CharacterInstance,
    ) -> bool:
        if room_name not in self.rooms:
            return False

        room = self.rooms[room_name]

        if not room.unlocked:
            return False

        # Characters entering a room go to the entry side first.
        room.occupants.insert(0, character)

        # If this character qualifies for an empty station in this room,
        # they automatically take that station.
        self.auto_station_character_if_possible(room_name, character)

        if not self.room_needs_overflow(room_name):
            return True

        pushed_character = self.pop_exit_character_from_room(room_name)

        if pushed_character is None:
            return False

        exit_name = self.choose_overflow_exit(room, pushed_character)

        if exit_name is None:
            # Safety fallback. This should be avoided by can_accept_character().
            room.occupants.append(pushed_character)
            return False

        return self.insert_character_into_room(exit_name, pushed_character)

    def choose_overflow_exit(
        self,
        room: RoomState,
        character: CharacterInstance,
    ) -> Optional[str]:
        valid_exits = [
            exit_name
            for exit_name in room.exits
            if exit_name in self.rooms
            and self.can_accept_character(exit_name, character)
        ]

        if not valid_exits:
            return None

        choice_index = room.next_exit_index % len(valid_exits)
        chosen_exit = valid_exits[choice_index]

        room.next_exit_index = (choice_index + 1) % len(valid_exits)

        return chosen_exit

    def reset_room_occupants_for_round(self) -> None:
        self.reset_stations()

        for room in self.rooms.values():
            room.clear()

            # This makes the first overflow direction a 50/50-style choice
            # when two exits are available, then alternates afterward.
            if room.exits:
                room.next_exit_index = self.rng.randrange(len(room.exits))

    def ability_name_for_character(self, character) -> str | None:
        """Read an ability name from either a CharacterInstance or CharacterDef."""

        if character is None:
            return None

        ability_name = getattr(character, "ability_name", None)
        if ability_name:
            return ability_name

        definition = getattr(character, "definition", None)
        if definition is None:
            return None

        return (
            getattr(definition, "ability_name", None)
            or getattr(definition, "ability", None)
        )

    # How the round flow works below

    def _start_round(self) -> None:
        self.phase = Phase.ROUND

        self.round_points = 0
        self.round_money = 0
        self.negative_count = 0

        self.draws_this_round = 0
        self.draws_since_move_opportunity = 0
        self.move_opportunity_available = False
        self.moves_remaining = 0

        self.round_draw_counts = Counter()

        self.reset_room_occupants_for_round()

        # Limited-copy draw pool for the current round.
        # Each round starts with a fresh copy of the owned pool.
        self.round_draw_pool = list(self.owned_pool)

        # Remember a randomly selected guest if placement is blocked.
        self.pending_draw_index: int | None = None

        self.update_total_capacity()

    def draw_block_reason(self) -> str | None:
        """Return a reason when no ordinary draw can currently proceed."""

        if not self.round_draw_pool:
            return "No characters remain in the draw pool."

        # If a guest is waiting, check whether that specific guest can enter.
        if self.pending_draw_index is not None:
            candidate = self.round_draw_pool[self.pending_draw_index]

            if not self.can_accept_character("Main Hall", candidate):
                return "The next guest has no valid space."

        # Otherwise, check whether any remaining guest can enter.
        elif not self.can_accept_character("Main Hall"):
            return "No remaining guest can fit in the manor."

        # Drawing is available.
        return None

    def resolve_round_if_blocked(self) -> str:
        """Keep the round open for legal abilities; otherwise settle it."""

        if self.phase != Phase.ROUND:
            return ""

        reason = self.draw_block_reason()

        # Ordinary drawing is still possible.
        if reason is None:
            return ""

        # Allow the player to use their remaining abilities.
        if self.has_usable_abilities():
            return (
                f"{reason} Use an available ability "
                "or bank the round."
            )

        # No draws or abilities remain. Bank existing rewards.
        if self.manor_has_occupants():
            return self.bank_round(
                f"{reason} Round banked automatically."
            )

        # Nothing remains in the manor.
        return self._finish_round(
            f"{reason} Round ended with no rewards."
        )

    def draw_character(self) -> str:
        if self.phase != Phase.ROUND:
            return "You can only draw during a round."

        # Check whether drawing is currently possible.
        if self.draw_block_reason() is not None:
            return self.resolve_round_if_blocked()

        # Select a random guest only if one is not already waiting.
        if self.pending_draw_index is None:
            self.pending_draw_index = self.rng.randrange(
                len(self.round_draw_pool)
            )

        index = self.pending_draw_index
        character_def = self.round_draw_pool[index]

        # Verify placement before modifying the manor.
        if not self.can_accept_character("Main Hall", character_def):
            return self.resolve_round_if_blocked()

        # Save placement information in case insertion unexpectedly fails.
        room_snapshot = {
            name: (list(room.occupants), room.next_exit_index)
            for name, room in self.rooms.items()
        }

        character_snapshot = [
            (c, c.station_id)
            for c in self.all_room_occupants()
        ]

        station_snapshot = {
            sid: station.occupied_uid
            for sid, station in self.stations.items()
        }

        # Create and attempt to place the new character.
        character = self.create_character_instance(character_def)

        if not self.insert_character_into_room("Main Hall", character):

            # Restore room occupants and overflow directions.
            for name, (occupants, exit_index) in room_snapshot.items():
                self.rooms[name].occupants[:] = occupants
                self.rooms[name].next_exit_index = exit_index

            # Restore previous station assignments.
            for existing, station_id in character_snapshot:
                existing.station_id = station_id

            for sid, uid in station_snapshot.items():
                self.stations[sid].occupied_uid = uid

            # Undo the creation of the unsuccessful character instance.
            self.next_character_uid -= 1

            return (
                "Placement failed safely. "
                "Use an ability, rearrange, or bank."
            )

        # Only remove the guest from the pool after successful placement.
        self.round_draw_pool.pop(index)
        self.pending_draw_index = None

        # Record the successful draw.
        self.round_draw_counts[character.name] += 1
        self.run_draw_counts[character.name] += 1

        message = f"{character.name} entered the manor."

        if character.negative:
            message += " They are NEGATIVE."

        # Recalculate current rewards and danger.
        self.update_round_rewards_from_rooms()
        self.negative_count = self.max_room_negative_count()

        # Check whether a room needs to be cleared out.
        danger_room = self.room_at_negative_limit()

        if danger_room is not None:
            message += "\n" + self.expel_room(danger_room)

        # Advance the rearrangement opportunity counter.
        message += self.record_successful_draw_for_move_opportunity()

        message += (
            f"\nCurrent round: {self.round_points} points, "
            f"${self.round_money}."
        )

        # Decide whether to continue or automatically end the round.
        ending = self.resolve_round_if_blocked()

        return message + ("\n" + ending if ending else "")


    def finish_round_when_no_draws_remain(self) -> str:
        return self.resolve_round_if_blocked()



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
        self.pending_draw_index = None

        self.move_opportunity_available = False
        self.moves_remaining = 0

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

    #  Shop information found below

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

    # General reports and helper functions


    def remove_character_from_manor_by_uid(
        self,
        target_uid: int,
    ) -> tuple[str, CharacterInstance] | None:
        location = self.character_location_by_uid(target_uid)

        if location is None:
            return None

        room_name, index, character = location
        room = self.rooms[room_name]

        self.release_station_for_character(character)
        removed_character = room.occupants.pop(index)

        return room_name, removed_character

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
            bonus_text = self.room_bonus_description(room_name)

            lines.append(
                f"  {room.name}: {len(room.occupants)}/{room.capacity} | "
                f"Negatives: {negatives}/{self.NEGATIVE_LIMIT} | {names}"
            )
            lines.append(f"    Bonus: {bonus_text}")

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

            sample_character = next(
                character for character in self.owned_pool if character.name == name
            )

            archetypes = ", ".join(sample_character.archetypes) if sample_character.archetypes else "None"

            lines.append(
                f"{name}: owned x{owned}, remaining x{remaining}, "
                f"chance now {chance_now:.1f}%"
            )
            lines.append(
                f"  Class: {sample_character.character_class} | "
                f"Archetypes: {archetypes} | "
                f"Ability: {sample_character.ability_name}"
            )
            lines.append(
                f"  Pulled this round x{pulled_this_round} "
                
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

            archetypes = ", ".join(character.archetypes) if character.archetypes else "None"

            lines.append(
                f"{index}. {character.name} | "
                f"Cost: {character.cost} pts | "
                f"Owned: {owned}/{character.max_owned} | "
                f"+{character.points} pts, +${character.money} | {trait}"
            )
            lines.append(
                f"   Class: {character.character_class} | "
                f"Archetypes: {archetypes} | "
                f"Ability: {character.ability_name}"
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
