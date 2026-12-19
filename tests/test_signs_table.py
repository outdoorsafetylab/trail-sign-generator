#!/usr/bin/env python3
"""tools/signs_table.py 的測試：每個測試在暫存目錄裡放一份 routes.yaml 與 CSV。

    python3 tests/test_signs_table.py
"""
import csv
import json
import os
import sys
import tempfile
import textwrap
import unittest

import yaml

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import osm_positions  # noqa: E402
import signs_table  # noqa: E402

HEADER = '路線名稱,里程,地標名稱,緯度,經度\n'
POS = '里程,緯度,經度\n'


class SignsTableTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, name, text):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(textwrap.dedent(text).lstrip('\n'))

    def routes(self, text):
        self.put('routes.yaml', text)

    def lines(self, *routes):
        """routes.yaml 寫這幾條路線。每條給 code 與 name，其他欄位沒給就照預設：
        牌面 CSV 是 <code>/<code>.csv，座標檔是 <code>/<code>_positions.csv。"""
        out = []
        for r in routes:
            d = r['code'] or 'x'
            out.append(dict({'area': '甲山區', 'color': '#ffff00', 'operator': '甲協會', 'data': '%s/%s.csv' % (d, d),
                             'positions': '%s/%s_positions.csv' % (d, d), 'osm': {'network': r['name']}}, **r))
        self.put('routes.yaml', yaml.safe_dump(out, allow_unicode=True))

    def build(self):
        return signs_table.build(self.root)

    def test_spares_count_once_and_landmark_comes_from_any_row(self):
        self.lines({'code': 'AA100', 'name': '甲線', 'installed': '2024-10'})
        self.put('AA100/AA100.csv', HEADER + '甲線,0,,,\n甲線,0,登山口,,\n甲線,1,,,\n')
        self.put('AA100/AA100_positions.csv', POS + '0,24.1,121.1\n1,24.2,121.2\n')
        signs, errors = self.build()
        self.assertEqual(errors, [])
        self.assertEqual([(s['no'], s['landmark']) for s in signs], [(0, '登山口'), (1, '')])
        self.assertEqual(signs[0]['installed'], '2024-10')
        self.assertEqual(signs[0]['source'], 'OpenStreetMap')

    def test_only_the_positions_file_places_the_signs(self):
        self.lines({'code': 'BB200', 'name': '乙線'})
        # 牌面 CSV 的座標是規劃位置：不用，填反了也不算錯；沒在座標檔裡的就是沒有座標。
        self.put('BB200/BB200.csv', HEADER + '乙線,0,岔路,25.0,120.0\n乙線,1,,25.1,120.1\n乙線,2,,121.2,25.2\n')
        self.put('BB200/BB200_positions.csv', POS + '0,23.1,121.1\n1,23.2,121.2\n')
        signs, errors = self.build()
        self.assertEqual(errors, ['BB200：里程碼 2 沒有座標'])
        self.assertEqual([(s['no'], s['lat'], s['lng'], s['landmark']) for s in signs],
                         [(0, 23.1, 121.1, '岔路'), (1, 23.2, 121.2, '')])

    def test_a_route_needs_positions_and_osm_and_no_licence_or_source(self):
        self.routes('''
            - {code: AA100, name: 甲線, area: 甲山區, color: '#ffff00', operator: 甲協會, data: a/AA100.csv, osm: {network: 甲}}
            - {code: BB100, name: 乙線, area: 甲山區, color: '#ffff00', operator: 乙協會, data: b/BB100.csv, positions: b/BB100_positions.csv}
            - {code: CC100, name: 丙線, area: 甲山區, color: '#ffff00', operator: 丙協會, data: b/BB100.csv, positions: b/BB100_positions.csv, osm: {network: 丙}, license: CC0-1.0}
            - {code: DD100, name: 丁線, area: 甲山區, color: '#ffff00', operator: 丁協會, data: b/BB100.csv, positions: b/BB100_positions.csv, osm: {network: 丁}, license: ODbL-1.0, source: OpenStreetMap}
            - {code: EE100, name: 戊線, color: '#ffff00', operator: 戊協會, data: b/BB100.csv, positions: b/BB100_positions.csv, osm: {network: 戊}}
        ''')
        self.put('b/BB100.csv', HEADER + '乙線,0,,,\n')
        self.put('b/BB100_positions.csv', POS + '0,24.1,121.1\n')
        signs, errors = self.build()
        self.assertEqual(errors, ['routes.yaml 第 1 筆少了 positions', 'routes.yaml 第 2 筆少了 osm',
                                  'CC100：拿掉 license，座標一律取自 OpenStreetMap、授權是 ODbL-1.0',
                                  'DD100：拿掉 license、source，座標一律取自 OpenStreetMap、授權是 ODbL-1.0',
                                  'routes.yaml 第 5 筆少了 area'])
        self.assertEqual(signs, [])

    def test_osm_and_the_files_must_be_given(self):
        self.put('b/BB100.csv', HEADER + '乙線,0,,,\n')
        self.put('b/BB100_positions.csv', POS + '0,24.1,121.1\n')
        base = {'code': 'BB100', 'name': '乙線', 'data': 'b/BB100.csv', 'positions': 'b/BB100_positions.csv'}
        for change, error in (
                ({'osm': None}, 'osm 要寫挑出這條路線里程樁的標籤'),
                ({'osm': {}}, 'osm 要寫挑出這條路線里程樁的標籤'),
                ({'osm': '甲'}, 'osm 要寫挑出這條路線里程樁的標籤'),
                ({'osm': ['network']}, 'osm 要寫挑出這條路線里程樁的標籤'),
                ({'positions': None}, 'positions 要寫檔案路徑'),
                ({'positions': ''}, 'positions 要寫檔案路徑'),
                ({'data': ' '}, 'data 要寫檔案路徑'),
                ({'area': None}, 'area 要寫路線所在的區域'),
                ({'area': ' '}, 'area 要寫路線所在的區域'),
                ({'area': ['玉山']}, 'area 要寫路線所在的區域')):
            self.lines(dict(base, **change))
            signs, errors = self.build()
            self.assertEqual(len(errors), 1, change)
            self.assertTrue(errors[0].startswith('BB100：' + error), (change, errors))
            self.assertEqual(signs, [])

    def test_the_positions_file_is_not_the_sign_csv(self):
        self.lines({'code': 'AA100', 'name': '甲線', 'data': 'a/face.csv', 'positions': './a/face.csv'})
        # 牌面 CSV 帶著規劃座標，欄位也長得像座標檔：仍然不能拿來當 OpenStreetMap 的座標。
        self.put('a/face.csv', '里程,緯度,經度\n0,24.1,121.1\n')
        signs, errors = self.build()
        self.assertEqual(errors, ['AA100：positions 不能是牌面 CSV，要另外從 OpenStreetMap 產生'])
        self.assertEqual(signs, [])

    def test_a_sign_without_a_place_stops_unless_unplaced(self):
        self.lines({'code': 'AA100', 'name': '甲線'})
        self.put('AA100/AA100.csv', HEADER + '甲線,0,,,\n甲線,1,,,\n')
        self.put('AA100/AA100_positions.csv', POS + '0,24.1,121.1\n')
        _, errors = self.build()
        self.assertEqual(errors, ['AA100：里程碼 1 沒有座標'])
        self.lines({'code': 'AA100', 'name': '甲線', 'unplaced': [1]})
        signs, errors = self.build()
        self.assertEqual(errors, [])
        self.assertEqual([s['no'] for s in signs], [0])

    def test_an_unplaced_number_that_has_a_place_stops(self):
        self.lines({'code': 'AA100', 'name': '甲線', 'unplaced': [0]})
        self.put('AA100/AA100.csv', HEADER + '甲線,0,,,\n')
        self.put('AA100/AA100_positions.csv', POS + '0,24.1,121.1\n')
        _, errors = self.build()
        self.assertEqual(errors, ['AA100：里程碼 0 已有座標，從 unplaced 拿掉'])

    def test_a_number_not_installed_is_left_out(self):
        self.lines({'code': 'AA100', 'name': '甲線', 'not_installed': [1]})
        self.put('AA100/AA100.csv', HEADER + '甲線,0,,,\n甲線,1,,,\n')
        self.put('AA100/AA100_positions.csv', POS + '0,24.1,121.1\n')
        signs, errors = self.build()
        self.assertEqual(errors, [])
        self.assertEqual([s['no'] for s in signs], [0])

    def test_signs_without_a_place_are_held_and_listed_on_the_page(self):
        self.lines({'code': 'AA100', 'name': '甲線', 'unplaced': [1, 4], 'not_installed': [2, 3]})
        self.put('AA100/AA100.csv', HEADER + '甲線,0,,,\n甲線,1,水源,,\n甲線,2,,,\n甲線,3,,,\n甲線,4,,,\n甲線,5,,,\n')
        self.put('AA100/AA100_positions.csv', POS + '0,24.1,121.1\n5,24.2,121.2\n')
        held = []
        signs, errors = signs_table.build(self.root, held)
        self.assertEqual(errors, [])
        self.assertEqual([s['no'] for s in signs], [0, 5])
        self.assertEqual([(h['no'], h['landmark'], h['status']) for h in held],
                         [(1, '水源', 'unplaced'), (2, '', 'not_installed'), (3, '', 'not_installed'), (4, '', 'unplaced')])
        cell = signs_table.held_cell(held)
        self.assertTrue(cell.startswith('<details><summary>4</summary>'))
        self.assertIn('<div>OpenStreetMap 上沒有：1 水源、4</div>', cell)
        self.assertIn('<div>沒有施作：2–3</div>', cell)
        page = signs_table.page(signs, 'now', held)
        self.assertIn('<th>待確認</th>', page)
        self.assertIn(cell, page)
        self.assertEqual(signs_table.held_cell([]), '')

    def test_route_codes_link_to_their_page_when_asked(self):
        self.lines({'code': 'AA100', 'name': '甲線'}, {'code': '', 'name': '乙線', 'color': '#ff0000', 'operator': '乙協會'})
        self.put('AA100/AA100.csv', HEADER + '甲線,0,,,\n')
        self.put('AA100/AA100_positions.csv', POS + '0,24.1,121.1\n')
        self.put('x/x.csv', HEADER + '乙線,0,,,\n')
        self.put('x/x_positions.csv', POS + '0,24.2,121.2\n')
        signs, errors = self.build()
        self.assertEqual(errors, [])
        linked = signs_table.page(signs, 'now', (), '/trail-signs/{code}')
        self.assertIn('<td class="c"><a href="/trail-signs/AA100">AA100</a></td>', linked)
        self.assertIn('<td class="c"></td><td class="c"><span class="dot" style="background:#ff0000"></span>乙線', linked)
        self.assertIn(signs_table.HELD_NOTE_LINKED, linked)
        # How reports are handled is the publishing site's, so it is told only with its route pages,
        # after the routes and before the licence.
        self.assertIn(signs_table.REPORT_SECTION, linked)
        self.assertLess(linked.index('<h2>路線</h2>'), linked.index('<h2>回報與處理</h2>'))
        self.assertLess(linked.index('<h2>回報與處理</h2>'), linked.index('<h2>授權</h2>'))
        section = linked[linked.index('<h2>回報與處理</h2>'):linked.index('<h2>授權</h2>')]
        # Missing is between the two it may turn out to be, and only it forks.
        kinds = ['號碼不符、位置不符<small>牌面上的號碼，或地圖上的位置，跟現場不一樣</small>',
                 '缺少<small>可能是原本就沒規劃要做、現場判斷不用做，或本來有施作但因故不見了</small>',
                 '汙損或臨時手寫<small>牌子髒了、壞了，或不見後暫時用空白牌手寫號碼掛上</small>']
        at = [section.index(k) for k in kinds]
        self.assertEqual(at, sorted(at))
        fork = section.index('<div class="fa fork k3"><span>↙</span><span>↘</span></div>')
        self.assertEqual(section[at[2]:fork].count('<div class="fa'), 1)
        self.assertEqual(section.count('↙'), 1)
        for words in ('<span>↙</span><span>↘</span>',
                      '管理員進行確認<small>在 OpenStreetMap 上核對，或向施作單位確認', '回覆確認結果<ul>',
                      '<li>已改 OpenStreetMap</li>', '<li>已改路標資料</li>', '<li>資料不需修改</li>',
                      '施作單位到現場補換', '施作人員補上後，或經過的山友，在現場確認已排除', '「沒有施作」', '把那個里程樁刪掉',
                      '本來有施作、但因故不見了要補掛的，不記處理結果', '每週和 OpenStreetMap 比對一次', '變動經人審過、網站更新之後'):
            self.assertIn(words, section)
        # A missing sign may be our data's or the trail's: it is told by itself, not with either side.
        self.assertNotIn('遺失', section)
        plain = signs_table.page(signs, 'now', ())
        self.assertIn(signs_table.HELD_NOTE, plain)
        self.assertNotIn('回報與處理', plain)
        self.assertIn('<td class="c">AA100</td>', plain)
        self.assertNotIn('/trail-signs/', plain)

    def test_the_route_page_lists_held_signs_by_part(self):
        self.lines({'code': 'AA100', 'name': '甲線', 'unplaced': [1], 'not_installed': [2]},
                   {'code': '', 'name': '乙線', 'color': '#ff0000', 'operator': '乙協會', 'unplaced': [1]})
        self.put('AA100/AA100.csv', HEADER + '甲線,0,,,\n甲線,1,,,\n甲線,2,,,\n')
        self.put('AA100/AA100_positions.csv', POS + '0,24.1,121.1\n')
        self.put('x/x.csv', HEADER + '乙線,0,,,\n乙線,1,,,\n')
        self.put('x/x_positions.csv', POS + '0,24.2,121.2\n')
        held = []
        signs, errors = signs_table.build(self.root, held)
        self.assertEqual(errors, [])
        page = signs_table.page(signs, 'now', held, '/trail-signs/{code}')
        self.assertIn('<td class="h"><div><a href="/trail-signs/AA100#onsite">現場問題 1</a></div>'
                      '<div><a href="/trail-signs/AA100#data">資料問題 1</a></div></td>', page)
        # A route with no code has no page, so its held signs open in place.
        self.assertIn('<td class="h">%s</td>' % signs_table.held_cell([h for h in held if h['route_name'] == '乙線']), page)
        self.assertIn('<details><summary>1</summary>', page)

    def test_route_link_is_checked_before_anything_is_written(self):
        self.assertIsNone(signs_table.route_link_error('/trail-signs/{code}'))
        self.assertIsNone(signs_table.route_link_error('https://example.org/r?c={code}'))
        # Replaced as it is, every time it appears.
        self.assertEqual(signs_table.route_page('A/B 1', '/r/{code}/{code}'), '/r/A%2FB%201/A%2FB%201')
        for bad in ('/trail-signs/', '/trail-signs/{code}/{lang}', '/trail-signs/{0}', '/trail-signs/{code',
                    '/trail-signs/{code}#intro', '/trail-signs/{{code}}', '/trail-signs/{code[0]}',
                    '/trail-signs/{code:{code}<5}', '/trail-signs/{code}}'):
            self.assertIsNotNone(signs_table.route_link_error(bad), bad)
        # main() refuses before it writes: an existing page is left as it was.
        out = os.path.join(self.root, 'out')
        os.makedirs(out)
        with open(os.path.join(out, 'index.html'), 'w') as f:
            f.write('old')
        argv = sys.argv
        sys.argv = ['signs_table.py', '--route-link', '/trail-signs/{code}/{lang}', out]
        try:
            with self.assertRaises(SystemExit) as stop:
                signs_table.main()
        finally:
            sys.argv = argv
        self.assertIn('{lang}', str(stop.exception.code))
        self.assertEqual(os.listdir(out), ['index.html'])
        with open(os.path.join(out, 'index.html')) as f:
            self.assertEqual(f.read(), 'old')

    def test_held_signs_link_to_the_two_parts_of_the_route_page(self):
        held = [{'route': 'AA100', 'route_name': '甲線', 'no': n, 'landmark': '', 'status': st}
                for n, st in ((1, 'unplaced'), (2, 'not_installed'), (3, 'not_installed'), (4, 'not_on_sign'))]
        self.assertEqual(signs_table.held_column(held, '/trail-signs/AA100'),
                         '<div><a href="/trail-signs/AA100#onsite">現場問題 2</a></div>'
                         '<div><a href="/trail-signs/AA100#data">資料問題 2</a></div>')
        # A part with none is left out.
        self.assertEqual(signs_table.held_column(held[1:3], '/trail-signs/AA100'),
                         '<div><a href="/trail-signs/AA100#onsite">現場問題 2</a></div>')
        self.assertEqual(signs_table.held_column([], '/trail-signs/AA100'), '')
        # No page: opened in place, as before.
        self.assertEqual(signs_table.held_column(held, ''), signs_table.held_cell(held))

    def test_positions_not_on_the_sign_can_be_listed_and_are_held(self):
        self.lines({'code': 'AA100', 'name': '甲線', 'not_on_sign': [7]})
        self.put('AA100/AA100.csv', HEADER + '甲線,0,,,\n甲線,1,,,\n')
        self.put('AA100/AA100_positions.csv', POS + '0,24.1,121.1\n1,24.2,121.2\n7,24.7,121.7\n')
        held = []
        signs, errors = signs_table.build(self.root, held)
        self.assertEqual(errors, [])
        self.assertEqual([s['no'] for s in signs], [0, 1])
        self.assertEqual([(h['no'], h['status']) for h in held], [(7, 'not_on_sign')])
        self.assertIn('<div>OpenStreetMap 上有、牌面 CSV 沒有：7</div>', signs_table.held_cell(held))

    def test_not_on_sign_must_name_a_number_only_the_positions_have(self):
        self.lines({'code': 'AA100', 'name': '甲線', 'not_on_sign': [1, 9]})
        self.put('AA100/AA100.csv', HEADER + '甲線,0,,,\n甲線,1,,,\n')
        self.put('AA100/AA100_positions.csv', POS + '0,24.1,121.1\n1,24.2,121.2\n')
        _, errors = self.build()
        self.assertEqual(errors, ['AA100：里程碼 1,9 不是座標檔多出、牌面上沒有的，從 not_on_sign 拿掉'])

    def test_a_landmark_keeps_its_own_entry_in_a_run(self):
        held = [{'route': 'AA100', 'route_name': '甲線', 'no': n, 'landmark': l, 'status': 'unplaced'}
                for n, l in ((1, ''), (2, '營地'), (3, ''), (4, ''))]
        self.assertIn('<div>OpenStreetMap 上沒有：1、2 營地、3–4</div>', signs_table.held_cell(held))

    def test_a_gap_in_the_numbers_starts_a_new_entry(self):
        held = [{'route': 'AA100', 'route_name': '甲線', 'no': n, 'landmark': '', 'status': 'unplaced'} for n in (5, 7, 8)]
        self.assertIn('<div>OpenStreetMap 上沒有：5、7–8</div>', signs_table.held_cell(held))

    def test_a_route_with_no_place_yet_still_has_a_row(self):
        self.lines({'code': 'AA100', 'name': '甲線'},
                   {'code': 'BB100', 'name': '乙線', 'color': '#ff0000', 'operator': '乙協會', 'unplaced': [0]})
        self.put('AA100/AA100.csv', HEADER + '甲線,0,,,\n')
        self.put('AA100/AA100_positions.csv', POS + '0,24.1,121.1\n')
        self.put('BB100/BB100.csv', HEADER + '乙線,0,,,\n')
        self.put('BB100/BB100_positions.csv', POS)
        held = []
        signs, errors = signs_table.build(self.root, held)
        self.assertEqual(errors, [])
        page = signs_table.page(signs, 'now', held)
        # 路線一列只到「待確認」：座標來源與授權每條路線都一樣，不另列。
        self.assertIn('乙線</td><td>乙協會</td><td class="c"></td><td class="n">0</td><td class="h">%s</td></tr>'
                      % signs_table.held_cell(held), page)
        self.assertIn('<th>待確認</th></tr>', page)

    def test_a_number_not_installed_that_has_a_place_stops(self):
        self.lines({'code': 'AA100', 'name': '甲線', 'not_installed': [0]})
        self.put('AA100/AA100.csv', HEADER + '甲線,0,,,\n')
        self.put('AA100/AA100_positions.csv', POS + '0,24.1,121.1\n')
        _, errors = self.build()
        self.assertEqual(errors, ['AA100：里程碼 0 已有座標，從 not_installed 拿掉'])

    def test_positions_file_with_a_number_not_on_the_signs_stops(self):
        self.lines({'code': 'BB200', 'name': '乙線'})
        self.put('BB200/BB200.csv', '里程,地標名稱\n0,岔路\n')
        self.put('BB200/BB200_positions.csv', POS + '0,23.1,121.1\n0,23.1,121.1\n5,23.2,121.2\n')
        _, errors = self.build()
        self.assertEqual(errors, ['BB200：座標檔裡里程碼 0 出現兩次', 'BB200：座標檔的里程碼 5 不在牌面上'])

    def test_a_mistyped_row_stops_and_a_blank_spare_does_not(self):
        self.lines({'code': 'AA100', 'name': '甲線'})
        # 第 3 列是補滿版面的空白牌；第 4 列 20 誤打成 2O；第 5 列有地標卻沒有里程碼；
        # 第 6 列只有規劃座標、沒有里程碼。
        self.put('AA100/AA100.csv', HEADER + '甲線,0,,,\n甲線,,,,\n甲線,2O,,,\n甲線,,岔路,,\n甲線,,,24.2,121.2\n')
        self.put('AA100/AA100_positions.csv', POS + '0,24.1,121.1\n')
        _, errors = self.build()
        self.assertEqual(errors, ['AA100：AA100/AA100.csv 第 4 列的里程碼「2O」不是整數',
                                  'AA100：AA100/AA100.csv 第 5 列有資料但沒有里程碼',
                                  'AA100：AA100/AA100.csv 第 6 列有資料但沒有里程碼'])

    def test_an_error_names_the_line_in_the_file_and_only_ascii_digits_count(self):
        self.lines({'code': 'AA100', 'name': '甲線'})
        # 表頭後有一個空行，錯的那一列在檔案的第 4 列。
        self.put('AA100/AA100.csv', HEADER + '\n甲線,0,,,\n甲線,²,,,\n')
        self.put('AA100/AA100_positions.csv', POS + '0,24.1,121.1\n2,24.2,121.2\n')
        _, errors = self.build()
        self.assertEqual(errors, ['AA100：AA100/AA100.csv 第 4 列的里程碼「²」不是整數',
                                  'AA100：座標檔的里程碼 2 不在牌面上'])

    def test_a_csv_without_the_number_column_stops(self):
        self.lines({'code': 'AA100', 'name': '甲線'})
        self.put('AA100/AA100_positions.csv', POS + '0,24.1,121.1\n')
        for text in ('路線名稱,里程碼,緯度,經度\n甲線,0,24.1,121.1\n', '路線名稱,里程碼,緯度,經度\n', ''):
            self.put('AA100/AA100.csv', text)
            _, errors = self.build()
            self.assertEqual(errors, ['AA100：AA100/AA100.csv 沒有「里程」欄'], repr(text))

    def test_an_invalid_coordinate_stops(self):
        self.lines({'code': 'BB200', 'name': '乙線'})
        self.put('BB200/BB200.csv', '里程,地標名稱\n0,岔路\n1,\n2,\n3,\n4,\n')
        # 緯度經度填反、無限大、NaN、只填一半、里程碼不是整數。
        self.put('BB200/BB200_positions.csv', POS + '0,121.1,23.1\n1,inf,121.2\n2,nan,121.2\n3,23.1,\n4.5,23.1,121.1\n')
        _, errors = self.build()
        self.assertEqual(errors, [
            'BB200：BB200/BB200_positions.csv 第 2 列的座標不是有效的緯度、經度',
            'BB200：BB200/BB200_positions.csv 第 3 列的座標不是有效的緯度、經度',
            'BB200：BB200/BB200_positions.csv 第 4 列的座標不是有效的緯度、經度',
            'BB200：BB200/BB200_positions.csv 第 5 列的座標不是有效的緯度、經度',
            'BB200：BB200/BB200_positions.csv 第 6 列的里程碼「4.5」不是整數',
            'BB200：里程碼 0,1,2,3,4 沒有座標',
        ])

    def test_a_repeated_route_stops(self):
        self.lines({'code': 'AA100', 'name': '甲線'}, {'code': 'AA100', 'name': '甲線二'},
                   {'code': '', 'name': '無代碼山徑'}, {'code': '', 'name': '無代碼山徑'})
        self.put('AA100/AA100.csv', HEADER + '甲線,0,,,\n')
        self.put('AA100/AA100_positions.csv', POS + '0,24.1,121.1\n')
        self.put('x/x.csv', HEADER + '無代碼山徑,0,,,\n')
        self.put('x/x_positions.csv', POS + '0,24.1,121.1\n')
        _, errors = self.build()
        self.assertEqual(errors, ['路線 AA100 出現兩次', '路線 無代碼山徑 出現兩次'])

    def test_missing_fields_and_files_stop(self):
        self.routes('''
            - {code: AA100, name: 甲線, area: 甲山區, color: '#ffff00', data: a/AA100.csv, positions: a/p.csv, osm: {network: 甲}}
            - {code: CC300, name: 丙線, area: 甲山區, color: '#ffff00', operator: 丙協會, data: c/none.csv, positions: c/p.csv, osm: {network: 丙}}
            - {code: DD400, name: 丁線, area: 甲山區, color: '#ffff00', operator: 丁協會, data: d/DD400.csv, positions: d/none.csv, osm: {network: 丁}}
        ''')
        self.put('d/DD400.csv', HEADER + '丁線,0,,,\n')
        _, errors = self.build()
        self.assertEqual(errors, ['routes.yaml 第 1 筆少了 operator', 'CC300：找不到 c/none.csv', 'DD400：找不到 d/none.csv'])

    def test_write_puts_every_route_in_one_odbl_table(self):
        self.lines({'code': 'AA100', 'name': '甲線'}, {'code': 'BB200', 'name': '乙線', 'color': '#ff9000', 'operator': '乙協會'})
        self.put('AA100/AA100.csv', HEADER + '甲線,0,,,\n')
        self.put('AA100/AA100_positions.csv', POS + '0,24.1,121.1\n')
        self.put('BB200/BB200.csv', '里程,地標名稱\n0,岔路\n1,\n')
        self.put('BB200/BB200_positions.csv', POS + '0,23.1,121.1\n1,23.2,121.2\n')
        signs, errors = self.build()
        self.assertEqual(errors, [])
        out = os.path.join(self.root, 'dist')
        signs_table.write(signs, out)
        self.assertEqual(sorted(os.listdir(out)), ['index.html', 'signs-odbl.csv', 'signs-odbl.geojson'])
        with open(os.path.join(out, 'signs-odbl.csv'), encoding='utf-8') as f:
            self.assertEqual([r['路線代碼'] for r in csv.DictReader(f)], ['AA100', 'BB200', 'BB200'])
        with open(os.path.join(out, 'signs-odbl.geojson'), encoding='utf-8') as f:
            g = json.load(f)
        self.assertEqual(g['license'], 'ODbL-1.0')
        self.assertEqual([x['properties']['route'] for x in g['features']], ['AA100', 'BB200', 'BB200'])
        with open(os.path.join(out, 'index.html'), encoding='utf-8') as f:
            index = f.read()
        self.assertIn('<p class="dl"><b>共 3 支路標，ODbL 1.0 授權</b><a href="signs-odbl.csv" download>下載 CSV</a>'
                      '<a href="signs-odbl.geojson" download>下載 GeoJSON</a></p>', index)
        # 下載與授權寫成段落，不用項目符號。
        self.assertNotIn('<ul>', index)
        self.assertNotIn('<li>', index)
        self.assertIn('<h2>授權</h2>\n<p><a href="https://opendatacommons.org/licenses/odbl/1-0/">ODbL 1.0</a>', index)
        self.assertNotIn('CC0', index)
        self.assertNotIn('cc0', index)
        self.assertIn('href="https://opendatacommons.org/licenses/odbl/1-0/"', index)
        # 地圖連結帶參數，打開地圖時路標圖層是開的。
        self.assertIn('href="https://gpx.oslab.tw/?layers=signs"', index)

    def test_write_gives_csv_rows_and_geojson_points(self):
        self.lines({'code': '', 'name': '無代碼山徑', 'operator': '丁協會'})
        self.put('x/x.csv', HEADER + '無代碼山徑,3,山頂,,\n')
        self.put('x/x_positions.csv', POS + '3,24.123456789,121.5\n')
        signs, errors = self.build()
        self.assertEqual(errors, [])
        out = os.path.join(self.root, 'dist')
        signs_table.write(signs, out)
        with open(os.path.join(out, 'signs-odbl.csv'), encoding='utf-8') as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows, [signs_table.CSV_HEADER,
                                ['', '無代碼山徑', '3', '24.123457', '121.500000', '山頂', '丁協會', '', 'OpenStreetMap']])
        with open(os.path.join(out, 'signs-odbl.geojson'), encoding='utf-8') as f:
            g = json.load(f)
        self.assertEqual(g['features'][0]['geometry'], {'type': 'Point', 'coordinates': [121.5, 24.123457]})
        self.assertEqual(g['features'][0]['properties']['route_name'], '無代碼山徑')
        self.assertEqual(g['features'][0]['properties']['source'], 'OpenStreetMap')



