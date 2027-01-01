# ComfyUI 桌面 UI（自用）

用 PySide6 製作的 ComfyUI 桌面程式，連線本機 ComfyUI（127.0.0.1:8188）。

- 功能：文生圖、圖生圖、影片生成（Wan 2.2 5B）、反推提示詞（WD14）、換臉（ComfyUI FaceSwapONNX / FaceFusion，圖片和影片）
- 部署位置：家裡電腦 `G:\ComfyUI\desktop_ui`（本倉庫直接 clone 到這裡）
- 執行環境：`G:\ComfyUI\desktop_ui\.venv`；**所有相關檔案只安裝在 G:\ComfyUI 底下**
- 開發方式：Kilo（DeepSeek）只在離峰時段開發，進度記錄在 `PROGRESS.md`

## 近期功能

- **影片生成**：直接輸入提示詞（中英文皆可）產生 mp4；放起始圖片就是圖生影片。不經過任何 AI IDE，不耗額度。
  - 工作流改自 Comfy-Org/workflow_templates 的 `video_wan2_2_5B_ti2v`（MIT）。
  - 模型放在 ComfyUI 的 `models\` 底下：`diffusion_models\wan2.2_ti2v_5B_fp16.safetensors`、`text_encoders\umt5_xxl_fp8_e4m3fn_scaled.safetensors`、`vae\wan2.2_vae.safetensors`（Hugging Face `Comfy-Org/Wan_2.2_ComfyUI_Repackaged`；文字編碼器在 `Comfy-Org/Wan_2.1_ComfyUI_repackaged`）。
  - 影片存到輸出資料夾的 `video\`；歷史頁目前只列圖片。
- 換臉雙引擎：ComfyUI `FaceSwapONNX`（`hyperswap_1a_256`，256px）與 FaceFusion（含內容檢查）；圖片支援來源/目標/原圖/結果清除、縮圖預覽、轉換進度條。
- 其他：全模型批次、圖生圖預設提示詞、中文提示詞自動翻譯（預設關閉，需在設定分頁開啟）、`ComfyUI_DesktopUI.exe` 打包（`build_exe.ps1`，onedir 資料夾版，不解壓到 C:）；每次推送 GitHub Actions 也會自動打包，到該次執行的 Artifacts 下載 `ComfyUI_DesktopUI-win64`。
- 反推模型下載失敗時的手動補檔方式：`docs/WD14_手動下載.md`。
- ComfyUI 自訂節點原始碼：`custom_nodes/comfyui_faceswap_onnx/`（模型需自行下載，見該目錄 README）。

## 給 AI 工具（Kilo、Antigravity 等）：只讀需要的檔案

**不要一次讀取整個倉庫**，會浪費大量額度。開工時只讀：

1. `PROGRESS.md`（目前進度與下一步）
2. 本次任務的提示詞檔（例如 `docs/批次執行提示詞_v3.md`）及它指定的檔案
3. `docs/共用規則.md`
4. 任務要修改的程式檔（`core/`、`ui/`、`workflows/` 底下，依需要逐一開啟）

以下除非任務明確要求，否則**不要讀**：

- `docs/screenshots/`（驗收截圖，約 20 張 PNG）
- `docs/reports/`（舊的驗收和批次報告；只在接續同一批次時讀那一份）
- 已完成階段的提示詞：`docs/S1～S9*`、`docs/批次執行提示詞_v2.md`、`docs/E1E2_*`、`docs/開發規格_v1.md`
- `custom_nodes/`（不准修改）

## 家裡電腦第一次設定

```powershell
git clone https://github.com/wahaha232/comfyui-desktop-ui G:\ComfyUI\desktop_ui
```

接著照下方「給 Kilo 的啟動指令」依序進行。

## 給 Kilo 的啟動指令（每次開一個新對話，只在離峰時段）

每句都以「先在 G:\ComfyUI\desktop_ui 執行 git pull，」開頭（公司端會更新提示詞和 PROGRESS.md）。Kilo 會自己讀提示詞檔、共用規則和 PROGRESS.md，不用複製貼上。

| 次序 | 跟 Kilo 說 |
|---|---|
| 1 | 先 git pull，再讀 G:\ComfyUI\desktop_ui\docs\E1E2_環境準備提示詞.md，執行裡面 text 區塊的任務 |
| 2 | 先 git pull，再讀 G:\ComfyUI\desktop_ui\docs\S1_提示詞.md，執行裡面 text 區塊的任務 |
| — | （你照 docs/S1_驗收清單.md 檢查） |
| 2.1 | 先 git pull，再讀 G:\ComfyUI\desktop_ui\docs\S1.1_修正提示詞.md，執行裡面 text 區塊的任務 |
| 3 | 先 git pull，再讀 G:\ComfyUI\desktop_ui\docs\S2_提示詞.md，執行裡面 text 區塊的任務 |
| 3.1 | 先 git pull，再讀 G:\ComfyUI\desktop_ui\docs\S2.1_修正提示詞.md，執行裡面 text 區塊的任務 |
| 4 | 先 git pull，再讀 G:\ComfyUI\desktop_ui\docs\S4_提示詞.md，執行裡面 text 區塊的任務 |
| 5 | 先 git pull，再讀 G:\ComfyUI\desktop_ui\docs\S3_提示詞.md，執行裡面 text 區塊的任務 |
| 6～10 | 先 git pull，再讀 G:\ComfyUI\desktop_ui\docs\S5_提示詞.md，只執行 S5-1 的 text 區塊任務（之後依序 S5-2～S5-5） |

同一階段沒做完、跨時段接續時，也是同一句話；Kilo 會從 PROGRESS.md 的「下一步」接著做。

## 文件

| 檔案 | 內容 |
|---|---|
| `PROGRESS.md` | 進度與下一步（Kilo 每次開工先讀這份） |
| `docs/開發規格_v1.md` | 開發規格、各階段提示詞、時段規則 |
| `docs/E1E2_環境準備提示詞.md` | 開發前環境準備（WD14 Tagger、.venv） |
| `docs/S1_提示詞.md` | S1：核心層（工作流抽取、comfy_client、runner） |
| `docs/S1.1_修正提示詞.md` | S1.1：comfy_client 三個問題修正（S2 之前做） |
| `docs/S2.1_修正提示詞.md` | S2.1：S2 審查的 4 個問題修正（S3 之前做） |
| `docs/S1_驗收清單.md` | S1 完成後的檢查項目 |
| `docs/S2_提示詞.md` | S2：主視窗、文生圖、圖生圖、成人模式（qt-material 主題＋QtAwesome 圖示） |
| `docs/S3_提示詞.md` | S3：換臉（FaceFusion，圖片和影片） |
| `docs/S4_提示詞.md` | S4：反推提示詞（WD14） |
| `docs/S5_提示詞.md` | S5：歷史、佇列、Preset、LoRA、局部重繪、放大（5 個子任務） |
| `docs/S7_UI重新設計提示詞.md` | S7：UI 重新設計（左側導覽＋深色現代風＋參數精簡＋大預覽） |
| `docs/S8_畫質修正提示詞.md` | S8：畫質修正（高 DPI、反向提示詞、圖生圖裁切、模型專屬設定） |
| `docs/S9_P2功能提示詞.md` | S9：系統匣通知、提示詞輔助、XY 比較、批次反推 |
| `docs/批次執行提示詞_v2.md` | 批次 v2：S8 → S9 一次跑完（可排程） |
| `docs/S10_穩定性修正提示詞.md` | S10：全模型批次過濾、ComfyClient 任務隔離、關閉流程、程序管理、小問題修正 |
| `docs/批次執行提示詞_v3.md` | 批次 v3：S10-1 → S10-5 一次跑完（離峰排程） |
| `docs/共用規則.md` | 時段、安裝位置、程式慣例（每階段都適用） |
| `docs/WD14_手動下載.md` | WD14 標籤模型手動下載與續傳（節點自動下載逾時時使用） |
| `docs/功能需求.md` | 完整功能清單與優先度 |
| `docs/開源套用對照.md` | 各功能對應的開源資源 |
