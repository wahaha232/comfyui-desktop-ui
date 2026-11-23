# PROGRESS — ComfyUI 桌面 UI

> Kilo 每次開工**先 `git pull`**，再只讀這份檔案和該階段的提示詞，從「下一步」接著做。
> 每完成一個小項目就更新；平日 08:50、13:50 前（尖峰前 10 分鐘）寫好再停。
> 規格：docs/開發規格_v1.md（只在需要查規則時才讀對應章節，不要整份重讀）

## 目前狀態

- 目前階段：S1 核心層 ✅ 完成（含 S1.1 修正，2026-11-23）
- 最後更新：2026-11-23 13:15
- 最後一次 commit：S1.1 修正完成（見 git log）

## 下一步（只寫 1～3 項，越具體越好）

1. 使用者用 Telegram Bot 實際生一張圖，確認 bot 正常
2. 之後開新對話執行 docs/S2_提示詞.md（開頭有「先修正：中斷不能影響別人的任務」，先做那段）

## 階段進度

| 階段 | 狀態 | 備註 |
|---|---|---|
| E1 WD14 Tagger | ✅ 完成 2026-11-23 | 節點已載入；requirements 只有 onnxruntime（已存在），python_embeded 套件 0 變更 |
| E2 .venv（G:\ComfyUI\desktop_ui\.venv） | ✅ 完成 2026-11-23 | Python 3.12.10（G:\Python312）；PySide6 6.12.0 |
| S1 核心層 | ✅ 完成 2026-11-23（S1.1 修正完成） | workflows＋map＋core 完成；S1.1：WS 先連線＋execution_success＋5 秒 /history 保險、ComfyError 400 中文節點錯誤、預覽只收類型 1、pending 取消刪除、cli --save-preview；全部實測通過 |
| S2 文生圖 / 圖生圖 / 成人模式 | ⬜ 未開始 | |
| S3 換臉（FaceFusion） | ⬜ 未開始 | |
| S4 反推 | ⬜ 未開始 | |
| S5 P1 功能 | ⬜ 未開始 | |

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
- S1.1 ComfyUI 需以 `--preview-method latent2rgb` 啟動才會送預覽影格；目前以參數啟動（PID 32608，背景常駐），`run_nvidia_gpu.bat` 未修改
- S1.1 WebSocket 先連線再送 /prompt；相同參數連送兩次，第二次實測 0.69 秒完成並取得圖片（快取命中）
- S1.1 錯誤 ckpt 實測訊息：`ComfyUI 工作流錯誤：節點 1（CheckpointLoaderSimple）的 ckpt_name：值不在清單中`
- S1.1 預覽實測 `output\_preview_last.jpg`（341x512，QImage 可開啟）；cli_test stdout 已改 UTF-8，中文正常
- S1 實測輸出：`output\desktop_ui_txt2img_00001_.png`、`output\desktop_ui_img2img_00001_.png`；interrupt() 實測 running 1→0、無輸出

## 未解問題

- [E1] ComfyUI 目前是 Kilo 以背景程序啟動的（帶 G: 的 TEMP、HF_HOME 環境變數）。如果 Kilo 結束後 ComfyUI 跟著停掉，或電腦重開機，改用 `run_nvidia_gpu.bat` 啟動即可；之後 S2 的「啟動 ComfyUI」按鈕會接手。
- [S2 注意] .venv 是 PySide6 **6.12.0**（不是原先盤點的 6.11.2）；qt-material 的相容性要在 S2 實測，不相容就用 Fusion＋深色 QPalette 備案。
- [S1] Telegram Bot 未透過 Telegram 實際傳訊生圖（Kilo 無 Telegram 用戶端）；bot 程序 48588 仍在執行，bot/ComfyUI 檔案皆未修改，需使用者在驗收清單 F 項實測。
- [S2 已處理] 預覽需要 `--preview-method latent2rgb`：S2 提示詞的啟動指令已加上這個參數（不用 bat）；用 bat 啟動時沒有預覽，S2 要能正常生成。
- [S2 先修正] `interrupt()` 一律先呼叫 POST /interrupt，會中斷 ComfyUI 目前正在跑的任務（可能是 Telegram Bot 的）；S2 提示詞開頭已要求改成：在 running 才 /interrupt、在 pending 只刪除。

## 工作紀錄（新的寫在最上面，每筆一行）

- 2026-11-23 公司端審查 S1.1（56c6621）：三項修正正確；發現 interrupt() 會誤中斷其他程式的任務 → 併入 S2 提示詞開頭的「先修正」；S2 啟動指令加 --preview-method latent2rgb

- 2026-11-23 13:08～13:15 S1.1：修 comfy_client（WS 先連、execution_success、5 秒 history 保險、ComfyError 400 中文、預覽事件類型、pending 取消）、cli --save-preview＋UTF-8；實測快取第二次 0.69 秒、錯 ckpt 中文訊息、預覽圖可開、img2img 與 interrupt 回歸通過；ComfyUI 以 --preview-method latent2rgb 重啟
- 2026-11-23 公司端審查 S1（eee11d7）：3 個工作流的 map 路徑全部對得上、output_node 都是 SaveImage、list_models 邏輯正確、沒有洩漏 token；發現 comfy_client 3 個問題 → 新增 docs/S1.1_修正提示詞.md

- 2026-11-23 12:22～12:27 S1：git pull；建立 workflows（3 工作流＋3 map＋adult_presets）、core（config/comfy_client/workflow_runner）、config.json、cli_test.py；txt2img 與 img2img 實際出圖、WebSocket 進度、interrupt 實測通過
- 2026-11-23 12:00～12:11 E1E2：clone 倉庫、安裝 WD14 Tagger、重啟 ComfyUI、建立 .venv；全部 ✅，未觸發停止條件（報告：E1E2_環境準備報告_20261123.md）
