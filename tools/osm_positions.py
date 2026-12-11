#!/usr/bin/env python3
"""從 OpenStreetMap 的里程樁取出一條路線各支路標的座標，寫成座標檔。

牌面 CSV 裡的座標是規劃時的位置，不一定是牌子實際掛的地方。施工後施作團隊
照實際位置在 OpenStreetMap 標上里程樁（highway=milestone），總表的座標就從
那裡取。輸出的座標檔來自 OpenStreetMap，依 ODbL 釋出，routes.yaml 裡這條
路線要寫 source: OpenStreetMap、license: ODbL-1.0。

只在要重新取座標時手動執行，總表不會呼叫它。需要 osmium，與 Geofabrik 的
taiwan-latest.osm.pbf：

    python3 tools/osm_positions.py TAIWAN_OSM_PBF 輸出檔 標籤=值 [標籤=值 ...]

標籤=值 用來挑出這條路線的里程樁，全部符合才算，例如
source=中華民國山岳協會 network=能高安東軍縱走。幾條路線共用同一組標籤、
只靠 name 的開頭分辨時（玉山後四峰的「南0.9k」「鹿東1.2k」），用
name_prefix=開頭|開頭：name 去掉結尾的里程數字後，要等於其中一個。里程碼取自 distance 標籤
（公里），沒有時取 name 去掉結尾的 K，乘以 10。同一個里程碼有兩個不同位置的
里程樁時不寫檔，列出兩組座標，先到 OpenStreetMap 上修正。

各路線用的標籤寫在 routes.yaml 那條路線上方的註解。收到路標位置不符的回報，
或 OpenStreetMap 上這條路線的里程樁有人修改時重取。重取後用 git diff 看座標
變了哪些，確認是 OpenStreetMap 上有人修正位置，再提交。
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
    tail = re.search(r'([\d.]+)[kK]?$', p.get('name', ''))
    for v in (p.get('distance'), tail and tail.group(1)):
        try:
            return int(round(float(v) * 10))
        except (TypeError, ValueError):
            continue
    return None


def prefix(p):
    """name 去掉結尾里程數字的部分：「鹿東1.2k」是「鹿東」。"""
    return re.sub(r'[\d.]+[kK]?$', '', p.get('name', ''))


def matches(p, want):
    """里程樁 p 是否符合 want 的每一項。name_prefix 的值是用 | 分開的幾個開頭。"""
    for k, v in want.items():
        if k == 'name_prefix':
            if prefix(p) not in v.split('|'):
                return False
        elif p.get(k) != v:
            return False
    return True


def places(found, want):
    """符合 want 每個標籤的里程樁，依里程碼給座標。同一個里程碼有兩個不同位置
    的里程樁時回傳錯誤，不替人挑一個。"""
    place, errors = {}, []
    for p in found:
        if matches(p, want):
            no = number(p)
            if no is None:
                continue
            here = (round(p['lat'], 6), round(p['lng'], 6))
            if place.setdefault(no, here) != here:
                errors.append('里程碼 %d 有兩個里程樁：%.6f,%.6f 與 %.6f,%.6f' % ((no,) + place[no] + here))
    return place, errors


def main():
    if len(sys.argv) < 4 or any('=' not in a for a in sys.argv[3:]):
        sys.exit(__doc__)
    pbf, out = sys.argv[1], sys.argv[2]
    want = dict(a.split('=', 1) for a in sys.argv[3:])
    place, errors = places(milestones(pbf), want)
    if errors:
        sys.exit('\n'.join(errors))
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
