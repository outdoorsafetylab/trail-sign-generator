#!/usr/bin/env python3
"""產生全部路線的路標總表：signs.csv 與 signs.geojson。

路線清單在 routes.yaml。每條路線讀它的牌面 CSV：里程碼取「里程」欄，地標取
「地標名稱」，座標取「緯度(DD)」或「緯度」、「經度(DD)」或「經度」；有另給
座標檔的路線，座標改從座標檔取。為了排滿版面多印的備品列，同一個里程碼只算
一支。

下列情形不產生總表、列出原因後結束，交給 CI 擋下：
- 路線代碼重複；沒有代碼的路線，名稱重複
- routes.yaml 少了必填欄位，或檔案不存在
- 同一個里程碼有兩組不同的座標
- 牌面上的里程碼沒有座標，且沒有列在這條路線的 unplaced
- 座標檔裡有牌面上沒有的里程碼

    python3 tools/signs_table.py [輸出目錄，預設 dist]
"""
import csv
import json
import os
import sys

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQUIRED = ('code', 'name', 'color', 'operator', 'data')
CSV_HEADER = ['路線代碼', '路線名稱', '里程碼', '緯度', '經度', '地標', '施作單位', '施作日期', '座標來源']


def first(row, *keys):
    for k in keys:
        v = (row.get(k) or '').strip()
        if v:
            return v
    return ''


def read_csv(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def route_signs(root, route, errors):
    """一條路線的路標，依里程碼排序。錯誤加進 errors。"""
    label = route['code'] or route['name']
    data = os.path.join(root, route['data'])
    if not os.path.exists(data):
        errors.append('%s：找不到 %s' % (label, route['data']))
        return []
    landmark, place, numbers = {}, {}, set()
    for row in read_csv(data):
        no = first(row, '里程')
        if not no.isdigit():
            continue
        no = int(no)
        numbers.add(no)
        name = first(row, '地標名稱')
        if name:
            landmark.setdefault(no, name)
        lat, lng = first(row, '緯度(DD)', '緯度'), first(row, '經度(DD)', '經度')
        if lat and lng and 'positions' not in route:
            here = (round(float(lat), 6), round(float(lng), 6))
            if place.setdefault(no, here) != here:
                errors.append('%s：里程碼 %d 有兩組座標' % (label, no))
    if 'positions' in route:
        path = os.path.join(root, route['positions'])
        if not os.path.exists(path):
            errors.append('%s：找不到 %s' % (label, route['positions']))
            return []
        for row in read_csv(path):
            no = int(row['里程'])
            if no in place:
                errors.append('%s：座標檔裡里程碼 %d 出現兩次' % (label, no))
            place[no] = (round(float(row['緯度']), 6), round(float(row['經度']), 6))
    unplaced = set(route.get('unplaced', []))
    missing = sorted(numbers - set(place) - unplaced)
    if missing:
        errors.append('%s：里程碼 %s 沒有座標' % (label, ','.join(map(str, missing))))
    extra = sorted(set(place) - numbers)
    if extra:
        errors.append('%s：座標檔的里程碼 %s 不在牌面上' % (label, ','.join(map(str, extra))))
    stale = sorted(unplaced & set(place))
    if stale:
        errors.append('%s：里程碼 %s 已有座標，從 unplaced 拿掉' % (label, ','.join(map(str, stale))))
    signs = []
    for no in sorted(place):
        lat, lng = place[no]
        signs.append({
            'route': route['code'], 'route_name': route['name'], 'no': no,
            'lat': lat, 'lng': lng, 'landmark': landmark.get(no, ''),
            'operator': route['operator'], 'installed': str(route.get('installed', '')),
            'source': route.get('source', route['operator']), 'color': route['color'],
        })
    return signs


def build(root):
    """回傳 (路標清單, 錯誤清單)。"""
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
        signs.extend(route_signs(root, route, errors))
    return signs, errors


def write(signs, out):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'signs.csv'), 'w', encoding='utf-8', newline='') as f:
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
    with open(os.path.join(out, 'signs.geojson'), 'w', encoding='utf-8') as f:
        json.dump({'type': 'FeatureCollection', 'features': features}, f,
                  ensure_ascii=False, separators=(',', ':'))
        f.write('\n')


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'dist')
    signs, errors = build(ROOT)
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        sys.exit(1)
    write(signs, out)
    print('%d 支路標 -> %s' % (len(signs), out))


if __name__ == '__main__':
    main()
