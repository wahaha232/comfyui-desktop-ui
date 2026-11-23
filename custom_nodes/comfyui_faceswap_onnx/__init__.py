import os

import cv2
import numpy as np
import torch
import onnxruntime as ort

MODEL_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "models",
    "faceswap",
)
YUNET_PATH = os.path.join(MODEL_DIR, "face_detection_yunet_2023mar.onnx")
ARCFACE_PATH = os.path.join(MODEL_DIR, "w600k_r50.onnx")
INSWAPPER_PATH = os.path.join(MODEL_DIR, "inswapper_128.onnx")
EMAP_PATH = os.path.join(MODEL_DIR, "inswapper_emap.npy")
HYPERSWAP_PATH = os.path.join(MODEL_DIR, "hyperswap_1a_256.onnx")

ARC_TEMPLATE = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ],
    dtype=np.float32,
)
TEMPLATE_112_V2 = np.array(
    [
        [0.34191607, 0.46157411],
        [0.65653393, 0.45983393],
        [0.50022500, 0.64050536],
        [0.37097589, 0.82469196],
        [0.63151696, 0.82325089],
    ],
    dtype=np.float32,
) * 112.0
TEMPLATE_128 = np.array(
    [
        [0.36167656, 0.40387734],
        [0.63696719, 0.40235469],
        [0.50019687, 0.56044219],
        [0.38710391, 0.72160547],
        [0.61507734, 0.72034453],
    ],
    dtype=np.float32,
) * 128.0

_CACHE = {}


def _detector():
    det = _CACHE.get("detector")
    if det is None:
        if not os.path.isfile(YUNET_PATH):
            raise RuntimeError(f"missing face detector: {YUNET_PATH}")
        det = cv2.FaceDetectorYN.create(YUNET_PATH, "", (320, 320), 0.6, 0.3, 5000)
        _CACHE["detector"] = det
    return det


def _session(path):
    key = "session:" + path
    sess = _CACHE.get(key)
    if sess is None:
        if not os.path.isfile(path):
            raise RuntimeError(f"missing model: {path}")
        sess = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
        _CACHE[key] = sess
    return sess


def _largest_face(img):
    det = _detector()
    h, w = img.shape[:2]
    det.setInputSize((w, h))
    _, faces = det.detect(img)
    if faces is None or len(faces) == 0:
        return None
    idx = int(np.argmax([float(f[2]) * float(f[3]) for f in faces]))
    f = faces[idx]
    pts = f[4:14].reshape(5, 2).astype(np.float32)
    eyes = pts[0:2][np.argsort(pts[0:2, 0])]
    mouth = pts[3:5][np.argsort(pts[3:5, 0])]
    return np.array([eyes[0], eyes[1], pts[2], mouth[0], mouth[1]], dtype=np.float32)


