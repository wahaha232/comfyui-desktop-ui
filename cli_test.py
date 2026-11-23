import argparse
from pathlib import Path

from core.comfy_client import ComfyClient
from core.config import load_config
from core.workflow_runner import WorkflowRunner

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
    args = parser.parse_args()

    cfg = load_config()
    client = ComfyClient(cfg["comfy_url"], cfg["output_dir"], cfg)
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

    try:
        paths = runner.run(
            args.workflow,
            values,
            adult_mode=args.adult,
            on_progress=on_progress,
        )
    except Exception as exc:
        print(f"\n失敗：{exc}")
        raise SystemExit(1)

    print()
    for path in paths:
        print(f"輸出圖片：{path}")


if __name__ == "__main__":
    main()
