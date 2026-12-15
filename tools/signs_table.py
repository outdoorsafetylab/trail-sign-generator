#!/usr/bin/env python3
"""產生全部路線的路標總表與說明頁 index.html。

總表依授權分兩份，一份檔案只有一種授權：CC0 路線寫進 signs-cc0.csv 與
signs-cc0.geojson，ODbL 路線寫進 signs-odbl.csv 與 signs-odbl.geojson。每條路線
的授權寫在 routes.yaml。

路線清單在 routes.yaml。每條路線讀它的牌面 CSV：里程碼取「里程」欄，地標取
「地標名稱」，座標取「緯度(DD)」或「緯度」、「經度(DD)」或「經度」；有另給
座標檔的路線，座標改從座標檔取。為了排滿版面多印的備品列，同一個里程碼只算
一支。列在 unplaced、not_installed 或 not_on_sign 的里程碼不進下載檔，說明頁在路線
那一列可以點開來看。

下列情形不產生總表、列出原因後結束，交給 CI 擋下：
- 路線代碼重複；沒有代碼的路線，名稱重複
- routes.yaml 少了必填欄位、授權不是 CC0-1.0 或 ODbL-1.0，或檔案不存在
- 座標取自 OpenStreetMap 的路線標成 CC0
- 牌面 CSV 沒有「里程」欄、里程碼不是整數，或有地標、座標卻沒有里程碼
- 座標不是有效的緯度、經度（不是數字、超出範圍，例如緯度與經度填反）
- 同一個里程碼有兩組不同的座標
- 牌面上的里程碼沒有座標，且沒有列在這條路線的 unplaced 或 not_installed
- 列在 unplaced 或 not_installed 的里程碼已有座標
- 座標檔裡有牌面上沒有的里程碼，且沒有列在這條路線的 not_on_sign；列在 not_on_sign 的里程碼不是座標檔多出的

    python3 tools/signs_table.py [--route-link 網址] [輸出目錄，預設 dist]

給 --route-link（含 {code}，例如 /trail-signs/{code}）時，說明頁的路線代碼連到
那條路線自己的頁面，「待確認」依那一頁的兩段（錨點 onsite、data）分開計數並連過去；
沒有代碼的路線不連。
"""
import csv
import datetime
import html
import json
import os
import sys
import urllib.parse

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQUIRED = ('code', 'name', 'color', 'operator', 'license', 'data')
REPO = 'https://github.com/outdoorsafetylab/trail-sign-generator'
# 每種授權：檔名用的代號、顯示名稱、授權全文。
LICENSES = {
    'CC0-1.0': ('cc0', 'CC0 1.0', 'https://creativecommons.org/publicdomain/zero/1.0/deed.zh-hant'),
    'ODbL-1.0': ('odbl', 'ODbL 1.0', 'https://opendatacommons.org/licenses/odbl/1-0/'),
}
CSV_HEADER = ['路線代碼', '路線名稱', '里程碼', '緯度', '經度', '地標', '施作單位', '施作日期', '座標來源']


def first(row, *keys):
    for k in keys:
        v = (row.get(k) or '').strip()
        if v:
            return v
    return ''


