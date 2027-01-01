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

    def run(self, name, values, adult_mode=False, on_progress=None, on_preview=None, task=None):
        graph = self._build(name, values, adult_mode)
        timeout = self._load(self.workflows_dir / f"{name}.map.json").get("timeout", 900)
        prompt_id = self.client.run(
            graph, on_progress=on_progress, on_preview=on_preview, timeout=timeout, task=task
        )
        return self.client.get_outputs(prompt_id)

    def run_text(self, name, values, on_progress=None, task=None):
        graph = self._build(name, values)
        prompt_id = self.client.run(graph, on_progress=on_progress, task=task)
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

        for key in ("input_image", "source_face", "target_image", "image", "mask_image"):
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

        for key, dotted in (mapping.get("optional_image") or {}).items():
            if not vals.get(key):
                node_id, section, field = dotted.split(".", 2)
                loader_id = graph[node_id][section].pop(field)[0]
                del graph[loader_id]

        self._apply_clip_and_loras(graph, vals.get("loras"), vals.get("clip_skip"))

        return graph

    def _apply_clip_and_loras(self, graph, loras, clip_skip=None):
        enabled = [
            lora
            for lora in (loras or [])
            if isinstance(lora, dict)
            and lora.get("enabled", True)
            and str(lora.get("name") or "").strip()
        ]
        try:
            clip_skip = int(clip_skip) if clip_skip else 0
        except (TypeError, ValueError):
            clip_skip = 0
        if not enabled and not clip_skip:
            return
        checkpoint_ids = [
            node_id
            for node_id, node in graph.items()
            if isinstance(node, dict) and node.get("class_type") == "CheckpointLoaderSimple"
        ]
        if not checkpoint_ids:
            return
        checkpoint_id = checkpoint_ids[0]
        numeric = [int(key) for key in graph if str(key).isdigit()]
        next_id = (max(numeric) if numeric else 0) + 1
        new_ids = set()
        model_link = [checkpoint_id, 0]
        clip_link = [checkpoint_id, 1]
        if clip_skip:
            node_id = str(next_id)
            next_id += 1
            graph[node_id] = {
                "class_type": "CLIPSetLastLayer",
                "inputs": {
                    "clip": list(clip_link),
                    "stop_at_clip_layer": -abs(clip_skip),
                },
            }
            new_ids.add(node_id)
            clip_link = [node_id, 0]
        for lora in enabled:
            node_id = str(next_id)
            next_id += 1
            weight = float(lora.get("strength_model", 1.0))
            clip_weight = float(lora.get("strength_clip", weight))
            graph[node_id] = {
                "class_type": "LoraLoader",
                "inputs": {
                    "model": list(model_link),
                    "clip": list(clip_link),
                    "lora_name": str(lora["name"]),
                    "strength_model": weight,
                    "strength_clip": clip_weight,
                },
            }
            new_ids.add(node_id)
            model_link = [node_id, 0]
            clip_link = [node_id, 1]
        for node_id, node in graph.items():
            if node_id in new_ids or node_id == checkpoint_id or not isinstance(node, dict):
                continue
            inputs = node.get("inputs") or {}
            for key, value in inputs.items():
                if not (isinstance(value, list) and len(value) == 2):
                    continue
                if str(value[0]) != str(checkpoint_id):
                    continue
                if value[1] == 0:
                    inputs[key] = list(model_link)
                elif value[1] == 1:
                    inputs[key] = list(clip_link)
