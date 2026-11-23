# PROGRESS — ComfyUI 桌面 UI

> Kilo 每次開工**先 `git pull`**，再只讀這份檔案和該階段的提示詞，從「下一步」接著做。
> 每完成一個小項目就更新；平日 08:50、13:50 前（尖峰前 10 分鐘）寫好再停。
> 規格：docs/開發規格_v1.md（只在需要查規則時才讀對應章節，不要整份重讀）

## 目前狀態

- 目前階段：S1 核心層（尚未開始）
- 最後更新：2026-11-23（公司端依 E1E2 報告更新）
- 最後一次 commit：—

## 下一步（只寫 1～3 項，越具體越好）

1. 執行 docs/S1_提示詞.md
2. S1 完成後，使用者照 docs/S1_驗收清單.md 檢查

## 階段進度

| 階段 | 狀態 | 備註 |
|---|---|---|
| E1 WD14 Tagger | ✅ 完成 2026-11-23 | 節點已載入；requirements 只有 onnxruntime（已存在），python_embeded 套件 0 變更 |
| E2 .venv（G:\ComfyUI\desktop_ui\.venv） | ✅ 完成 2026-11-23 | Python 3.12.10（G:\Python312）；PySide6 6.12.0 |
| S1 核心層 | ⬜ 未開始 | |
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

## 未解問題

- [E1] ComfyUI 目前是 Kilo 以背景程序啟動的（帶 G: 的 TEMP、HF_HOME 環境變數）。如果 Kilo 結束後 ComfyUI 跟著停掉，或電腦重開機，改用 `run_nvidia_gpu.bat` 啟動即可；之後 S2 的「啟動 ComfyUI」按鈕會接手。
- [S2 注意] .venv 是 PySide6 **6.12.0**（不是原先盤點的 6.11.2）；qt-material 的相容性要在 S2 實測，不相容就用 Fusion＋深色 QPalette 備案。

## 工作紀錄（新的寫在最上面，每筆一行）

- 2026-11-23 12:00～12:11 E1E2：clone 倉庫、安裝 WD14 Tagger、重啟 ComfyUI、建立 .venv；全部 ✅，未觸發停止條件（報告：E1E2_環境準備報告_20261123.md）
