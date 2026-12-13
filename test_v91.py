import unittest
from server import best, combo_name
class OrderTests(unittest.TestCase):
    def test_strict_order(self):
        rows = [('Роял-флеш', 'As Ks Qs Js Ts'), ('Стрит-флеш', '9h 8h 7h 6h 5h'), ('Каре', 'Ah Ad Ac As 2d'), ('Фулл-хаус', 'Kh Kd Kc 8s 8h'), ('Флеш', 'Ad Jd 8d 5d 2d'), ('Стрит', '9s 8d 7c 6h 5s'), ('Тройка', 'Qs Qd Qh 8c 4d'), ('Две пары', 'Js Jd 7h 7c As'), ('Пара', '9s 9h Ac Jd 4s'), ('Старшая карта', 'As Kd 9c 7h 2s')]
        scores=[best(cards.split()) for name,cards in rows]
        self.assertEqual([combo_name(s) for s in scores],[name for name,cards in rows])
        for high,low in zip(scores,scores[1:]):
            self.assertGreater(high,low)
        self.assertEqual(len(set(scores)),10)
if __name__=='__main__':unittest.main()
