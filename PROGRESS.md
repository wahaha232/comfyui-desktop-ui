# PROGRESS — ComfyUI 桌面 UI

> Kilo 每次開工**先 `git pull`**，再只讀這份檔案和該階段的提示詞，從「下一步」接著做。
> 每完成一個小項目就更新；平日 08:50、13:50 前（尖峰前 10 分鐘）寫好再停。
> 規格：docs/開發規格_v1.md（只在需要查規則時才讀對應章節，不要整份重讀）

## 目前狀態

- 目前階段：批次 v3 完成（S10-1～S10-5），總報告 `docs/reports/批次執行報告_v3_20261125.md`
- 最後更新：2026-11-26
- 最後一次 commit：S10 批次 v3 完成（本 commit）

## 批次執行 v3（開始 2026-11-25 22:38）

| 步驟 | 狀態 |
|---|---|
| S10-1 全模型批次過濾 | ✅ 2026-11-26 00:01 |
| S10-2 ComfyClient 任務隔離 | ✅ 2026-11-26 18:30 |
| S10-3 背景工作與關閉流程 | ✅ 2026-11-26 20:10 |
| S10-4 ComfyProcess 程序管理 | ✅ 2026-11-26 21:10 |
| S10-5 已確認的小問題 | ✅ 2026-11-26 20:55 |

- 下一個：無（批次 v3 完成；總報告 `docs\reports\批次執行報告_v3_20261125.md`）
- S10-2 完成（18:00～18:30）：`s10_2_test.py` 23/23、`s10_2_integration.py` 13/13（文生圖＋圖生圖同時、生成中反推、排隊中斷只刪自己、送出瞬間取消）、ComfyUI 換臉引擎實測成功；回歸 s9_3 11/11、s9_4 12/12、s2_e2e、s21 23/23 全 PASS。
- S10-3 完成（18:30～20:10）：MainWindow 非阻塞關閉流程（列出工作、可取消者送取消、QTimer 輪詢、15 秒後詢問繼續等待/取消關閉）、`running_jobs()`（生成/放大/全模型清單/反推/批次反推/歷史掃描/換臉）、TaggerTab 與放大工作納入、BatchTaggerDialog 與 XYDialog 關閉確認＋停止後才關、HistoryTab 掃描等待；`s10_3_test.py` 18/18；7 種實機關閉情境（生成×2、反推、批次反推、放大、XY、歷史）皆關閉成功、無殘留執行緒、stderr 無 QThread destroyed。
- S10-4 完成（20:10～21:10）：`ComfyProcess` 只認「main.py 在設定的 comfy_root 下且 Port 相符」的程序、正常終止→等待→必要時 `/T /F`、結束後確認、啟動鎖＋忙碌停用按鈕、失敗關閉 log；`s10_4_test.py` 16/16、`s10_4_real.py` 14/14（8188 關閉/重啟、18188 隔離、連點只一份、latent2rgb）、`s2_offline_test.py` PASS（等待加長到 240 秒）。
- S10-5 完成（20:10～20:55）：局部重繪 1000×750→1000×744＋輸入圖/遮罩同步縮放（實測遮罩區變化 218 vs 未遮罩 14.7）、Shift 擦除只影響單次筆劃（移動事件也套用）、歷史 faceswap_comfy＋跨午夜自動推進、只有錯誤訊息跳視窗（換臉維持原判斷）、輸出資料夾立即同步＋儲存失敗提示、佇列面板顯示才輪詢、翻譯 zh-TW、預設比例 2:3、刪除 tab_placeholder 與 core/config；`s10_5_test.py` 29/29、`s10_5_real.py` 6/6。
- S10-2 進度（2026-11-26 08:12～08:55）：沿用上次未提交的 7 檔修改並修正——移除危險的「只有一個任務就取消它」fallback、移除 TypeError 相容分支、預覽 metadata 解析失敗改為略過、WebSocket 關閉錯誤改記錄；`s10_2_test.py` 23/23 PASS；`s21_test.py` 的 queue_prompt monkeypatch 簽名已配合新 API 調整。程式已 commit（d2e464a）。
- S10-2 回歸（08:55 前）：s2_main、s2_theme、s2_state、s5_2 11/11、s7_1 14/14、s7_2 23/23、s8 18/18、s9_1 10/10、s9_2 15/15、s4 10/10、s5_1 16/16、s5_3 14/14、s5_4 14/14、s5_5 12/12 全 PASS。
- 2026-11-26 13:55 使用者指示：18:00 一次全部完成（S10-2 剩餘＋S10-3～S10-5＋build_exe＋Telegram 檢查＋總報告＋TG 推播），不中途等審查。
- 2026-11-25 08:55 觸發：已過 08:50（尖峰前 10 分鐘）不開始新項目，未開工；等 12:00 離峰再執行。
- 全部完成時（或 ⛔ 結束時）：用 `.venv\Scripts\python.exe tools\tg_notify.py "<訊息>"` 推播 Telegram 通知（token 讀 `G:\ComfyUI\telegram_bot\config.json`，chat_id 預設讀 `state.json` 最後互動者；`--check` 只驗證不發送）。

## 批次執行 v2（開始 2026-11-24 18:00）

| 步驟 | 狀態 |
|---|---|
| S8 畫質修正 | ✅ 2026-11-24 18:45 |
| S9-1 系統匣通知 | ✅ 2026-11-24 18:55 |
| S9-2 提示詞輔助 | ✅ 2026-11-24 19:25 |
| S9-3 XY 比較 | ✅ 2026-11-24 19:45 |
| S9-4 批次反推 | ✅ 2026-11-24 20:45 |

- 實機驗收：✅ 2026-11-25 使用者確認 7 個 👀 項目 OK（S8 三組比對、S9-1 系統匣、S9-2 標籤/歷史、S9-3 XY、S9-4 批次）

## 下一步（只寫 1～3 項，越具體越好）

1. 使用者實機確認批次 v3 的 6 個 👀 項目（關閉流程、對話框關閉、系統匣、ComfyUI 啟停連點、Telegram Bot 實送、翻譯 zh-TW），見 `docs/reports/批次執行報告_v3_20261125.md`
2. （下次用 Kilo 時順便）更新 `s3_ui_test` 3 項過時測試素材/假設

## S10-1 全模型批次過濾（2026-11-26 00:01）

- `_all_checkpoints()` 改呼叫 `client.list_models("checkpoints", adult_mode)`（若 Fake client 無 `list_models` 則套用相同 `exclude_models`／`adult_models` 過濾），並在 `generate_styles()` 中以 `FunctionWorker` 背景執行緒取得，期間不阻塞 UI 主執行緒、支援中斷。
- 抽出共用模型參數計算 `_sampling_for_model()` 與 `_apply_model_params()`，並讓 `_profile()`、`_is_xl()`、`_ratio_size()`、`_quality_presets()` 支援傳入指定模型名稱；全模型批次 `_style_jobs()` 與單張切換模型共用同一套 `sdxl_models`、`model_profiles`（步數、CFG、取樣器、排程器、`clip_skip`）與 `lora_fits` 判斷。記錄使用者非 profile 基準取樣參數 `_user_sampling`，避免切過 Hyper 模型後污染後續無 profile 模型的步數與取樣器。
- 驗收：`G:\ComfyUI\_temp\s10_1_test.py` 11/11 PASS（成人模式開/關模型過濾、各模型 job 參數與單張選該模型完全一致、Fake 延遲 3 秒期間 UI 可持續回應操作）。
- 回歸：s2_main、s2_theme、s2_state、s2_e2e、s4 10/10、s5_1 16/16、s5_2 11/11、s5_3 14/14、s5_4 14/14、s5_5 12/12、s21 23/23、s7_1 14/14、s7_2 23/23、s8 18/18、s9_1 10/10、s9_2 15/15、s9_3 11/11、s9_4 12/12 全 PASS。

## S7.1 外觀微調

| 項目 | 狀態 |
|---|---|
| 卡片標題輕量化 | ✅ 2026-11-24 13:35 |
| 用詞統一（生成／中斷） | ✅ |
| 模型名稱去副檔名＋中間省略＋tooltip | ✅ |
| 動作列無結果隱藏 | ✅ |
| 歷史詳情欄位列表＋原始資料切換 | ✅ |
| 圖生圖拖放框高度 | ✅ |

## S7 UI 重新設計

| 子步驟 | 狀態 |
|---|---|
| S7-1 外框與導覽 | ✅ 2026-11-24 08:45（＋12:05 補充 6 項） |
| S7-2 文生圖／圖生圖重新排版 | ✅ 2026-11-24 12:35 |
| S7-3 其他頁面套新風格 | ✅ 2026-11-24 12:40 |

