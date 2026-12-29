"""Each adventure appears once: in Omega64's single menu, or under E in config.ini."""
import configparser
from pathlib import Path
import unittest

from installa import update_menu as lighthouse
from installa_pawn import update_menu as pawn


class GamesMenuTests(unittest.TestCase):
    def test_games_menu(self):
        for config, number in [('omega.ini',None), ('config.ini',9)]:
            with self.subTest(config=config):
                source = (Path(__file__).resolve().parents[1]/config).read_text('utf8')
                cfg = configparser.ConfigParser(interpolation=None)
                cfg.read_string(source)
                def entries(menu):
                    for section in range(1, cfg[menu].getint('sections')+1):
                        sec = cfg[f'{menu}SECTION{section}']
                        for n in range(1,sec.getint('entries')+1):
                            yield (sec.get(f'entry{n}key'),sec.get(f'entry{n}func'),
                                   sec.get(f'entry{n}id'),sec.get(f'entry{n}title'))
                count = int(cfg['MAIN'].get('menus',cfg['MAIN'].get('menues','1')))
                games = main = list(entries('MAINMENU'))
                if number is None:
                    self.assertEqual(count,1)
                else:
                    self.assertGreaterEqual(count,number)
                    self.assertEqual([x[1:3] for x in main if x[0]=='e'], [('SWITCHMENU',str(number))])
                    self.assertFalse(any(x[1] in ('LIGHTHOUSE','PAWN') for x in main))
                    target = f'MENU{number}'
                    self.assertEqual(cfg[target]['title'],'Games')
                    games = list(entries(target))
                    self.assertIn(('_','BACK'),[x[:2] for x in games])
                for key, func, title in [('l','LIGHTHOUSE','The Lighthouse'),('t','PAWN','The Pawn')]:
                    self.assertEqual([x for x in games if x[0]==key or x[1]==func],[(key,func,None,title)])
                self.assertEqual(lighthouse(source,number==9),(source,'l'))
                self.assertEqual(pawn(source,number==9),(source,'t'))
