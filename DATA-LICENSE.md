# 路標資料的授權

本 repo 的路標資料以 [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/)（ODbL）釋出，資料庫裡每一筆內容以 [Database Contents License 1.0](https://opendatacommons.org/licenses/dbcl/1-0/)（DbCL）釋出，跟 OpenStreetMap 同一套。

路標資料指：

- `routes.yaml`
- 各步道目錄裡的牌面 CSV 與座標檔
- `tools/signs_table.py` 產生的總表：`signs.csv`、`signs.geojson`

使用時標明出處，例如「系統化路標總表，trail-sign-generator 貢獻者」。改過或混進其他資料後再公開，要以 ODbL 提供。

`routes.yaml` 裡 `source: OpenStreetMap` 的路線，座標取自 OpenStreetMap，© OpenStreetMap contributors，依 ODbL 使用。

程式、SVG 樣版與文件的授權另訂，不在本文件範圍。