- 套件決定：PySide6-Fluent-Widgets 1.11.3 dry-run 不會改 PySide6 6.12.0，實際安裝後以 offscreen 實測，既有 plain QWidget 頁面（含不可修改的換臉頁）在 Fluent 深色主題下仍是淺色、元件破版；依提示詞改用備案：56px QToolButton 導覽＋QStackedWidget＋qt-material dark＋QtAwesome。Fluent 與其依賴（PySideSix-Frameless-Window 0.8.2、darkdetect、pywin32）已卸載，未留在 .venv。
- S7.1 外觀微調（2026-11-24 13:35）：卡片標題改透明底＋粗體＋左箭頭（移除灰底與右側綠條，設定頁 5 組同步）；主按鈕「生成」、停止「中斷」，空狀態「輸入提示詞後按生成」；模型下拉用 `ElidedComboBox` 顯示去副檔名（送出仍用完整檔名）並以 Qt.ElideMiddle 省略、tooltip 完整名稱，參數欄上限 260px；預覽下方動作列無結果時隱藏、有結果才顯示（送到換臉規則不變）；歷史詳情改欄位列表（提示詞/反向/模型/尺寸/步數/CFG/種子/重繪幅度/LoRA/來源圖/建立時間/工作流程/成人），加「顯示原始資料」切換 JSON；圖生圖拖放框改 compact（未選圖 110px、最高 170px，已含尺寸文字）。
- S7.1 驗收：`G:\ComfyUI\_temp\s7_1_test.py` 15/15 PASS；s7_2 23/23、s2_main/theme/state/e2e、s4 10/10、s5_1 16/16、s5_2 11/11、s5_3 14/14、s5_4 14/14、s5_5 12/12、s21 23/23 全 PASS（s5_1 只在讀 JSON 前按「顯示原始資料」，查找方式調整）。截圖 8 張已重拍。重建 `build_exe.ps1` 成功，EXE offscreen 啟動正常、`_MEI*` 維持 16。
- S7-1：新增 `ui\shell.py`（NavRail 56px、HeaderBar、PageContainer）；`ui\main_window.py` 改為左側導覽＋分頁頁首（連線狀態／VRAM／成人模式／啟動按鈕）、佇列徽章、最小視窗 1024×700；保留 `win.tabs`（QStackedWidget）與 `conn_label`、`vram_label`、`adult_button`、`power_button` 別名，既有 Signal 行為不變。
- S7-1 驗收：7 頁導覽切換正常、佇列徽章 5/0 正確、成人模式同步 7 個頁首且橘色樣式、深/淺色切換正常（30728/30716 字元）。
- 回歸：s2_main PASS（測試預期字串改「ComfyUI 已連線」）、s2_theme PASS、s5_2 11/11、s5_3 14/14、s2_e2e PASS、s4 10/10、s5_1 16/16、s5_4 14/14、s5_5 12/12 PASS；s2_e2e/s4/s5_1 的 `tabs` 查找已改成 `win._containers[...]`／`win._select_tab()`。s21 尚未重跑。
- 截圖：`docs\screenshots\S7\`（文生圖、圖生圖、反推、換臉-圖片、換臉-影片、歷史、設定）；截圖用 `WA_DontShowOnScreen`（offscreen 平台中文會變方塊）。
- 順手修正：`build_exe.ps1` 已存成 UTF-8 with BOM（內容不變）。
- 停止點（2026-11-24 08:50，尖峰前）：S7-1 已 commit／push（914b454）；S7-2 尚未開始，工作區乾淨、無半改檔案；`.batch.lock` 已刪除。下個離峰時段觸發同一句即可從 S7-2 第 1 項接續。
- S7-1 補充（公司端截圖審查 6 項，2026-11-24 12:05）：①`tabs.currentChanged` → `nav.set_current`（`_page_changed` 反查 `_page_keys`），移除手動呼叫；②NavRail 移除頂端留白、加 mdi6.palette logo、頁面按鈕貼齊頂端；③qt-material 的 `text-transform: uppercase` 以附加 QSS 覆寫成 none（QPushButton/QToolButton/QCheckBox/QLabel）；④`ui\theme.py` 統一字型 Microsoft JhengHei UI（找不到退回 JhengHei）＋`*` 覆寫 font-family；⑤按鈕扁平化（無外框、hover 淡底），主按鈕以 `primary=true` 實心強調色（產生／反推／開始換臉／開始），頁首成人模式與啟動按鈕高 28px 扁平、成人模式開啟才橘色；⑥全域進度列待機時隱藏軌道（`ProgressBar.reset`／初始隱藏，`start`／`update_progress` 顯示）。
- 補充驗收：導覽 7 頁由 nav 點擊切換且亮點正確、字型一致（無襯線）、按鈕大小寫照原文、待機無灰色長條；s2_main PASS、s2_theme PASS；截圖已用 nav 點擊重拍。
- S7-2（2026-11-24 12:35）：`ui\generate_tab.py` 重新排版——上方提示詞列（正向可拉高、反向收合成「反向：<前 40 字> ▼」、右側大「產生」＋「中止」）、左側 220～244px 可捲動參數欄（基本／進階卡片、進階預設收合且狀態存 `ui.<tab>.advanced_open`）、右側大預覽（深色圓角、右上開資料夾／原尺寸／更多）、結果縮圖（右鍵同選單）、圖生圖「結果／對照」切換。
- S7-2 基本卡片：模型下拉＋重新整理、尺寸比例 2:3／3:2／1:1／自訂（圖生圖多「沿用原圖」且預設），SD1.5 512×768／768×512／512×512、SDXL 832×1216／1216×832／1024×1024（新 config 鍵 `sdxl_models`，預設 `["ponyDiffusion*","bigASP*"]`，fnmatch；另保留檔名含 xl/pony 判斷）、品質 快速(12,6)／標準(25,7)／精細(40,7)，手動改步數或 CFG 顯示「自訂」、種子＋隨機＋沿用上一張＋張數；圖生圖輸入圖／重繪幅度／局部重繪在基本卡片上方。
- S7-2 進階卡片：取樣器、排程器、步數、CFG、LoRA、全模型批次、生成後自動放大、預設組。
- S7-2 相容：舊 config 的 `size`（512×768／768×512／832×1216／沿用原圖）自動對應新比例並保留原 width/height；`_size_group` 舊方法移除，測試只改尺寸按鈕文字（512×768→2:3、768×512→3:2）與容器查找， 功能未改。
- S7-2 驗收：`G:\ComfyUI\_temp\s7_2_test.py` 23/23 PASS（SD1.5/SDXL 三比例、品質三段與自訂、反向收合/40 字、進階記憶、舊 config 還原、對照切換、更多選單、浮動按鈕）；回歸 s2_main、s2_theme、s2_state、s2_e2e、s4 10/10、s5_1 16/16、s5_2 11/11、s5_3 14/14、s5_4 14/14、s5_5 12/12 全 PASS。截圖已重拍（7 頁，深色、nav 點擊）。
- S7-3（2026-11-24 12:40）：反推改左（輸入圖＋參數卡片）右（結果卡片＋複製／送到文生圖／送到圖生圖）＋主「反推」按鈕；歷史篩選改一列分段（全部/文生圖/圖生圖/換臉/其他，隱藏相容 `kind_combo` 供測試）、縮圖牆圓角與選取外框、右側「詳情」卡片（大圖＋參數＋動作）；設定改 5 張卡片（連線／路徑／外觀／翻譯／模型清單，模型清單唯讀顯示 adult/exclude patterns）；佇列改卡片列表（狀態、本程式/其他、提示詞、刪除；非本程式或執行中停用，Bot 任務不能刪）。
- S7-3 驗收：s4 10/10、s5_1 16/16、s5_2 11/11（佇列卡片改讀 `panel.card_buttons`）、s2_theme、s2_main、s7_2 23/23 全 PASS。截圖：`docs\screenshots\S7\`（含以樣本圖重拍的歷史頁與佇列面板 `佇列.png`）。
- S7 收尾（12:45）：`build_exe.ps1` 建置成功（`dist\ComfyUI_DesktopUI`）；offscreen 啟動 EXE 後程序存活、`%LOCALAPPDATA%\Temp` 的 `_MEI*` 維持 16（未新增解壓）；s21 中斷隔離 23/23 PASS。S7-1～S7-3 全部完成。


## S9-4 批次反推（2026-11-24 20:45）

- 反推頁新增「批次資料夾…」：選資料夾、顯示張數、可含子資料夾；沿用目前模型/門檻/角色門檻/排除標籤；固定前綴可留空。
- 每張輸出同名 `.txt`（UTF-8，一行標籤）；已有 `.txt` 可略過/覆蓋/另存 `_tags.txt`（預設略過）；只處理 png/jpg/jpeg/webp。
- 進度 `第 n / N 張、剩餘約 X 秒`、可中斷；完成顯示成功/略過/失敗，失敗清單可複製；中斷後再跑會略過已完成。
- 驗收：`s9_4_test.py` 12/12（22 張含子資料夾與壞檔、略過/覆蓋/另存、前綴、失敗清單、中斷接續）。
- 截圖：`docs\screenshots\S9\反推.png`、`批次反推.png`。
- 回歸：s2_main/theme/state/e2e、s4 10/10、s5_1 16/16、s5_2 11/11、s5_3 14/14、s5_4 14/14、s5_5 12/12、s21 23/23、s7_1 14/14、s7_2 23/23、s8 18/18、s9_1 10/10、s9_2 15/15、s9_3 11/11、s9_4 12/12。`s2_offline_test.py` 失敗（測試自行重啟第二個 ComfyUI 時 `started=False`，與本次功能無關）；已把 ComfyUI 重啟回 `--preview-method latent2rgb`。

## S9-3 XY 參數比較（2026-11-24 19:45）

- 新增 `ui\xy_dialog.py`：X/Y 軸（步數、CFG、取樣器、排程器、模型、LoRA 權重；Y 可「無」），數值支援 `20-40:10`、模型/取樣器/排程器用可勾選清單；顯示張數、預估分鐘與固定種子，>25 張再確認。
- 依序用 `GenerateWorker` 送 ComfyUI 佇列（走既有佇列），可中斷；單張照常存檔，sidecar 加頂層 `"xy": {x, y, x_axis, y_axis}`。
- 完成後用 Pillow 拼圖（X 標題在上、Y 標題在左、每格縮圖、未完成格灰底），存 `output\xy\xy_<時間>.png`，對話框顯示並可開資料夾。
- 驗收：`s9_3_test.py` 11/11（範圍語法、3×3 拼圖、sidecar、中斷保留已完成、模型軸跨 2 個 SD1.5 模型）；s9_1/s9_2/s8/s7_2/s2_main/s2_e2e PASS。截圖：`docs\screenshots\S9\XY比較.png`。
- 環境：`.venv` 新增 Pillow 13.0.0（S9-3 指定用 Pillow 拼圖）。

## S9-2 提示詞歷史與常用標籤（2026-11-24 19:25）

- 提示詞歷史：生成成功後把正向提示詞寫入 `config.local.json` 的 `prompt_history`（去重、新的在前、最多 200）；輸入框右側歷史圖示開可搜尋清單，點選覆蓋、Shift＋點選附加。
- 常用標籤：`favorite_tags` 分組（預設畫質/光線/構圖），提示詞下方一排可收合晶片，點擊附加且不重複、右鍵移除；成人模式關閉時隱藏含 nsfw/nude 等字樣的標籤。管理入口在提示詞列「管理」；2026-11-24 22:55 依授權補上設定頁「常用標籤」卡片（可直接新增/刪除分組與標籤，變更即時同步生成頁晶片）。
- 權重快捷鍵：正向框選取文字 Ctrl+↑／Ctrl+↓ → `(文字:1.1)`，每次 0.1 增減（0.1～2.0）。
- 驗收：`s9_2_test.py` 15/15（預設標籤、附加不重複、成人過濾、權重、歷史去重/生成寫入/搜尋/覆蓋/附加、重開保留）；s9_1、s8、s7_2、s2_main、s2_e2e PASS。截圖：`docs\screenshots\S9\文生圖.png`、`圖生圖.png`。

## S9-1 系統匣與完成通知（2026-11-24 18:55）

- `QSystemTrayIcon`（程式圖示）右鍵選單：顯示主視窗、啟動/關閉 ComfyUI、結束程式；雙擊圖示顯示。
- 設定「視窗與通知」卡片：關閉視窗時縮到系統匣（`minimize_to_tray` 預設 false）、完成通知（`notify_on_done` 預設 true）。關閉視窗縮到系統匣；「結束程式」走原 closeEvent 確認與存檔。
- 完成通知（主視窗不在前景才跳）：文生圖/圖生圖完成顯示張數、失敗顯示第一行；反推完成/失敗；放大完成/失敗。點通知帶回主視窗並選到該頁與最後一張結果。視窗隱藏時不再彈錯誤對話框（改由系統匣通知）。
- 頁首新增 RAM（`/system_stats` 的 `system.ram_total/ram_free`，顯示已用/總量）。
- 驗收：`s9_1_test.py` 10/10（RAM、完成/失敗/反推/放大通知、可關閉通知、點通知回結果、設定儲存、縮到系統匣、結束程式），s2_main/theme/state/e2e、s4、s5_1～s5_5、s21、s7_1/7_2、s8 全 PASS（s5_4 第一次 13/14，重跑 14/14）。截圖：`docs\screenshots\S9\文生圖.png`、`設定.png`。



## S8 畫質修正（2026-11-24 18:45）

- 第 0 步診斷：輸出檔本身清楚（512×768、565～618 KB；euler/normal、25 步、反向空字串）；程式內大預覽在 175% 縮放時模糊（縮到邏輯像素再被 Qt 放大）→ 屬於「只有畫面模糊」。圖生圖橫圖（768×512）選 2:3 後被拉伸。
- A 高 DPI：`ImagePreview`、縮圖列、歷史縮圖、拖放框縮圖都改為 size×DPR 并以 `setDevicePixelRatio` 顯示；不放大超過原檔 100%；歷史縮圖檔尺寸隨 DPR（快取檔名含 px）；`app.py` 設 `PassThrough`。原尺寸檢視以 1:1 裝置像素顯示。
- B 反向：新增 `default_negative`；UI 收合顯示「反向：預設」，展開可改；「清空」才送空字串。側車檔 negative 為預設字串（未填時）。成人 suffix 規則未改。
- C 預設：新安裝（config.local 沒有 tabs）用 dpmpp_2m＋karras；品質「快速」改 15 步、CFG 6。使用者既有存檔不動。
- D 圖生圖：`img2img.json`、`inpaint.json` 的 ImageScale crop 改 `center`；選到與原圖不同比例時尺寸提示「（會裁切成 X）」；沿用原圖不變。
- E 模型 profile：`config.json` 新增 `model_profiles`（*Hyper*／ponyDiffusion*／MeinaV11*），切換模型套用步數/CFG/取樣器與「已套用此模型建議設定」提示；品質三段以 profile 為標準；family 優先於 sdxl_models；clip_skip 由 `WorkflowRunner` 插入 CLIPSetLastLayer（-2），LoRA 鏈接在其後。
- F 解析度：SD1.5 單邊 >1024、SDXL 單邊 <768 時狀態列警告，不阻擋。
- 驗收：`s8_test.py` 18/18；s7_1 14/14、s7_2 23/23、s2_main/theme/state/e2e、s4 10/10、s5_1 16/16、s5_2 11/11、s5_3 14/14、s5_4 14/14、s5_5 12/12、s21 23/23 全 PASS（s7_2 品質快速期望改 15/6）。
- 改前/改後（不 commit）：`output\_quality_check\before_t2i_majicmix.png` ↔ `after_t2i_majicmix.png`（反向＋取樣器後貓臉/耳朵/尾巴更完整）、`before_i2i_stretch.png` ↔ `after_i2i_crop.png`（裁切置中、不拉伸）、`before_preview_175.png` ↔ `after_preview_175.png`（預覽 1:1 裝置像素）。Hyper 6 步/CFG2 輸出 `after_t2i_hyper.png`；Meina clip_skip=2 輸出 `after_t2i_meina.png`。



## 2026-11-24 08:25 S6 審查修正（第 2～6 項）

- 第 2、3 項 EXE 打包：新增 `build_exe.ps1`（PyInstaller 6.22.3 onedir 資料夾版，參數全在腳本、不依賴被忽略的 .spec）；TEMP/TMP/PIP_CACHE_DIR/HF_HOME/PYINSTALLER_CONFIG_DIR 都指到 G:。`.gitignore` 維持忽略 `build/`、`dist/`、`*.spec`。產出 `dist\ComfyUI_DesktopUI\ComfyUI_DesktopUI.exe`（資料夾約 158 MB）。
- 驗證（第 2、3 項）：建置成功；offscreen 啟動 EXE 後 `%LOCALAPPDATA%\Temp` 的 `_MEI*` 數量維持 16（沒有新增解壓資料夾）；在 EXE 旁放 `config.local.json` 指向 `127.0.0.1:18188`，EXE 實際連上該埠，確認讀取 EXE 旁邊的 `config.local.json`（`logs`、`output` 同樣由 user_dir／G: 決定）。
- 第 4 項 自動翻譯：`config.json` 的 `auto_translate` 改 `false`；設定分頁開關旁加「開啟後，含中文的提示詞會送到外部翻譯服務（MyMemory / Google）再生成」；成功時狀態列顯示「已翻譯：<前 40 字>」；翻譯失敗改用原文繼續生成，狀態列顯示「翻譯服務暫時無法使用，已改用原文生成。」（不中斷）。`ui\workers.py` 預設值同步改 false。
- 第 5 項 啟動逾時：`ComfyProcess.start()` 等待到期時若程序仍存活回 `starting`（已結束回 `exited`）；UI 顯示「ComfyUI 仍在啟動中，連線後會自動更新狀態」，由 StatsWorker 偵測到連線後顯示「ComfyUI 已啟動」。
- 第 6 項 WD14：新增 `docs\WD14_手動下載.md`（模型網址、`curl -C -` 續傳、放置資料夾、`selected_tags.csv`＋`<模型名>.csv` 的原因），README 加連結。
- 自動驗收：`G:\ComfyUI\_temp\s6_test.py` 15/15 PASS（關閉翻譯不呼叫 translator、開啟後替換＋40 字訊息、失敗用原文、starting/exited、UI 狀態訊息、設定頁說明與預設關閉）。
- 未修改 `ui\tab_faceswap_image.py`（第 1 項已移除）；Telegram Bot 與 ComfyUI 本體未變更。

## 2026-11-24 01:55 程式碼整理與自訂節點

- 將 ComfyUI `FaceSwapONNX` 節點原始碼加入 `custom_nodes/comfyui_faceswap_onnx/`，附模型需求與授權說明。
- README 更新近期功能（雙引擎、預覽/清除/進度條、EXE、自訂節點）。

## 2026-11-24 01:40 換臉預覽、原圖/結果清除、進度條

- `ImageDropBox` 修正縮圖預覽：`setText` 會清掉 pixmap，改為獨立檔名標籤＋`_update_thumb()`，上傳後可看到圖片。
- 換臉-圖片新增「原圖」「結果」清除按鈕；清除原圖同步清目標圖，清除結果停用「送到圖生圖」。
- 新增轉換進度條：處理中為不確定動畫，完成顯示 100%、失敗顯示 0%。
- 測試：預覽/清除/進度 UI 測試全 PASS。

## 2026-11-24 01:05 換臉輸出副檔名修正

- FaceFusion 圖片/影片換臉輸出改為跟隨目標副檔名（`.jpg`/`.JPG`/`.mov`/`.MP4`…），修正 `match the target and output extension!` 導致無產出。
- 換臉-圖片新增來源/目標「清除」按鈕，清除目標時同步清空原圖預覽；`ImageDropBox` 新增 `clear()`。
- 實測 JPEG 目標：`ff_ext_test.jpg` 成功產出；輸出命名測試 4/4 PASS；清除按鈕 UI 測試 PASS。
- ComfyUI 換臉節點已升級 `hyperswap_1a_256`（256px + 模型遮罩），建議融合強度用 0.85。

## 2026-11-23 23:05 圖片換臉雙引擎（ComfyUI / FaceFusion）

- 圖片換臉新增引擎下拉：ComfyUI FaceSwapONNX（預設，與 TG 相同、無 FaceFusion 內容檢查）與 FaceFusion（可選臉部編號/修臉，NSFW 可能被內容檢查擋）。
- 兩種引擎都允許成人模式產圖，輸出 sidecar 標記 `adult=true`；FaceFusion 失敗會顯示「換臉失敗：…」對話框。
- ComfyUI 使用「融合強度」滑桿（預設 0.85）；FaceFusion 使用臉部編號與修臉選項。
- 驗證：ComfyUI `faceswap_onnx` 實測成功（`output/desktop_ui_faceswap_00001_.png`）；雙引擎 UI 測試 PASS；MainWindow offscreen PASS。

## 2026-11-23 22:45 UI/TG 一致化與 EXE 打包

- 全模型批次：Txt2ImgTab 新增「全模型批次」，列出所有 checkpoint（含 v2-1），SDXL 用 832×1216、其餘 512×768，共用 seed，LoRA 依模型相容性過濾，對齊 TG `/styles`。
- 圖生圖：提示詞空白時自動套用 `img2img_default_prompt`；合併重複的 `generate()`，恢復 inpaint 的輸入圖/遮罩驗證。
- 自動翻譯：新增 `core/translator.py`，CJK 提示詞於背景下翻譯（`auto_translate`，設定頁可關）。
- 打包：新增 `core/paths.py` 區分打包資源與使用者資料（config.local.json/logs/output 留在 EXE 目錄）；PyInstaller onefile 產出 `ComfyUI_DesktopUI.exe`。
- 驗證：`_temp/ui_consistency_test.py` 19/19 PASS；S2 offscreen PASS；EXE offscreen 啟動 OK。

## 批次執行（開始 2026-11-23 18:00）

| 步驟 | 狀態 |
|---|---|
| S2.1 | ✅ 18:00～18:12 |
| S4 | ✅ 18:14～18:36 |
| S3 | ✅ 18:37～19:45 |
| S5-1 | ✅ 19:47～20:12 |
| S5-2 | ✅ 20:13～20:20 |
| S5-3 | ✅ 20:21～20:29 |
| S5-4 | ✅ 20:41～20:52 |
| S5-5 | ✅ 20:53～20:59 |

- 下一個：無（批次完成，等實機驗收）

## 階段進度

| 階段 | 狀態 | 備註 |
|---|---|---|
| E1 WD14 Tagger | ✅ 完成 2026-11-23 | 節點已載入；requirements 只有 onnxruntime（已存在），python_embeded 套件 0 變更 |
| E2 .venv（G:\ComfyUI\desktop_ui\.venv） | ✅ 完成 2026-11-23 | Python 3.12.10（G:\Python312）；PySide6 6.12.0 |
| S1 核心層 | ✅ 完成 2026-11-23（S1.1 修正完成） | workflows＋map＋core 完成；S1.1：WS 先連線＋execution_success＋5 秒 /history 保險、ComfyError 400 中文節點錯誤、預覽只收類型 1、pending 取消刪除、cli --save-preview；全部實測通過 |
| S2 文生圖 / 圖生圖 / 成人模式 | ✅ 完成 2026-11-23（S2.1 修正完成） | 程式＋實機驗收全部通過（A1～A3、B1～B5、C1～C7、D1～D2）；S2.1：TEMP 指到 G:、adult 經圖生圖保留、關窗確認＋中斷、太早中斷有效；23 項自動驗收＋中斷隔離回歸全 PASS |
| S3 換臉（FaceFusion） | ✅ 完成 2026-11-23 | 圖片／影片換臉分頁＋facefusion_runner；15 項自動驗收全 PASS（多臉指定編號 1 只換第二張、影片 4 秒成品有 flac 音軌、取消後無殘留程序、adult 圖被拒絕、GPU 71～96%）；程式內播放與實際 Telegram 由使用者確認 |
| S4 反推 | ✅ 完成 2026-11-23 | WD14 Tagger 分頁＋run_text；10 項自動驗收全 PASS（首次 5.3 秒、第二次 0.21 秒；門檻 0.9 標籤 36→3；排除標籤有效；送到文生圖生成後反推有 25 個共同標籤） |
| S5 P1 功能 | ✅ 完成 2026-11-23（S5-1～S5-5 全部） | S5-1：歷史分頁（背景掃描、縮圖快取、分頁、篩選、還原、回收筒刪除、內嵌 prompt）；S5-2：佇列面板（2 秒更新、本程式任務才可刪）＋文生圖/圖生圖預設組（存 config.local.json presets） |
| S6 審查修正 | ✅ 完成 2026-11-24 | 第 2～6 項；EXE onedir＋build_exe.ps1、翻譯預設關閉＋送出可見、慢啟動回 starting、WD14 手動下載文件；15 項自動驗收 PASS |

狀態：⬜ 未開始、🟡 進行中、✅ 完成、⛔ 卡住

## 已確認的事實（之後不用再查）

- ComfyUI 0.45.0，127.0.0.1:8188；`/object_info` 有 `WD14Tagger|pysssss`、`FaceSwapONNX`、`LoadImage`、`VAEEncodeForInpaint`
- WD14 Tagger：commit 9e0a6e7；**標籤模型尚未下載**（第一次反推時才下載，S4 要確認下載位置）
- .venv 套件：PySide6 6.12.0（含 Addons、WebEngine）、websocket-client 1.9.2、requests 2.34.2；Python 3.12.10
- pip 快取 `G:\ComfyUI\_cache\pip`、暫存 `G:\ComfyUI\_temp`、HF_HOME `G:\ComfyUI\_cache\huggingface` 實測都寫在 G:
- python_embeded 安裝前後的 pip freeze 備份：`G:\ComfyUI\pip_freeze_before_wd14_20261123_1200.txt`、`..._after_...`
- S1 節點 ID：txt2img（ckpt=1、positive=3、negative=4、EmptyLatent=5、KSampler=6、VAEDecode=7、Save=8）；img2img（ckpt=1、LoadImage=5、ImageScale=6、VAEEncode=7、KSampler=8、VAEDecode=9、Save=10）；faceswap（target=1、source=2、FaceSwapONNX=3、Save=4）
- S1 `/models/checkpoints` 回傳 JSON 陣列；非成人模式排除 `erosmixSFWNSFW*`、`bigASP*`（及 exclude `v2-1_768-ema-pruned.ckpt`）；成人模式只排除該 ckpt
- S1 `adult_presets.json` 只有正向後綴（bot.py 無成人專用反向後綴，`negative_suffix` 留空）
- S1 WebSocket 進度用 `/ws?clientId=`；預覽二進位影格前 4 bytes 是大端事件類型，只有 1（PREVIEW_IMAGE）才把 `out[8:]` 交給 on_preview
- S1.1 ComfyUI 需以 `--preview-method latent2rgb` 啟動才會送預覽影格；目前由 S2「啟動 ComfyUI」按鈕啟動（PID 21380，背景常駐），`run_nvidia_gpu.bat` 未修改
- S1.1 WebSocket 先連線再送 /prompt；相同參數連送兩次，第二次實測 0.69 秒完成並取得圖片（快取命中）
- S1.1 錯誤 ckpt 實測訊息：`ComfyUI 工作流錯誤：節點 1（CheckpointLoaderSimple）的 ckpt_name：值不在清單中`
- S1.1 預覽實測 `output\_preview_last.jpg`（341x512，QImage 可開啟）；cli_test stdout 已改 UTF-8，中文正常
- S2 已修正 interrupt()：先查 /queue，我方 prompt 在 queue_running 才 POST /interrupt、在 queue_pending 只 POST /queue delete、都不在就不動作；2026-11-23 實測（A 150 步在跑、B 排隊後中斷 B）：B 從 pending 移除且無 history，A 照常 success 出 1 張
- S2 端到端實測（offscreen，2026-11-23 13:31）：文生圖 majicmix 8 步 512×512 出圖、8 個 progress、10 張預覽影格、同名 .json 內 adult=false；「送到圖生圖」帶入輸入框、denoise 0.55 出圖；60 步生成中按中斷→按鈕恢復、無殘留輸出
- S2 狀態保留實測：關閉再開後 prompt/negative/steps/cfg/seed/count/模型/尺寸/成人模式/視窗高度都還原（config.local.json 只在有差異時寫入；offscreen 螢幕只有 800×600，寬度被夾到 798，實機才會是 1000）
- S2 成人模式實測：非成人 6 個模型、成人 8 個（多 bigASP_v2、erosmixSFWNSFW_v10）；adult=true 出圖的 sidecar 為 true、縮圖選取後「送到換臉」按鈕隱藏
- S2 離線與無預覽實測：關掉 ComfyUI 後生成→中文「ComfyUI 沒有回應，請按右上角啟動」、按鈕恢復；以不含 --preview-method 的指令啟動 ComfyUI 仍可正常出圖（預覽影格照樣有 2 張）；按 UI「啟動 ComfyUI」可恢復連線（目前 PID 21380，帶 latent2rgb）
- S2 主題實測：設定分頁切深色/淺色 stylesheet 30728/30716 字元、切回正常，theme 存到 config.local.json
- S1 實測輸出：`output\desktop_ui_txt2img_00001_.png`、`output\desktop_ui_img2img_00001_.png`；interrupt() 實測 running 1→0、無輸出
- S3 FaceFusion 3.9.2 參數（以 headless-run --help 為準）：`-s` 來源、`-t` 目標、`-o` 輸出、`--processors face_swapper face_enhancer`、`--face-swapper-model`（預設 present 的 hyperswap_1a_256）、`--face-enhancer-model`、`--face-selector-mode {many,one,reference}`、`--reference-face-position N`（整數＝臉的編號）、`--trim-frame-start/--trim-frame-end`（影格數）、`--execution-providers cuda`、`--output-video-quality 0-100`；沒有「保留音訊」開關（預設保留，音訊編碼預設 flac），要移除音訊只能事後 ffmpeg -an
- S3 臉部編號實測：`--face-selector-mode many`＝全部；`reference --reference-face-position 0/1`＝第 1／第 2 張臉（用 2 臉圖實測只換指定那張，`output\faceswap\s3_idx0.png`／`s3_idx1.png`）；`one --face-selector-order top-bottom/bottom-top` 只能取最上／最下
- S3 結束代碼不可靠：成功＝0；來源偵測不到臉也＝0（stdout 有 `no source face detected!`、不產檔）；參數錯誤也＝0（只印 argparse 訊息）。成功判定一律看「輸出檔存在」＋關鍵字（no source face detected／nsfw）
- S3 stdout 進度格式（tqdm，用 \r）：`analysing:  3%|...| 3/96 [00:02<03:58, 2.56s/frame, rate=0]`、`processing: 84%|...| 81/96 [00:06<00:00, 26.36frame/s, execution_providers=['cuda']]`，最後 `[FACEFUSION.TO_VIDEO] processing to video succeeded in 25.58 seconds`
- S3 模型位置：`G:\FaceResearch\facefusion\.assets\models`（已存在 hyperswap_1a_256、gfpgan_1.4、nsfw_1～3 等）；每次執行都要重新載入模型，開始後約 20～45 秒才出現第一行進度
- S3 實測 GPU（--execution-providers cuda）：nvidia-smi utilization 71%／87%／96%，記憶體約 5.6 GB（`test_gpu.mp4` 產生時）
- S3 輸出：`output\faceswap\` 底下 `faceswap_img_00001_.png`、`faceswap_vid_00001_.mp4`，旁邊同名 .json；單幀預覽在 `output\faceswap\preview\`
- S3 測試素材：`G:\ComfyUI\_temp\s3media\`（從 FaceFusion 的 `.github\preview.png` 裁出真實臉 s3_src/s3_src2/s3_tgt1/s3_tgt2，另有 4 秒與 30 秒測試影片）；驗收腳本 `G:\ComfyUI\_temp\s3_runner_test.py`、`s3_runner_test2.py`、`s3_ui_test.py`（15 項全 PASS）
- S5-1 歷史分頁：`ui\tab_history.py`；掃描 config.output_dir（含子夾）圖片＋同名 .json 在 QThread；縮圖快取 `output_dir\.thumbs\<md5路徑>_<mtime>.png`（144px）；每次載入 100 張、捲到底或捲軸範圍變動自動補；篩選來源（文生圖/圖生圖/換臉/其他）＋日期＋成人；詳情顯示 sidecar 與參數；還原用 `GenerateTab._apply_state`（含模型/種子/尺寸/取樣器），成人圖不顯示「送到換臉」
- S5-1 刪除走 shell32 SHFileOperationW（FO_DELETE＋FOF_ALLOWUNDO，資源回收筒），.json 一起刪；無 .json 的 PNG 用 QImageReader.text("prompt") 解析 KSampler/CheckpointLoaderSimple/EmptyLatentImage/CLIPTextEncode 還原參數
- S5-1 實測（`G:\ComfyUI\_temp\s5_1_test.py` 16 項全 PASS）：130 張（含 10 張 45 天前）掃描＋縮圖 5.09 秒（背景）；預設近一個月 120 張；文生圖/圖生圖/換臉各 40；只看一般 108、只看成人 12；近 3 天 120；還原 seed=1111 生成後 framemd5 相同；刪除後回收筒 4→6；拖入無 sidecar PNG 解析出 seed 4321/positive 1girl
- S5-2 佇列面板：`ui\queue_panel.py`（QDockWidget，點狀態列「佇列 N」開關）；每 2 秒 GET /queue；判斷本程式用 `extra_data.client_id == client.client_id`；只能刪「等待中且是本程式」的任務，執行中的不能刪；「清空本程式的等待」只刪自己的 pending，不動其他來源（Telegram Bot）
- S5-2 刪除單筆/多筆用 `POST /queue {"delete": [pid...]}`（client 新增 `delete_queued(ids)`）；`clear_queue()` 保留原有的 /queue clear
- S5-2 預設組：在 `GenerateTab`（文生圖、圖生圖共用）參數區上方加「預設組」下拉＋儲存/刪除；存在 config.local.json 的 `presets` → `presets[tab_key][名稱]`，內容就是 _values()＋size＋count（不含 adult）；套用走 `_apply_state`（模型會在載入清單後套用）＋圖生圖會帶 input_image
- S5-2 實測（`G:\ComfyUI\_temp\s5_2_test.py` 11 項全 PASS）：3 筆本程式＋1 筆其他來源佇列，面板顯示 4 筆（1 執行中 3 等待）；中間那筆可刪；其他來源按鈕 disabled；清空後 Bot 任務保留；預設組存/讀/刪、寫進 config.local.json、圖生圖重繪幅度一併還原
- S5-3 LoRA：`GenerateTab` 每列＝開關＋LoRA 下拉＋權重滑桿（-2～2，預設 1，model/clip 同值）＋刪除；清單用 list_models("loras", adult)；`_values()` 帶 `loras`（name/strength_model/strength_clip/enabled），reload_models 一次抓 checkpoints＋loras，sidecar 與預設組都會存 loras，`_apply_state` 會重建列
- S5-3 workflow_runner：`_apply_loras` 動態把 CheckpointLoaderSimple 的 MODEL(0)/CLIP(1) 串上 LoraLoader 鏈（新節點 id 接在最大數字 id 後面），把其他節點原本指向 checkpoint 0/1 的連結改接最後一個 LoraLoader；VAE(2) 不動；enabled=false 的略過；不另存含 LoRA 的工作流
- S5-3 實測（`G:\ComfyUI\_temp\s5_3_test.py` 14 項全 PASS）：0/1/2 個 LoRA 實際出圖；權重 0 與 1 framemd5 不同、有無 LoRA 不同；停用的不插節點；UI 開關/權重/還原/sidecar 都正確
- S5-4 局部重繪：`workflows\inpaint.json`＋map（1 Checkpoint、3/4 CLIPTextEncode、5 LoadImage、6 ImageScale、7 VAEEncodeForInpaint(pixels 6、vae 1[2]、mask 11、grow_mask_by 6)、8 KSampler(denoise 1.0)、9 VAEDecode、10 SaveImage(desktop_ui_inpaint)、11 LoadImageMask(channel red)）；已用 /object_info 確認 VAEEncodeForInpaint 與 LoadImageMask 欄位
- S5-4 遮罩：`ui\widgets.MaskCanvas`（Grayscale8 遮罩＋ARGB 紅色覆蓋層；筆刷 5～200、橡皮擦、清除、反轉、滾輪縮放 0.05～12、空白鍵或中鍵平移；匯出跟原圖同尺寸黑白 PNG，白=重繪）；遮罩存到 `output_dir\.masks\mask_<時間>.png`，用 /upload/image 上傳、LoadImageMask(channel=red) 讀取
- S5-4 圖生圖分頁：勾「局部重繪」顯示畫布；generate 前檢查有圖＆有遮罩；workflow_name 切成 inpaint、width/height 設成遮罩(原圖)尺寸；sidecar 的 params 會記 mask_image；history 把 inpaint 歸類成「圖生圖」
- S5-4 實測（`G:\ComfyUI\_temp\s5_4_test.py` 14 項全 PASS）：畫筆/大小/反轉/清除/縮放/平移；832×1216 畫 100 筆 0.02 秒、匯出 0.007 秒；實際 inpaint 只塗左上區域→外側 PSNR 31.94 dB、塗抹區 18.03 dB；反轉遮罩後外側 6.91 dB（整張都變）；ffmpeg 的 psnr 統計要 `-v info` 才看得到（-v error 會沒有）
- S5-5 放大：`workflows\upscale.json`＋map（1 LoadImage、2 UpscaleModelLoader(RealESRGAN_x4plus.pth)、3 ImageUpscaleWithModel、4 ImageScaleBy(lanczos, scale_by)、5 SaveImage(desktop_ui_upscaled)）；倍率換算 scale_by=倍率/4（模型固定 x4）；RealESRGAN_x4plus.pth 來自 extra_model_paths 的共享路徑 G:/stable-diffusion-webui/models/RealESRGAN（/models/upscale_models 查得到）
- S5-5 UI：結果按鈕列「放大」選單 1.5/2/4（對目前大圖）；文生圖左側「生成後自動放大」勾選＋倍率（預設關、2 倍）；放大結果 sidecar workflow=upscale（adult 沿用來源），history 會列在「其他」
- S5-5 實測（`G:\ComfyUI\_temp\s5_5_test.py` 12 項全 PASS）：手動 2 倍 512×768→1024×1536、自動放大也 1024×1536；參數錯（model_name 不存在）回「ComfyUI 工作流錯誤：節點 2…值不在清單中」且 ComfyUI 仍 200；檔案不存在會顯示「放大失敗…」不會當掉；4 倍（1024×1536→4096×6144）在這台 12GB VRAM 直接成功，沒有觸發 OOM
- S4 WD14Tagger|pysssss 實測欄位：image（IMAGE，必填）、model（下拉，預設 `wd-v1-4-moat-tagger-v2`，共 11 個 v3/v2 模型）、threshold（FLOAT 預設 0.35，0～1 步 0.05）、character_threshold（0.85）、replace_underscore（false）、trailing_comma（false）、exclude_tags（STRING 空字串）；`output`=["STRING"]、`output_node`=true
- S4 /history 的 WD14 文字在 `outputs["2"]["tags"][0]`（範例：`1girl, solo, long_hair, ...`）；`WorkflowRunner.run_text(name, values)` 取這裡的文字
- S4 標籤模型位置：`G:\ComfyUI\ComfyUI\custom_nodes\ComfyUI-WD14-Tagger\models\wd-v1-4-moat-tagger-v2.onnx`（326,197,340 bytes），同資料夾另有 `selected_tags.csv`（253,906 bytes，另複製一份 `wd-v1-4-moat-tagger-v2.csv`）；都在 G: 底下
- S4 反推工作流：`workflows\tagger_wd14.json`（1=LoadImage、2=WD14Tagger|pysssss）、`tagger_wd14.map.json`；`ui\tab_tagger.py`（反推分頁，取代空白頁）；圖生圖多「反推目前輸入圖」按鈕；反推參數存在 config.local.json 的 tab `tagger`
- S4 實測（offscreen，`G:\ComfyUI\_temp\s4_test.py`）：首次反推 5.30 秒（模型載入）、第二次 0.21 秒；門檻 0.9 標籤 36→3；排除 `blush, skirt` 有效；送到文生圖生成後再反推有 25 個共同標籤；文生圖結果按「反推」會切到反推分頁並自動開始
- S2.1 `core\comfy_process._env()` 改為直接指定（不用 setdefault）TEMP/TMP=G:\ComfyUI\_temp、HF_HOME=G:\ComfyUI\_cache\huggingface、PIP_CACHE_DIR=G:\ComfyUI\_cache\pip，並自動建立資料夾；實測用程式重啟 ComfyUI（PID 42736）後，以 python_embeded＋psutil 讀該程序環境變數，三項都是 G:
- S2.1 圖生圖 adult 規則：輸出的 adult = 成人模式開關 OR 輸入圖 sidecar 的 adult（`ui\tab_img2img._input_sidecar_adult`）；sidecar 多記 `source_image`、`source_adult`（無 sidecar 時 source_adult=null，輸出 adult 只看開關）
- S2.1 關窗：`MainWindow.closeEvent` 若有 GenerateWorker 在跑，跳「目前有任務正在生成，關閉會中斷它。確定要關閉嗎？」；確定→`GenerateTab.interrupt_and_wait(10000)` 等 worker 結束再關
- S2.1 太早中斷：`ComfyClient.interrupt()` 沒有 prompt_id 時設 `_pending_cancel`，`run()` 取得 prompt_id 後立刻 `_cancel_queued()`（查 /queue，pending→delete、running→interrupt，查不到 1 秒後也 delete）並以「已取消」結束；`GenerateWorker._do_interrupt` 只在 worker 還在跑時呼叫，做完重設 `_interrupting`
- S2.1 驗收腳本：`G:\ComfyUI\_temp\s21_test.py`（23 項全 PASS）、`s21_regress.py`（中斷隔離：模擬 bot 任務照常出圖、我方取消 PASS）、`s21_envcheck.py`（讀執行中 ComfyUI 的 TEMP/TMP/HF_HOME）
- S6 打包：`.venv` 已有 PyInstaller 6.22.3；`build_exe.ps1` 用 `--onedir --windowed`、`--add-data "workflows:workflows"`（PyInstaller 6 分隔符是 `:`）、spec 產生在專案根（被 `*.spec` 忽略）；`dist\ComfyUI_DesktopUI` 約 158 MB、EXE 5 MB
- S6 打包實測（2026-11-24 08:11）：EXE offscreen 啟動正常；`%LOCALAPPDATA%\Temp` 的 `_MEI*` 維持 16 個（onedir 不解壓）；在 EXE 旁放無 BOM 的 `config.local.json`（comfy_url 指到 127.0.0.1:18188）後，EXE 的 StatsWorker 確實連上 18188
- S6 ComfyUI 慢啟動：`ComfyProcess.start()` 到期時 `_proc.poll() is None` 回 `starting`，程序已結束回 `exited`；UI 收到 starting 顯示「仍在啟動中」，`_on_stats` 首次連線成功後顯示「ComfyUI 已啟動」且只顯示一次
- S6 翻譯：`auto_translate` 預設 false（config.json 與 workers.py fallback）；成功訊息「已翻譯：<前 40 字>」；失敗訊息「翻譯服務暫時無法使用，已改用原文生成。」；翻譯失敗時 runner 仍用原文執行
- S6 驗收腳本：`G:\ComfyUI\_temp\s6_test.py`（15 項全 PASS）

## 未解問題

- [E1] ComfyUI 目前是 Kilo 以背景程序啟動的（帶 G: 的 TEMP、HF_HOME 環境變數）。如果 Kilo 結束後 ComfyUI 跟著停掉，或電腦重開機，改用 `run_nvidia_gpu.bat` 啟動即可；之後 S2 的「啟動 ComfyUI」按鈕會接手。
- [S2 已解決] qt-material 2.17 與 PySide6 6.12.0 相容（實機外觀與深/淺色切換皆正常）
- [S2 已解決] 實機驗收 A～D 全部通過（bat 無黑窗、圖示/版面正常、拖放、成人模式、狀態保留、Telegram Bot 與中斷隔離）
- [S1/S2 已解決] Telegram Bot 已實機生圖通過（D1/D2）
- [S2 已處理] 預覽需要 `--preview-method latent2rgb`：S2 的啟動按鈕已帶此參數；實測用 bat 式啟動（無此參數）也能生成，只是預覽不保證。
- [S2 已處理] `interrupt()` 會誤中斷別人任務：已改成先查 /queue（見上），並用兩個 client 實測。
- [S2.1 已解決] `ComfyProcess.start(wait=180)` 曾回傳 `timeout`（實際 3 分多鐘後才 200）；S6 起到期但程序仍存活改回 `starting`，UI 顯示仍在啟動中，StatsWorker 連上後自動更新為已啟動。
- [S4 需注意] WD14 節點自己下載標籤模型時，aiohttp 兩次都在 300 秒逾時（`asyncio.TimeoutError`，約 0.5 MB/s，檔案被截斷），且缺少 `selected_tags.csv` 時會重下 onnx；本次改用 `curl -C -` 續傳補齊 326,197,340 bytes＋手動放 `selected_tags.csv` 後正常。之後換模型可能重現（新模型第一次要下載），必要時照同樣方式補檔。
- [S3 待實機確認] FaceFusion 的內容檢查沒有實際觸發過（測試素材都是正常圖），目前只在 stdout 出現 nsfw／content check 字樣時回報「此內容被 FaceFusion 的內容檢查擋下」；沒有關閉或繞過任何檢查。實際被擋的訊息內容待使用者遇到時回報。
- [S3 已注意] 每次換臉都要重新載入模型，畫面按下開始後約 20～45 秒才會看到第一行進度（圖片本身約 11 秒處理、影片 4 秒約 25 秒處理），不是卡住；若之後要更快可考慮常駐服務，屬 S5 之後再評估。
- [S3 已注意] FaceFusion 結束代碼一律 0（含失敗），所以不能只看 exit code；`core\facefusion_runner.py` 已改成看輸出檔與關鍵字。
- [S6 已注意] `config.local.json` 若存成「UTF-8 with BOM」，`core\settings._read_json` 的 `json.loads` 會失敗並靜默忽略（本次驗證時發現）；程式自己寫檔不含 BOM，未修改讀取邏輯。

## 工作紀錄（新的寫在最上面，每筆一行）

- 2026-11-24 13:35 S7.1 外觀微調：卡片標題輕量化、生成/中斷用詞、模型去副檔名＋中間省略＋tooltip、動作列無結果隱藏、歷史欄位列表＋原始資料切換、圖生圖 compact 拖放框；s7_1 15/15 與全部回歸 PASS，截圖重拍

- 2026-11-24 12:45 S7 完成：build_exe onedir 建置＋EXE offscreen 啟動（無新 `_MEI`）、s21 23/23；S7-1（外框＋6 項補充）、S7-2（生成頁重排）、S7-3（反推/歷史/設定/佇列）全數完成，待實機驗收

- 2026-11-24 12:40 S7-3 完成：反推（左右卡片）、歷史（分段篩選＋圓角牆＋詳情卡片）、設定（5 張分組卡片）、佇列（任務卡片、Bot 不可刪）；s4/s5_1/s5_2/s2_theme/s2_main/s7_2 全 PASS；截圖含歷史樣本與佇列

- 2026-11-24 12:35 S7-2 完成：generate_tab 提示詞列／基本進階卡片／大預覽工具列／縮圖右鍵／圖生圖對照；新增 `sdxl_models`、品質三段、舊 config 比例對應；s7_2 23/23＋s2/s4/s5 全回歸 PASS；截圖重拍

- 2026-11-24 12:05 S7-1 補充 6 項：導覽 currentChanged 同步、NavRail 貼頂＋logo、qt-material 全大寫覆寫、統一字型 JhengHei、按鈕扁平＋主按鈕強調、待機進度列隱藏；s2_main/s2_theme PASS，截圖重拍

- 2026-11-24 08:45 S7-1 完成：新增 `ui\shell.py`（56px NavRail＋每頁 HeaderBar＋PageContainer），main_window 改左側導覽＋QStackedWidget、佇列徽章、保留舊別名與 Signal；Fluent 1.11.3 實測深色主題下既有頁面破版，已卸載改備案；截圖 7 張；s2_main/s2_theme/s5_2/s5_3/s2_e2e/s4/s5_1/s5_4/s5_5 全 PASS；build_exe.ps1 改 UTF-8 BOM

- 2026-11-24 08:25 S6 審查修正完成（第 2～6 項）：`build_exe.ps1` onedir＋G: 暫存、EXE 實測無新 `_MEI` 且讀 EXE 旁 config.local.json；`auto_translate` 預設 false＋設定頁說明＋40 字訊息＋失敗用原文；慢啟動回 `starting` 並自動更新已啟動；新增 `docs\WD14_手動下載.md`＋README 連結；`s6_test.py` 15/15 PASS

- 2026-11-23 21:00 批次 8/8 完成（S2.1、S4、S3、S5-1～S5-5），報告 docs/reports/批次執行報告_20261123.md；各步自動驗收合計 115 項全 PASS
- 2026-11-23 20:53～20:59 S5-5 完成：新增 `workflows\upscale.json`＋map、結果列「放大」1.5/2/4、文生圖「生成後自動放大」；12 項自動驗收全 PASS（2 倍、自動、錯誤訊息、4 倍成功）
- 2026-11-23 20:41～20:52 S5-4 完成：新增 `workflows\inpaint.json`＋map、`ui\widgets.MaskCanvas`，圖生圖加「局部重繪」切換（筆刷/橡皮擦/清除/反轉/縮放/平移）；14 項自動驗收全 PASS
- 2026-11-23 20:21～20:29 S5-3 完成：`GenerateTab` 加 LoRA 列（開關/清單/權重/刪除）、`workflow_runner._apply_loras` 動態插入 LoraLoader 鏈；14 項自動驗收全 PASS
- 2026-11-23 20:13～20:20 S5-2 完成：新增 `ui\queue_panel.py`（右側 Dock 佇列面板）＋`ui\widgets.ClickableLabel`（佇列標籤可點）＋`GenerateTab` 預設組（存 config.local.json presets）；main_window 接上 Dock 與 Signal；11 項自動驗收全 PASS
- 2026-11-23 19:47～20:12 S5-1 歷史分頁完成：新增 `ui\tab_history.py`（背景掃描＋縮圖快取＋100 張分頁＋來源/日期/成人篩選＋詳情＋還原參數＋送到圖生圖/換臉/反推＋資源回收筒刪除＋拖入 PNG 讀內嵌 prompt），main_window 換掉歷史空白頁並接 Signal；16 項自動驗收全 PASS
- 2026-11-23 18:37～19:45 S3 換臉完成：新增 `core\facefusion_runner.py`（swap／cancel／preview_frame／probe／strip_audio，解析 tqdm 進度）、`core\sidecar.py`、`ui\tab_faceswap_image.py`、`ui\tab_faceswap_video.py`；`ui\widgets.py` 加 SafeImageDropBox／VideoDropBox；main_window 接上「送到換臉」→ 目標圖、關窗一併處理換臉 worker；臉部編號 -1→many、N→reference+N（實測 2 臉只換第 2 張）；影片 4 秒成品有 flac 音軌、可取消且無殘留程序；adult 圖拖入被拒；GPU 71～96%
- 2026-11-23 18:14～18:36 S4 反推完成：新增 `workflows\tagger_wd14.json`＋map、`core\workflow_runner._build/run_text/_first_text`、`ui\tab_tagger.py`（拖放、模型、門檻、角色門檻、排除標籤、複製、送到文生圖（覆蓋/附加選單）、送到圖生圖）、main_window 接上反推 Signal、圖生圖「反推目前輸入圖」；WD14 模型兩次自動下載 300 秒逾時，用 curl 續傳＋手動放 selected_tags.csv 後成功（模型在 G:\ComfyUI\ComfyUI\custom_nodes\ComfyUI-WD14-Tagger\models，326,197,340 bytes）；驗收腳本 `G:\ComfyUI\_temp\s4_test.py` 10 項全 PASS
- 2026-11-23 18:00～18:12 S2.1 修正完成：①`_env()` 直接指定 TEMP/TMP/HF_HOME/PIP_CACHE_DIR＋建資料夾（重啟後實讀 PID 42736 三項都是 G:）②圖生圖 adult = 開關 OR 輸入 sidecar，sidecar 加 source_image/source_adult（實測 A adult=true → 關成人 → B adult=true、換臉按鈕隱藏）③closeEvent 確認＋interrupt＋最多等 10 秒（offscreen 實測確認視窗、worker 停止、佇列無殘留、無新圖）④interrupt() 沒有 prompt_id 時記待取消、拿到後刪佇列並以「已取消」結束，_interrupting 會重設（0.2 秒中斷實測有效、按鈕恢復、無出圖）；中斷隔離回歸（另一 client 任務照常出圖）PASS
- 2026-11-23 15:20 批次執行準備：git pull 取得 docs\批次執行提示詞.md、docs\後續啟動指令.md；建立「批次執行」段落（8 步全 ⬜），排定 18:00（離峰）開工；現在為平日尖峰（14:00～18:00）不開工
- 2026-11-23 14:00 S2.1：Get-Date 顯示 14:00，已進入平日尖峰時段（14:00～18:00），依共用規則第 1 節未開工；下次離峰（18:00 後）再執行 docs/S2.1_修正提示詞.md
- 2026-11-23 公司端審查 S2（bc7fab1）：interrupt 隔離、背景執行緒、錯誤訊息、成人模式過濾都正確；發現 4 個問題（TEMP 仍寫 C:、成人圖經圖生圖後標記消失可送換臉、生成中關視窗可能閃退、太早按中斷無效）→ 新增 docs/S2.1_修正提示詞.md

- 2026-11-23 13:53 S2 實機驗收由使用者確認全部通過；PROGRESS 標 ✅、commit＋push
- 2026-11-23 13:37 S2-9 狀態保留＋成人模式＋離線/無預覽＋主題實測：全 PASS；修 ui\workers.py friendly_error 把 WebSocket/ConnectionRefused 也轉成「ComfyUI 沒有回應，請按右上角啟動」；修 save_state 補存張數
- 2026-11-23 13:31 S2-8 端到端（一）：文生圖 8 步出圖＋進度＋預覽＋sidecar、送到圖生圖 denoise 0.55 出圖、60 步中斷恢復，全 PASS
- 2026-11-23 13:30 S2-7 UI 完成：ui\generate_tab.py（共用參數/結果欄）、tab_txt2img、tab_img2img（拖放框、denoise、沿用原圖）、tab_settings（網址/output/主題/log 夾）、tab_placeholder、main_window（狀態列、7 分頁、成人模式按鈕、啟動/關閉 ComfyUI、進度列、幾何還原）、theme.py、app.py、啟動桌面版.bat；offscreen 建視窗實測：已連線、VRAM 3.1/12 GB、6 模型、45 取樣器、7 分頁 PASS

- 2026-11-23 13:23 S2-5 套件：dry-run 只會裝 QtAwesome 1.4.2、qt-material 2.17、QtPy、Jinja2、MarkupSafe、packaging；實際裝完 PySide6 仍 6.12.0；offscreen 實測 dark_teal/light_teal 可套用（stylesheets 30728/30716 字元）、13 個 mdi6 圖示都存在
- 2026-11-23 13:24 S2-6 ui\widgets.py（ImagePreview/ThumbStrip/ImageDropBox/LabeledSlider/ProgressBar）＋ui\workers.py（FunctionWorker/GenerateWorker/StatsWorker）；offscreen 實測滑桿步進、縮圖、拖放框、進度列文字、FunctionWorker、StatsWorker 抓 system_stats 全部 PASS

- 2026-11-23 13:22 S2-3 core\comfy_process.py：find_pids 用 PowerShell CIM 找 CommandLine 含 ComfyUI\main.py 的 python.exe；start 用 python_embeded＋--preview-method latent2rgb、log 追加到 logs\comfyui.log、TEMP/HF_HOME 指到 G:；stop 只 taskkill 這些 PID；非破壞性實測（找到 PID 38296、start 回 already_running）PASS
- 2026-11-23 13:22 S2-4 準備安裝 qtawesome（MIT，mdi6 圖示）、qt-material（BSD，dark_teal.xml/light_teal.xml 主題）進 .venv；原因：S2 指定用開源圖示與主題、不自寫 QSS；裝前 dry-run 確認不更動 PySide6 6.12.0

- 2026-11-23 13:21 S2-2 core\settings.py：config.json＋config.local.json 遞迴合併、只把與預設不同的鍵寫回 local、get/set/get_tab/set_tab/window；暫存檔實測 PASS

- 2026-11-23 13:19～13:20 S2-1「先修正：中斷」：改 core\comfy_client.py interrupt()；用 cli 直呼 ComfyClient 實測 A(150 步) 在跑＋B 排隊，中斷 B 後 B 消失、A success 出圖；測試腳本 G:\ComfyUI\_temp\s2_interrupt_test.py

- 2026-11-23 公司端審查 S1.1（56c6621）：三項修正正確；發現 interrupt() 會誤中斷其他程式的任務 → 併入 S2 提示詞開頭的「先修正」；S2 啟動指令加 --preview-method latent2rgb

- 2026-11-23 13:08～13:15 S1.1：修 comfy_client（WS 先連、execution_success、5 秒 history 保險、ComfyError 400 中文、預覽事件類型、pending 取消）、cli --save-preview＋UTF-8；實測快取第二次 0.69 秒、錯 ckpt 中文訊息、預覽圖可開、img2img 與 interrupt 回歸通過；ComfyUI 以 --preview-method latent2rgb 重啟
- 2026-11-23 公司端審查 S1（eee11d7）：3 個工作流的 map 路徑全部對得上、output_node 都是 SaveImage、list_models 邏輯正確、沒有洩漏 token；發現 comfy_client 3 個問題 → 新增 docs/S1.1_修正提示詞.md

- 2026-11-23 12:22～12:27 S1：git pull；建立 workflows（3 工作流＋3 map＋adult_presets）、core（config/comfy_client/workflow_runner）、config.json、cli_test.py；txt2img 與 img2img 實際出圖、WebSocket 進度、interrupt 實測通過
- 2026-11-23 12:00～12:11 E1E2：clone 倉庫、安裝 WD14 Tagger、重啟 ComfyUI、建立 .venv；全部 ✅，未觸發停止條件（報告：E1E2_環境準備報告_20261123.md）