def _align(img, landmarks, size, template=None):
    dst = template if template is not None else ARC_TEMPLATE * (size / 112.0)
    matrix, _ = cv2.estimateAffinePartial2D(landmarks, dst, method=cv2.LMEDS)
    if matrix is None:
        return None, None
    crop = cv2.warpAffine(
        img,
        matrix,
        (size, size),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return crop, matrix


def _embedding(crop112):
    sess = _session(ARCFACE_PATH)
    blob = cv2.dnn.blobFromImage(
        crop112, 1.0 / 127.5, (112, 112), (127.5, 127.5, 127.5), swapRB=True
    )
    name = sess.get_inputs()[0].name
    emb = sess.run(None, {name: blob})[0].reshape(1, -1).astype(np.float32)
    if float(np.linalg.norm(emb)) == 0.0:
        raise RuntimeError("face embedding failed")
    return emb


def _emap():
    emap = _CACHE.get("emap")
    if emap is None:
        if not os.path.isfile(EMAP_PATH):
            raise RuntimeError(f"missing embedding matrix: {EMAP_PATH}")
        emap = np.load(EMAP_PATH)
        _CACHE["emap"] = emap
    return emap


def swap_faces(target, source, blend=0.85):
    target_landmarks = _largest_face(target)
    if target_landmarks is None:
        raise RuntimeError("target face not found")
    source_landmarks = _largest_face(source)
    if source_landmarks is None:
        raise RuntimeError("source face not found")

    source_crop, _ = _align(source, source_landmarks, 112, TEMPLATE_112_V2)
    if source_crop is None:
        raise RuntimeError("source alignment failed")
    raw_embedding = _embedding(source_crop)
    height, width = target.shape[:2]

    if os.path.isfile(HYPERSWAP_PATH):
        embedding = raw_embedding / np.linalg.norm(raw_embedding)
        target_crop, matrix = _align(target, target_landmarks, 256, TEMPLATE_128 * 2.0)
        if target_crop is None:
            raise RuntimeError("target alignment failed")
        sess = _session(HYPERSWAP_PATH)
        blob = cv2.dnn.blobFromImage(
            target_crop, 1.0 / 255.0, (256, 256), (0, 0, 0), swapRB=True
        )
        blob = (blob - 0.5) / 0.5
        outputs = sess.run(None, {"source": embedding, "target": blob})
        face = outputs[0][0].astype(np.float32)
        face = np.clip((face * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
        face = np.transpose(face, (1, 2, 0))
        face = cv2.cvtColor(face, cv2.COLOR_RGB2BGR)
        inverse = cv2.invertAffineTransform(matrix)
        warped = cv2.warpAffine(
            face,
            inverse,
            (width, height),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        )
        if len(outputs) > 1:
            mask = np.clip(outputs[1][0, 0], 0, 1)
            mask = cv2.GaussianBlur(mask, (15, 15), 0)
            full_mask = cv2.warpAffine(
                mask,
                inverse,
                (width, height),
                flags=cv2.INTER_LINEAR,
                borderValue=0,
            )
        else:
            full_mask = np.ones((height, width), np.float32)
    else:
        embedding = np.dot(raw_embedding, _emap()) / np.linalg.norm(raw_embedding)
        embedding = embedding.astype(np.float32)
        target_crop, matrix = _align(target, target_landmarks, 128, TEMPLATE_128)
        if target_crop is None:
            raise RuntimeError("target alignment failed")
        sess = _session(INSWAPPER_PATH)
        blob = cv2.dnn.blobFromImage(
            target_crop, 1.0 / 255.0, (128, 128), (0, 0, 0), swapRB=True
        )
        result = sess.run(None, {"target": blob, "source": embedding})[0]
        raw = result[0].astype(np.float32)
        if float(raw.max()) <= 1.5:
            raw *= 255.0
        face = np.clip(raw, 0, 255).astype(np.uint8)
        face = np.transpose(face, (1, 2, 0))
        face = cv2.cvtColor(face, cv2.COLOR_RGB2BGR)
        inverse = cv2.invertAffineTransform(matrix)
        warped = cv2.warpAffine(
            face,
            inverse,
            (width, height),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        )
        mask = np.zeros((128, 128), np.uint8)
        cv2.ellipse(mask, (64, 64), (52, 60), 0, 0, 360, 255, -1)
        mask = cv2.GaussianBlur(mask, (15, 15), 0)
        full_mask = cv2.warpAffine(
            mask,
            inverse,
            (width, height),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=0,
        ).astype(np.float32) / 255.0

    alpha = (full_mask.astype(np.float32) * float(blend))[..., None]
    output = warped.astype(np.float32) * alpha + target.astype(np.float32) * (1.0 - alpha)
    return np.clip(output, 0, 255).astype(np.uint8)


def _to_bgr(tensor):
    array = tensor[0].detach().cpu().numpy()
    array = np.clip(array * 255.0, 0, 255).astype(np.uint8)
    return cv2.cvtColor(array, cv2.COLOR_RGB2BGR)


def _to_tensor(image):
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    return torch.from_numpy(rgb)[None, ...]


class FaceSwapONNX:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "target": ("IMAGE",),
                "source": ("IMAGE",),
                "blend": ("FLOAT", {"default": 0.85, "min": 0.0, "max": 1.0, "step": 0.05}),
            }
        }

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "swap"
    CATEGORY = "face"

    def swap(self, target, source, blend):
        output = swap_faces(_to_bgr(target), _to_bgr(source), blend)
        return (_to_tensor(output),)


NODE_CLASS_MAPPINGS = {"FaceSwapONNX": FaceSwapONNX}
NODE_DISPLAY_NAME_MAPPINGS = {"FaceSwapONNX": "Face Swap (ONNX)"}
