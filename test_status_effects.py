import unittest
from dataclasses import asdict

from game.state import GameState
from game.models import CharacterDef, Phase
from game.catalog import SHOP_CATALOG, STARTING_POOL_PLAN


# -------------------------------------------------------
# Character definitions used throughout the tests
# -------------------------------------------------------

GHOST = next(
    c for c in SHOP_CATALOG
    if c.name == "Ghost Child"
)

KNIGHT = next(
    c for c in SHOP_CATALOG
    if c.name == "Haunted Knight"
)

PURIFIER = next(
    c for c in SHOP_CATALOG
    if c.name == "Purifier"
)

DOLL = next(
    c for c, count in STARTING_POOL_PLAN
    if c.name == "Cursed Doll"
)

GUEST = next(
    c for c, count in STARTING_POOL_PLAN
    if c.name == "Polite Guest"
)

# A simple test character who cannot occupy special stations.
PLAIN = CharacterDef(
    name="Plain Test Guest",
    points=10,
    money=1,
    negative=False,
)


class StatusEffectTests(unittest.TestCase):

    # ---------------------------------------------------
    # Test setup and helper methods
    # ---------------------------------------------------

    def setUp(self):
        """Create a fresh game before every test."""

        self.game = GameState(seed=7)

    def unlock_room(self, room_name):
        """Unlock a room without needing to purchase it."""

        self.game.rooms[room_name].unlocked = True
        self.game.update_total_capacity()

    def place(self, definition, room="Main Hall"):
        """Place a character for a controlled test scenario."""

        character = self.game.create_character_instance(
            definition
        )

        self.assertTrue(
            self.game.insert_character_into_room(
                room,
                character,
            )
        )

        self.game.update_round_rewards_from_rooms()

        self.game.negative_count = (
            self.game.max_room_negative_count()
        )

        return character

    def draw_specific(self, definition):
        """Select a known guest and execute the real draw logic."""

        self.game.pending_draw_index = (
            self.game.round_draw_pool.index(definition)
        )

        return self.game.draw_character()

    # ---------------------------------------------------
    # TEST 1: Status persists through manual rearrangement
    # ---------------------------------------------------

    def test_pacify_persists_after_rearrangement(self):

        self.unlock_room("Kitchen")

        ghost = self.place(GHOST)
        doll = self.place(DOLL)

        self.game.use_active_ability(
            ghost.uid,
            doll.uid,
        )

        self.assertTrue(doll.pacified)
        self.assertFalse(doll.negative)

        # Grant a rearrangement opportunity.
        self.game.move_opportunity_available = True
        self.game.moves_remaining = 2

        source_room, source_index, _ = (
            self.game.character_location_by_uid(doll.uid)
        )

        self.game.move_character_to_room(
            source_room,
            source_index,
            "Kitchen",
        )

        room_name, _, moved_doll = (
            self.game.character_location_by_uid(doll.uid)
        )

        self.assertEqual(room_name, "Kitchen")
        self.assertIs(moved_doll, doll)
        self.assertTrue(moved_doll.pacified)
        self.assertFalse(moved_doll.negative)

        self.assertEqual(
            self.game.room_negative_count("Kitchen"),
            0,
        )

    # ---------------------------------------------------
    # TEST 2: Status persists through automatic overflow
    # ---------------------------------------------------

    def test_pacify_persists_after_overflow(self):

        self.unlock_room("Kitchen")

        # Ghost Child occupies the available Arcane station.
        ghost = self.place(GHOST)

        # Cursed Doll occupies an ordinary room slot.
        doll = self.place(DOLL)

        self.assertIsNone(doll.station_id)

        self.game.use_active_ability(
            ghost.uid,
            doll.uid,
        )

        # Fill the remaining ordinary Main Hall slots.
        while self.game.room_has_normal_space("Main Hall"):
            self.place(PLAIN)

        # Force a new ordinary guest to enter the Main Hall.
        # This should push the oldest normal occupant,
        # the pacified Cursed Doll, into the Kitchen.
        self.game.round_draw_pool = [PLAIN, GUEST]

        self.draw_specific(PLAIN)

        room_name, _, moved_doll = (
            self.game.character_location_by_uid(doll.uid)
        )

        self.assertEqual(room_name, "Kitchen")
        self.assertIs(moved_doll, doll)
        self.assertTrue(moved_doll.pacified)
        self.assertFalse(moved_doll.negative)

        self.assertEqual(
            self.game.room_negative_count("Kitchen"),
            0,
        )

    # ---------------------------------------------------
    # TEST 3: Character instances remain independent
    # ---------------------------------------------------

    def test_pacify_only_affects_selected_copy(self):

        self.unlock_room("Kitchen")

        ghost = self.place(GHOST, "Kitchen")

        doll_one = self.place(DOLL)
        doll_two = self.place(DOLL)

        self.game.use_active_ability(
            ghost.uid,
            doll_one.uid,
        )

        # The selected copy becomes safe.
        self.assertTrue(doll_one.pacified)
        self.assertFalse(doll_one.negative)

        # The other copy remains negative.
        self.assertFalse(doll_two.pacified)
        self.assertTrue(doll_two.negative)

        self.assertNotEqual(
            doll_one.uid,
            doll_two.uid,
        )

        self.assertTrue(DOLL.negative)

    # ---------------------------------------------------
    # TEST 4: Ability exhaustion remains independent
    # ---------------------------------------------------

    def test_ability_exhaustion_is_independent(self):

        ghost_one = self.place(GHOST)
        ghost_two = self.place(GHOST)

        # One Ghost Child pacifies the other.
        self.game.use_active_ability(
            ghost_one.uid,
            ghost_two.uid,
        )

        self.assertTrue(ghost_one.ability_used)
        self.assertFalse(ghost_two.ability_used)
        self.assertTrue(ghost_two.pacified)

        # The pacified Ghost Child can still use its ability.
        doll = self.place(DOLL)

        self.game.use_active_ability(
            ghost_two.uid,
            doll.uid,
        )

        self.assertTrue(ghost_two.ability_used)
        self.assertTrue(doll.pacified)

    # ---------------------------------------------------
    # TEST 5: Boot can remove pacified characters
    # ---------------------------------------------------

    def test_boot_removes_pacified_character(self):

        # Place the Doll first so it occupies the Arcane station.
        doll = self.place(DOLL)
        ghost = self.place(GHOST)

        station_id = doll.station_id
        self.assertIsNotNone(station_id)

        self.game.use_active_ability(
            ghost.uid,
            doll.uid,
        )

        knight = self.place(KNIGHT)

        self.assertTrue(doll.pacified)

        rewards_before = (
            self.game.round_points,
            self.game.round_money,
        )

        target_points, target_money = (
            self.game.effective_character_rewards(
                doll,
                "Main Hall",
            )
        )

        pool_before = list(self.game.round_draw_pool)

        self.game.use_active_ability(
            knight.uid,
            doll.uid,
        )

        self.assertIsNone(
            self.game.character_by_uid(doll.uid)
        )

        self.assertTrue(knight.ability_used)

        # The removed character's station must be released.
        self.assertIsNone(
            self.game.stations[station_id].occupied_uid
        )

        self.assertEqual(
            self.game.round_points,
            rewards_before[0] - target_points,
        )

        self.assertEqual(
            self.game.round_money,
            rewards_before[1] - target_money,
        )

        # Boot should not return the character to the draw pool.
        self.assertEqual(
            self.game.round_draw_pool,
            pool_before,
        )

    # ---------------------------------------------------
    # TEST 6: Purify ignores already-pacified characters
    # ---------------------------------------------------

    def test_purify_ignores_pacified_characters(self):

        self.unlock_room("Kitchen")

        ghost = self.place(GHOST, "Kitchen")
        doll_one = self.place(DOLL)
        purifier = self.place(PURIFIER)

        self.game.use_active_ability(
            ghost.uid,
            doll_one.uid,
        )

        # Main Hall has no effective negative occupants.
        self.assertEqual(
            self.game.purify_targets(purifier.uid),
            [],
        )

        # Attempting Purify should not consume the ability.
        self.game.use_active_ability(purifier.uid)

        self.assertFalse(purifier.ability_used)

        # Introduce a new negative character.
        doll_two = self.place(DOLL)

        targets = self.game.purify_targets(
            purifier.uid
        )

        self.assertEqual(
            [c.uid for c in targets],
            [doll_two.uid],
        )

        self.game.use_active_ability(purifier.uid)

        self.assertTrue(doll_one.pacified)
        self.assertTrue(doll_two.pacified)
        self.assertTrue(purifier.ability_used)

        # Ghost Child occupies a different room.
        self.assertTrue(ghost.negative)

    # ---------------------------------------------------
    # TEST 7: Room danger uses effective negative status
    # ---------------------------------------------------

    def test_pacified_character_does_not_trigger_clearout(self):

        ghost = self.place(GHOST)
        doll_one = self.place(DOLL)

        self.game.use_active_ability(
            ghost.uid,
            doll_one.uid,
        )

        self.game.round_draw_pool = [
            DOLL,
            DOLL,
            GUEST,
        ]

        clearouts_before = self.game.room_clearout_count

        # This brings the original negative-character
        # total to three, but effective danger is only two.
        self.draw_specific(DOLL)

        self.assertEqual(
            self.game.room_negative_count("Main Hall"),
            2,
        )

        self.assertEqual(
            self.game.room_clearout_count,
            clearouts_before,
        )

        self.assertIsNotNone(
            self.game.character_by_uid(doll_one.uid)
        )

        # Another negative guest brings effective danger to three.
        self.draw_specific(DOLL)

        self.assertEqual(
            self.game.room_clearout_count,
            clearouts_before + 1,
        )

        self.assertEqual(
            len(self.game.rooms["Main Hall"].occupants),
            0,
        )

        # Pacify does not protect occupants from expulsion.
        self.assertIsNone(
            self.game.character_by_uid(doll_one.uid)
        )

        self.assertEqual(self.game.round_points, 0)
        self.assertEqual(self.game.round_money, 0)

        # One guest remains available in the draw pool.
        self.assertEqual(self.game.phase, Phase.ROUND)

    # ---------------------------------------------------
    # TEST 8: Temporary state resets between rounds
    # ---------------------------------------------------

    def test_status_and_abilities_reset_next_round(self):

        self.game.owned_pool = [
            GHOST,
            DOLL,
            PURIFIER,
            GUEST,
        ]

        ghost = self.place(GHOST)
        doll = self.place(DOLL)
        purifier = self.place(PURIFIER)

        self.game.use_active_ability(
            ghost.uid,
            doll.uid,
        )

        self.game.use_active_ability(purifier.uid)

        self.assertTrue(doll.pacified)
        self.assertTrue(ghost.pacified)
        self.assertTrue(ghost.ability_used)
        self.assertTrue(purifier.ability_used)

        self.game.bank_round()

        self.assertEqual(
            self.game.phase,
            Phase.SHOP,
        )

        self.game.continue_to_next_round()

        self.assertEqual(
            self.game.phase,
            Phase.ROUND,
        )

        self.assertFalse(self.game.all_room_occupants())

        # Draw fresh copies during the next round.
        self.draw_specific(DOLL)
        self.draw_specific(GHOST)
        self.draw_specific(PURIFIER)

        occupants = {
            c.name: c
            for c in self.game.all_room_occupants()
        }

        new_doll = occupants["Cursed Doll"]
        new_ghost = occupants["Ghost Child"]
        new_purifier = occupants["Purifier"]

        # Negative status is restored.
        self.assertTrue(new_doll.negative)
        self.assertTrue(new_ghost.negative)

        self.assertFalse(new_doll.pacified)
        self.assertFalse(new_ghost.pacified)

        # Both active abilities are available again.
        self.assertFalse(new_ghost.ability_used)
        self.assertFalse(new_purifier.ability_used)

        # These are new instances, not the old occupants.
        self.assertIsNot(new_doll, doll)
        self.assertIsNot(new_ghost, ghost)
        self.assertIsNot(new_purifier, purifier)

    # ---------------------------------------------------
    # TEST 9: Permanent definitions remain unchanged
    # ---------------------------------------------------

    def test_status_effects_preserve_character_definitions(self):

        self.game.owned_pool = [
            GHOST,
            DOLL,
            DOLL,
            PURIFIER,
            GUEST,
        ]

        owned_before = [
            asdict(c)
            for c in self.game.owned_pool
        ]

        catalog_before = [
            asdict(c)
            for c in SHOP_CATALOG
        ]

        starting_pool_before = [
            (asdict(c), count)
            for c, count in STARTING_POOL_PLAN
        ]

        ghost = self.place(GHOST)
        doll = self.place(DOLL)
        purifier = self.place(PURIFIER)

        self.game.use_active_ability(
            ghost.uid,
            doll.uid,
        )

        self.game.use_active_ability(purifier.uid)

        self.assertTrue(doll.pacified)
        self.assertTrue(ghost.pacified)

        # Permanent definitions must remain unchanged.
        self.assertEqual(
            [asdict(c) for c in self.game.owned_pool],
            owned_before,
        )

        self.assertEqual(
            [asdict(c) for c in SHOP_CATALOG],
            catalog_before,
        )

        self.assertEqual(
            [
                (asdict(c), count)
                for c, count in STARTING_POOL_PLAN
            ],
            starting_pool_before,
        )


if __name__ == "__main__":
    unittest.main()