# 新增或更正路線

這個 repo 收錄各協會施作的系統化編碼路標。合併到 master 後，由維護者把全部路線的總表同步到 <https://gpx.oslab.tw/trail-signs/>。CI 只檢查資料、不會自動發佈。

## 送資料之前

- **位置要先標在 OpenStreetMap**：總表的路標位置只認 OpenStreetMap 上的里程樁，牌面 CSV 的座標是規劃位置，不用。施作後在 OpenStreetMap 上每支路標掛的地方加一個里程樁（`highway=milestone`），寫上里程（`distance`，公里；或 `name`，例如 `28.4K`），再加能挑出這條路線的標籤，例如 `network`、`source`。這一步由施作單位自己完成；不會編輯 OpenStreetMap 的話，魯地圖社群的圖客通常願意幫忙。
- **授權**：全部路線依 ODbL 釋出，見 [DATA-LICENSE.md](DATA-LICENSE.md)。ODbL 要求標出處、改過再公開要用同樣授權。送出資料代表你同意以 ODbL 釋出。
- **有權釋出**：受林業及自然保育署、國家公園等機關委託施作的路線，資料可能依合約屬於委託機關。請先確認你的單位可以釋出。
- **只收已經掛上去的路標**：還沒施作的路線先不要放。

## 一條路線要放什麼

1. **牌面 CSV**：放在步道目錄下，命名與欄位見 [README](README.md) 的「使用方式」。總表會讀：
   - `里程`：里程碼，整數。為了排滿版面多印的備品列可以重複，總表只算一支。
   - `地標名稱`：選填。
2. **座標檔**：欄位是 `里程`、`緯度`、`經度`，從 OpenStreetMap 的里程樁產生：`osm` 寫挑出這條路線里程樁的標籤，用 `tools/osm_positions.py` 產生座標檔。之後每週會自動照 `osm` 重產，有變化就開 PR。OpenStreetMap 上還沒有的里程碼列在 `unplaced`。
3. **`routes.yaml` 加一筆**：路線代碼、名稱、所在區域、底色、施作單位、牌面 CSV 與座標檔的路徑、`osm`，各欄說明在檔案開頭。施作日期知道就寫。

送出前在本機跑：

```sh
make signs
```

下列情形總表不會產生，會列出原因：

- 路線代碼跟別條路線重複；沒有代碼的路線，名稱重複
- 少了座標檔或 `osm`；還寫著已經不用的 `license` 或 `source`
- 座標檔裡同一個里程碼出現兩次
- 牌面上的里程碼沒有座標。確定還沒有座標的路標，列在這條路線的 `unplaced`；有現場依據（照片或到過現場的人回報）確認印了但沒有掛的，列在 `not_installed`，聽說的不算
- 座標檔裡有牌面上沒有的里程碼。確定牌面上沒有、只是 OpenStreetMap 上有的，列在這條路線的 `not_on_sign`

## 怎麼送

- **會用 GitHub**：fork 後送 pull request。
- **不會用 GitHub**：開一個 [issue](https://github.com/outdoorsafetylab/trail-sign-generator/issues/new)，附上牌面 CSV、施作單位、施作日期，並說明里程樁在 OpenStreetMap 上怎麼認（標籤），由維護者代為加入。

## 更正

發現號碼或地標有誤，送 pull request 改牌面 CSV，或開 issue 說明哪條路線、哪個里程碼、哪裡錯。位置有誤，到 OpenStreetMap 修正那支里程樁；每週的排程會重產座標檔、開 PR，合併後總表就更新。急的話可以自己跑 `python3 tools/osm_sync.py TAIWAN_OSM_PBF`。
