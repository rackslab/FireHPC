# Copyright (c) 2026 Rackslab
#
# This file is part of FireHPC.
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of the fake GPUs Ansible filters."""

import importlib.util
import unittest
from pathlib import Path

PLUGIN_PATH = (
    Path(__file__).parent.parent / "lib" / "ansible" / "filters" / "FakeGPUsFilter.py"
)

spec = importlib.util.spec_from_file_location("fake_gpus_filter", PLUGIN_PATH)
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)

NODE_TYPE = {
    "type": "gpu-mig",
    "gpus": {"Nvidia H100": 2, "Nvidia A100": 1},
    "nodes": ["cn1"],
}
LAYOUTS = {
    "gpu-mig": [
        {"gpu": 0, "instances": ["1g.10gb", "1g.10gb", "2g.20gb", "3g.40gb"]},
        {"gpu": 2, "instances": ["7g.80gb"]},
    ]
}
MODELS_MAP = {"Nvidia H100": {"type": "h100"}, "Nvidia A100": {"type": "a100"}}
PROFILES = {
    "Nvidia H100": {
        "name": "NVIDIA H100 80GB HBM3",
        "architecture": "Hopper",
        "memory_mib": 81559,
        "power_idle_w": 70,
        "power_max_w": 700,
        "mig": {
            "slices": 7,
            "profiles": {
                "1g.10gb": {"memory_mib": 9856, "sm_count": 16},
                "2g.20gb": {"memory_mib": 19968, "sm_count": 32},
                "3g.40gb": {"memory_mib": 40192, "sm_count": 60},
                "4g.40gb": {"memory_mib": 40192, "sm_count": 64},
            },
        },
    },
    "Nvidia A100": {
        "name": "NVIDIA A100-SXM4-80GB",
        "architecture": "Ampere",
        "memory_mib": 81920,
        "power_idle_w": 55,
        "power_max_w": 400,
        "mig": {
            "slices": 7,
            "profiles": {"7g.80gb": {"memory_mib": 80896, "sm_count": 98}},
        },
    },
    "Nvidia L40S": {
        "name": "NVIDIA L40S",
        "architecture": "Ada Lovelace",
        "memory_mib": 46068,
        "power_idle_w": 35,
        "power_max_w": 350,
    },
}


class TestSlots(unittest.TestCase):
    def test_without_mig(self):
        slots = plugin.gpus_slots(
            {"type": "gpu", "gpus": {"Nvidia L40S": 2, "Nvidia H100": 1}},
            {"Nvidia H100": {"type": "h100", "topology": False}},
        )
        self.assertEqual(
            slots,
            [
                {
                    "model": "Nvidia L40S",
                    "gpu": 0,
                    "type": None,
                    "topology": True,
                    "mig": False,
                },
                {
                    "model": "Nvidia L40S",
                    "gpu": 1,
                    "type": None,
                    "topology": True,
                    "mig": False,
                },
                {
                    "model": "Nvidia H100",
                    "gpu": 2,
                    "type": "h100",
                    "topology": False,
                    "mig": False,
                },
            ],
        )

    def test_no_gpu(self):
        self.assertEqual(plugin.gpus_slots({"type": "cpu", "gpus": {}}), [])

    def test_mig(self):
        slots = plugin.gpus_slots(NODE_TYPE, MODELS_MAP, LAYOUTS)
        self.assertEqual(
            [(slot["gpu"], slot["type"], slot["mig"]) for slot in slots],
            [
                (0, "1g.10gb", True),
                (0, "1g.10gb", True),
                (0, "2g.20gb", True),
                (0, "3g.40gb", True),
                (1, "h100", False),
                (2, "7g.80gb", True),
            ],
        )
        self.assertTrue(all(slot["topology"] for slot in slots))

    def test_mig_untyped_whole_gpu(self):
        with self.assertRaisesRegex(
            plugin.AnsibleFilterError,
            "Nvidia H100 of node type gpu-mig with MIG needs a type",
        ):
            plugin.gpus_slots(NODE_TYPE, {}, LAYOUTS)

    def test_mig_whole_gpu_without_topology(self):
        models_map = {"Nvidia H100": {"type": "h100", "topology": False}}
        with self.assertRaisesRegex(plugin.AnsibleFilterError, "needs a type"):
            plugin.gpus_slots(NODE_TYPE, models_map, LAYOUTS)

    def test_mig_shards(self):
        with self.assertRaisesRegex(plugin.AnsibleFilterError, "shards"):
            plugin.gpus_slots(NODE_TYPE, MODELS_MAP, LAYOUTS, {"gpu-mig": 2})

    def test_without_layouts(self):
        # Slurm emulator mode: no layouts, so no MIG slots and no MIG checks.
        slots = plugin.gpus_slots(NODE_TYPE, {}, {}, {"gpu-mig": 2})
        self.assertEqual(
            [(slot["type"], slot["mig"]) for slot in slots], [(None, False)] * 3
        )

    def test_layout_errors(self):
        cases = [
            ({"gpu-mig": {}}, "must be a list"),
            ({"gpu-mig": ["x"]}, "must be records"),
            ({"gpu-mig": [{"gpu": "0", "instances": ["1g.10gb"]}]}, "invalid GPU"),
            ({"gpu-mig": [{"gpu": True, "instances": ["1g.10gb"]}]}, "invalid GPU"),
            ({"gpu-mig": [{"gpu": 3, "instances": ["1g.10gb"]}]}, "does not exist"),
            (
                {
                    "gpu-mig": [
                        {"gpu": 0, "instances": ["1g.10gb"]},
                        {"gpu": 0, "instances": ["1g.10gb"]},
                    ]
                },
                "more than once",
            ),
            ({"gpu-mig": [{"gpu": 0, "instances": []}]}, "non-empty"),
            ({"gpu-mig": [{"gpu": 0, "instances": ["big"]}]}, "invalid MIG profile"),
        ]
        for layouts, message in cases:
            with self.subTest(message=message):
                with self.assertRaisesRegex(plugin.AnsibleFilterError, message):
                    plugin.gpus_slots(NODE_TYPE, MODELS_MAP, layouts)

    def test_slots_map(self):
        result = plugin.gpus_slots_map(
            [NODE_TYPE, {"type": "cpu", "gpus": {}}], MODELS_MAP, LAYOUTS
        )
        self.assertEqual(list(result), ["gpu-mig", "cpu"])
        self.assertEqual(len(result["gpu-mig"]), 6)
        self.assertEqual(result["cpu"], [])


class TestGres(unittest.TestCase):
    def test_gres_mig(self):
        slots = plugin.gpus_slots(NODE_TYPE, MODELS_MAP, LAYOUTS)
        self.assertEqual(
            plugin.gpus_gres(slots),
            "gpu:1g.10gb:2,gpu:2g.20gb:1,gpu:3g.40gb:1,gpu:h100:1,gpu:7g.80gb:1",
        )

    def test_gres_models(self):
        # One entry per model, even when models share a type.
        node_type = {
            "type": "gpu",
            "gpus": {"Nvidia L40S": 2, "Nvidia V100": 1, "Nvidia H100": 1},
        }
        slots = plugin.gpus_slots(node_type, {"Nvidia H100": {"type": "h100"}})
        self.assertEqual(plugin.gpus_gres(slots), "gpu:2,gpu:1,gpu:h100:1")

    def test_types(self):
        slots_map = plugin.gpus_slots_map(
            [NODE_TYPE, {"type": "gpu", "gpus": {"Nvidia L40S": 1}}],
            MODELS_MAP,
            LAYOUTS,
        )
        self.assertEqual(
            plugin.gpus_types(slots_map),
            ["1g.10gb", "2g.20gb", "3g.40gb", "7g.80gb", "h100"],
        )


class TestConfig(unittest.TestCase):
    def _config(self, layouts=LAYOUTS, node_type=NODE_TYPE):
        return plugin.gpus_config(
            node_type, PROFILES, PROFILES["Nvidia H100"], layouts, "localhost"
        )

    def test_gpus(self):
        gpus = self._config({})
        self.assertEqual([gpu["index"] for gpu in gpus], [0, 1, 2])
        self.assertEqual(
            [gpu["pci_bus_id"] for gpu in gpus],
            ["00000000:10:00.0", "00000000:11:00.0", "00000000:12:00.0"],
        )
        self.assertEqual(gpus[2]["name"], "NVIDIA A100-SXM4-80GB")
        self.assertEqual(gpus[0]["power_max_w"], 700.0)
        self.assertTrue(all(gpu["mig_instances"] == [] for gpu in gpus))

    def test_uuids_compatible_with_ansible_to_uuid(self):
        # Values generated by Ansible to_uuid filter in nvidia-fake role
        # templates before fake_gpus_config filter.
        gpus = self._config()
        self.assertEqual(gpus[0]["uuid"], "GPU-43ef1b3e-9df2-561a-a457-0303e1b6b3ab")
        self.assertEqual(
            gpus[0]["mig_instances"][0]["uuid"],
            "MIG-d125670c-af6a-5565-82c9-a693bc3bb9eb",
        )

    def test_default_profile(self):
        gpus = self._config({}, {"type": "x", "gpus": {"Unknown": 1}})
        self.assertEqual(gpus[0]["name"], "NVIDIA H100 80GB HBM3")

    def test_mig_instances(self):
        gpus = self._config()
        self.assertEqual(
            [
                (i["gpu_instance_id"], i["profile"], i["memory_mib"], i["sm_count"])
                for i in gpus[0]["mig_instances"]
            ],
            [
                (7, "1g.10gb", 9856, 16),
                (8, "1g.10gb", 9856, 16),
                (3, "2g.20gb", 19968, 32),
                (1, "3g.40gb", 40192, 60),
            ],
        )
        self.assertEqual(gpus[1]["mig_instances"], [])
        self.assertEqual([i["gpu_instance_id"] for i in gpus[2]["mig_instances"]], [0])
        uuids = [i["uuid"] for gpu in gpus for i in gpu["mig_instances"]]
        self.assertEqual(len(set(uuids)), len(uuids))

    def test_mig_instance_id_fallback(self):
        # 4g then 3g: GI 1 is taken, 3g gets 2. A second 3g placement would
        # take the next free ID.
        layouts = {"gpu-mig": [{"gpu": 0, "instances": ["4g.40gb", "3g.40gb"]}]}
        gpus = self._config(layouts)
        self.assertEqual(
            [i["gpu_instance_id"] for i in gpus[0]["mig_instances"]], [1, 2]
        )
        layouts = {"gpu-mig": [{"gpu": 0, "instances": ["1g.10gb"] * 7}]}
        ids = [i["gpu_instance_id"] for i in self._config(layouts)[0]["mig_instances"]]
        self.assertEqual(ids, [7, 8, 9, 10, 11, 12, 13])

    def test_mig_errors(self):
        cases = [
            (
                {"gpu-mig": [{"gpu": 0, "instances": ["5g.50gb"]}]},
                NODE_TYPE,
                "unknown MIG profile 5g.50gb",
            ),
            (
                {"gpu-mig": [{"gpu": 0, "instances": ["4g.40gb", "4g.40gb"]}]},
                NODE_TYPE,
                "need 8 slices, Nvidia H100 has 7",
            ),
            (
                {"gpu": [{"gpu": 0, "instances": ["1g.10gb"]}]},
                {"type": "gpu", "gpus": {"Nvidia L40S": 1}},
                "does not support MIG",
            ),
        ]
        for layouts, node_type, message in cases:
            with self.subTest(message=message):
                with self.assertRaisesRegex(plugin.AnsibleFilterError, message):
                    self._config(layouts, node_type)


class TestFilterModule(unittest.TestCase):
    def test_filters(self):
        self.assertEqual(
            sorted(plugin.FilterModule().filters()),
            [
                "fake_gpus_config",
                "fake_gpus_gres",
                "fake_gpus_slots",
                "fake_gpus_slots_map",
                "fake_gpus_types",
            ],
        )
