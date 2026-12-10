# -*- coding: utf-8 -*-
"""photo_rotate のテスト（python3 tools/test_photo_rotate.py）"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))
from PIL import Image
import photo_rotate as pr


def make(root, sku, name, size):
    d = os.path.join(root, 'assets', 'products', sku)
    os.makedirs(os.path.join(d, 'thumb'), exist_ok=True)
    im = Image.new('RGB', size, (200, 10, 10))
    im.putpixel((0, 0), (0, 0, 255))   # 左上に青い点
    im.save(os.path.join(d, name), 'JPEG', quality=95)
    open(os.path.join(d, 'thumb', os.path.splitext(name)[0] + '.webp'), 'wb').write(b'x')


def main():
    with tempfile.TemporaryDirectory() as root:
        os.makedirs(os.path.join(root, 'data'))
        make(root, 'k1', '01.jpg', (400, 300))
        make(root, 'k1', '02.jpg', (400, 300))
        products = [{'sku': 'K1', 'photo_rotate': {'01.jpg': 90, '02.jpg': 0, '../x.jpg': 90, '09.jpg': 90}}]
        # 2026-12-10：スイッチのファイルが無ければ回さない（自動回転は止めている）
        assert pr.apply_rotations(root, products, log=lambda *_: None) == 0
        with Image.open(os.path.join(root, 'assets/products/k1/01.jpg')) as im:
            assert im.size == (400, 300), im.size
        open(os.path.join(root, pr.AUTO_SWITCH), 'w').close()
        n = pr.apply_rotations(root, products, log=lambda *_: None)
        assert n == 1, n
        with Image.open(os.path.join(root, 'assets/products/k1/01.jpg')) as im:
            assert im.size == (300, 400), im.size        # 横長 → 縦長
            assert not im.info.get('exif')
        with Image.open(os.path.join(root, 'assets/products/k1/02.jpg')) as im:
            assert im.size == (400, 300)                 # 0度は回さない
        assert not os.path.exists(os.path.join(root, 'assets/products/k1/thumb/01.webp'))
        assert os.path.exists(os.path.join(root, 'assets/products/k1/thumb/02.webp'))
        led = json.load(open(os.path.join(root, 'data/photo_rotated.json'), encoding='utf-8'))
        assert led == {'k1/01.jpg': 90}, led
        # 2回目は回さない
        assert pr.apply_rotations(root, products, log=lambda *_: None) == 0
        with Image.open(os.path.join(root, 'assets/products/k1/01.jpg')) as im:
            assert im.size == (300, 400)
    print('ok')


if __name__ == '__main__':
    main()
