#!/usr/bin/env python3
"""tools/osm_sync.py 的測試：不跑 osmium，直接給它里程樁清單。"""
import os
import sys
import tempfile
import textwrap
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import osm_sync  # noqa: E402

HEADER = '路線名稱,里程,地標名稱,緯度,經度\n'
ROUTES = '''
    # 甲線
    - code: AA100
      name: 甲線
      color: '#ffff00'
      operator: 甲協會
      license: ODbL-1.0
      data: a/AA100.csv
      positions: a/AA100_positions.csv
      source: OpenStreetMap
      osm:
        network: 甲
      unplaced: [2, 3]
    - code: BB100
      name: 乙線
      color: '#ff0000'
      operator: 乙協會
      license: ODbL-1.0
      data: b/BB100.csv
      positions: b/BB100_positions.csv
      source: OpenStreetMap
      osm:
        network: 乙
      same_as: {0: [AA100, 1]}
'''


def ms(network, no, lat, lng):
    return {'network': network, 'distance': str(no / 10), 'lat': lat, 'lng': lng}


class OsmSyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.put('routes.yaml', ROUTES)
        self.put('a/AA100.csv', HEADER + '甲線,0,,,\n甲線,1,,,\n甲線,2,水源,,\n甲線,3,,,\n')
        self.put('a/AA100_positions.csv', '里程,緯度,經度\n0,24.000000,121.000000\n1,24.001000,121.000000\n')
        self.put('b/BB100.csv', HEADER + '乙線,0,,,\n乙線,1,,,\n')
        self.put('b/BB100_positions.csv', '里程,緯度,經度\n0,24.001000,121.000000\n1,24.100000,121.100000\n')

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, name, text):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(textwrap.dedent(text).lstrip('\n'))

    def read(self, name):
        with open(os.path.join(self.root, name), encoding='utf-8') as f:
            return f.read()

    def test_nothing_changed_writes_nothing(self):
        found = [ms('甲', 0, 24.0, 121.0), ms('甲', 1, 24.001, 121.0), ms('乙', 1, 24.1, 121.1)]
        before = self.read('routes.yaml')
        self.assertEqual(osm_sync.sync(self.root, found), [])
        self.assertEqual(self.read('routes.yaml'), before)

    def test_moves_new_and_gone_signs_are_listed_and_written(self):
        found = [
            ms('甲', 1, 24.002, 121.0),    # 1 moved about 111 m
            ms('甲', 2, 24.003, 121.0),    # 2 now placed: off unplaced
            ms('乙', 1, 24.1001, 121.1),   # moved about 11 m
        ]
        report = osm_sync.sync(self.root, found)
        text = '\n'.join(report)
        self.assertIn('### AA100 甲線', text)
        self.assertIn('- **移動超過 50 公尺**：1（111 公尺）', text)
        self.assertIn('- 新出現：2', text)
        self.assertIn('- 從 unplaced 拿掉：2', text)
        self.assertIn('- **不見了**：0', text)
        self.assertIn('### BB100 乙線', text)
        self.assertIn('- **移動超過 50 公尺**：0（111 公尺）\n- 移動：1（11 公尺）', text)
        self.assertEqual(self.read('a/AA100_positions.csv'),
                         '里程,緯度,經度\n1,24.002000,121.000000\n2,24.003000,121.000000\n')
        # BB100 0 is the same place as AA100 1.
        self.assertEqual(self.read('b/BB100_positions.csv'),
                         '里程,緯度,經度\n0,24.002000,121.000000\n1,24.100100,121.100000\n')
        self.assertIn('  unplaced: [3]\n', self.read('routes.yaml'))
        self.assertIn('# 甲線\n- code: AA100\n', self.read('routes.yaml'))
        # 0 is gone from AA100 and nobody listed it: the table will not build.
        self.assertIn('### 總表檢查', text)
        self.assertIn('- AA100：里程碼 0 沒有座標', text)

    def test_an_emptied_unplaced_line_is_removed(self):
        found = [ms('甲', n, 24.0 + n / 1000, 121.0) for n in range(4)] + [ms('乙', 1, 24.1, 121.1)]
        report = osm_sync.sync(self.root, found)
        self.assertIn('- 從 unplaced 拿掉：2、3', '\n'.join(report))
        self.assertNotIn('unplaced', self.read('routes.yaml'))
        self.assertNotIn('### 總表檢查', '\n'.join(report))

    def test_a_route_that_fails_keeps_its_file(self):
        found = [ms('甲', 0, 24.0, 121.0), ms('甲', 1, 24.001, 121.0), ms('甲', 1, 24.5, 121.5)]
        before = self.read('a/AA100_positions.csv')
        text = '\n'.join(osm_sync.sync(self.root, found))
        self.assertIn('- 沒有更新，挑里程樁時出錯：里程碼 1 有兩個里程樁', text)
        self.assertIn('- 沒有更新，挑里程樁時出錯：OpenStreetMap 上一支符合的里程樁都沒有', text)
        self.assertEqual(self.read('a/AA100_positions.csv'), before)
        self.assertEqual(self.read('b/BB100_positions.csv'),
                         '里程,緯度,經度\n0,24.001000,121.000000\n1,24.100000,121.100000\n')


    def test_same_as_keeps_its_place_when_the_other_route_fails(self):
        # AA100 has 1 twice, so it is not updated; BB100 0 copies AA100 1.
        found = [ms('甲', 0, 24.0, 121.0), ms('甲', 1, 24.001, 121.0), ms('甲', 1, 24.5, 121.5),
                 ms('乙', 1, 24.1001, 121.1)]
        text = '\n'.join(osm_sync.sync(self.root, found))
        self.assertIn('- same_as 保留原座標：0（AA100 沒有更新）', text)
        self.assertNotIn('不見了', text)
        self.assertEqual(self.read('b/BB100_positions.csv'),
                         '里程,緯度,經度\n0,24.001000,121.000000\n1,24.100100,121.100000\n')

    def test_unplaced_on_a_route_without_a_code_keeps_its_comment(self):
        self.put('routes.yaml', '''
            - code: ''
              name: 丙線
              color: '#ffff00'
              operator: 丙協會
              license: ODbL-1.0
              data: c/C.csv
              positions: c/C_positions.csv
              source: OpenStreetMap
              osm: {network: 丙}
              unplaced: [2, 3]  # 待確認
        ''')
        self.put('c/C.csv', HEADER + '丙線,0,,,\n丙線,2,,,\n丙線,3,,,\n')
        self.put('c/C_positions.csv', '里程,緯度,經度\n0,24.000000,121.000000\n')
        text = '\n'.join(osm_sync.sync(self.root, [ms('丙', 0, 24.0, 121.0), ms('丙', 2, 24.002, 121.0)]))
        self.assertIn('### 丙線', text)
        self.assertIn('- 從 unplaced 拿掉：2', text)
        self.assertIn('  unplaced: [3]  # 待確認\n', self.read('routes.yaml'))
        self.assertNotIn('### 總表檢查', text)

    def test_an_edit_that_does_not_read_back_is_not_written(self):
        # YAML keeps the last of two unplaced keys: editing the first changes nothing.
        self.put('routes.yaml', self.read('routes.yaml').replace('  unplaced: [2, 3]\n', '  unplaced: [2, 3]\n  unplaced: [2, 3]\n'))
        before = self.read('routes.yaml')
        found = [ms('甲', n, 24.0 + n / 1000, 121.0) for n in range(3)] + [ms('乙', 1, 24.1, 121.1)]
        self.assertIn('- **unplaced 沒能自動改，請手動拿掉**：2', '\n'.join(osm_sync.sync(self.root, found)))
        self.assertEqual(self.read('routes.yaml'), before)

    def test_same_as_kept_is_listed_even_when_nothing_else_moved(self):
        found = [ms('甲', 0, 24.0, 121.0), ms('甲', 1, 24.001, 121.0), ms('甲', 1, 24.5, 121.5),
                 ms('乙', 1, 24.1, 121.1)]
        self.assertIn('- same_as 保留原座標：0（AA100 沒有更新）', '\n'.join(osm_sync.sync(self.root, found)))

    def test_unplaced_is_rewritten_from_what_yaml_reads(self):
        # YAML reads 010 as 8: the rewrite keeps what the table sees, not the digits.
        self.put('routes.yaml', self.read('routes.yaml').replace('  unplaced: [2, 3]\n', '  unplaced: [2, 010]\n'))
        found = [ms('甲', n, 24.0 + n / 1000, 121.0) for n in range(3)] + [ms('乙', 1, 24.1, 121.1)]
        osm_sync.sync(self.root, found)
        self.assertIn('  unplaced: [8]\n', self.read('routes.yaml'))

    def test_a_manual_unplaced_edit_is_asked_for_again_on_the_next_run(self):
        self.put('routes.yaml', self.read('routes.yaml').replace('  unplaced: [2, 3]\n', '  unplaced:\n    - 2\n    - 3\n'))
        found = [ms('甲', n, 24.0 + n / 1000, 121.0) for n in range(3)] + [ms('乙', 1, 24.1, 121.1)]
        osm_sync.sync(self.root, found)
        # The positions file is up to date now, but 2 still waits in unplaced.
        self.assertIn('- **unplaced 沒能自動改，請手動拿掉**：2', '\n'.join(osm_sync.sync(self.root, found)))

    def test_same_as_follows_a_source_listed_later(self):
        text = self.read('routes.yaml')
        aa, bb = text.split('- code: BB100')
        self.put('routes.yaml', '- code: BB100' + bb + aa)
        found = [ms('甲', 0, 24.0, 121.0), ms('甲', 1, 24.002, 121.0), ms('乙', 1, 24.1, 121.1)]
        osm_sync.sync(self.root, found)
        self.assertEqual(self.read('b/BB100_positions.csv'),
                         '里程,緯度,經度\n0,24.002000,121.000000\n1,24.100000,121.100000\n')

    def test_an_unplaced_list_it_cannot_edit_is_left_to_a_person(self):
        self.put('routes.yaml', self.read('routes.yaml').replace('  unplaced: [2, 3]\n', '  unplaced:\n    - 2\n    - 3\n'))
        before = self.read('routes.yaml')
        found = [ms('甲', n, 24.0 + n / 1000, 121.0) for n in range(3)] + [ms('乙', 1, 24.1, 121.1)]
        text = '\n'.join(osm_sync.sync(self.root, found))
        self.assertIn('- **unplaced 沒能自動改，請手動拿掉**：2', text)
        self.assertNotIn('- 從 unplaced 拿掉：', text)
        self.assertEqual(self.read('routes.yaml'), before)
        self.assertIn('- AA100：里程碼 2 已有座標，從 unplaced 拿掉', text)


if __name__ == '__main__':
    unittest.main()
