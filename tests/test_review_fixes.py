"""Unit tests for code-review fixes and redesigned UI/icon helpers."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.comfy_client import ComfyClient  # noqa: E402


class ComfyClientFixTests(unittest.TestCase):
    def test_list_models_handles_windows_backslashes(self):
        client = ComfyClient(
            "http://127.0.0.1:8188",
            ".",
            config={
                "exclude_models": ["bad.safetensors"],
                "adult_models": ["nsfw_*"],
            },
        )
        with patch.object(
            client,
            "_get",
            return_value=[
                r"sdxl\good.safetensors",
                r"sub\bad.safetensors",
                r"sub\NSFW_model.safetensors",
                "other/good.safetensors",
            ],
        ):
            models = client.list_models("checkpoints", adult_mode=False)
        self.assertEqual(models, [r"sdxl\good.safetensors"])

    def test_get_outputs_supports_videos_and_sanitizes_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            client = ComfyClient("http://127.0.0.1:8188", tmp)
            history = {
                "pid1": {
                    "status": {"status_str": "success"},
                    "outputs": {
                        "12": {
                            "videos": [
                                {
                                    "filename": "../../evil.mp4",
                                    "subfolder": "../video",
                                    "type": "output",
                                }
                            ]
                        }
                    },
                }
            }
            fake_resp = MagicMock()
            fake_resp.content = b"MP4DATA"
            fake_resp.raise_for_status = MagicMock()
            with patch.object(client, "_get", return_value=history), patch(
                "core.comfy_client.requests.get", return_value=fake_resp
            ):
                paths = client.get_outputs("pid1", timeout=5)
            self.assertEqual(len(paths), 1)
            saved = Path(paths[0]).resolve()
            self.assertTrue(str(saved).startswith(str(Path(tmp).resolve())))
            self.assertEqual(saved.name, "evil.mp4")
            self.assertEqual(saved.read_bytes(), b"MP4DATA")


if __name__ == "__main__":
    unittest.main()
