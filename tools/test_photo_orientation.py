# -*- coding: utf-8 -*-
"""photo_orientation のテスト（python3 tools/test_photo_orientation.py）"""
import json, os, sys, tempfile, types
sys.path.insert(0, os.path.dirname(__file__))
from PIL import Image
import photo_orientation as po


def main():
    with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as bk:
        po.ROOT = root
        po.PRODUCTS = os.path.join(root, 'data', 'products.json')
        po.LOG = os.path.join(root, 'data', 'photo_orientation_log.json')
        d = os.path.join(root, 'assets', 'products', 'k1')
        os.makedirs(os.path.join(d, 'thumb'))
        os.makedirs(os.path.join(root, 'data'))
        # 普通の写真：横長・左上に青い点
        im = Image.new('RGB', (400, 300), (200, 10, 10)); im.paste((0, 0, 255), (0, 0, 20, 20))
        im.save(os.path.join(d, '01.jpg'), quality=95)
        open(os.path.join(d, 'thumb', '01.webp'), 'wb').write(b'x')
        # 背景をそろえた写真：縦長4:5のキャンバスに横長の服
        bg = (243, 241, 236)
        v = Image.new('RGB', (400, 500), bg); v.paste((30, 30, 120), (60, 180, 340, 320))
        v.save(os.path.join(d, 'v2_front.jpg'), quality=95)
        Image.new('RGB', (200, 250), bg).save(os.path.join(d, 'v2_thumb.jpg'), quality=95)
        json.dump([{'sku': 'K1', 'published': True}], open(po.PRODUCTS, 'w'))
        args = types.SimpleNamespace(items=['k1/01.jpg=90', 'K1/v2_front.jpg=90'], backup=bk, date='2026-12-10', by='テスト')
        po.cmd_fix(args)
        with Image.open(os.path.join(d, '01.jpg')) as r:
            assert r.size == (300, 400), r.size
            assert r.getpixel((290, 5))[2] > 200          # 左上の青い点が右上へ（右回り90度）
            assert not r.info.get('exif')
        assert not os.path.exists(os.path.join(d, 'thumb', '01.webp'))
        with Image.open(os.path.join(bk, 'k1', '01.jpg')) as o:
            assert o.size == (400, 300)                   # 元の写真が残っている
        with Image.open(os.path.join(d, 'v2_front.jpg')) as r:
            assert r.size == (400, 500)                   # キャンバスは縦長のまま
            px = r.getpixel((200, 250)); assert px[2] > 90 and px[0] < 80, px   # 真ん中に服
            px = r.getpixel((200, 140)); assert px[2] > 90 and px[0] < 80, px   # 縦長に置き直された
        with Image.open(os.path.join(d, 'v2_thumb.jpg')) as t:
            assert t.size == (200, 250)
        assert os.path.exists(os.path.join(bk, 'k1', 'v2_thumb.jpg'))
        log = json.load(open(po.LOG, encoding='utf-8'))
        assert log['k1/01.jpg'][0]['deg'] == 90 and 'k1/v2_thumb.jpg' in log
        assert json.load(open(po.PRODUCTS))[0]['photo_checked'] == '2026-12-10'
    print('ok')


if __name__ == '__main__':
    main()
