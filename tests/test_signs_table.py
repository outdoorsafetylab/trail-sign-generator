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

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import osm_positions  # noqa: E402
import signs_table  # noqa: E402

HEADER = '路線名稱,里程,地標名稱,緯度,經度\n'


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

    def build(self):
        return signs_table.build(self.root)

    def test_spares_count_once_and_landmark_comes_from_any_row(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, installed: 2024-10, license: CC0-1.0, data: a/AA100.csv}
        ''')
        self.put('a/AA100.csv', HEADER + '甲線,0,,24.1,121.1\n甲線,0,登山口,24.1,121.1\n甲線,1,,24.2,121.2\n')
        signs, errors = self.build()
        self.assertEqual(errors, [])
        self.assertEqual([(s['no'], s['landmark']) for s in signs], [(0, '登山口'), (1, '')])
        self.assertEqual(signs[0]['installed'], '2024-10')
        self.assertEqual(signs[0]['source'], '甲協會')

    def test_a_number_with_two_places_stops(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC0-1.0, data: a/AA100.csv}
        ''')
        self.put('a/AA100.csv', HEADER + '甲線,0,,24.1,121.1\n甲線,0,,24.3,121.1\n')
        _, errors = self.build()
        self.assertEqual(errors, ['AA100：里程碼 0 有兩組座標'])

    def test_a_sign_without_a_place_stops_unless_unplaced(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC0-1.0, data: a/AA100.csv}
        ''')
        self.put('a/AA100.csv', HEADER + '甲線,0,,24.1,121.1\n甲線,1,,,\n')
        _, errors = self.build()
        self.assertEqual(errors, ['AA100：里程碼 1 沒有座標'])
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC0-1.0, data: a/AA100.csv, unplaced: [1]}
        ''')
        signs, errors = self.build()
        self.assertEqual(errors, [])
        self.assertEqual([s['no'] for s in signs], [0])

    def test_an_unplaced_number_that_has_a_place_stops(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC0-1.0, data: a/AA100.csv, unplaced: [0]}
        ''')
        self.put('a/AA100.csv', HEADER + '甲線,0,,24.1,121.1\n')
        _, errors = self.build()
        self.assertEqual(errors, ['AA100：里程碼 0 已有座標，從 unplaced 拿掉'])

    def test_a_number_not_installed_is_left_out(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC0-1.0, data: a/AA100.csv, not_installed: [1]}
        ''')
        self.put('a/AA100.csv', HEADER + '甲線,0,,24.1,121.1\n甲線,1,,,\n')
        signs, errors = self.build()
        self.assertEqual(errors, [])
        self.assertEqual([s['no'] for s in signs], [0])

    def test_signs_without_a_place_are_held_and_listed_on_the_page(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC0-1.0, data: a/AA100.csv, unplaced: [1, 4], not_installed: [2, 3]}
        ''')
        self.put('a/AA100.csv', HEADER + '甲線,0,,24.1,121.1\n甲線,1,水源,,\n甲線,2,,,\n甲線,3,,,\n甲線,4,,,\n甲線,5,,24.2,121.2\n')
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
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC0-1.0, data: a/AA100.csv}
            - {code: '', name: 乙線, color: '#ff0000', operator: 乙協會, license: CC0-1.0, data: b/BB100.csv}
        ''')
        self.put('a/AA100.csv', HEADER + '甲線,0,,24.1,121.1\n')
        self.put('b/BB100.csv', HEADER + '乙線,0,,24.2,121.2\n')
        signs, errors = self.build()
        self.assertEqual(errors, [])
        linked = signs_table.page(signs, 'now', (), '/trail-signs/{code}')
        self.assertIn('<td class="c"><a href="/trail-signs/AA100">AA100</a></td>', linked)
        self.assertIn('<td class="c"></td><td class="c"><span class="dot" style="background:#ff0000"></span>乙線', linked)
        self.assertIn(signs_table.HELD_NOTE_LINKED, linked)
        plain = signs_table.page(signs, 'now', ())
        self.assertIn(signs_table.HELD_NOTE, plain)
        self.assertIn('<td class="c">AA100</td>', plain)
        self.assertNotIn('/trail-signs/', plain)

    def test_the_route_page_lists_held_signs_by_part(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC0-1.0, data: a/AA100.csv, unplaced: [1], not_installed: [2]}
            - {code: '', name: 乙線, color: '#ff0000', operator: 乙協會, license: CC0-1.0, data: b/BB100.csv, unplaced: [1]}
        ''')
        self.put('a/AA100.csv', HEADER + '甲線,0,,24.1,121.1\n甲線,1,,,\n甲線,2,,,\n')
        self.put('b/BB100.csv', HEADER + '乙線,0,,24.2,121.2\n乙線,1,,,\n')
        held = []
        signs, errors = signs_table.build(self.root, held)
        self.assertEqual(errors, [])
        page = signs_table.page(signs, 'now', held, '/trail-signs/{code}')
        self.assertIn('<td class="h"><div><a href="/trail-signs/AA100#onsite">現場待處理 1</a></div>'
                      '<div><a href="/trail-signs/AA100#data">資料要修正 1</a></div></td>', page)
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
                         '<div><a href="/trail-signs/AA100#onsite">現場待處理 2</a></div>'
                         '<div><a href="/trail-signs/AA100#data">資料要修正 2</a></div>')
        # A part with none is left out.
        self.assertEqual(signs_table.held_column(held[1:3], '/trail-signs/AA100'),
                         '<div><a href="/trail-signs/AA100#onsite">現場待處理 2</a></div>')
        self.assertEqual(signs_table.held_column([], '/trail-signs/AA100'), '')
        # No page: opened in place, as before.
        self.assertEqual(signs_table.held_column(held, ''), signs_table.held_cell(held))

    def test_positions_not_on_the_sign_can_be_listed_and_are_held(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: ODbL-1.0, data: a/AA100.csv, positions: a/AA100_positions.csv, source: OpenStreetMap, not_on_sign: [7]}
        ''')
        self.put('a/AA100.csv', HEADER + '甲線,0,,,\n甲線,1,,,\n')
        self.put('a/AA100_positions.csv', '里程,緯度,經度\n0,24.1,121.1\n1,24.2,121.2\n7,24.7,121.7\n')
        held = []
        signs, errors = signs_table.build(self.root, held)
        self.assertEqual(errors, [])
        self.assertEqual([s['no'] for s in signs], [0, 1])
        self.assertEqual([(h['no'], h['status']) for h in held], [(7, 'not_on_sign')])
        self.assertIn('<div>OpenStreetMap 多出、牌面上沒有：7</div>', signs_table.held_cell(held))

    def test_not_on_sign_must_name_a_number_only_the_positions_have(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: ODbL-1.0, data: a/AA100.csv, positions: a/AA100_positions.csv, source: OpenStreetMap, not_on_sign: [1, 9]}
        ''')
        self.put('a/AA100.csv', HEADER + '甲線,0,,,\n甲線,1,,,\n')
        self.put('a/AA100_positions.csv', '里程,緯度,經度\n0,24.1,121.1\n1,24.2,121.2\n')
        _, errors = self.build()
        self.assertEqual(errors, ['AA100：里程碼 1,9 不是座標檔多出、牌面上沒有的，從 not_on_sign 拿掉'])

    def test_osm_tags_need_a_positions_file_from_osm(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: ODbL-1.0, data: a/AA100.csv, source: OpenStreetMap, osm: {network: 甲}}
            - {code: BB100, name: 乙線, color: '#ffff00', operator: 乙協會, license: ODbL-1.0, data: b/BB100.csv, positions: b/BB100_positions.csv, osm: {network: 乙}}
        ''')
        self.put('a/AA100.csv', HEADER + '甲線,0,,24.1,121.1\n')
        self.put('b/BB100.csv', HEADER + '乙線,0,,,\n')
        self.put('b/BB100_positions.csv', '里程,緯度,經度\n0,24.1,121.1\n')
        _, errors = self.build()
        self.assertEqual(errors, ['AA100：有 osm 欄位，要有 positions 與 source: OpenStreetMap',
                                  'BB100：有 osm 欄位，要有 positions 與 source: OpenStreetMap'])

    def test_a_landmark_keeps_its_own_entry_in_a_run(self):
        held = [{'route': 'AA100', 'route_name': '甲線', 'no': n, 'landmark': l, 'status': 'unplaced'}
                for n, l in ((1, ''), (2, '營地'), (3, ''), (4, ''))]
        self.assertIn('<div>OpenStreetMap 上沒有：1、2 營地、3–4</div>', signs_table.held_cell(held))

    def test_a_gap_in_the_numbers_starts_a_new_entry(self):
        held = [{'route': 'AA100', 'route_name': '甲線', 'no': n, 'landmark': '', 'status': 'unplaced'} for n in (5, 7, 8)]
        self.assertIn('<div>OpenStreetMap 上沒有：5、7–8</div>', signs_table.held_cell(held))

    def test_a_route_with_no_place_yet_still_has_a_row(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC0-1.0, data: a/AA100.csv}
            - {code: BB100, name: 乙線, color: '#ff0000', operator: 乙協會, license: CC0-1.0, data: b/BB100.csv, unplaced: [0]}
        ''')
        self.put('a/AA100.csv', HEADER + '甲線,0,,24.1,121.1\n')
        self.put('b/BB100.csv', HEADER + '乙線,0,,,\n')
        held = []
        signs, errors = signs_table.build(self.root, held)
        self.assertEqual(errors, [])
        page = signs_table.page(signs, 'now', held)
        self.assertIn('乙線</td><td>乙協會</td><td class="c"></td><td class="n">0</td>', page)

    def test_a_number_not_installed_that_has_a_place_stops(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC0-1.0, data: a/AA100.csv, not_installed: [0]}
        ''')
        self.put('a/AA100.csv', HEADER + '甲線,0,,24.1,121.1\n')
        _, errors = self.build()
        self.assertEqual(errors, ['AA100：里程碼 0 已有座標，從 not_installed 拿掉'])

    def test_positions_file_places_the_signs_and_names_its_source(self):
        self.routes('''
            - {code: BB200, name: 乙線, color: '#ff9000', operator: 乙協會, license: ODbL-1.0, data: b/BB200.csv,
               positions: b/BB200_positions.csv, source: OpenStreetMap}
        ''')
        # 牌面 CSV 自己的座標不算，以座標檔為準。
        self.put('b/BB200.csv', '里程,地標名稱,緯度,經度\n0,岔路,25.0,120.0\n1,,25.1,120.1\n')
        self.put('b/BB200_positions.csv', '里程,緯度,經度\n0,23.1,121.1\n1,23.2,121.2\n')
        signs, errors = self.build()
        self.assertEqual(errors, [])
        self.assertEqual([(s['no'], s['lat'], s['source']) for s in signs],
                         [(0, 23.1, 'OpenStreetMap'), (1, 23.2, 'OpenStreetMap')])

    def test_positions_file_with_a_number_not_on_the_signs_stops(self):
        self.routes('''
            - {code: BB200, name: 乙線, color: '#ff9000', operator: 乙協會, license: CC0-1.0, data: b/BB200.csv,
               positions: b/BB200_positions.csv}
        ''')
        self.put('b/BB200.csv', '里程,地標名稱\n0,岔路\n')
        self.put('b/BB200_positions.csv', '里程,緯度,經度\n0,23.1,121.1\n0,23.1,121.1\n5,23.2,121.2\n')
        _, errors = self.build()
        self.assertEqual(errors, ['BB200：座標檔裡里程碼 0 出現兩次', 'BB200：座標檔的里程碼 5 不在牌面上'])

    def test_a_mistyped_row_stops_and_a_blank_spare_does_not(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC0-1.0, data: a/AA100.csv}
        ''')
        # 第 3 列是補滿版面的空白牌；第 4 列 20 誤打成 2O；第 5 列有地標卻沒有里程碼。
        self.put('a/AA100.csv', HEADER + '甲線,0,,24.1,121.1\n甲線,,,,\n甲線,2O,,24.2,121.2\n甲線,,岔路,,\n')
        _, errors = self.build()
        self.assertEqual(errors, ['AA100：a/AA100.csv 第 4 列的里程碼「2O」不是整數',
                                  'AA100：a/AA100.csv 第 5 列有資料但沒有里程碼'])

    def test_an_error_names_the_line_in_the_file_and_only_ascii_digits_count(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC0-1.0, data: a/AA100.csv}
        ''')
        # 表頭後有一個空行，錯的那一列在檔案的第 4 列。
        self.put('a/AA100.csv', HEADER + '\n甲線,0,,24.1,121.1\n甲線,²,,24.2,121.2\n')
        _, errors = self.build()
        self.assertEqual(errors, ['AA100：a/AA100.csv 第 4 列的里程碼「²」不是整數'])

    def test_a_csv_without_the_number_column_stops(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC0-1.0, data: a/AA100.csv}
        ''')
        for text in ('路線名稱,里程碼,緯度,經度\n甲線,0,24.1,121.1\n', '路線名稱,里程碼,緯度,經度\n', ''):
            self.put('a/AA100.csv', text)
            _, errors = self.build()
            self.assertEqual(errors, ['AA100：a/AA100.csv 沒有「里程」欄'], repr(text))

    def test_an_invalid_coordinate_stops(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC0-1.0, data: a/AA100.csv}
            - {code: BB200, name: 乙線, color: '#ff9000', operator: 乙協會, license: ODbL-1.0, data: b/BB200.csv,
               positions: b/BB200_positions.csv, source: OpenStreetMap}
        ''')
        # 緯度經度填反、NaN、只填一半。
        self.put('a/AA100.csv', HEADER + '甲線,0,,121.1,24.1\n甲線,1,,nan,121.1\n甲線,2,,24.1,\n')
        self.put('b/BB200.csv', '里程,地標名稱\n0,岔路\n1,\n')
        self.put('b/BB200_positions.csv', '里程,緯度,經度\n0,121.1,23.1\n1,inf,121.2\n')
        _, errors = self.build()
        self.assertEqual(errors, [
            'AA100：a/AA100.csv 第 2 列的座標「121.1, 24.1」不是有效的緯度、經度',
            'AA100：a/AA100.csv 第 3 列的座標「nan, 121.1」不是有效的緯度、經度',
            'AA100：a/AA100.csv 第 4 列的座標「24.1, 」不是有效的緯度、經度',
            'AA100：里程碼 0,1,2 沒有座標',
            'BB200：b/BB200_positions.csv 第 2 列的座標不是有效的緯度、經度',
            'BB200：b/BB200_positions.csv 第 3 列的座標不是有效的緯度、經度',
            'BB200：里程碼 0,1 沒有座標',
        ])

    def test_a_repeated_route_stops(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC0-1.0, data: a/AA100.csv}
            - {code: AA100, name: 甲線二, color: '#ffff00', operator: 丙協會, license: CC0-1.0, data: a/AA100.csv}
            - {code: '', name: 無代碼山徑, color: '#ffff00', operator: 丁協會, license: CC0-1.0, data: a/AA100.csv}
            - {code: '', name: 無代碼山徑, color: '#ffff00', operator: 戊協會, license: CC0-1.0, data: a/AA100.csv}
        ''')
        self.put('a/AA100.csv', HEADER + '甲線,0,,24.1,121.1\n')
        _, errors = self.build()
        self.assertEqual(errors, ['路線 AA100 出現兩次', '路線 無代碼山徑 出現兩次'])

    def test_missing_fields_and_files_stop(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', license: CC0-1.0, data: a/AA100.csv}
            - {code: CC300, name: 丙線, color: '#ffff00', operator: 丙協會, license: CC0-1.0, data: c/none.csv}
        ''')
        _, errors = self.build()
        self.assertEqual(errors, ['routes.yaml 第 1 筆少了 operator', 'CC300：找不到 c/none.csv'])

    def test_a_licence_other_than_the_two_stops(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC-BY-4.0, data: a/AA100.csv}
        ''')
        self.put('a/AA100.csv', HEADER + '甲線,0,,24.1,121.1\n')
        signs, errors = self.build()
        self.assertEqual(errors, ['AA100：授權 CC-BY-4.0 不是 CC0-1.0 或 ODbL-1.0'])
        self.assertEqual(signs, [])

    def test_openstreetmap_positions_cannot_be_cc0(self):
        self.routes('''
            - {code: BB200, name: 乙線, color: '#ff9000', operator: 乙協會, license: CC0-1.0, data: b/BB200.csv,
               positions: b/BB200_positions.csv, source: OpenStreetMap}
        ''')
        self.put('b/BB200.csv', '里程,地標名稱\n0,岔路\n')
        self.put('b/BB200_positions.csv', '里程,緯度,經度\n0,23.1,121.1\n')
        signs, errors = self.build()
        self.assertEqual(errors, ['BB200：座標取自 OpenStreetMap，授權只能是 ODbL-1.0'])
        self.assertEqual(signs, [])

    def test_write_puts_each_licence_in_its_own_files(self):
        self.routes('''
            - {code: AA100, name: 甲線, color: '#ffff00', operator: 甲協會, license: CC0-1.0, data: a/AA100.csv}
            - {code: BB200, name: 乙線, color: '#ff9000', operator: 乙協會, license: ODbL-1.0, data: b/BB200.csv,
               positions: b/BB200_positions.csv, source: OpenStreetMap}
        ''')
        self.put('a/AA100.csv', HEADER + '甲線,0,,24.1,121.1\n')
        self.put('b/BB200.csv', '里程,地標名稱\n0,岔路\n1,\n')
        self.put('b/BB200_positions.csv', '里程,緯度,經度\n0,23.1,121.1\n1,23.2,121.2\n')
        signs, errors = self.build()
        self.assertEqual(errors, [])
        out = os.path.join(self.root, 'dist')
        signs_table.write(signs, out)
        for code, routes in (('cc0', ['AA100']), ('odbl', ['BB200', 'BB200'])):
            with open(os.path.join(out, 'signs-%s.csv' % code), encoding='utf-8') as f:
                self.assertEqual([r['路線代碼'] for r in csv.DictReader(f)], routes)
            with open(os.path.join(out, 'signs-%s.geojson' % code), encoding='utf-8') as f:
                g = json.load(f)
            self.assertEqual([x['properties']['route'] for x in g['features']], routes)
        with open(os.path.join(out, 'index.html'), encoding='utf-8') as f:
            index = f.read()
        self.assertIn('CC0 1.0 路線 1 支', index)
        self.assertIn('ODbL 1.0 路線 2 支', index)
        # 地圖連結帶參數，打開地圖時路標圖層是開的。
        self.assertIn('href="https://gpx.oslab.tw/?layers=signs"', index)

    def test_write_gives_csv_rows_and_geojson_points(self):
        self.routes('''
            - {code: '', name: 無代碼山徑, color: '#ffff00', operator: 丁協會, license: CC0-1.0, data: d/x.csv}
        ''')
        self.put('d/x.csv', HEADER + '無代碼山徑,3,山頂,24.123456789,121.5\n')
        signs, errors = self.build()
        self.assertEqual(errors, [])
        out = os.path.join(self.root, 'dist')
        signs_table.write(signs, out)
        with open(os.path.join(out, 'signs-cc0.csv'), encoding='utf-8') as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows, [signs_table.CSV_HEADER,
                                ['', '無代碼山徑', '3', '24.123457', '121.500000', '山頂', '丁協會', '', '丁協會']])
        with open(os.path.join(out, 'signs-cc0.geojson'), encoding='utf-8') as f:
            g = json.load(f)
        self.assertEqual(g['license'], 'CC0-1.0')
        self.assertEqual(g['features'][0]['geometry'], {'type': 'Point', 'coordinates': [121.5, 24.123457]})
        self.assertEqual(g['features'][0]['properties']['route_name'], '無代碼山徑')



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
