# P3C 輸出與混色

對應 `easycad\bambu.py` 與 `easycad\colormix.py`。格式依 Bambu Studio 02.09.02.65 存出的專案檔整理。

## 耗材順序

| 槽 | 耗材 | 顏色 | 用途 |
|---|---|---|---|
| 1 | Bambu PLA Palette 青 | `#0090DA` | 混色 |
| 2 | Bambu PLA Palette 洋紅 | `#E24585` | 混色 |
| 3 | Bambu PLA Palette 黃 | `#FCE300` | 混色 |
| 4 | Bambu PLA Palette 黑 | `#000000` | 混色 |
| 5 | Bambu PLA Palette 白 | `#FFFFFF` | 混色 |
| 6 | Bambu PLA Basic 膚色 | 預設 `#FFA6A6`，可改 | 單獨使用 |
| 7 | Bambu PETG Basic 白 | `#FFFFFF` | 支撐面 |
| 8 起 | 混色耗材 | 由配方決定 | 不需裝料，最多 16 種 |

P3C 有 7 個噴嘴，正好一卷一個。

## 固定設定

| 欄位 | 值 | 說明 |
|---|---|---|
| `printer_settings_id` | `Bambu Lab P3C 0.2 nozzle` | 可改 0.4 |
| `print_settings_id` | 0.2：`0.10mm Standard @BBL P3C 0.2 nozzle`；0.4：`0.20mm Standard @BBL P3C` | |
| `enable_support` | 1 | 可在輸出視窗關閉 |
| `support_interface_filament` | 7 | |
| `support_top_z_distance`、`support_interface_spacing` | 0 | PLA 與 PETG 黏不牢，不留縫底面較平整也好拆 |
| `support_interface_pattern` | `rectilinear_interlaced` | |
| `independent_support_layer_height` | 0 | |
| `prime_volume_mode` | `Saving` | 介面上的「省料模式」 |
| `enable_prime_tower` | 1 | 右後角 |

**必須把改過的製程欄位列在 `different_settings_to_system[0]`**（以 `;` 分隔）。Bambu Studio 視窗開檔時，沒列出的欄位會換回系統預設，支撐就變成關閉。命令列切片不走這段，所以切片成功不代表視窗裡是對的。這個陣列與 `inherits_group` 的長度都是耗材數＋2，順序為製程、各耗材、機器。

機器、製程與耗材的其他參數，在輸出時讀取本機 Bambu Studio 的設定檔：依序找 `%APPDATA%\BambuStudio\system\BBL` 與安裝資料夾的 `resources\profiles\BBL`，展開 `inherits` 與 `include` 後合併。找不到 P3C 設定時，輸出視窗改用標準 3MF 並提示。

## 3MF 結構

```
[Content_Types].xml、_rels\.rels
3D\3dmodel.model                 組合物件與擺放位置
3D\_rels\3dmodel.model.rels
3D\Objects\object_N.model        第 N 盤的網格
Metadata\project_settings.config 列印設定（JSON）
Metadata\model_settings.config   部件名稱、耗材編號、各盤內容
Metadata\slice_info.config
```

- 每盤是一個物件，零件是其中的部件；部件的 `extruder` 是耗材編號。
- 網格以自身中心為原點，位置放在 component 的 transform。
- 多盤都在同一檔。第 k 盤的偏移：欄 × 307.2、列 × -307.2 mm，欄數為 `ceil(sqrt(盤數))`。
- 每個耗材欄位的陣列長度＝每卷值的數目 × 耗材總數，缺一個就會錯位。
- 混色槽寫 `filament_is_mixed`、`filament_mixed_components`（例 `2,3`）、`filament_mixed_sublayer_ratios`（例 `0.5700,0.4300`）。

## 混色配方

演算法移植自作者的 Chibi3D，針對 PLA Palette（CMYKW 線組）校準；不可換成 PLA Basic 的 CMY 配方。

1. 目標色與單卷顏色的 ΔE2000 小於 3，直接用單卷。接近黑的中性色直接用黑。
2. 搜尋所有兩色與三色組合，1% 一階。黑色最多 20%；三色時每色至少 20%。
3. 分數＝ΔE2000＋每多一色 0.9，取最低。
4. 單卷與最佳混色相差不到 0.5 時，用單卷。
5. 最佳配方有一色低於 10% 時，用主色單卷。混色是逐層交替，2% 等於每 50 層一條線。這條是 EasyCAD 加的規則。
6. 膚色只單獨使用，不參與混色。

顏色預測：每色有校準過的「有效顏色」與強度，兩兩送進 4 次多項式模型（filament-mixer，MIT）；兩色另以 Bambu Studio 實測值修正，比例之間內插。校準數據都在 `colormix.py`。

## 驗證方式

- `tests\test_core.py bambu colormix`：模擬 Studio 開檔的還原規則，並比對 Chibi3D 的配方。
- 以 Bambu Studio 命令列實際切片：

  ```
  bambu-studio.exe --slice 0 --export-3mf out.3mf --outputdir 資料夾 檔案.3mf
  ```

  看 `result.json` 的 `return_code` 為 0，且第 7 卷有用量。
- 最後仍要在 Bambu Studio 視窗開啟，確認支撐已勾選。

## 限制

- 接近滿床的大件放不下換料塔。介面會提示；多色時需換色或分割。
- 所有零件都以 PLA 列印；模型的材質欄只影響外觀與重量。
- 混色每層都要換料，時間與換料塔用量明顯增加。
