import unittest
from server import Room
import test_hands

class V7Tests(unittest.TestCase):
    def settle(self,*args,**kwargs):
        return test_hands.HandTests().settle(*args,**kwargs)
    def test_equal_bets_pair_wins_only(self):
        r,p=self.settle('2s 5d 8h Jc 3c',['2d 7s','As Kd'],[1000,1000])
        self.assertEqual(p[0]['chips'],101000);self.assertEqual(p[1]['chips'],99000)
        self.assertEqual(r.snapshot(p[1])['pot'],2000);self.assertFalse(r.pots[0]['tied'])
    def test_board_pair_kicker(self):
        r,p=self.settle('2s 2d 8h Jc 3c',['As Kd','Qs Td'],[1000,1000])
        self.assertEqual([w['id'] for w in r.winners],[p[0]['id']]);self.assertEqual(r.showdown[p[1]['id']],'Пара')
    def test_true_tie(self):
        r,p=self.settle('As Ks Qs Js Ts',['2d 3h','4d 5h'],[100,100])
        self.assertTrue(r.pots[0]['tied']);self.assertEqual([w['amount'] for w in r.winners],[100,100])
    def test_refund_is_not_win(self):
        r,p=self.settle('2s 5d 8h Jc 3c',['As Kd','2d 7s'],[60000,10000])
        self.assertEqual(r.winners[0]['id'],p[1]['id']);self.assertEqual(r.winners[0]['amount'],20000);self.assertEqual(len(r.winners),1)
        self.assertEqual(r.returns[0]['amount'],50000);self.assertEqual(r.returns[0]['id'],p[0]['id'])
    def test_dead_stakes(self):
        r,p=self.settle('2s 5d 8h Jc 3c',['2d 7s','As Kd','Qs Td'],[100,200,200],folded=(1,2))
        self.assertEqual(len(r.winners),1);self.assertEqual(r.winners[0]['amount'],500);self.assertEqual(r.returns,[])
    def test_side_pots_two_different_winners(self):
        r,p=self.settle('2s 5d 8h Jc 3c',['2d 7s','As Kd','5h 5c'],[30000,30000,10000]);self.assertEqual([pot['amount'] for pot in r.pots],[30000,40000]);self.assertEqual([pot['winners'][0]['id'] for pot in r.pots],[p[2]['id'],p[0]['id']])
    def test_rebuy(self):
        r=Room('TEST','test',{'stack':100000,'rebuyLimit':2});p=r.join('a')
        with self.assertRaises(ValueError):r.refill(p,1000)
        p['chips']=1
        with self.assertRaises(ValueError):r.refill(p,1000)
        p['chips']=0
        with self.assertRaises(ValueError):r.refill(p,1001)
        r.street='river'
        with self.assertRaises(ValueError):r.refill(p,1000)
        r.street='done';r.refill(p,1000);self.assertEqual(p['chips'],1000)
        p['chips']=0;r.refill(p,1000);p['chips']=0
        with self.assertRaises(ValueError):r.refill(p,1000)
if __name__=='__main__':unittest.main()

class HighlightTests(unittest.TestCase):
    def test_exact_five_and_pair(self):
        from server import best,winning_five,made_cards
        r,p=test_hands.HandTests().settle('2s 5d 8h Jc 3c',['2d 7s','As Kd'],[100,100])
        snap=r.snapshot(p[0]);five=snap['winningCards'][p[0]['id']]
        self.assertEqual(len(five),5);self.assertEqual(best(five),best(p[0]['cards']+r.board));self.assertEqual(set(snap['madeCards'][p[0]['id']]),{'2s','2d'});self.assertEqual(snap['pots'][0]['winners'][0]['cards'],five)
        self.assertNotIn(p[1]['id'],snap['winningCards'])
    def test_board_tie_uses_board(self):
        from server import winning_five
        board='As Kd Qh Jc Ts'.split();self.assertEqual(winning_five(board,['Ah','2s']),board)
    def test_side_pots_separate_fives(self):
        from server import best
        r,p=test_hands.HandTests().settle('2s 5d 8h Jc 3c',['2d 7s','As Kd','5h 5c'],[30000,30000,10000]);s=r.snapshot(p[0]);self.assertEqual(len(s['winningCards']),2)
        for pot in s['pots']:
            for w in pot['winners']:
                self.assertEqual(len(w['cards']),5);self.assertEqual(list(best(w['cards'])),w['score']);self.assertEqual(w['cards'],s['winningCards'][w['id']])
