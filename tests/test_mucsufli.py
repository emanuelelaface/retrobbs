"""Offline checks for the Side 4 add-on. Run within the supplied RetroBBS."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from plugins import mucsufli as m


class Session:
    def __init__(self, keys=b'', cmd=4, flag=128):
        self.encoder = SimpleNamespace(
            name='PET64', nl='\r', bs='\x14', back='_', txt_geo=(40,25),
            tml_mono={'AT': True, 'HOME': True}, tml_multi={},
            ctrlkeys={'CRSRU':'\x91','CRSRD':'\x11','CRSRL':'\x9d','CRSRR':'\x1d'},
            decode=lambda raw:raw.swapcase())
        self.keys = bytearray(keys)
        self.mode = 'PET64'
        self.T56KVer = 0.8
        self.cmd, self.flag, self.connected = cmd, flag, True
        self.output, self.binary = [], []

    def QueryFeature(self, n):
        return {0x93:self.cmd,0xa4:1,0x81:1,0x82:2,0x92:3}.get(n, 128)

    def QueryClient(self, n):
        return {'GFXModes':self.flag} if n == 5 else None

    def Receive(self, n):
        return bytes([self.keys.pop(0)]) if self.keys else b''

    def SendTML(self, text):
        self.output.append(text)

    def Sendallbin(self, data):
        self.binary.append(data)


class SlideTests(unittest.TestCase):
    def test_feature_gates(self):
        self.assertEqual(m.setup(), ('MUCSUFLI', []))
        for cmd,flag in ((128,0),(4,0),(4,None),(128,128),(3,128),(4,3)):
            c=Session(b'1_',cmd,flag)
            m.plugFunction(c)
            self.assertEqual(c.binary,[m.packet(1,False)])
        self.assertTrue(m.supports_muc(Session()))
        c=Session()
        c.T56KVer=0.7
        self.assertFalse(m.supports_muc(c))
        c.encoder.name='PET264'
        self.assertFalse(m.supports_koala(c))

    def test_all_data(self):
        for i in range(1,5):
            ext=m.packet(i,True)
            self.assertEqual(ext[:6],bytes.fromhex('ff 93 01 00 3e 7a'))
            self.assertEqual(len(ext),31301)
            self.assertEqual(ext[6:-1],(m.DATA/f'{i}.muc').read_bytes())
            self.assertEqual(ext[-1],254)
            self.assertEqual(len(set(ext[6:-1])),256)
            stock=m.packet(i,False)
            koa=(m.DATA/f'{i}.koa').read_bytes()
            p=1
            self.assertEqual(stock[0],255)
            for preset,block in ((16,koa[2:8002]),(0,koa[8002:9002]),(32,koa[9002:10002])):
                self.assertEqual(stock[p:p+3],bytes((129,preset,130)))
                self.assertEqual(int.from_bytes(stock[p+3:p+5],'little'),len(block))
                self.assertEqual(stock[p+5:p+5+len(block)],block)
                p+=5+len(block)
            self.assertEqual(stock[p:],bytes((146,0,0,koa[-1],254)))

    def test_controls_restore_text(self):
        c=Session(b'\r\x1dMVM4I\r\x14')
        m.plugFunction(c)
        self.assertEqual(c.binary,[m.packet(1,True),m.packet(2,True),m.packet(2,False),
                                  m.packet(2,True,1),m.packet(2,False),m.packet(4,False),
                                  m.packet(4,False)])
        self.assertIn('<TEXT',c.output[-1])

    def test_text_only_and_disconnect(self):
        c=Session(b'\r')
        c.encoder.name='ASCII'
        c.T56KVer=0
        m.plugFunction(c)
        self.assertFalse(c.binary)
        c=Session()
        m.plugFunction(c)
        self.assertFalse(c.connected)

    def test_missing_or_unexpected_input(self):
        with patch.object(m,'DATA',m.DATA/'unavailable'):
            c=Session(b'1\r')
            with self.assertLogs(m.LOG,'WARNING'):
                m.plugFunction(c)
            self.assertFalse(c.binary)
            self.assertIn('<TEXT',c.output[-1])
        for bad in (0,-1,5):
            with self.assertRaises(ValueError):
                m.packet(bad,True)
        with self.assertRaises(ValueError):
            m.packet(1,True,4)
