"""tools/carousel.py の選び方のテスト（画像は作らない）。python3 tools/test_carousel.py"""
import datetime as dt, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import carousel as c

TODAY = '2026-12-25'
SALE = {'from': '2026-12-12 00:00', 'to': '2027-01-01 00:00', 'by_sku': {'S1': {'rate': 30, 'base': 10000, 'after': 7700}, 'S2': {'rate': 15, 'base': 5000, 'after': 5500}}}


def prod(sku, cat='メンズ／トップス／Tシャツ', genre='tops', price=10000, days=60, **kw):
    d = (dt.date.fromisoformat(TODAY) - dt.timedelta(days=days)).isoformat()
    p = {'sku': sku, 'published': True, 'status': 'available', 'release': 'live', 'category': cat, 'genre': genre,
         'prices': {'site': price}, 'images': ['/x.jpg'], 'published_date': d, 'product_name': 'N' + sku}
    p.update(kw)
    return p


class T(unittest.TestCase):
    def led(self, **kw):
        return {'runs': 0, 'd_runs': 0, 'items': {}, 'dates': {}, **kw}

    def test_filters(self):
        ps = [prod('A1'), prod('A2', days=10), prod('A3', price=0), prod('A4', images=[]), prod('A5', status='sold'),
              prod('A6', release='draft'), prod('A7', published=False)]
        got, why = c.eligible(ps, TODAY, {}, self.led(), None)
        self.assertEqual([x['p']['sku'] for x in got], ['A1'])
        self.assertEqual(why['在庫30日未満'], 1); self.assertEqual(why['値段なし'], 1); self.assertEqual(why['写真なし'], 1)

    def test_cooldown_28(self):
        l = self.led(items={'A1': {'last': '2026-11-28', 'count': 1}, 'A2': {'last': '2026-11-27', 'count': 1}})
        got, why = c.eligible([prod('A1'), prod('A2')], TODAY, {}, l, None)   # 27日前＝除外／28日前＝OK
        self.assertEqual([x['p']['sku'] for x in got], ['A2'])

    def test_first_seen_overrides_published_date(self):
        got, _ = c.eligible([prod('A1', days=5)], TODAY, {'A1': '2026-01-01'}, self.led(), None)
        self.assertEqual(got[0]['days'], (dt.date(2026, 12, 25) - dt.date(2026, 1, 1)).days)

    def test_sale(self):
        self.assertEqual(c.sale_info(prod('S1'), TODAY, SALE), {'rate': 30, 'after': 7700})
        self.assertEqual(c.sale_info(prod('S1', price=9000), TODAY, SALE), 'mismatch')       # 値段が表と違う
        self.assertIsNone(c.sale_info(prod('S2', price=5000), TODAY, SALE))                 # 下限で割引なし
        self.assertIsNone(c.sale_info(prod('S1'), '2027-01-01', SALE))                      # 期間外
        got, why = c.eligible([prod('S1', price=9000)], TODAY, {}, self.led(), SALE)
        self.assertEqual(got, []); self.assertEqual(why['セールの表と値段が違う'], 1)

    def test_tax(self):
        self.assertEqual(c.tax_price(14080), 15490); self.assertEqual(c.tax_price(10000), 11000)

    def test_pattern_rotation_and_skip(self):
        ps = [prod(f'M{i}') for i in range(8)] + [prod(f'L{i}', cat='レディース／トップス／ブラウス') for i in range(6)]
        cands, _ = c.eligible(ps, TODAY, {}, self.led(), None)
        self.assertEqual(c.pick_pattern(self.led(runs=0), cands)[0], 'A')
        self.assertEqual(c.pick_pattern(self.led(runs=1), cands)[0], 'B')
        self.assertEqual(c.pick_pattern(self.led(runs=2), cands)[0], 'C')
        self.assertEqual(c.pick_pattern(self.led(runs=3), cands)[0], 'D')
        pat, g, pool = c.pick_pattern(self.led(runs=1), [x for x in cands if gender_m(x)])   # レディース不足→次（C）へ飛ばす
        self.assertEqual(pat, 'C')

    def test_sample_weighted_unique_deterministic(self):
        pool = [{'p': prod(f'P{i}'), 'days': 30 + i} for i in range(10)]
        a = c.weighted_sample(pool, 6, 7); b = c.weighted_sample(pool, 6, 7)
        self.assertEqual([x['p']['sku'] for x in a], [x['p']['sku'] for x in b])
        self.assertEqual(len({x['p']['sku'] for x in a}), 6)
        heavy = [{'p': prod('H'), 'days': 10000}] + [{'p': prod(f'x{i}'), 'days': 1} for i in range(30)]
        n = sum(1 for s in range(200) if c.weighted_sample(heavy, 1, s)[0]['p']['sku'] == 'H')
        self.assertGreater(n, 180)                                                           # 日数が長い品がほぼ必ず選ばれる

    def test_undo(self):
        l = {'runs': 2, 'd_runs': 0, 'items': {'A': {'last': '2026-12-25', 'count': 2}, 'B': {'last': '2026-12-25', 'count': 1}},
             'dates': {'2026-12-21': {'pattern': 'A', 'skus': ['A']}, '2026-12-25': {'pattern': 'B', 'skus': ['A', 'B']}}}
        l = c.build.__globals__['_undo'](l, '2026-12-25')
        self.assertEqual(l['runs'], 1); self.assertEqual(l['items']['A'], {'last': '2026-12-21', 'count': 1}); self.assertNotIn('B', l['items'])

    def test_short_name(self):
        self.assertEqual(c.short_name({'product_name': '洋白スプーンのペンダント（GAW・ホワイトハーツ）'}), '洋白スプーンのペンダント')
        self.assertTrue(c.short_name({'product_name': 'あ' * 40}).endswith('…'))


def gender_m(x):
    return c.gender_of(x['p']) == 'C'


if __name__ == '__main__':
    unittest.main(verbosity=1)
