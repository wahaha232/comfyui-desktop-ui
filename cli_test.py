import argparse
import sys
from pathlib import Path

from core.comfy_client import ComfyClient
from core.settings import Settings
from core.workflow_runner import WorkflowRunner

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(__file__).resolve().parent
VALUE_ARGS = (
    ("negative", "neg"),
    ("ckpt", "ckpt"),
    ("seed", "seed"),
    ("steps", "steps"),
    ("cfg", "cfg"),
    ("width", "width"),
    ("height", "height"),
    ("sampler_name", "sampler"),
    ("scheduler", "scheduler"),
    ("denoise", "denoise"),
    ("input_image", "image"),
    ("target_image", "target"),
    ("source_face", "source"),
    ("blend", "blend"),
)


def main():
    parser = argparse.ArgumentParser(description="ComfyUI 桌面 UI 核心層測試 CLI")
    parser.add_argument("workflow", help="txt2img / img2img / faceswap_onnx")
    parser.add_argument("prompt", nargs="?", default="")
    parser.add_argument("--neg")
    parser.add_argument("--ckpt")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--steps", type=int)
    parser.add_argument("--cfg", type=float)
    parser.add_argument("--w", type=int, dest="width")
    parser.add_argument("--h", type=int, dest="height")
    parser.add_argument("--sampler")
    parser.add_argument("--scheduler")
    parser.add_argument("--denoise", type=float)
    parser.add_argument("--image")
    parser.add_argument("--target")
    parser.add_argument("--source")
    parser.add_argument("--blend", type=float)
    parser.add_argument("--adult", action="store_true")
    parser.add_argument("--save-preview", action="store_true")
    args = parser.parse_args()

    settings = Settings()
    client = ComfyClient(settings.get("comfy_url"), settings.get("output_dir"), settings.values)
    runner = WorkflowRunner(client, BASE / "workflows")

    values = {}
    if args.prompt:
        values["positive"] = args.prompt
    for key, attr in VALUE_ARGS:
        value = getattr(args, attr)
        if value is not None:
            values[key] = value

    def on_progress(value, maximum, node_id):
        print(f"\r進度 node {node_id}: {value}/{maximum}", end="", flush=True)

    last_preview = {}

    def on_preview(data):
        last_preview["data"] = data

    try:
        paths = runner.run(
            args.workflow,
            values,
            adult_mode=args.adult,
            on_progress=on_progress,
            on_preview=on_preview,
        )
    except Exception as exc:
        print(f"\n失敗：{exc}")
        raise SystemExit(1)

    print()
    for path in paths:
        print(f"輸出圖片：{path}")

    if args.save_preview:
        data = last_preview.get("data")
        if not data:
            print("沒有收到預覽影格")
            raise SystemExit(1)
        dest = Path(settings.get("output_dir")) / "_preview_last.jpg"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        print(f"預覽圖：{dest}")


if __name__ == "__main__":
    main()

