import random, unittest, time
from server import Room

class PokerTests(unittest.TestCase):
    def make(self, stacks):
        r=Room('TEST','test',{'stack':100000,'bb':20});p=[r.join(str(i)) for i in range(len(stacks))]
        for q,n in zip(p,stacks):q['chips']=n
        r.start(p[0]);return r,p
    def runout(self,r):
        for _ in range(5):
            if r.street=='done':break
            self.assertIsNotNone(r.runout_at);r.runout_at=0;r.expire()
        self.assertEqual(r.street,'done')
    def test_return_and_side_pot(self):
        for stacks,expected,bank in [([60000,10000,10000],50000,30000),([60000,30000,10000],30000,70000)]:
            r,p=self.make(stacks)
            # Three-handed dealer acts first before the flop.
            self.assertIs(r.players[r.turn],p[0]);r.act(p[0],'allin',0)
            while r.turn is not None:r.act(r.players[r.turn],'call',0)
            self.assertEqual(p[0]['chips'],expected);self.assertEqual(sum(q['total'] for q in p),bank);self.assertEqual(r.returns[0]['amount'],expected)
            self.runout(r);self.assertEqual(sum(q['chips'] for q in p),sum(stacks));self.assertEqual(sum(w['amount'] for w in r.winners),bank)
    def test_fold_return(self):
        r,p=self.make([60000,10000]);r.act(r.players[r.turn],'allin',0);r.act(r.players[r.turn],'fold',0)
        self.assertEqual(r.street,'done');self.assertEqual(sum(w['amount'] for w in r.winners),40);self.assertEqual(p[0]['chips'],60020)
    def test_autostart(self):
        r,p=self.make([1000,1000]);r.act(r.players[r.turn],'fold',0);self.assertIsNotNone(r.auto_at);r.auto_at=0;r.expire();self.assertEqual(r.hand,2)
    def test_random_hands(self):
        rng=random.Random(44)
        for n in range(2,10):
            for _ in range(30):
                stacks=[rng.randrange(1,4000) for _ in range(n)];r,p=self.make(stacks)
                for step in range(200):
                    if r.street=='done':break
                    if r.runout_at is not None:r.runout_at=0;r.expire();continue
                    q=r.players[r.turn];l=r.snapshot(q)['legal'];acts=['fold','call' if l['call'] else 'check'];
                    if l['allin']:acts.append('allin')
                    if l['raiseok'] and l['maxraise']>=l['minraise']:acts.append('raise')
                    a=rng.choice(acts);r.act(q,a,l['minraise'])
                self.assertEqual(r.street,'done');self.assertEqual(sum(q['chips'] for q in p),sum(stacks));self.assertTrue(all(q['chips']>=0 for q in p))
if __name__=='__main__':unittest.main()
