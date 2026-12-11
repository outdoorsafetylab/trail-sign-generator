#!/usr/bin/env python3
"""從 OpenStreetMap 重產 routes.yaml 裡每條有 osm 欄位的路線的座標檔，列出變了什麼。

施作團隊依實際位置在 OpenStreetMap 標上里程樁，總表的座標從那裡取。這支程式
一次重取全部路線：用各路線 osm 欄位的標籤挑出里程樁（規則同
tools/osm_positions.py），寫回 positions 指的座標檔，再把差異寫成 Markdown：
每條路線哪幾支移動了多少公尺、哪些新出現、哪些不見了，以及重取後總表檢查
的錯誤。排程每週跑一次，有變化就開 PR 給人看過再合併（.github/workflows/osm-sync.yml）。

- 列在 unplaced 的號碼，OpenStreetMap 上有人標了，就從 unplaced 拿掉。
- same_as 的號碼（同一個位置只標了另一條路線的里程樁）照抄那條路線的座標。
- 一條路線挑里程樁時出錯（同一個里程碼有兩個位置），或一支都挑不到，就不動
  它的座標檔，錯誤列在差異裡。

    python3 tools/osm_sync.py TAIWAN_OSM_PBF [差異輸出檔]

需要 osmium 與 Geofabrik 的 taiwan-latest.osm.pbf。沒給輸出檔就印在畫面上。
"""
import csv
import math
import os
import re
import subprocess
import sys

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import osm_positions  # noqa: E402
import signs_table  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 移動超過這個距離的路標在差異裡另外標出來，值得先看。
FAR = 50


