# 路標資料的授權

路標資料依路線分成兩種授權，每條路線的授權寫在 `routes.yaml` 的 `license`。總表也照授權分成兩份檔案，一份檔案只有一種授權。

| 授權 | 總表檔案 | 條件 |
|---|---|---|
| [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/deed.zh-hant) | `signs-cc0.csv`、`signs-cc0.geojson` | 放棄所有權利，怎麼用都可以，不必標出處 |
| [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)，每筆內容依 [DbCL 1.0](https://opendatacommons.org/licenses/dbcl/1-0/) | `signs-odbl.csv`、`signs-odbl.geojson` | 使用時標明出處；改過或混進其他資料後再公開，要以 ODbL 提供 |

一條路線的牌面 CSV、座標檔與它在總表裡的資料，都依那條路線的授權。

**座標取自 OpenStreetMap 的路線只能是 ODbL**：`routes.yaml` 裡寫 `source: OpenStreetMap` 的路線，座標 © OpenStreetMap contributors，依 ODbL 使用，不能改成 CC0。施作單位找回原始航跡、換成自己的座標後，可以改成 CC0。

ODbL 那份標出處的寫法，例如「系統化路標總表，trail-sign-generator 貢獻者；部分座標 © OpenStreetMap contributors」。

`routes.yaml` 沒有列出的路線不在總表裡，也不依本文件授權。程式、SVG 樣版與文件的授權另訂。
