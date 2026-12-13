import unittest
from server import Room

class Preactions(unittest.TestCase):
    def room(self):
        r=Room('TEST','test',{'blindGrowth':0});p=[r.join(str(i)) for i in range(3)];r.start(p[0]);return r,p
    def queue(self,r,p,mode):r.set_preaction(p,mode,r.hand,r.street,r.target)
    def flop(self,r):
        while r.street=='preflop':
            p=r.players[r.turn];r.act(p,'call' if p['bet']<r.target else 'check',0)
    def test_checkfold_folds_to_bet(self):
        r,p=self.room();q=r.players[r.nextidx(r.turn,r.pending)];self.queue(r,q,'checkfold');r.act(r.players[r.turn],'raise',60);self.assertTrue(q['fold']);self.assertNotIn(q['id'],r.preactions)
    def test_call_does_not_follow_raise(self):
        r,p=self.room();q=r.players[r.nextidx(r.turn,r.pending)];self.queue(r,q,'call');balance=q['chips'];r.act(r.players[r.turn],'raise',60);self.assertEqual(r.players[r.turn],q);self.assertEqual(q['chips'],balance);self.assertNotIn(q['id'],r.preactions)
    def test_call_exact(self):
        r,p=self.room();q=r.players[r.nextidx(r.turn,r.pending)];balance=q['chips'];need=r.target-q['bet'];self.queue(r,q,'call');r.act(r.players[r.turn],'call',0);self.assertEqual(q['chips'],balance-need);self.assertNotEqual(r.players[r.turn],q)
    def test_private_cancel(self):
        r,p=self.room();q=r.players[r.nextidx(r.turn,r.pending)];self.queue(r,q,'fold');self.assertEqual(r.snapshot(q)['preaction']['mode'],'fold');self.assertIsNone(r.snapshot(r.players[r.turn])['preaction']);self.assertTrue(all('preaction' not in x for x in r.snapshot(r.players[r.turn])['players']));r.set_preaction(q,'cancel',r.hand,r.street,r.target);r.act(r.players[r.turn],'call',0);self.assertFalse(q['fold']);self.assertEqual(r.players[r.turn],q)
    def test_check_and_checkfold_free(self):
        r,p=self.room();self.flop(r);first=r.players[r.turn];q=r.players[r.nextidx(r.turn,r.pending)];self.queue(r,q,'check');r.act(first,'check',0);self.assertEqual(q['action'],'Чек');self.assertNotIn(q['id'],r.preactions)
        last=r.players[r.turn];r.act(last,'check',0);self.assertEqual(r.street,'turn');self.assertFalse(r.preactions)
        q=r.players[r.nextidx(r.turn,r.pending)];self.queue(r,q,'checkfold');r.act(r.players[r.turn],'check',0);self.assertEqual(q['action'],'Чек')
    def test_auto_bet_only_if_no_bet(self):
        r,p=self.room();self.flop(r);q=r.players[r.nextidx(r.turn,r.pending)];self.queue(r,q,'bet');r.act(r.players[r.turn],'check',0);self.assertEqual(q['bet'],r.bb);self.assertEqual(r.target,r.bb)
    def test_auto_bet_cancel_on_bet(self):
        r,p=self.room();self.flop(r);q=r.players[r.nextidx(r.turn,r.pending)];self.queue(r,q,'bet');r.act(r.players[r.turn],'raise',r.bb);self.assertEqual(r.players[r.turn],q);self.assertEqual(q['bet'],0)
    def test_check_cancel_on_bet(self):
        r,p=self.room();self.flop(r);q=r.players[r.nextidx(r.turn,r.pending)];self.queue(r,q,'check');r.act(r.players[r.turn],'raise',r.bb);self.assertEqual(r.players[r.turn],q);self.assertFalse(q['fold'])
    def test_reset_after_hand_and_stale_request(self):
        r,p=self.room();q=r.players[r.nextidx(r.turn,r.pending)];self.queue(r,q,'fold');r.act(r.players[r.turn],'fold',0);self.assertEqual(r.street,'done');self.assertFalse(r.preactions);r.start(p[0]);self.assertFalse(r.preactions)
        with self.assertRaises(ValueError):r.set_preaction(q,'fold',r.hand-1,r.street,r.target)
    def test_checkcall_exact(self):
        r,p=self.room();q=r.players[r.nextidx(r.turn,r.pending)];self.queue(r,q,'checkcall');r.act(r.players[r.turn],'call',0);self.assertTrue(q['action'].startswith('Колл'))
    def test_turn_serial_increases(self):
        r,p=self.room();old=r.turn_serial;r.act(r.players[r.turn],'call',0);self.assertGreater(r.turn_serial,old);self.assertEqual(r.snapshot(p[0])['turnSerial'],r.turn_serial)
if __name__=='__main__':unittest.main()
