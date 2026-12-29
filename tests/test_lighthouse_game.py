"""Offline gameplay and 6510 parity tests. Contains spoilers."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from plugins.lighthouse.game import Game, ROOMS, STORY, MSG, LOST, END_HINT, HELD
from recupero.reference import COMMANDS, ITEMS, Reference, clean, string

FIRST = ('N,TAKE KEY,E,E,N,N,E,D,EXAMINE BOAT,TAKE OIL,U,W,N,TAKE HANDLE,'
         'S,S,S,W,W,U,UNLOCK DOOR,OPEN DOOR,GO DOOR,U,TAKE LAMP,U,U,USE OIL,'
         'D,D,TAKE LOG,READ LOG,D,GO DOOR,D,E,E,S,USE HANDLE,TAKE MEDALLION,'
         'N,E,USE MEDALLION,TAKE HAMMER,')
CAVE = 'W,W,W,W,W,W,GO PASSAGE,USE HAMMER,TAKE CRYSTAL,GO PASSAGE,E,E,E,U,GO DOOR,U,U,U,USE CRYSTAL'
SOLUTIONS = [(FIRST + 'U,RING BELL,D,' + CAVE).split(','),
             (FIRST + CAVE + ',D,D,D,GO DOOR,D,E,E,GO TOWER,PULL ROPE').split(',')]


def state(game):
    return [int(game.locked), int(game.open), game.location, 1,
            *(game.positions[name.upper()] for name in ITEMS),
            *(int(name in game.used) for name in ('OIL','HANDLE','MEDALLION','HAMMER','CRYSTAL')),
            int(game.rang), int(game.won), int(game.location == LOST), game.turn, game.light]


def machine_state(ref):
    m = ref.mem
    return list(m[0x8056:0x805a]) + [m[p] for p in ITEMS.values()] + list(m[0x8065:0x806f])


def words(text):
    # Compare prose without the C64's artificial spacing, layout and separators.
    return ''.join(c for c in text if c.isalnum())


def original_text(ref):
    out = list(ref.out)
    if out and string(out[0]).startswith('\x12'):
        out.pop(0)
    if out and out[0] in (0x2969, 0x284c) and len(out) > 1:
        # The pier routines fall through after reporting the wrong room.
        if out[1] == 0x395a:
            out.pop(0)
        elif out[1] in (0x384a, 0x38ec):
            out.pop(1)
    return ' '.join(clean(string(0x45c0 if p == 0x45b8 else p)) for p in out)


class Parity(unittest.TestCase):
    def compare(self, g, ref, command):
        pic = g.image
        result = g.play(command)
        ref.step(command)
        self.assertEqual(state(g), machine_state(ref))
        images = [pic if name == 'IMAGE' else name for name in ref.images]
        self.assertEqual([result.image] if result.image else [], images)
        text = result.text.removesuffix(END_HINT) if g.won else result.text
        if 0x664c in ref.out:
            # One supplied line stops mid-sentence. Check the original words
            # separately from the editorial completion in the port.
            self.assertIn('East lies the cave entrance.', text)
            text = text.replace('East lies the cave entrance.', 'East lies')
        self.assertEqual(words(text), words(original_text(ref)))
        return result

    def test_solutions_in_both_orders(self):
        for i, sequence in enumerate(SOLUTIONS):
            g, ref = Game(), Reference()
            ref.start()
            self.assertEqual([g.start().image], ref.images)
            self.assertEqual(words(g.start().text), words(original_text(ref)))
            for n, command in enumerate(sequence):
                with self.subTest(path=i, turn=n + 1, command=command):
                    result = self.compare(g, ref, command)
            self.assertTrue(g.won)
            self.assertEqual(result.image, '25.KLA')
            self.assertIn(STORY['end'][('crystal','bell')[i]], result.text)
            self.assertEqual(g.play('PLAY AGAIN').image, '06A.KLA')
            self.assertFalse(g.ended)

    def test_all_commands_by_location(self):
        self.assertEqual(list(COMMANDS), STORY['commands'])
        self.assertEqual(len(COMMANDS), 143)
        self.assertEqual(len(ROOMS)-1, 22)
        for loc in ROOMS:
            if loc == LOST:
                continue
            for command in COMMANDS:
                if command == 'EXIT':  # exits to RetroBBS anywhere
                    continue
                with self.subTest(location=loc, command=command):
                    g, ref = Game(), Reference()
                    g.enter(loc)
                    ref.mem[0x8058] = loc
                    ref.mem[0x8059] = 1
                    self.compare(g, ref, command)

    def test_loss_and_restart(self):
        g, ref = Game(), Reference()
        ref.start()
        for _ in range(30):
            self.compare(g, ref, 'INVENTORY')
        self.assertEqual(g.light, 0)
        self.assertFalse(g.ended)
        ref.step('LOOK')
        result = g.play('LOOK')
        self.assertEqual(state(g), machine_state(ref))
        self.assertEqual(result.image, '24.KLA')
        self.assertTrue(g.ended)
        self.assertEqual(g.play('TAKE KEY').text, END_HINT)
        self.compare(g, ref, 'PLAY AGAIN')
        self.assertEqual(g.light, 29)

    def test_last_move_still_shows_its_picture(self):
        g, ref = Game(), Reference()
        ref.start()
        for _ in range(30):
            self.compare(g, ref, 'INVENTORY')
        ref.step('N')
        result = g.play('N')
        self.assertEqual([result.prior_image, result.image], ref.images)
        self.assertEqual(state(g), machine_state(ref))

    def test_late_game_and_dropped_items(self):
        g, ref = Game(), Reference()
        ref.start()
        checks = {'TAKE LOG':'EXAMINE KEY,DROP KEY,LOOK,TAKE KEY',
                  'EXAMINE BOAT':'EXAMINE BOAT', 'USE OIL':'EXAMINE LIGHT',
                  'USE HANDLE':'EXAMINE HANDLE,EXAMINE WELL,EXAMINE BUCKET,USE HANDLE',
                  'USE MEDALLION':'EXAMINE ALTAR,USE MEDALLION',
                  'USE HAMMER':'EXAMINE MARKINGS,EXAMINE FLOOR,EXAMINE ROCKS,USE HAMMER',
                  'TAKE CRYSTAL':'INVENTORY,EXAMINE CRYSTAL,DROP CRYSTAL,LOOK,TAKE CRYSTAL'}
        for cmd in SOLUTIONS[0]:
            self.compare(g, ref, cmd)
            if cmd in checks:
                for extra in checks[cmd].split(','):
                    self.compare(g, ref, extra)
        self.assertTrue(g.won)

    def test_last_turn_refuel(self):
        g, ref = Game(), Reference()
        ref.start()
        for cmd in SOLUTIONS[0][:27] + ['EXAMINE LIGHT']*3 + ['USE OIL']:
            self.compare(g, ref, cmd)
        self.assertEqual(g.light, 99)
        self.assertFalse(g.ended)


class SessionState(unittest.TestCase):
    def test_graph(self):
        seen = {9}
        for _ in ROOMS:
            for loc in list(seen):
                seen.update(ROOMS[loc]['exits'].values())
                for route in STORY['go'].values():
                    if str(loc) in route['routes']:
                        seen.add(route['routes'][str(loc)])
                if loc == 4:
                    seen.add(5)
                if loc == 24:
                    seen.add(23)
        self.assertEqual(seen, set(ROOMS) - {LOST})

    def test_help_unknown_and_independence(self):
        def run(i):
            g = Game()
            self.assertEqual(g.play('  ? ').text, g.play('HELP').text)
            self.assertEqual(g.turn, 0)
            g.play('n')
            if i % 2:
                g.play('  TaKe   kEy ')
            self.assertEqual(g.play('EXAMINE FOG').text, MSG['unseen'])
            self.assertEqual(g.play('BOGUS').text, MSG['unknown'])
            self.assertTrue(g.play('EXIT').leave)
            return g.positions['KEY']
        with ThreadPoolExecutor(5) as pool:
            self.assertEqual(list(pool.map(run, range(20))), [0, HELD]*10)


if __name__ == '__main__':
    unittest.main()
