"""Cross-check the binary, regenerated data, menu patch and the local preview."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from plugins import lighthouse
from plugins.lighthouse.game import STORY
from recupero.assemble import assemble
from recupero.reference import PRG
from recupero.extract import story
from installa import install, update_menu
from prova import Preview
from test_lighthouse_game import SOLUTIONS


class Recovery(unittest.TestCase):
    def test_build(self):
        path = Path(__file__).resolve().parents[1] / 'recupero' / 'ADVENTURE.asm'
        self.assertEqual(assemble(path.read_text(encoding='utf8')), PRG)

    def test_recovered_data(self):
        self.assertEqual(story(), STORY)

    def test_menu_backup_idempotence_and_conflict(self):
        original = ('[MAINMENU]\r\nsections = 1\r\n[MAINMENUSECTION1]\r\n; Keep this\r\n'
                    'entries = 1\r\nentry1title = Exit\r\nentry1key = x\r\nentry1func = EXIT\r\n')
        with self.assertRaises(ValueError):
            update_menu(original.replace('key = x', 'key = l'))
        with tempfile.TemporaryDirectory() as temp, patch('builtins.print'):
            bbs = Path(temp)
            (bbs/'plugins').mkdir()
            (bbs/'common').mkdir()
            (bbs/'common/extensions.py').touch()
            ini = bbs/'omega.ini'
            ini.write_bytes(original.encode())
            install(bbs, dry_run=True)
            self.assertEqual(ini.read_bytes(), original.encode())
            install(bbs)
            install(bbs)
            self.assertEqual((bbs/'omega.ini.pre-lighthouse').read_bytes(), original.encode())
            self.assertIn(b'; Keep this\r\n', ini.read_bytes())
            self.assertIn(b'entry2func = EXIT', ini.read_bytes())
            self.assertIn(b'entry1func  = LIGHTHOUSE', ini.read_bytes())
            self.assertEqual(len(list((bbs/'plugins/lighthouse/images').glob('*.KLA'))), 26)
            (bbs/'plugins/lighthouse/game.py').write_text('# edited')
            with self.assertRaises(ValueError):
                install(bbs)

    def test_preview_end_to_end(self):
        for commands, ending in [(SOLUTIONS[0], '25.KLA'), (SOLUTIONS[1], '25.KLA'),
                                 (['LOOK']*31, '24.KLA')]:
            client = Preview()
            pictures = []
            inputs = iter('\r'.join(commands + ['EXIT']) + '\r')

            def receive(count):
                self.assertLess(client.row, 25)
                self.assertLess(client.col, 40)
                self.assertEqual(len(client.pixels), 64000)
                if client.cursor:
                    return next(inputs).encode('ascii')
                if not client.top:
                    pictures.append(bytes(client.pixels))
                return b' '

            client.Receive = receive
            lighthouse.plugFunction(client)
            self.assertIsNone(next(inputs, None))
            expected = Preview()
            planes, bg = lighthouse.terminal.koala(ending)
            expected.Sendallbin((*planes, bg))
            self.assertEqual(pictures[-1], expected.pixels)
            self.assertEqual(client.top, 0)
            self.assertEqual(len(expected.frame()), 192015)


if __name__ == '__main__':
    unittest.main()