class OsmPositionsTest(unittest.TestCase):
    def test_two_milestones_with_one_number_in_different_places_stop(self):
        found = [
            {'network': '甲', 'distance': '1.0', 'lat': 24.1, 'lng': 121.1},
            {'network': '甲', 'distance': '1.0', 'lat': 24.2, 'lng': 121.2},
            {'network': '甲', 'name': '1.1K', 'lat': 24.3, 'lng': 121.3},
            {'network': '甲', 'name': '1.1K', 'lat': 24.3, 'lng': 121.3},
            {'network': '乙', 'distance': '1.2', 'lat': 24.4, 'lng': 121.4},
        ]
        place, errors = osm_positions.places(found, {'network': '甲'})
        self.assertEqual(place, {10: (24.1, 121.1), 11: (24.3, 121.3)})
        self.assertEqual(errors, ['里程碼 10 有兩個里程樁：24.100000,121.100000 與 24.200000,121.200000'])

    def test_name_prefix_picks_one_route_out_of_shared_tags(self):
        found = [
            {'source': '甲', 'name': '南0.9k', 'distance': '0.9', 'lat': 24.1, 'lng': 121.1},
            {'source': '甲', 'name': '南鹿東0.1k', 'distance': '0.1', 'lat': 24.2, 'lng': 121.2},
            {'source': '甲', 'name': '鹿東0.2k', 'distance': '0.2', 'lat': 24.3, 'lng': 121.3},
            {'source': '甲', 'name': '鹿0.3k', 'distance': '0.3', 'lat': 24.4, 'lng': 121.4},
            {'source': '乙', 'name': '南0.5k', 'distance': '0.5', 'lat': 24.5, 'lng': 121.5},
        ]
        place, errors = osm_positions.places(found, {'source': '甲', 'name_prefix': '南|南鹿東'})
        self.assertEqual(errors, [])
        self.assertEqual(place, {9: (24.1, 121.1), 1: (24.2, 121.2)})
        # 鹿 is not 鹿東: the whole prefix has to match.
        place, _ = osm_positions.places(found, {'source': '甲', 'name_prefix': '鹿'})
        self.assertEqual(place, {3: (24.4, 121.4)})

    def test_a_milestone_without_distance_takes_its_number_from_the_name(self):
        found = [{'source': '甲', 'name': '鹿東1.2k', 'lat': 24.1, 'lng': 121.1}]
        place, errors = osm_positions.places(found, {'source': '甲', 'name_prefix': '鹿東'})
        self.assertEqual((place, errors), ({12: (24.1, 121.1)}, []))


if __name__ == '__main__':
    unittest.main()
