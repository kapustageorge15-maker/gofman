"""Statistical smoke test for the actual server shuffle, not a proof of randomness."""
from collections import Counter
from math import comb
from server import fresh_deck, RANKS, SUITS
import sys

def audit(n=100000):
    expected={r+s for r in RANKS for s in SUITS}
    positions=[Counter() for _ in range(52)];pairs=aces=0
    for _ in range(n):
        deck=fresh_deck()
        assert len(deck)==52 and set(deck)==expected
        # Room.start deals from the end, one card per player per round.
        for i,c in enumerate(reversed(deck)):positions[i][c]+=1
        a,b=deck[-1],deck[-3]  # first seat, two-player game
        pairs+=a[0]==b[0];aces+=a[0]==b[0]=='A'
    expected_count=n/52
    def chi(counts):return sum((counts[c]-expected_count)**2/expected_count for c in expected)
    print(f'Decks: {n:,}; unique valid cards in every deck: yes')
    print(f'First dealt card: min={min(positions[0].values())}, max={max(positions[0].values())}, expected={expected_count:.2f}; chi-square={chi(positions[0]):.3f}, df=51')
    print(f'All 52 positions: chi-square min={min(map(chi,positions)):.3f}, max={max(map(chi,positions)):.3f}, df=51 each')
    print(f'Pocket pair: {pairs:,}/{n:,} = {pairs/n:.4%}; theoretical {3/51:.4%}')
    print(f'Pocket aces: {aces:,}/{n:,} = {aces/n:.4%}; theoretical {comb(4,2)/comb(52,2):.4%}')
    print('Statistical checks cannot prove fairness; server implementation uses secrets.SystemRandom (OS CSPRNG).')
if __name__=='__main__':audit(int(sys.argv[1]) if len(sys.argv)>1 else 100000)
