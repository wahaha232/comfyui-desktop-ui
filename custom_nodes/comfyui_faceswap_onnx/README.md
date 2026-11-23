# comfyui_faceswap_onnx

ComfyUI 用的簡易換臉節點，`FaceSwapONNX`。

## 安裝

把這個資料夾放到：

```
G:\ComfyUI\ComfyUI\custom_nodes\comfyui_faceswap_onnx
```

放置完成後重新啟動 ComfyUI。

## 必要模型

放到 `G:\ComfyUI\ComfyUI\models\faceswap\`：

| 檔案 | 用途 |
|---|---|
| `face_detection_yunet_2023mar.onnx` | 臉部偵測（YuNet） |
| `w600k_r50.onnx` | ArcFace 人臉特徵 |
| `hyperswap_1a_256.onnx` | 主要換臉模型（256px） |
| `inswapper_128.onnx` | 備援換臉模型（128px） |
| `inswapper_emap.npy` | inswapper 用的特徵轉換矩陣 |

模型不隨此倉庫提供，請自行從 FaceFusion 的 models 目錄（`.assets/models`）或 InsightFace 取得，並遵守各模型授權：

- `hyperswap_1a_256`：FaceFusion，ResearchRAIL
- `inswapper_128`：InsightFace，Non-Commercial

## 節點

- `FaceSwapONNX`
  - `target`：要被換臉的圖
  - `source`：來源臉圖片
  - `blend`：融合強度（預設 0.85）
- 有 `hyperswap_1a_256.onnx` 時使用 256px hyperswap；否則退回 `inswapper_128.onnx`。

## 授權與使用

僅限本人或已取得同意者的臉；請遵守模型授權與當地法律，不可用於未成年人或未經同意的真人。
