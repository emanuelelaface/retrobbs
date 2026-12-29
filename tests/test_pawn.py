"""Portable integration and regression tests for the supplied The Pawn release."""
import hashlib
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from plugins import pawn
from plugins.pawn.disks import HERE, disks
from plugins.pawn.game import Game, Slots, Drive, boot, BYTE, READ
from plugins.pawn.processor import native
from plugins.pawn.terminal import hint_text, Session, koala
from estrai_pawn import koala as export_kla, strings, unpack, read_extras
from installa_pawn import update_menu
from prova_pawn import Preview

BASE = HERE.parents[1]
EXTRA = BASE/'recupero_pawn'


def play(g, *commands):
    for cmd in commands:
        r = g.play(cmd)
    return r


def guest():
    return SimpleNamespace(userid=0, userclass=0)


class Tests(unittest.TestCase):
    def test_recovery(self):
        import json
        d = disks()
        self.assertEqual(d.program, (EXTRA/'THE-PAWN.prg').read_bytes())
        self.assertEqual(d.resource(4), (EXTRA/'CAMEO.bin').read_bytes())
        text = list(strings(d.resource(2), d.resource(3)))
        self.assertEqual(text, json.loads((EXTRA/'testi.json').read_text('utf8')))
        self.assertEqual(len(text), 1181)
        self.assertEqual(sum(bool(t['text']) for t in text), 1180)
        self.assertIn('gravel path', text[0]['text'])
        self.assertIn('wristband', str(text))
        self.assertEqual(sorted(boot(d).ram[0xdfd:0xe1b]),list(range(30)))
        for i in range(30):
            raw = unpack(d.resource(5+i))
            f = HERE/'images'/f'{i:02}.KLA'
            self.assertEqual(f.read_bytes(), export_kla(raw))
            planes, bg = koala(f.name)
            self.assertEqual(planes[0][960:-960],raw[2:6082])
            self.assertEqual(planes[1][120:-120],raw[6146:])
            self.assertEqual(planes[2][120:-120],bytes([raw[1]])*760)
            self.assertEqual(bg,raw[0])

    def test_all_pictures_against_the_6510_decoder(self):
        # Independent check. Run the disk's own picture decoder in isolation,
        # including the graphics located on the second side.
        d = disks()
        m = boot(d)
        for i in range(30):
            drive = Drive(d)
            c,r = m.cpu,m.ram
            c.pc,c.s,c.a,r[1] = 0xe1b,0xf0,i+5,0x34
            r[0x1f1:0x1f3] = bytes([0x23,0xee])
            m.stop[0xee24] = 1
            for _ in range(6000):
                self.assertEqual(m.run(2000000),1)
                if c.pc == 0xee24:
                    break
                self.assertIn(c.pc,(READ,BYTE))
                drive.serve(m)
            self.assertEqual(c.pc,0xee24)
            rdata = bytes([r[0x1397],r[0x157d]])+bytes(r[0xc000:0xdaf8])
            self.assertEqual(unpack(d.resource(i+5)),rdata,i)

    def test_documents(self):
        import json
        guide, hints = read_extras(*((EXTRA/n).read_bytes() for n in ('DOX.prg','HINTS.prg')))
        self.assertIn('GRAPHICS NORMAL',guide)
        self.assertEqual(hints,json.loads((HERE/'data'/'indizi.json').read_text('utf8')))
        self.assertEqual(len(hints),11)
        self.assertNotIn(hints[0]['clues'][0].capitalize(),hint_text('/HINTS'))
        self.assertIn('Next clue',hint_text('/HINT 1'))
        self.assertIn('Use /HINTS',hint_text('/HINT -1'))

    def test_progress(self):
        g = Game()
        opening = g.start()
        self.assertEqual((opening.title,opening.score,opening.image), ('On The Path','0/1',0))
        self.assertIn('Version 2.3',opening.text)
        self.assertEqual(g.play('E').image,2)
        self.assertIn('sealed',g.play('WAIT').text)
        self.assertIn('got the note',g.play('TAKE NOTE').text)
        self.assertEqual(g.play('E').image,3)
        self.assertFalse(g.play('E').changes)
        self.assertEqual(g.play('E').image,4)
        self.assertEqual(g.play('E').title,'Gateway')
        reply = g.play('SHOW NOTE TO GUARD')
        self.assertTrue(reply.score.startswith('10/'))
        self.assertIn('palace',reply.text)
        self.assertIn('350',g.play('SCORE').text)
        self.assertFalse(g.play('QUIT').leave)
        self.assertTrue(play(g,'Q','Y').leave)

    def test_multiple_scenes_and_graphics_control(self):
        g=Game()
        g.start()
        r=g.play('E.E.E')
        self.assertEqual([x[0] for x in r.changes],[2,3])
        self.assertEqual(r.title,'On The Bridge')
        self.assertEqual(g.play('GRAPHICS OFF').image,None)
        self.assertEqual(g.play('GRAPHICS ON').image,3)
        self.assertEqual(play(g,'RESTART','YES').title,'On The Path')
        self.assertEqual(play(g,'N','N','N').image,6)

    def test_inventory_and_private_memory(self):
        a,b = Game(),Game()
        a.start()
        b.start()
        self.assertEqual(a.play('W').image,7)
        self.assertEqual(b.image,0)
        self.assertIn('jeans and a wristband',b.play('I').text)
        self.assertIn('silver band',b.play('EXAMINE WRISTBAND').text)
        self.assertIn('forest',a.play('LOOK').text)
        self.assertIsNot(a.m.mem,b.m.mem)

    def test_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            def person(uid):
                conn = SimpleNamespace(userid=uid,username='Test',userclass=1,
                                       bbs=SimpleNamespace(Paths={'bbsfiles':tmp}))
                g = Game(Slots.for_user(conn))
                g.start()
                return g
            a = person(1)
            play(a,'E','WAIT','TAKE NOTE','E')
            before = (a.title, a.score, a.image)
            self.assertIn('Saved',play(a,'SAVE','slot1','y').text)
            self.assertEqual(a.slots.names(),['slot1'])
            b = person(2)
            self.assertIn('not found',play(b,'LOAD','slot1','y').text)
            c = person(1)
            loaded = play(c,'LOAD','slot1','y')
            self.assertEqual((loaded.title,loaded.score,loaded.image),before)
            self.assertIn('note',c.play('I').text)
            self.assertEqual(c.play('LOOK').title,'Stone Bridge')
            with self.assertRaises(ValueError):
                a.slots.store('../test',b'x')
            conn = guest()
            Slots.for_user(conn).store('first',b'ok')
            self.assertEqual(Slots.for_user(conn).names(),['first'])
            self.assertEqual(Slots.for_user(guest()).names(),[])

    def test_menu(self):
        self.assertEqual(pawn.setup(), ('PAWN',[]))
        source = '[MAINMENU]\r\nsections = 1\r\n[MAINMENUSECTION1]\r\nentries = 1\r\nentry1key = x\r\nentry1func = EXIT\r\n'
        result,key = update_menu(source)
        self.assertEqual(key,'t')
        self.assertIn('entry2func = EXIT',result)
        self.assertEqual(update_menu(result)[0],result)
        with self.assertRaises(ValueError):
            update_menu(source.replace('key = x','key = t'))

    def test_plugin(self):
        for opt in ('full','no split','text'):
            conn = Preview()
            conn.local_saves = None
            if opt == 'text':
                conn.T56KVer=0
                conn.tml_mono={'CURSOR':None}
            elif opt == 'no split':
                conn.QueryFeature=lambda n: 128 if n==0xb3 else 0
            keys=iter('I\rE\rE\rE\r?\r/HINTS\r/HINT 1\r/IMAGE\r/EXIT\r')
            pics=[]
            frames=[]
            def key(n):
                self.assertLess(conn.row,25)
                self.assertLess(conn.col,40)
                self.assertEqual(len(conn.pixels),64000)
                frames.append(conn.top)
                return next(keys).encode() if conn.cursor else b' '
            conn.Receive=key
            def record(packet):
                pics.append(packet)
                Preview.Sendallbin(conn,packet)
            conn.Sendallbin=record
            pawn.plugFunction(conn)
            self.assertIsNone(next(keys,None))
            self.assertEqual(conn.top,0)
            self.assertEqual(13 in frames, opt=='full')
            self.assertEqual(len(pics),0 if opt=='text' else 4)
            if pics:
                self.assertEqual(pics[2],pics[3])
                self.assertNotEqual(pics[1],pics[2])

    def test_long_lines_and_back(self):
        conn=Preview()
        conn.local_saves=None
        chars = iter('A'*78+'\x08'*77+'\r_')
        conn.Receive = lambda n: next(chars).encode() if conn.cursor else b' '
        pawn.plugFunction(conn)
        self.assertIsNone(next(chars,None))
        self.assertEqual(conn.top,0)

    @unittest.skipUnless(native(), 'Optional native backend is not installed')
    def test_portable_and_c(self):
        a,b = Game(),Game(python=True)
        self.assertEqual(a.start(),b.start())
        for cmd in ('E','WAIT','TAKE NOTE','E','LOOK','EXAMINE NOTE'):
            self.assertEqual(a.play(cmd),b.play(cmd))
        self.assertEqual(hashlib.sha256(a.m.mem).digest(),hashlib.sha256(b.m.mem).digest())


if __name__ == '__main__':
    unittest.main()
