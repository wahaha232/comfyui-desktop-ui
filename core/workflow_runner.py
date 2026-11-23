import json
import random
from copy import deepcopy
from pathlib import Path


class WorkflowRunner:
    def __init__(self, client, workflows_dir):
        self.client = client
        self.workflows_dir = Path(workflows_dir)

    @staticmethod
    def _load(path):
        return json.loads(Path(path).read_text(encoding="utf-8"))

    @staticmethod
    def _assign(graph, dotted, value):
        node_id, section, field = dotted.split(".", 2)
        graph[node_id][section][field] = value

    @staticmethod
    def _read(graph, dotted):
        node_id, section, field = dotted.split(".", 2)
        return graph[node_id][section][field]

    def run(self, name, values, adult_mode=False, on_progress=None, on_preview=None):
        graph = self._build(name, values, adult_mode)
        prompt_id = self.client.run(graph, on_progress=on_progress, on_preview=on_preview)
        return self.client.get_outputs(prompt_id)

    def run_text(self, name, values, on_progress=None):
        graph = self._build(name, values)
        prompt_id = self.client.run(graph, on_progress=on_progress)
        entry = self.client._get(f"/history/{prompt_id}").get(prompt_id) or {}
        outputs = entry.get("outputs") or {}
        output_node = (self._load(self.workflows_dir / f"{name}.map.json").get("output_node"))
        if output_node and output_node in outputs:
            text = self._first_text(outputs[output_node])
            if text:
                return text
        for node_id in sorted(outputs):
            text = self._first_text(outputs[node_id])
            if text:
                return text
        return ""

    @staticmethod
    def _first_text(node_output):
        for value in node_output.values():
            if isinstance(value, str) and value.strip():
                return value.strip()
            if isinstance(value, (list, tuple)):
                for item in value:
                    if isinstance(item, str) and item.strip():
                        return item.strip()
        return ""

    def _build(self, name, values, adult_mode=False):
        graph = deepcopy(self._load(self.workflows_dir / f"{name}.json"))
        mapping = self._load(self.workflows_dir / f"{name}.map.json")
        fields = mapping.get("fields") or {}
        vals = dict(values or {})

        for key in ("input_image", "source_face", "target_image", "image"):
            if vals.get(key):
                vals[key] = self.client.upload_image(vals[key])

        seed_field = fields.get("seed")
        if seed_field:
            try:
                seed = int(vals.get("seed", -1))
            except (TypeError, ValueError):
                seed = -1
            if seed == -1:
                seed = random.randint(0, 2**32 - 1)
            vals["seed"] = seed

        if adult_mode:
            presets_path = self.workflows_dir / "adult_presets.json"
            if presets_path.exists():
                presets = self._load(presets_path)
                positive = presets.get("positive_suffix") or ""
                negative = presets.get("negative_suffix") or ""
                if positive and "positive" in fields:
                    base = vals.get("positive")
                    if base is None:
                        base = self._read(graph, fields["positive"])
                    vals["positive"] = base + positive
                if negative and "negative" in fields:
                    base = vals.get("negative")
                    if base is None:
                        base = self._read(graph, fields["negative"])
                    vals["negative"] = base + negative

        for key, dotted in fields.items():
            if key in vals and vals[key] is not None:
                self._assign(graph, dotted, vals[key])

        return graph
