import unittest
from game.state import GameState
from game.models import CharacterDef, Phase
from game.catalog import SHOP_CATALOG, STARTING_POOL_PLAN

KNIGHT = next(c for c in SHOP_CATALOG if c.name == 'Haunted Knight')
GHOST = next(c for c in SHOP_CATALOG if c.name == 'Ghost Child')
DOLL = next(c for c,n in STARTING_POOL_PLAN if c.name == 'Cursed Doll')
GUEST = STARTING_POOL_PLAN[0][0]
PLAIN = CharacterDef('Plain', 10, 1, False)

class RoundFlow(unittest.TestCase):
    def game(self, pool, guests=()):
        g = GameState(seed=7)
        g.round_draw_pool = list(pool)
        for guest in guests:
            c = g.create_character_instance(guest)
            self.assertTrue(g.insert_character_into_room('Main Hall', c))
        g.update_round_rewards_from_rooms()
        g.negative_count = g.max_room_negative_count()
        return g

    def test_last_draw_with_pacify(self):
        g = self.game([DOLL], [GHOST])
        g.draw_character()
        self.assertEqual(g.phase, Phase.ROUND)
        self.assertIsNotNone(g.draw_block_reason())
        user, target = [next(c for c in g.all_room_occupants() if c.definition == d) for d in (GHOST,DOLL)]
        points, money = g.round_points,g.round_money
        g.use_active_ability(user.uid, target.uid)
        self.assertEqual(g.phase, Phase.SHOP)
        self.assertTrue(target.pacified and user.ability_used)
        self.assertEqual((g.total_score,g.money),(points,money))

    def test_full_boot_reopens(self):
        g = self.game([GUEST], [KNIGHT, GUEST]+[PLAIN]*6)
        self.assertIsNotNone(g.draw_block_reason())
        self.assertTrue(g.has_usable_abilities())
        g.resolve_round_if_blocked()
        self.assertEqual(g.phase,Phase.ROUND)
        user = next(c for c in g.all_room_occupants() if c.definition==KNIGHT)
        target = next(c for c in g.all_room_occupants() if c.definition==PLAIN)
        g.use_active_ability(user.uid,target.uid)
        self.assertIsNone(g.draw_block_reason())
        self.assertEqual(g.phase,Phase.ROUND)
        self.assertEqual(g.round_draw_pool,[GUEST])
        g.draw_character()
        self.assertEqual(g.phase,Phase.SHOP)

    def test_no_valid_target_autobanks(self):
        g=self.game([GUEST],[GHOST])
        g.draw_character()
        self.assertEqual(g.phase,Phase.SHOP)

    def test_last_draw_without_ability(self):
        g=self.game([GUEST]); g.draw_character()
        self.assertEqual(g.phase,Phase.SHOP)

    def test_empty_after_clearout(self):
        g=self.game([DOLL],[DOLL,DOLL]); g.draw_character()
        self.assertEqual(g.phase,Phase.SHOP)
        self.assertEqual(g.total_score,0)
        self.assertFalse(g.all_room_occupants())

    def test_manual_bank_ignores_unused(self):
        g=self.game([], [GHOST,DOLL]); self.assertTrue(g.has_usable_abilities()); g.bank_round()
        self.assertEqual(g.phase,Phase.SHOP)

    def test_reserved_station_blocked_no_duplicate(self):
        g=self.game([PLAIN,GUEST],[KNIGHT]+[PLAIN]*6)
        # only the Greeter station remains: Plain doesn't qualify; Guest does
        g.pending_draw_index=0
        before=list(g.all_room_occupants()); g.draw_character()
        self.assertEqual(g.phase,Phase.ROUND)
        self.assertEqual(g.all_room_occupants(),before)
        self.assertEqual(g.pending_draw_index,0)
        self.assertEqual(len(g.round_draw_pool),2)
        knight=next(c for c in before if c.definition==KNIGHT)
        target=next(c for c in before if c.definition==PLAIN)
        g.use_active_ability(knight.uid,target.uid)
        self.assertIsNone(g.draw_block_reason())
        g.draw_character()
        self.assertEqual(g.round_draw_pool,[GUEST])
        self.assertEqual(g.pending_draw_index,None)

    def test_two_abilities_wait_until_last(self):
        g=self.game([], [KNIGHT,GHOST,GUEST])
        # Ghost can target Knight; Knight can target Guest.
        u=next(c for c in g.all_room_occupants() if c.definition==GHOST)
        k=next(c for c in g.all_room_occupants() if c.definition==KNIGHT)
        t=next(c for c in g.all_room_occupants() if c.definition==GUEST)
        g.use_active_ability(u.uid,k.uid)
        self.assertEqual(g.phase,Phase.ROUND)
        g.use_active_ability(k.uid,t.uid)
        self.assertEqual(g.phase,Phase.SHOP)

    def test_seeded_draws_with_unlocked_rooms(self):
        for seed in range(100):
            g=GameState(seed=seed)
            for r in g.rooms.values(): r.unlocked=True
            g.round_draw_pool.extend(SHOP_CATALOG*2)
            for _ in range(80):
                if g.phase!=Phase.ROUND: break
                if g.draw_block_reason():
                    g.bank_round(); break
                g.draw_character()
                occupants=g.all_room_occupants()
                self.assertEqual(len({c.uid for c in occupants}),len(occupants))
                for room in g.rooms.values():
                    self.assertLessEqual(len(room.occupants),room.capacity)
                    self.assertLessEqual(g.normal_occupant_count(room.name),g.normal_slot_capacity(room.name))
            self.assertNotEqual(g.phase,Phase.ROUND)

if __name__=='__main__': unittest.main()
