"""data/sale.json を作る（歳末セールの率と割引後の値段。build_site.py の表の写し）。
build_site.py の YE_SKU_RATES・YE_PRICE_TABLE・BF_SALES だけを取り出して計算する（ページは作らない）。
使い方：python3 tools/export_sale_json.py   ※表を直したら（build_site.py の注意書きどおり）これも走らせて data/sale.json を更新する。"""
import ast, json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = open(os.path.join(ROOT, 'tools', 'build_site.py'), encoding='utf-8').read()
tree = ast.parse(src)
want = {'YE_SKU_RATES', 'YE_PRICE_TABLE', 'BF_SALES'}
ns = {}
for node in tree.body:
    if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in want for t in node.targets):
        exec(compile(ast.Module([node], []), 'build_site', 'exec'), ns)
sale = next(x for x in ns['BF_SALES'] if x.get('by_sku'))
by = {}
for sku, r in ns['YE_SKU_RATES'].items():
    ent = ns['YE_PRICE_TABLE'].get(sku)
    if ent:                              # 割引後の額が表に無い品は /sale/ にも出さない＝ここにも入れない
        by[sku] = {'rate': r, 'base': ent[0], 'after': ent[1]}
out = {'name': '歳末セール', 'from': sale['from'], 'to': sale['to'], 'by_sku': dict(sorted(by.items()))}
json.dump(out, open(os.path.join(ROOT, 'data', 'sale.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('data/sale.json', len(by), '品')
