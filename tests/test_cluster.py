# Copyright (c) 2026 Rackslab
#
# This file is part of FireHPC.
#
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest
from pathlib import Path
from types import SimpleNamespace

import yaml

from unittest import mock

from firehpc.cluster import EmulatedCluster
from firehpc.errors import FireHPCRuntimeError
from firehpc.settings import ClusterSettings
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


def settings():
    return ClusterSettings.from_values(
        os="rocky9",
        environment="ansible-latest",
        slurm_emulator=False,
    )


class TestNodeOS(unittest.TestCase):
    def test_node_os(self):
        os_per_tag = {"service": "debian13", "monitoring": "debian13"}
        for tags, expected in (
            (["compute"], "rocky9"),
            ([], "rocky9"),
            (["service"], "debian13"),
            (["service", "monitoring"], "debian13"),
        ):
            with self.subTest(tags=tags):
                self.assertEqual(
                    EmulatedCluster._node_os(tags, "rocky9", os_per_tag), expected
                )

    def test_node_os_conflict(self):
        with self.assertRaisesRegex(FireHPCRuntimeError, "different OS"):
            EmulatedCluster._node_os(
                ["service", "monitoring"],
                "rocky9",
                {"service": "debian13", "monitoring": "rocky10"},
            )


class TestContainersOS(unittest.TestCase):
    def test_os(self):
        self.assertEqual(
            EmulatedCluster._containers_os(
                INFRASTRUCTURE, False, "rocky9", {"service": "debian13"}
            ),
            {
                "admin": "rocky9",
                "login": "rocky9",
                "cn01": "rocky9",
                "cn02": "rocky9",
                "srv01": "debian13",
                "srv02": "debian13",
                "misc": "rocky9",
            },
        )

    def test_os_emulator(self):
        self.assertEqual(
            EmulatedCluster._containers_os(
                INFRASTRUCTURE,
                True,
                "rocky9",
                {"compute": "debian13", "gpu": "rocky10"},
            ),
            {
                "admin": "rocky9",
                "login": "rocky9",
                "srv01": "rocky9",
                "srv02": "rocky9",
                "misc": "rocky9",
                "compute": "debian13",
            },
        )

    def test_os_conflict(self):
        with self.assertRaisesRegex(FireHPCRuntimeError, "different OS"):
            EmulatedCluster._containers_os(
                INFRASTRUCTURE,
                False,
                "rocky9",
                {"service": "debian13", "monitoring": "rocky10"},
            )


class TestDeploy(unittest.TestCase):
    def setUp(self):
        self.provider = mock.Mock()
        self.provider.image_exists.return_value = False
        mock.patch.object(
            EmulatedCluster, "provider", new_callable=mock.PropertyMock
        ).start().return_value = self.provider
        mock.patch.object(
            EmulatedCluster, "host", new_callable=mock.PropertyMock
        ).start().return_value.is_remote = False
        self.addCleanup(mock.patch.stopall)
        self.os_db = mock.Mock()
        self.os_db.url.side_effect = lambda _os: f"https://images/node-{_os}_1.raw.xz"
        self.db = SimpleNamespace(infrastructures={"hpc": INFRASTRUCTURE})

    def cluster(self):
        return EmulatedCluster(mock.Mock(), "hpc", mock.Mock(), settings())

    def test_select_os(self):
        cluster = self.cluster()
        cluster.select_os(self.db, {"service": "debian13"})
        self.assertEqual(cluster.cluster_settings.containers_os["srv01"], "debian13")
        self.assertEqual(cluster.cluster_settings.containers_os["admin"], "rocky9")
        self.assertEqual(len(cluster.cluster_settings.containers_os), 7)

    def test_deploy(self):
        cluster = self.cluster()
        cluster.select_os(self.db, {"service": "debian13"})
        cluster.deploy(self.os_db, False, self.db)
        self.assertEqual(
            self.provider.import_image.call_args_list,
            [
                mock.call(
                    url="https://images/node-rocky9_1.raw.xz", name="node-rocky9_1"
                ),
                mock.call(
                    url="https://images/node-debian13_1.raw.xz", name="node-debian13_1"
                ),
            ],
        )
        bases = {
            call.kwargs["name"]: call.kwargs["base"]
            for call in self.provider.create_machine.call_args_list
        }
        self.assertEqual(bases["admin"], "node-rocky9_1")
        self.assertEqual(bases["srv01"], "node-debian13_1")
        self.assertEqual(bases["srv02"], "node-debian13_1")
        self.assertEqual(len(bases), 7)

    def test_select_os_conflict(self):
        cluster = self.cluster()
        with self.assertRaisesRegex(FireHPCRuntimeError, "different OS"):
            cluster.select_os(self.db, {"service": "debian13", "monitoring": "rocky10"})
        self.assertEqual(cluster.cluster_settings.containers_os, {})

    def test_status_os(self):
        self.provider.running.return_value = ["admin", "srv01"]
        mock.patch.object(
            EmulatedCluster, "users_directory", new_callable=mock.PropertyMock
        ).start()
        cluster = self.cluster()
        cluster.cluster_settings.containers_os = {
            "admin": "rocky9",
            "srv01": "debian13",
            "srv02": "debian13",
        }
        self.assertEqual(cluster.status().os, {"admin": "rocky9", "srv01": "debian13"})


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
