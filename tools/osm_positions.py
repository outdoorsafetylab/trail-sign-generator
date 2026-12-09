#!/usr/bin/env python3
"""從 OpenStreetMap 的里程樁取出一條路線各支路標的座標，寫成座標檔。

給牌面 CSV 沒有座標、原始航跡也找不回來的路線用：這些路標施工後有人照牌子
標上 OpenStreetMap 的里程樁（highway=milestone），就從那裡回溯。輸出的座標
檔來自 OpenStreetMap，依 ODbL 釋出，routes.yaml 裡這條路線要寫
source: OpenStreetMap、license: ODbL-1.0。

只在要重新取座標時手動執行，總表不會呼叫它。需要 osmium，與 Geofabrik 的
taiwan-latest.osm.pbf：

    python3 tools/osm_positions.py TAIWAN_OSM_PBF 輸出檔 標籤=值 [標籤=值 ...]

標籤=值 用來挑出這條路線的里程樁，全部符合才算，例如
source=中華民國山岳協會 network=能高安東軍縱走。里程碼取自 distance 標籤
（公里），沒有時取 name 去掉結尾的 K，乘以 10。
"""
import csv
import json
import os
import re
import subprocess
import sys
import tempfile


def milestones(pbf):
    """台灣所有的里程樁，每支是一個 dict：標籤加上 lat、lng。"""
    with tempfile.TemporaryDirectory() as d:
        ms = os.path.join(d, 'ms.osm.pbf')
        out = os.path.join(d, 'ms.geojsonseq')
        subprocess.run(['osmium', 'tags-filter', pbf, 'n/highway=milestone', '-o', ms],
                       check=True, capture_output=True)
        subprocess.run(['osmium', 'export', ms, '-f', 'geojsonseq', '-o', out],
                       check=True, capture_output=True)
        found = []
        for line in open(out, encoding='utf-8'):
            line = line.strip('\x1e\n')
            if not line:
                continue
            f = json.loads(line)
            p = dict(f['properties'])
            p['lng'], p['lat'] = f['geometry']['coordinates']
            found.append(p)
        return found


def number(p):
    """里程樁代表的里程碼：公里數乘以 10。"""
    for v in (p.get('distance'), re.sub(r'[kK]$', '', p.get('name', ''))):
        try:
            return int(round(float(v) * 10))
        except (TypeError, ValueError):
            continue
    return None


def main():
    if len(sys.argv) < 4 or any('=' not in a for a in sys.argv[3:]):
        sys.exit(__doc__)
    pbf, out = sys.argv[1], sys.argv[2]
    want = dict(a.split('=', 1) for a in sys.argv[3:])
    place = {}
    for p in milestones(pbf):
        if all(p.get(k) == v for k, v in want.items()):
            no = number(p)
            if no is not None:
                place.setdefault(no, (p['lat'], p['lng']))
    if not place:
        sys.exit('沒有符合 %s 的里程樁' % ' '.join(sys.argv[3:]))
    with open(out, 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['里程', '緯度', '經度'])
        for no in sorted(place):
            lat, lng = place[no]
            w.writerow([no, '%.6f' % lat, '%.6f' % lng])
    print('%d 支 -> %s' % (len(place), out))


if __name__ == '__main__':
    main()