def metres(a, b):
    r = math.pi / 180
    dlat, dlng = (b[0] - a[0]) * r, (b[1] - a[1]) * r
    h = math.sin(dlat / 2) ** 2 + math.cos(a[0] * r) * math.cos(b[0] * r) * math.sin(dlng / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def read_positions(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as f:
        return {int(r['里程']): (float(r['緯度']), float(r['經度'])) for r in csv.DictReader(f)}


def write_positions(path, place):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['里程', '緯度', '經度'])
        for no in sorted(place):
            lat, lng = place[no]
            w.writerow([no, '%.6f' % lat, '%.6f' % lng])


def drop_unplaced(text, index, listed, numbers):
    """routes.yaml 的文字裡，第 index 筆路線（從 0 算）的 unplaced（讀出來是 listed）拿掉
    numbers，整串空了就刪掉那一行。只認單行的 [..] 寫法（後面可以有註解）；改不了或
    改完讀回來不對，回傳 None，由人手動改。"""
    lines = text.split('\n')
    starts = [i for i, line in enumerate(lines) if line.startswith('- ')]
    if index >= len(starts):
        return None
    end = starts[index + 1] if index + 1 < len(starts) else len(lines)
    for i in range(starts[index], end):
        m = re.match(r'^(\s+unplaced:\s*)\[([^\]]*)\](\s*#.*)?$', lines[i])
        if m:
            keep = [n for n in listed if n not in numbers]
            if keep:
                lines[i] = '%s[%s]%s' % (m.group(1), ', '.join(map(str, keep)), m.group(3) or '')
            else:
                del lines[i]
            break
    else:
        return None
    out = '\n'.join(lines)
    try:
        route = (yaml.safe_load(out) or [])[index]
    except (yaml.YAMLError, IndexError):
        return None
    if set(route.get('unplaced') or []) != set(listed) - set(numbers):
        return None
    return out


def fmt(here):
    return '%.6f,%.6f' % here


def runs(numbers):
    return '、'.join(map(str, sorted(numbers)))


def sync(root, found):
    """重寫座標檔與 routes.yaml，回傳差異的 Markdown 各行，沒有任何變化時回傳空串列。"""
    path = os.path.join(root, 'routes.yaml')
    with open(path, encoding='utf-8') as f:
        text = f.read()
    routes = yaml.safe_load(text) or []
    # 先把每條路線的里程樁都挑出來，same_as 才不受路線在 routes.yaml 的先後影響。
    picked = {}
    for route in routes:
        if 'osm' in route:
            place, errors = osm_positions.places(found, route['osm'])
            if not errors and not place:
                errors = ['OpenStreetMap 上一支符合的里程樁都沒有']
            picked[route['code'] or route['name']] = (place, errors)
    fresh = {label: dict(place) for label, (place, errors) in picked.items() if not errors}
    report = []
    for index, route in enumerate(routes):
        if 'osm' not in route:
            continue
        label = route['code'] or route['name']
        title = '### %s %s' % (route['code'], route['name']) if route['code'] else '### %s' % route['name']
        place, errors = picked[label]
        if errors:
            report += [title, ''] + ['- 沒有更新，挑里程樁時出錯：%s' % e for e in errors] + ['']
            continue
        positions = os.path.join(root, route['positions'])
        old = read_positions(positions)
        kept = []
        for no, (other, other_no) in (route.get('same_as') or {}).items():
            if other in fresh:
                if other_no in fresh[other]:
                    place[no] = fresh[other][other_no]
            elif no in old:
                # 那條路線這次沒更新：不知道它的位置變了沒，留著原本的座標。
                place[no] = old[no]
                kept.append('%d（%s 沒有更新）' % (no, other))
        moved = sorted(((metres(old[n], place[n]), n) for n in set(old) & set(place) if fmt(old[n]) != fmt(place[n])), reverse=True)
        added, gone = set(place) - set(old), set(old) - set(place)
        placed = set(route.get('unplaced') or []) & set(place)
        # unplaced 還要改、或 same_as 保留了原座標，即使座標檔沒變也要列出來。
        if not (moved or added or gone or placed or kept):
            continue
        write_positions(positions, place)
        lines = []
        if placed:
            edited = drop_unplaced(text, index, route.get('unplaced') or [], placed)
            if edited is None:
                lines.append('- **unplaced 沒能自動改，請手動拿掉**：%s' % runs(placed))
                placed = set()
            else:
                text = edited
        far = [(d, n) for d, n in moved if d > FAR]
        if far:
            lines.append('- **移動超過 %d 公尺**：%s' % (FAR, '、'.join('%d（%.0f 公尺）' % (n, d) for d, n in far)))
        near = [(d, n) for d, n in moved if d <= FAR]
        if near:
            lines.append('- 移動：%s' % '、'.join('%d（%.0f 公尺）' % (n, d) for d, n in near))
        if added:
            lines.append('- 新出現：%s' % runs(added))
        if placed:
            lines.append('- 從 unplaced 拿掉：%s' % runs(placed))
        if gone:
            lines.append('- **不見了**：%s' % runs(gone))
        if kept:
            lines.append('- same_as 保留原座標：%s' % '、'.join(kept))
        report += [title, ''] + lines + ['']
    if report:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)
        _, errors = signs_table.build(root)
        if errors:
            report += ['### 總表檢查', '', '更新後總表不會產生，要先處理：', ''] + ['- %s' % e for e in errors] + ['']
    return report


def timestamp(pbf):
    try:
        out = subprocess.run(['osmium', 'fileinfo', '-g', 'header.option.osmosis_replication_timestamp', pbf],
                             check=True, capture_output=True, text=True).stdout.strip()
        return out or '不明'
    except (OSError, subprocess.CalledProcessError):
        return '不明'


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    pbf = sys.argv[1]
    report = sync(ROOT, osm_positions.milestones(pbf))
    if report:
        report = ['OpenStreetMap 資料時間：%s' % timestamp(pbf), ''] + report
        body = '\n'.join(report).rstrip() + '\n'
    else:
        body = ''
    if len(sys.argv) == 3:
        with open(sys.argv[2], 'w', encoding='utf-8') as f:
            f.write(body)
    else:
        sys.stdout.write(body or '沒有變化\n')


if __name__ == '__main__':
    main()
