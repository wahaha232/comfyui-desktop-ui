# ComfyUI 桌面 UI（自用）

用 PySide6 製作的 ComfyUI 桌面程式，連線本機 ComfyUI（127.0.0.1:8188）。

- 功能：文生圖、圖生圖、反推提示詞（WD14）、換臉（FaceFusion，圖片和影片）
- 部署位置：家裡電腦 `G:\ComfyUI\desktop_ui`（本倉庫直接 clone 到這裡）
- 執行環境：`G:\ComfyUI\desktop_ui\.venv`；**所有相關檔案只安裝在 G:\ComfyUI 底下**
- 開發方式：Kilo（DeepSeek）只在離峰時段開發，進度記錄在 `PROGRESS.md`

## 家裡電腦第一次設定

```powershell
git clone https://github.com/wahaha232/comfyui-desktop-ui G:\ComfyUI\desktop_ui
```

接著依序把提示詞交給 Kilo（離峰時段）：E1E2 → S1 → S2 → S4 → S3 → S5-1～S5-5。
S1 完成後照 `docs/S1_驗收清單.md` 檢查。

## 文件

| 檔案 | 內容 |
|---|---|
| `PROGRESS.md` | 進度與下一步（Kilo 每次開工先讀這份） |
| `docs/開發規格_v1.md` | 開發規格、各階段提示詞、時段規則 |
| `docs/E1E2_環境準備提示詞.md` | 開發前環境準備（WD14 Tagger、.venv） |
| `docs/S1_驗收清單.md` | S1 完成後的檢查項目 |
| `docs/S2_提示詞.md` | S2：主視窗、文生圖、圖生圖、成人模式（qt-material 主題＋QtAwesome 圖示） |
| `docs/S3_提示詞.md` | S3：換臉（FaceFusion，圖片和影片） |
| `docs/S4_提示詞.md` | S4：反推提示詞（WD14） |
| `docs/S5_提示詞.md` | S5：歷史、佇列、Preset、LoRA、局部重繪、放大（5 個子任務） |
| `docs/共用規則.md` | 時段、安裝位置、程式慣例（每階段都適用） |
| `docs/功能需求.md` | 完整功能清單與優先度 |
| `docs/開源套用對照.md` | 各功能對應的開源資源 |