def read_csv(path):
    """表頭的欄名，與每一列：(在檔案裡的列號, 欄名對值)。"""
    with open(path, encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        rows = [(reader.line_num, row) for row in reader]
        return reader.fieldnames or [], rows


def is_number(v):
    """里程碼只收半形數字。"""
    return v.isascii() and v.isdigit()


def coordinate(lat, lng):
    """緯度、經度字串轉成數字，不是數字或超出範圍時回傳 None。NaN 與無限大比不過
    範圍，一樣回傳 None。"""
    try:
        lat, lng = float(lat), float(lng)
    except ValueError:
        return None
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return None
    return round(lat, 6), round(lng, 6)


def route_signs(root, route, errors, held=None):
    """一條路線的路標，依里程碼排序。錯誤加進 errors；列在 unplaced、
    not_installed 或 not_on_sign 的里程碼加進 held，不進路標清單。"""
    label = route['code'] or route['name']
    data = os.path.join(root, route['data'])
    if not os.path.exists(data):
        errors.append('%s：找不到 %s' % (label, route['data']))
        return []
    landmark, place, numbers = {}, {}, set()
    fields, rows = read_csv(data)
    if '里程' not in fields:
        errors.append('%s：%s 沒有「里程」欄' % (label, route['data']))
        return []
    for line, row in rows:
        where = '%s 第 %d 列' % (route['data'], line)
        no = first(row, '里程')
        name = first(row, '地標名稱')
        lat, lng = first(row, '緯度(DD)', '緯度'), first(row, '經度(DD)', '經度')
        if not no:
            # 補滿版面的空白牌：沒有里程碼，也沒有地標與座標。
            if name or lat or lng:
                errors.append('%s：%s有資料但沒有里程碼' % (label, where))
            continue
        if not is_number(no):
            errors.append('%s：%s的里程碼「%s」不是整數' % (label, where, no))
            continue
        no = int(no)
        numbers.add(no)
        if name:
            landmark.setdefault(no, name)
        if (lat or lng) and 'positions' not in route:
            here = coordinate(lat, lng)
            if here is None:
                errors.append('%s：%s的座標「%s, %s」不是有效的緯度、經度' % (label, where, lat, lng))
            elif place.setdefault(no, here) != here:
                errors.append('%s：里程碼 %d 有兩組座標' % (label, no))
    if 'positions' in route:
        path = os.path.join(root, route['positions'])
        if not os.path.exists(path):
            errors.append('%s：找不到 %s' % (label, route['positions']))
            return []
        for line, row in read_csv(path)[1]:
            where = '%s 第 %d 列' % (route['positions'], line)
            no = (row.get('里程') or '').strip()
            if not is_number(no):
                errors.append('%s：%s的里程碼「%s」不是整數' % (label, where, no))
                continue
            no = int(no)
            here = coordinate(row.get('緯度') or '', row.get('經度') or '')
            if here is None:
                errors.append('%s：%s的座標不是有效的緯度、經度' % (label, where))
                continue
            if no in place:
                errors.append('%s：座標檔裡里程碼 %d 出現兩次' % (label, no))
            place[no] = here
    unplaced = set(route.get('unplaced', []))
    not_installed = set(route.get('not_installed', []))
    missing = sorted(numbers - set(place) - unplaced - not_installed)
    if missing:
        errors.append('%s：里程碼 %s 沒有座標' % (label, ','.join(map(str, missing))))
    not_on_sign = set(route.get('not_on_sign', []))
    extra = sorted(set(place) - numbers - not_on_sign)
    if extra:
        errors.append('%s：座標檔的里程碼 %s 不在牌面上' % (label, ','.join(map(str, extra))))
    for key, listed in (('unplaced', unplaced), ('not_installed', not_installed)):
        stale = sorted(listed & set(place))
        if stale:
            errors.append('%s：里程碼 %s 已有座標，從 %s 拿掉' % (label, ','.join(map(str, stale)), key))
    stale = sorted(not_on_sign & numbers) + sorted(not_on_sign - numbers - set(place))
    if stale:
        errors.append('%s：里程碼 %s 不是座標檔多出、牌面上沒有的，從 not_on_sign 拿掉' % (
            label, ','.join(map(str, stale))))
    if held is not None:
        for no in sorted((numbers & (unplaced | not_installed)) | (not_on_sign & set(place) - numbers)):
            held.append({
                'route': route['code'], 'route_name': route['name'], 'no': no,
                'landmark': landmark.get(no, ''),
                'status': ('not_installed' if no in not_installed else
                           'unplaced' if no in numbers else 'not_on_sign'),
                'operator': route['operator'], 'installed_on': str(route.get('installed', '')),
                'source': route.get('source', route['operator']), 'color': route['color'],
                'license': route['license'],
            })
    signs = []
    for no in sorted(set(place) & numbers):
        lat, lng = place[no]
        signs.append({
            'route': route['code'], 'route_name': route['name'], 'no': no,
            'lat': lat, 'lng': lng, 'landmark': landmark.get(no, ''),
            'operator': route['operator'], 'installed': str(route.get('installed', '')),
            'source': route.get('source', route['operator']), 'color': route['color'],
            'license': route['license'],
        })
    return signs


def build(root, held=None):
    """回傳 (路標清單, 錯誤清單)。held 是串列時，待確認的路標加進去。"""
    with open(os.path.join(root, 'routes.yaml'), encoding='utf-8') as f:
        routes = yaml.safe_load(f) or []
    errors, signs, seen = [], [], set()
    for i, route in enumerate(routes):
        lacking = [k for k in REQUIRED if k not in route]
        if lacking:
            errors.append('routes.yaml 第 %d 筆少了 %s' % (i + 1, '、'.join(lacking)))
            continue
        key = route['code'] or route['name']
        if key in seen:
            errors.append('路線 %s 出現兩次' % key)
            continue
        seen.add(key)
        if route['license'] not in LICENSES:
            errors.append('%s：授權 %s 不是 %s' % (key, route['license'], ' 或 '.join(LICENSES)))
            continue
        if route.get('source') == 'OpenStreetMap' and route['license'] != 'ODbL-1.0':
            errors.append('%s：座標取自 OpenStreetMap，授權只能是 ODbL-1.0' % key)
            continue
        if 'osm' in route and (route.get('source') != 'OpenStreetMap' or 'positions' not in route):
            errors.append('%s：有 osm 欄位，要有 positions 與 source: OpenStreetMap' % key)
            continue
        signs.extend(route_signs(root, route, errors, held))
    return signs, errors


PAGE = """<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>系統化路標總表</title>
<style>
body{{font-family:system-ui,-apple-system,"Noto Sans TC",sans-serif;max-width:960px;margin:0 auto;padding:16px;color:#212529;line-height:1.6}}
h1{{font-size:1.5rem}} h2{{font-size:1.15rem;margin-top:1.6em}}
table{{border-collapse:collapse;width:100%;font-size:.95rem}} .wrap{{overflow-x:auto}} th,td.c{{white-space:nowrap}}
th,td{{border-bottom:1px solid #dee2e6;padding:6px 8px;text-align:left}}
td.n{{text-align:right}} .dot{{display:inline-block;width:.8em;height:.8em;border-radius:50%;border:1px solid #868e96;margin-right:6px;vertical-align:-1px}}
.dl li{{margin:4px 0}} .dl b{{display:inline-block;min-width:10em;margin-right:12px}}
.dl a{{display:inline-block;margin:4px 8px 4px 0;padding:6px 12px;border:1px solid #ced4da;border-radius:6px;text-decoration:none}}
small{{color:#495057}} td.h{{min-width:4em;max-width:18em}} summary{{cursor:pointer;color:#0d6efd}} td.h div{{margin:4px 0;font-size:.9rem}}
</style>
</head>
<body>
<h1>系統化路標總表</h1>
<p>各協會在步道上施作的編碼路標，一支路標一筆，含路線代碼、里程碼、座標與地標。山域報案時報出牌上的路線代碼與里程碼，就能對到位置。這些是由<a href="https://www.tytaaa.org.tw/">桃園市山岳協會</a>發起的<a href="https://www.tytaaa.org.tw/page/20">系統化反光路標</a>，牌面用 <a href="{repo}">trail-sign-generator</a> 產生，<a href="https://gpx.oslab.tw/?layers=signs">在地圖上看全部路線</a>。</p>
{downloads}
<h2>路線</h2>
<div class="wrap"><table>
<thead><tr><th>路線代碼</th><th>路線名稱</th><th>施作單位</th><th>施作日期</th><th>路標</th><th>待確認</th><th>座標來源</th><th>授權</th></tr></thead>
<tbody>
{rows}
</tbody>
</table></div>
<p><small>座標取自施作後依實際位置標在 OpenStreetMap 上的里程樁。{held_note}</small></p>
<h2>授權</h2>
<ul>
<li><a href="{cc0}">CC0 1.0</a>：放棄所有權利，怎麼用都可以，不必標出處。</li>
<li><a href="{odbl}">ODbL 1.0</a>：使用時標明出處；改過或混進其他資料後再公開，要以同樣的授權提供。座標取自 OpenStreetMap 的路線只能用這份，座標 © OpenStreetMap contributors。</li>
</ul>
<h2>新增或更正路線</h2>
<p>資料放在 <a href="{repo}">trail-sign-generator</a>，每條路線一份牌面 CSV。新增路線的方式見 <a href="{repo}/blob/master/CONTRIBUTING.md">投稿說明</a>。</p>
<p><small>產生於 {built}</small></p>
</body>
</html>
"""


def held_cell(held):
    """一條路線「待確認」那一格：支數，點開依狀況列出里程碼。同樣狀況、都沒有地標的
    連號併成一段，例如 418–432。"""
    if not held:
        return ''
    e = html.escape
    parts = []
    for status, label in (('unplaced', 'OpenStreetMap 上沒有'), ('not_installed', '沒有施作'),
                          ('not_on_sign', 'OpenStreetMap 多出、牌面上沒有')):
        runs = []
        for h in (h for h in held if h['status'] == status):
            last = runs[-1] if runs else None
            if last and not h['landmark'] and not last['landmark'] and last['to'] + 1 == h['no']:
                last['to'] = h['no']
            else:
                runs.append(dict(h, to=h['no']))
        if runs:
            parts.append('<div>%s：%s</div>' % (label, '、'.join(
                (str(r['no']) if r['to'] == r['no'] else '%d–%d' % (r['no'], r['to']))
                + (' ' + e(r['landmark']) if r['landmark'] else '') for r in runs)))
    return '<details><summary>%d</summary>%s</details>' % (len(held), ''.join(parts))


# 有路線頁時，「待確認」依路線頁的兩段分開計數，各自連到那一段（錨點 onsite、data）：
# 沒有施作的要到現場掛牌，其餘是資料要改。
HELD_SECTIONS = (('onsite', '現場待處理', ('not_installed',)),
                 ('data', '資料要修正', ('unplaced', 'not_on_sign')))


HELD_NOTE = '「待確認」的路標不在下載檔裡，點開數字看是哪幾支：「OpenStreetMap 上沒有」是還沒有人標上這支的里程樁，「沒有施作」是牌子沒有掛，「OpenStreetMap 多出、牌面上沒有」是 OpenStreetMap 上有這個里程碼的里程樁，但牌面 CSV 沒有。'
HELD_NOTE_LINKED = '「待確認」的路標不在下載檔裡，點數字到路線頁看是哪幾支：「現場待處理」是牌子沒有掛；「資料要修正」是 OpenStreetMap 上還沒有人標上這支的里程樁，或 OpenStreetMap 上有這個里程碼的里程樁，但牌面 CSV 沒有。路線頁另外列出山友回報、還沒排除的問題。'


def held_links(held, page):
    """有路線頁時「待確認」那一格：每一段一個連到該段的支數，0 支的段不寫。"""
    e = html.escape
    parts = []
    for anchor, label, statuses in HELD_SECTIONS:
        n = sum(1 for h in held if h['status'] in statuses)
        if n:
            parts.append('<div><a href="%s#%s">%s %d</a></div>' % (e(page), anchor, label, n))
    return ''.join(parts)


def held_column(held, page):
    """「待確認」那一格：有路線頁時連過去，沒有時點開看。"""
    return held_links(held, page) if page else held_cell(held)


def route_link_error(route_link):
    """--route-link 不能用時的原因，能用時是 None。只認 {code} 一個欄位，不能有 #，
    因為兩段的錨點要接在後面。在寫任何檔案之前檢查，錯的網址不會留下寫到一半的輸出。"""
    if '#' in route_link:
        return '--route-link 不能有 #，兩段的錨點會接在後面：%s' % route_link
    try:
        if route_link.format(code='X') == route_link:
            raise KeyError('code')
    except (KeyError, IndexError, ValueError):
        return '--route-link 要給只含 {code} 的網址，例如 /trail-signs/{code}：%s' % route_link
    return None


def route_page(code, route_link):
    """路線自己的頁面網址；沒有 route_link 或沒有代碼時是空字串。"""
    if not route_link or not code:
        return ''
    return route_link.format(code=urllib.parse.quote(code, safe=''))


def route_cell(code, route_link):
    """路線代碼那一格。有 route_link（例如 /trail-signs/{code}）時，有代碼的路線連到
    它自己的頁面。"""
    e = html.escape
    page = route_page(code, route_link)
    if not page:
        return e(code)
    return '<a href="%s">%s</a>' % (e(page), e(code))


def page(signs, built, held=(), route_link=None):
    """說明頁：兩份總表的下載連結、每條路線一列（含點開看的待確認路標）、授權說明。"""
    routes, count, waiting = [], {}, {}
    for s in signs:
        key = (s['route'], s['route_name'])
        if key not in count:
            routes.append(s)
        count[key] = count.get(key, 0) + 1
    for h in held:
        key = (h['route'], h['route_name'])
        if key not in count:
            # 一支座標都還沒有的路線也要有一列。
            routes.append(dict(h, installed=h['installed_on']))
            count[key] = 0
        waiting.setdefault(key, []).append(h)
    e = html.escape
    downloads = '<ul class="dl">\n%s\n</ul>' % '\n'.join(
        '<li><b>%s 路線 %d 支</b><a href="signs-%s.csv" download>下載 CSV</a><a href="signs-%s.geojson" download>下載 GeoJSON</a></li>' % (
            name, sum(1 for s in signs if s['license'] == lic), code, code)
        for lic, (code, name, _) in LICENSES.items())
    rows = '\n'.join(
        '<tr><td class="c">%s</td><td class="c"><span class="dot" style="background:%s"></span>%s</td><td>%s</td>'
        '<td class="c">%s</td><td class="n">%d</td><td class="h">%s</td><td>%s</td><td class="c">%s</td></tr>' % (
            route_cell(s['route'], route_link), e(s['color']), e(s['route_name']), e(s['operator']), e(s['installed']),
            count[(s['route'], s['route_name'])], held_column(waiting.get((s['route'], s['route_name']), []), route_page(s['route'], route_link)),
            e(s['source']), e(LICENSES[s['license']][1]))
        for s in routes)
    return PAGE.format(downloads=downloads, rows=rows, held_note=HELD_NOTE_LINKED if route_link else HELD_NOTE,
                       cc0=LICENSES['CC0-1.0'][2], odbl=LICENSES['ODbL-1.0'][2], repo=REPO, built=built)


def write(signs, out, held=(), route_link=None):
    """每種授權寫一份 CSV 與 GeoJSON，沒有路線的授權也寫一份空的，網址才固定。"""
    os.makedirs(out, exist_ok=True)
    for lic, (code, _, _) in LICENSES.items():
        mine = [s for s in signs if s['license'] == lic]
        with open(os.path.join(out, 'signs-%s.csv' % code), 'w', encoding='utf-8', newline='') as f:
            w = csv.writer(f, lineterminator='\n')
            w.writerow(CSV_HEADER)
            for s in mine:
                w.writerow([s['route'], s['route_name'], s['no'], '%.6f' % s['lat'], '%.6f' % s['lng'],
                            s['landmark'], s['operator'], s['installed'], s['source']])
        features = [{
            'type': 'Feature',
            'geometry': {'type': 'Point', 'coordinates': [s['lng'], s['lat']]},
            'properties': {k: s[k] for k in ('route', 'route_name', 'no', 'landmark', 'operator',
                                             'installed', 'source', 'color')},
        } for s in mine]
        with open(os.path.join(out, 'signs-%s.geojson' % code), 'w', encoding='utf-8') as f:
            json.dump({'type': 'FeatureCollection', 'license': lic, 'features': features}, f,
                      ensure_ascii=False, separators=(',', ':'))
            f.write('\n')
    built = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')
    with open(os.path.join(out, 'index.html'), 'w', encoding='utf-8') as f:
        f.write(page(signs, built, held, route_link))


def main():
    args = sys.argv[1:]
    route_link = None
    if args[:1] == ['--route-link']:
        if len(args) < 2:
            sys.exit('--route-link 要給只含 {code} 的網址，例如 /trail-signs/{code}')
        error = route_link_error(args[1])
        if error:
            sys.exit(error)
        route_link, args = args[1], args[2:]
    out = args[0] if args else os.path.join(ROOT, 'dist')
    held = []
    signs, errors = build(ROOT, held)
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        sys.exit(1)
    write(signs, out, held, route_link)
    print('%d 支路標 -> %s' % (len(signs), out))


if __name__ == '__main__':
    main()
