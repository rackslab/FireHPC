# Copyright (c) 2026 Rackslab
#
# This file is part of FireHPC.
#
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest
from pathlib import Path
from types import SimpleNamespace

import yaml

from firehpc.cluster import EmulatedCluster
from firehpc.errors import FireHPCRuntimeError
from firehpc.templates import Templater

HOSTS_TEMPLATE = Path(__file__).parent.parent / "conf" / "hosts.j2"


def infrastructure(*nodes):
    return SimpleNamespace(
        nodes=[SimpleNamespace(name=name, tags=tags) for name, tags in nodes]
    )


INFRASTRUCTURE = infrastructure(
    ("admin", ["admin"]),
    ("login", ["login"]),
    ("cn01", ["compute"]),
    ("cn02", ["compute", "gpu"]),
    ("srv01", ["service"]),
    ("srv02", ["service", "monitoring"]),
    ("misc", []),
)


class TestInventoryGroups(unittest.TestCase):
    def test_groups(self):
        self.assertEqual(
            EmulatedCluster._inventory_groups(INFRASTRUCTURE, False),
            {
                "admin": ["admin"],
                "login": ["login"],
                "compute": ["cn01", "cn02"],
                "gpu": ["cn02"],
                "service": ["srv01", "srv02"],
                "monitoring": ["srv02"],
            },
        )

    def test_groups_emulator(self):
        self.assertEqual(
            EmulatedCluster._inventory_groups(INFRASTRUCTURE, True),
            {
                "admin": ["admin"],
                "login": ["login"],
                "compute": ["compute"],
                "service": ["srv01", "srv02"],
                "monitoring": ["srv02"],
            },
        )

    def test_core_groups_always_defined(self):
        self.assertEqual(
            EmulatedCluster._inventory_groups(
                infrastructure(("srv", ["service"])), False
            ),
            {"admin": [], "login": [], "compute": [], "service": ["srv"]},
        )

    def test_reserved_tag(self):
        for tag in ("all", "ungrouped"):
            with self.assertRaisesRegex(FireHPCRuntimeError, "reserved"):
                EmulatedCluster._inventory_groups(
                    infrastructure(("node", [tag])), False
                )


class TestContainerNames(unittest.TestCase):
    def test_names(self):
        self.assertEqual(
            EmulatedCluster._container_names(INFRASTRUCTURE, False),
            ["admin", "login", "cn01", "cn02", "srv01", "srv02", "misc"],
        )

    def test_names_emulator(self):
        self.assertEqual(
            EmulatedCluster._container_names(INFRASTRUCTURE, True),
            ["admin", "login", "srv01", "srv02", "misc", "compute"],
        )

    def test_names_emulator_compute_node(self):
        # A node named compute without compute tag is not duplicated.
        self.assertEqual(
            EmulatedCluster._container_names(
                infrastructure(("admin", ["admin"]), ("compute", ["login"])), True
            ),
            ["admin", "compute"],
        )


class TestHostsTemplate(unittest.TestCase):
    def test_render(self):
        content = yaml.safe_load(
            Templater().frender(
                HOSTS_TEMPLATE,
                cluster="hpc",
                namespace="ns",
                groups=EmulatedCluster._inventory_groups(INFRASTRUCTURE, True),
            )
        )
        children = content["all"]["children"]
        self.assertEqual(
            list(children), ["admin", "login", "compute", "service", "monitoring"]
        )
        self.assertEqual(
            children["service"]["hosts"],
            {
                "srv01.hpc": {"ansible_host": "srv01.hpc.ns"},
                "srv02.hpc": {"ansible_host": "srv02.hpc.ns"},
            },
        )
        self.assertEqual(
            children["compute"]["hosts"],
            {"compute.hpc": {"ansible_host": "compute.hpc.ns"}},
        )

    def test_render_empty_group(self):
        content = yaml.safe_load(
            Templater().frender(
                HOSTS_TEMPLATE,
                cluster="hpc",
                namespace="ns",
                groups={"admin": ["admin"], "login": [], "compute": []},
            )
        )
        self.assertIsNone(content["all"]["children"]["login"]["hosts"])
