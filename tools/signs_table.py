#!/usr/bin/env python3
"""產生全部路線的路標總表與說明頁 index.html。

路標的位置只認 OpenStreetMap 上的里程樁：每條路線都要有 osm 與 positions，
座標一律取自 positions 指的座標檔（由 OpenStreetMap 產生），授權是 ODbL，總表寫進
signs-odbl.csv 與 signs-odbl.geojson。牌面 CSV 的座標是規劃位置，不用。

路線清單在 routes.yaml。每條路線讀它的牌面 CSV：里程碼取「里程」欄，地標取
「地標名稱」。為了排滿版面多印的備品列，同一個里程碼只算一支。列在 unplaced、not_installed 或 not_on_sign 的里程碼不進下載檔，說明頁在路線
那一列可以點開來看。

下列情形不產生總表、列出原因後結束，交給 CI 擋下：
- 路線代碼重複；沒有代碼的路線，名稱重複
- routes.yaml 少了必填欄位（含 osm 與 positions），或檔案不存在
- routes.yaml 還寫著 license 或 source（座標一律取自 OpenStreetMap，不用再寫）
- data、positions 不是檔案路徑；osm 不是標籤；positions 就是牌面 CSV
- 牌面 CSV 沒有「里程」欄、里程碼不是整數，或有地標、座標卻沒有里程碼
- 座標不是有效的緯度、經度（不是數字、超出範圍，例如緯度與經度填反）
- 座標檔裡同一個里程碼出現兩次
- 牌面上的里程碼沒有座標，且沒有列在這條路線的 unplaced 或 not_installed
- 列在 unplaced 或 not_installed 的里程碼已有座標
- 座標檔裡有牌面上沒有的里程碼，且沒有列在這條路線的 not_on_sign；列在 not_on_sign 的里程碼不是座標檔多出的

    python3 tools/signs_table.py [--route-link 網址] [輸出目錄，預設 dist]

給 --route-link（含 {code}，例如 /trail-signs/{code}）時，說明頁的路線代碼連到
那條路線自己的頁面，「待確認」依那一頁的兩段（錨點 onsite、data）分開計數並連過去；
沒有代碼的路線不連；並多一節「回報與處理」，說明在發佈端回報路標問題之後怎麼處理。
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
REQUIRED = ('code', 'name', 'area', 'color', 'operator', 'data', 'positions', 'osm')
REPO = 'https://github.com/outdoorsafetylab/trail-sign-generator'
SOURCE = 'OpenStreetMap'
LICENSE = 'ODbL-1.0'
LICENSE_URL = 'https://opendatacommons.org/licenses/odbl/1-0/'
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
    path = os.path.join(root, route['positions'])
    if not os.path.exists(path):
        errors.append('%s：找不到 %s' % (label, route['positions']))
        return []
    if os.path.samefile(path, data):
        # 牌面 CSV 的座標是規劃位置；座標檔要另外從 OpenStreetMap 產生，每週同步也會覆寫它。
        errors.append('%s：positions 不能是牌面 CSV，要另外從 OpenStreetMap 產生' % label)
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
                'color': route['color'],
            })
    signs = []
    for no in sorted(set(place) & numbers):
        lat, lng = place[no]
        signs.append({
            'route': route['code'], 'route_name': route['name'], 'no': no,
            'lat': lat, 'lng': lng, 'landmark': landmark.get(no, ''),
            'operator': route['operator'], 'installed': str(route.get('installed', '')),
            'source': SOURCE, 'color': route['color'],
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
        stale = [k for k in ('license', 'source') if k in route]
        if stale:
            errors.append('%s：拿掉 %s，座標一律取自 OpenStreetMap、授權是 ODbL-1.0' % (key, '、'.join(stale)))
            continue
        empty = [k for k in ('data', 'positions') if not isinstance(route[k], str) or not route[k].strip()]
        if empty:
            errors.append('%s：%s 要寫檔案路徑' % (key, '、'.join(empty)))
            continue
        if not isinstance(route['area'], str) or not route['area'].strip():
            errors.append('%s：area 要寫路線所在的區域，例如 玉山後四峰' % key)
            continue
        if not isinstance(route['osm'], dict) or not route['osm']:
            errors.append('%s：osm 要寫挑出這條路線里程樁的標籤，例如 {network: 能高安東軍縱走}' % key)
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
.dl b{{display:inline-block;margin-right:12px}}
.dl a{{display:inline-block;margin:4px 8px 4px 0;padding:6px 12px;border:1px solid #ced4da;border-radius:6px;text-decoration:none}}
.flow{{display:grid;grid-template-columns:repeat(6,1fr);gap:0 12px;max-width:640px;margin:12px 0;font-size:.95rem}} .flow>*{{grid-column:span 3}} .flow>.k3{{grid-column:span 2}}
.fb{{border:1px solid #ced4da;border-radius:8px;padding:8px 10px;background:#f8f9fa}} .fb small{{display:block}}
.fb.top,.fb.end{{grid-column:1/7;text-align:center}} .fb ul{{margin:4px 0;padding-left:1.2em}} .fb.span{{grid-column:4/7;grid-row:span 3}} .fa.fork{{display:flex;justify-content:space-around}} .fb.fk small{{font-weight:400;margin-top:2px}} .fb.fk{{font-weight:600;text-align:center;background:#fff;border-color:#868e96;display:flex;align-items:center;justify-content:center}}
.fa{{text-align:center;color:#868e96;line-height:1.4}}
small{{color:#495057}} td.h{{min-width:4em;max-width:18em}} summary{{cursor:pointer;color:#0d6efd}} td.h div{{margin:4px 0;font-size:.9rem}}
</style>
</head>
<body>
<h1>系統化路標總表</h1>
<p>各協會在步道上施作的編碼路標，一支路標一筆，含路線代碼、里程碼、座標與地標。山域報案時報出牌上的路線代碼與里程碼，就能對到位置。這些是由<a href="https://www.tytaaa.org.tw/">桃園市山岳協會</a>發起的<a href="https://www.tytaaa.org.tw/page/20">系統化反光路標</a>，牌面用 <a href="{repo}">trail-sign-generator</a> 產生，<a href="https://gpx.oslab.tw/?layers=signs">在地圖上看全部路線</a>。</p>
{downloads}
<h2>路線</h2>
<div class="wrap"><table>
<thead><tr><th>路線代碼</th><th>路線名稱</th><th>施作單位</th><th>施作日期</th><th>路標</th><th>待確認</th></tr></thead>
<tbody>
{rows}
</tbody>
</table></div>
<p><small>座標取自施作後依實際位置標在 OpenStreetMap 上的里程樁。{held_note}</small></p>
{report}<h2>授權</h2>
<p><a href="{odbl}">ODbL 1.0</a>：使用時標明出處；改過或混進其他資料後再公開，要以同樣的授權提供。座標 © OpenStreetMap contributors。</p>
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
                          ('not_on_sign', 'OpenStreetMap 上有、牌面 CSV 沒有')):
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
HELD_SECTIONS = (('onsite', '現場問題', ('not_installed',)),
                 ('data', '資料問題', ('unplaced', 'not_on_sign')))


HELD_NOTE = '「待確認」的路標不在下載檔裡，點開數字看是哪幾支：「OpenStreetMap 上沒有」是從 OpenStreetMap 抓到的這條路線里程樁裡沒有這一支（可能還沒有人標，或標籤對不上），「沒有施作」是到過現場確認牌子沒有掛，「OpenStreetMap 上有、牌面 CSV 沒有」是 OpenStreetMap 上有這個里程碼的里程樁，但牌面 CSV 沒有，要比對是哪一邊錯。'
HELD_NOTE_LINKED = '「待確認」的路標不在下載檔裡，點數字到路線頁看是哪幾支：「現場問題」是到過現場確認牌子沒有掛；「資料問題」是從 OpenStreetMap 抓到的這條路線里程樁裡沒有這一支（可能還沒有人標，或標籤對不上），或 OpenStreetMap 上有這個里程碼的里程樁，但牌面 CSV 沒有，要比對是哪一邊錯。路線頁另外列出山友回報、還沒排除的問題。'


# 路標回報怎麼處理。回報與處理都在發佈端的網站上，只在給了 --route-link（發佈端有
# 路線頁）時寫出來；說法照發佈端的處理結果：已改 OpenStreetMap、已改路標資料、資料不需修改。
REPORT_SECTION = (
    '<h2>回報與處理</h2>\n'
    '<div class="flow">'
    '<div class="fb top"><b>山友在路線頁或<a href="https://gpx.oslab.tw/?layers=signs">地圖</a>上點路標回報</b><small>公開在地圖與路線頁上，經過的山友可以確認仍在或已排除</small></div>'
    '<div class="fa k3">↓</div>'
    '<div class="fa k3">↓</div>'
    '<div class="fa k3">↓</div>'
    '<div class="fb fk k3"><span>號碼不符、位置不符<small>牌面上的號碼，或地圖上的位置，跟現場不一樣</small></span></div>'
    '<div class="fb fk k3"><span>缺少<small>可能是原本就沒規劃要做、現場判斷不用做，或本來有施作但因故不見了</small></span></div>'
    '<div class="fb fk k3"><span>汙損或臨時手寫<small>牌子髒了、壞了，或不見後暫時用空白牌手寫號碼掛上</small></span></div>'
    '<div class="fa k3">↓</div>'
    '<div class="fa fork k3"><span>↙</span><span>↘</span></div>'
    '<div class="fa k3">↓</div>'
    '<div class="fb">管理員進行確認<small>在 OpenStreetMap 上核對，或向施作單位確認；還不清楚就在回報下留言詢問，回報的人會收到通知、可以回覆</small></div>'
    '<div class="fb span">施作單位到現場補換<small>網站不會知道哪天換好，所以靠現場確認</small></div>'
    '<div class="fa">↓</div>'
    '<div class="fb">回覆確認結果<ul><li>已改 OpenStreetMap</li><li>已改路標資料</li><li>資料不需修改</li></ul><small>前兩種附修改的連結；資料不需修改要寫理由，例如回報的人看錯了，理由會顯示在回報上</small></div>'
    '<div class="fa">↓</div>'
    '<div class="fa">↓</div>'
    '<div class="fb">回報同一件事的人在網站上收到通知<small>管理員要補充說明就在回報下留言，回報的人可以回覆</small></div>'
    '<div class="fb">施作人員補上後，或經過的山友，在現場確認已排除</div>'
    '<div class="fa">↓</div>'
    '<div class="fa">↓</div>'
    '<div class="fb end">結案，地圖上的回報變成空心的點</div>'
    '</div>\n'
    '<p>缺少的路標，如果有現場照片或到過的人確認當初就沒有施作，不改牌面 CSV，改在路線資料標成「沒有施作」，'
    '列在上面路線的「待確認」裡；OpenStreetMap 上標了這支的，也把那個里程樁刪掉。處理結果依改了哪裡，'
    '記「已改路標資料」或「已改 OpenStreetMap」。本來有施作、但因故不見了要補掛的，不記處理結果，'
    '跟汙損一樣等施作單位補掛，再由施作人員或經過的山友在現場確認已排除。</p>\n'
    '<p><small>改了 OpenStreetMap 之後，魯地圖要等每週重建才會跟著變。這裡的路標資料每週和 OpenStreetMap 比對一次，變動經人審過、網站更新之後才會跟著變。</small></p>\n')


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
    """--route-link 不能用時的原因，能用時是 None。只認 {code}，不用 Python 的 format
    語法，其他大括號一律不收；不能有 #，因為兩段的錨點要接在後面。在寫任何檔案之前
    檢查，錯的網址不會留下寫到一半的輸出。"""
    if '#' in route_link:
        return '--route-link 不能有 #，兩段的錨點會接在後面：%s' % route_link
    rest = route_link.replace('{code}', '')
    if rest == route_link or '{' in rest or '}' in rest:
        return '--route-link 要給只含 {code} 的網址，例如 /trail-signs/{code}：%s' % route_link
    return None


def route_page(code, route_link):
    """路線自己的頁面網址；沒有 route_link 或沒有代碼時是空字串。"""
    if not route_link or not code:
        return ''
    return route_link.replace('{code}', urllib.parse.quote(code, safe=''))


def route_cell(code, route_link):
    """路線代碼那一格。有 route_link（例如 /trail-signs/{code}）時，有代碼的路線連到
    它自己的頁面。"""
    e = html.escape
    page = route_page(code, route_link)
    if not page:
        return e(code)
    return '<a href="%s">%s</a>' % (e(page), e(code))


def page(signs, built, held=(), route_link=None):
    """說明頁：總表的下載連結、每條路線一列（含待確認的路標）、授權說明；有 route_link
    時另有回報與處理的說明。"""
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
    downloads = ('<p class="dl"><b>共 %d 支路標，ODbL 1.0 授權</b><a href="signs-odbl.csv" download>下載 CSV</a>'
                 '<a href="signs-odbl.geojson" download>下載 GeoJSON</a></p>' % len(signs))
    rows = '\n'.join(
        '<tr><td class="c">%s</td><td class="c"><span class="dot" style="background:%s"></span>%s</td><td>%s</td>'
        '<td class="c">%s</td><td class="n">%d</td><td class="h">%s</td></tr>' % (
            route_cell(s['route'], route_link), e(s['color']), e(s['route_name']), e(s['operator']), e(s['installed']),
            count[(s['route'], s['route_name'])], held_column(waiting.get((s['route'], s['route_name']), []), route_page(s['route'], route_link)))
        for s in routes)
    return PAGE.format(downloads=downloads, rows=rows, held_note=HELD_NOTE_LINKED if route_link else HELD_NOTE,
                       report=REPORT_SECTION if route_link else '',
                       odbl=LICENSE_URL, repo=REPO, built=built)


def write(signs, out, held=(), route_link=None):
    """總表寫成一份 CSV 與一份 GeoJSON（ODbL），再寫說明頁。"""
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'signs-odbl.csv'), 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(CSV_HEADER)
        for s in signs:
            w.writerow([s['route'], s['route_name'], s['no'], '%.6f' % s['lat'], '%.6f' % s['lng'],
                        s['landmark'], s['operator'], s['installed'], s['source']])
    features = [{
        'type': 'Feature',
        'geometry': {'type': 'Point', 'coordinates': [s['lng'], s['lat']]},
        'properties': {k: s[k] for k in ('route', 'route_name', 'no', 'landmark', 'operator',
                                         'installed', 'source', 'color')},
    } for s in signs]
    with open(os.path.join(out, 'signs-odbl.geojson'), 'w', encoding='utf-8') as f:
        json.dump({'type': 'FeatureCollection', 'license': LICENSE, 'features': features}, f,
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
