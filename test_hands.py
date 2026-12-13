"""Deterministic hand and payout checks, plus independently enumerated 5-card reference."""
import collections, itertools, random, unittest
from server import Room, best, combo, fresh_deck, RANKS, SUITS

def reference5(cards):
    vals=sorted([RANKS.index(c[0])+2 for c in cards],reverse=True)
    groups=sorted(((n,v) for v,n in collections.Counter(vals).items()),reverse=True)
    flush=len({c[1] for c in cards})==1
    unique=sorted(set(vals),reverse=True)
    straight=unique[0] if len(unique)==5 and unique[0]-unique[-1]==4 else 5 if unique==[14,5,4,3,2] else 0
    if flush and straight:return (8,straight)
    if groups[0][0]==4:return (7,groups[0][1],groups[1][1])
    if [g[0] for g in groups]==[3,2]:return (6,groups[0][1],groups[1][1])
    if flush:return (5,*vals)
    if straight:return (4,straight)
    if groups[0][0]==3:return (3,groups[0][1],*sorted([v for n,v in groups[1:]],reverse=True))
    if groups[0][0]==groups[1][0]==2:return (2,groups[0][1],groups[1][1],groups[2][1])
    if groups[0][0]==2:return (1,groups[0][1],*sorted([v for n,v in groups[1:]],reverse=True))
    return (0,*vals)

def reference(cards):return max(reference5(c) for c in itertools.combinations(cards,5))

class HandTests(unittest.TestCase):
    def test_categories(self):
        cases=[('As Kd 9c 7h 2s',(0,14,13,9,7,2)),('2s 2d Ah Kc 9s',(1,2,14,13,9)),('As Ad Ks Kd 2s',(2,14,13,2)),('3s 3d 3h As Ks',(3,3,14,13)),('As 2d 3h 4c 5s',(4,5)),('As Js 9s 4s 2s',(5,14,11,9,4,2)),('Ks Kd Kh 2c 2s',(6,13,2)),('2s 2d 2h 2c As',(7,2,14)),('5s 6s 7s 8s 9s',(8,9)),('As Ks Qs Js Ts',(8,14)),('As Ad Ah Ks Kd Kh 2s',(6,14,13)),('As Ad Ks Kd Qh Qc Js',(2,14,13,12)),('As 2s 3s 4s 5s 6s 7h',(8,6))]
        for cards,score in cases:
            with self.subTest(cards=cards):self.assertEqual(best(cards.split()),score)
    def test_preflop(self):
        self.assertEqual(combo(['As','Kd']),'');self.assertEqual(combo(['As','Ad']),'Пара')
        self.assertEqual(combo('As Kd 9h 7s 2c'.split()),'Старшая карта')
    def test_reference(self):
        rng=random.Random(610);deck=[r+s for r in RANKS for s in SUITS]
        for _ in range(25000):
            cards=rng.sample(deck,rng.choice([5,6,7]));self.assertEqual(best(cards),reference(cards),cards)
    def settle(self,board,hands,contributions,folded=()):
        r=Room('TEST','test');p=[r.join(str(i)) for i in range(len(hands))];r.hand=1;r.street='river';r.dealer=0;r.board=board.split()
        for i,(q,h,n) in enumerate(zip(p,hands,contributions)):q.update(cards=h.split(),chips=100000-n,bet=0,total=n,fold=i in folded,inhand=True)
        all_cards=r.board+[c for q in p for c in q['cards']];self.assertEqual(len(set(all_cards)),len(all_cards));r.finish(True)
        self.assertEqual(sum(q['chips'] for q in p),100000*len(p));return r,p
    def test_pair_beats_ace_high(self):
        r,p=self.settle('2s 5d 8h Jc 3c',['2d 7s','As Kd'],[100,100]);self.assertEqual([(w['id'],w['amount'],w['combo']) for w in r.winners],[(p[0]['id'],200,'Пара')]);self.assertEqual(r.showdown[p[1]['id']],'Старшая карта')
    def test_kicker(self):
        r,p=self.settle('2s 5d 8h Jc 3c',['Jd As','Jh Kd'],[100,100]);self.assertEqual(r.winners[0]['id'],p[0]['id'])
    def test_board_tie(self):
        r,p=self.settle('As Ks Qs Js Ts',['2d 3h','4d 5h'],[100,100]);self.assertEqual([w['amount'] for w in r.winners],[100,100]);self.assertTrue(all(w['combo']=='Роял-флеш' for w in r.winners))
    def test_side_pots(self):
        r,p=self.settle('2s 5d 8h Jc 3c',['2d 7s','As Kd','5h 5c'],[30000,30000,10000]);self.assertEqual([pot['amount'] for pot in r.pots],[30000,40000]);self.assertEqual(r.pots[0]['winners'][0]['id'],p[2]['id']);self.assertEqual(r.pots[1]['winners'][0]['id'],p[0]['id'])
    def test_folded_pair(self):
        r,p=self.settle('2s 5d 8h Jc 3c',['2d 7s','As Kd','Qs Td'],[100,100,100],folded=(0,));self.assertEqual(r.winners[0]['id'],p[1]['id']);self.assertEqual(r.winners[0]['amount'],300)
    def test_nine_players_only_best_wins(self):
        r,p=self.settle('2s 5d 8h Jc 3c',['2d 7s','As Kd','Qs Td','9s 6d','4s 7d','Ah Kh','9d Qd','Tc 6c','4h 7h'],[100]*9)
        self.assertEqual([(w['id'],w['amount']) for w in r.winners],[(p[0]['id'],900)])
        self.assertEqual([q['won'] for q in r.history[-1]['details']],[900]+[0]*8)
    def test_history_privacy(self):
        r,p=self.settle('2s 5d 8h Jc 3c',['2d 7s','As Kd','Qs Td'],[100]*3,folded=(0,))
        self.assertEqual(r.history[-1]['details'][0]['cards'],[])
        self.assertEqual(r.history[-1]['details'][1]['cards'],['As','Kd'])
    def test_random_deck_unique(self):
        expected={r+s for r in RANKS for s in SUITS}
        for _ in range(1000):
            d=fresh_deck();self.assertEqual(len(d),52);self.assertEqual(set(d),expected)

if __name__=='__main__':unittest.main()
