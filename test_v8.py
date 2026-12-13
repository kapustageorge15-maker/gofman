import base64, unittest, time
from server import Room

class V8Tests(unittest.TestCase):
    def test_blind_orbit(self):
        r=Room('TEST','test',{'stack':100000,'bb':20,'blindGrowth':50});p=[r.join(str(i)) for i in range(3)]
        for hand,bb,left in [(1,20,2),(2,20,1),(3,20,0),(4,30,2),(5,30,1),(6,30,0),(7,45,2)]:
            r.start(p[0]);self.assertEqual(r.hand,hand);self.assertEqual(r.bb,bb);self.assertEqual(r.sb,bb//2);self.assertEqual(r.snapshot(p[0])['blindHandsLeft'],left)
            while r.street!='done':r.act(r.players[r.turn],'fold',0)
        self.assertEqual(r.blind_level,3);self.assertEqual(sum(q['chips'] for q in p),300000)
    def test_fixed_blinds(self):
        r=Room('TEST','test',{'blindGrowth':0});[r.update_blinds(2) for _ in range(8)];self.assertEqual(r.bb,20)
    def test_runout(self):
        r=Room('TEST','test');p=[r.join(str(i)) for i in range(2)];r.start(p[0]);r.act(r.players[r.turn],'allin',0);r.act(r.players[r.turn],'call',0)
        for street,delay,n in [('preflop',4,0),('flop',5,3),('turn',8,4),('river',4,5)]:
            s=r.snapshot(p[0]);self.assertEqual(s['street'],street);self.assertEqual(s['runoutDuration'],delay);self.assertEqual(len(s['board']),n);self.assertGreater(s['runoutSeconds'],delay-1);self.assertEqual(r.winners,[])
            r.runout_at=time.monotonic()-1;r.expire()
        self.assertEqual(r.street,'done');self.assertEqual(sum(q['chips'] for q in p),2000)
    def test_photo(self):
        r=Room('TEST','test');a,b=r.join('a'),r.join('b');raw=base64.b64encode(b'\xff\xd8example\xff\xd9').decode()
        with self.assertRaises(ValueError):r.set_table_photo(b,raw)
        with self.assertRaises(ValueError):r.set_table_photo(a,'invalid')
        r.set_table_photo(a,raw);self.assertGreater(r.table_photo_version,0);self.assertEqual(r.snapshot(a)['tablePhoto'],r.snapshot(b)['tablePhoto']);r.leave(a);r.set_table_photo(b,'');self.assertEqual(r.snapshot(b)['tablePhoto'],0);self.assertIsNone(r.table_photo)
if __name__=='__main__':unittest.main()
