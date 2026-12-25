# EasyCAD

在自己電腦上執行的參數化 3D 零件設計工具。幾何核心是 OpenCascade（與 FreeCAD 相同），介面在桌面視窗或瀏覽器中執行，不需連網。

## 使用

| 檔案 | 作用 |
|---|---|
| `start.bat` | 啟動。第一次會自動下載 Python 與所有套件到本資料夾（約 1 GB），之後直接開啟 |
| `pack.bat` | 打包成 Windows 程式並啟動，成品在 `dist\EasyCAD\EasyCAD.exe` |
| `shortcut.bat` | 選用。建立桌面捷徑，並讓 `.ecad` 檔案顯示專屬圖示、雙擊即可開啟；`shortcut.bat -Remove` 可還原 |

- `start.bat --browser`：改用瀏覽器開啟。
- `pack.bat --no-run`：只打包，不啟動。
- 要給別人使用時，請複製整個 `dist\EasyCAD` 資料夾，對方不需安裝 Python 或 Blender。

專案存在 `projects\`，匯出檔在 `exports\`。打包版改存在「文件\EasyCAD」。

## 建模流程

1. **基本體**或**草圖 → 擠出／旋轉／放樣／掃掠**建立實體。
2. 點選邊或面，再按**圓角、倒角、薄殼、鑽孔**。
3. 按住 Ctrl 複選實體，使用**聯集、差集、交集**。
4. 從**零件庫**加入標準件，用**貼附**對齊到平面或圓孔。
5. 右上角**輸出**：3MF、Blender、STEP、STL、glTF、OBJ。

## 讓零件動起來

1. 選取一個頂層實體，在右側**運動**選「旋轉」「公轉＋自轉」或「往復滑動」，設定軸向、軸心與轉速比。
2. 按畫面下方的播放鍵或空白鍵。拖曳滑桿可停在任意角度，關閉播放列會回到原位。

轉速比以主動件轉 1 圈為準，可用算式，例如齒輪對填 `-主動齒數/從動齒數`。這是依設定比例播放，不會計算碰撞或受力。輸出 `.blend` 時會一併寫入動畫。範例 2 已設定完成。

所有數值欄都可輸入算式和左下角的設計變數，例如 `寬度/2 + 5`、`cos(30)*中心距`。按介面右上角的 `?` 看快捷鍵。

## 注意

- 螺絲預設為簡化外觀；要列印真實螺紋，請勾選「真實螺紋」，運算會慢一些。
- 齒輪、鏈輪等以理論齒形產生；標準件尺寸依表列公稱值，用於正式生產前請與供應商圖面核對。
- 匯入的 STL／OBJ／3MF 須為封閉網格，上限 60,000 個三角形。

## 開發

```
easycad\engine.py      特徵運算        easycad\library.py   零件庫（新增零件加一個 @part 函式即可）
easycad\sketch.py      約束求解        easycad\meshio.py    網格與匯出格式
easycad\motion.py      運動設定        easycad\server.py    本機 API
static\js\             前端
```

測試：`.venv\Scripts\python -X utf8 tests\test_core.py`、`tests\check_library.py`、`tests\ui_flow.py`（需安裝 `requirements-dev.txt` 與 Chrome）。
