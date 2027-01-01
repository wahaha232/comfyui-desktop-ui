"""執行：python -m unittest discover tests（不需要 ComfyUI）"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.workflow_runner import WorkflowRunner  # noqa: E402


class FakeClient:
    def upload_image(self, path):
        return "uploaded.png"


class VideoWorkflowTest(unittest.TestCase):
    def build(self, **values):
        runner = WorkflowRunner(FakeClient(), ROOT / "workflows")
        return runner._build("video_wan22", {"positive": "貓", "length": 73, **values})

    def test_text_to_video_drops_image_loader(self):
        graph = self.build(input_image="")
        self.assertNotIn("start_image", graph["8"]["inputs"])
        self.assertNotIn("7", graph)
        self.assertEqual(graph["5"]["inputs"]["text"], "貓")
        self.assertEqual(graph["8"]["inputs"]["length"], 73)

    def test_image_to_video_keeps_image(self):
        graph = self.build(input_image="C:/a.png")
        self.assertEqual(graph["8"]["inputs"]["start_image"], ["7", 0])
        self.assertEqual(graph["7"]["inputs"]["image"], "uploaded.png")

    def test_empty_negative_keeps_builtin_default(self):
        self.assertTrue(self.build(negative=None)["6"]["inputs"]["text"])


if __name__ == "__main__":
    unittest.main()
