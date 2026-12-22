import unittest

from game.state import GameState
from game.models import Phase
from game.catalog import SHOP_CATALOG, STARTING_POOL_PLAN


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


class PurifyTests(unittest.TestCase):

    def setUp(self):
        self.game = GameState(seed=7)

    def place(self, definition, room="Main Hall"):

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

    def test_purify_only_affects_current_room(self):

        self.game.rooms["Kitchen"].unlocked = True

        doll_one = self.place(DOLL)
        doll_two = self.place(DOLL)
        purifier = self.place(PURIFIER)

        other_doll = self.place(DOLL, "Kitchen")

        rewards_before = (
            self.game.round_points,
            self.game.round_money,
        )

        station_before = doll_one.station_id
        pool_before = list(self.game.round_draw_pool)

        self.game.use_active_ability(purifier.uid)

        self.assertTrue(doll_one.pacified)
        self.assertTrue(doll_two.pacified)
        self.assertTrue(purifier.ability_used)

        self.assertFalse(other_doll.pacified)
        self.assertTrue(other_doll.negative)

        self.assertEqual(
            self.game.room_negative_count("Main Hall"),
            0,
        )

        self.assertEqual(
            self.game.room_negative_count("Kitchen"),
            1,
        )

        self.assertEqual(
            (
                self.game.round_points,
                self.game.round_money,
            ),
            rewards_before,
        )

        self.assertEqual(
            doll_one.station_id,
            station_before,
        )

        self.assertEqual(
            self.game.round_draw_pool,
            pool_before,
        )

    def test_no_targets_does_not_exhaust(self):

        purifier = self.place(PURIFIER)
        self.place(GUEST)

        self.game.use_active_ability(purifier.uid)

        self.assertFalse(purifier.ability_used)

        self.assertFalse(
            self.game.can_use_purify_ability(purifier.uid)
        )

    def test_purify_cannot_be_used_twice(self):

        purifier = self.place(PURIFIER)
        self.place(DOLL)

        self.game.use_active_ability(purifier.uid)

        new_doll = self.place(DOLL)

        self.game.use_active_ability(purifier.uid)

        self.assertTrue(purifier.ability_used)
        self.assertFalse(new_doll.pacified)

    def test_last_draw_waits_for_purify(self):

        doll = self.place(DOLL)

        self.game.round_draw_pool = [PURIFIER]

        self.game.draw_character()

        self.assertEqual(
            self.game.phase,
            Phase.ROUND,
        )

        purifier = next(
            c for c in self.game.all_room_occupants()
            if c.name == "Purifier"
        )

        self.assertTrue(
            self.game.has_usable_abilities()
        )

        self.game.use_active_ability(purifier.uid)

        self.assertTrue(doll.pacified)

        self.assertEqual(
            self.game.phase,
            Phase.SHOP,
        )

    def test_unused_purify_without_targets_autobanks(self):

        self.game.round_draw_pool = [PURIFIER]

        self.game.draw_character()

        self.assertEqual(
            self.game.phase,
            Phase.SHOP,
        )


if __name__ == "__main__":
    unittest.main()