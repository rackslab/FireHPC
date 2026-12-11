# Copyright (c) 2026 Rackslab
#
# This file is part of FireHPC.
#
# SPDX-License-Identifier: GPL-3.0-or-later

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import yaml

from firehpc.errors import FireHPCRuntimeError
from firehpc.os import OSDatabase

VENDOR_DB = Path(__file__).parent.parent / "etc" / "os" / "db.yml"

DB = {
    "environments": ["ansible-2.16", "ansible-latest"],
    "os": {
        "rocky8": {
            "url": "https://images/rocky8.raw.xz",
            "environment": "ansible-2.16",
        },
        "rocky9": {
            "url": "https://images/rocky9.raw.xz",
            "environment": "ansible-latest",
        },
        "debian13": {
            "url": "https://images/debian13.raw.xz",
            "environment": "ansible-latest",
        },
    },
}


class TestOSDatabase(unittest.TestCase):
    def load(self, content):
        with tempfile.NamedTemporaryFile("w", suffix=".yml") as fh:
            yaml.dump(content, fh)
            fh.flush()
            return OSDatabase(SimpleNamespace(os=SimpleNamespace(db=Path(fh.name))))

    def test_load(self):
        db = self.load(DB)
        self.assertEqual(db.environments, ["ansible-2.16", "ansible-latest"])
        self.assertTrue(db.supported("rocky9"))
        self.assertFalse(db.supported("unknown"))
        self.assertEqual(db.environment("rocky8"), "ansible-2.16")

    def test_vendor_db(self):
        db = OSDatabase(SimpleNamespace(os=SimpleNamespace(db=VENDOR_DB)))
        self.assertEqual(db.environment("rocky8"), "ansible-2.16")
        self.assertEqual(db.environment("debian13"), "ansible-latest")

    def test_legacy_format(self):
        with self.assertRaisesRegex(FireHPCRuntimeError, "must define"):
            self.load(DB["os"])

    def test_undeclared_environment(self):
        content = {"environments": ["ansible-latest"], "os": DB["os"]}
        with self.assertRaisesRegex(FireHPCRuntimeError, "not declared"):
            self.load(content)

    def test_compatible_environment_single(self):
        db = self.load(DB)
        self.assertEqual(
            db.compatible_environment(["rocky9", "debian13"]), "ansible-latest"
        )

    def test_compatible_environment_mixed(self):
        db = self.load(DB)
        self.assertEqual(
            db.compatible_environment(["debian13", "rocky8"]), "ansible-2.16"
        )

    def test_compatible_environment_order(self):
        # Order of environments in database decides.
        db = self.load({**DB, "environments": ["ansible-latest", "ansible-2.16"]})
        self.assertEqual(
            db.compatible_environment(["debian13", "rocky8"]), "ansible-latest"
        )

    def test_compatible_environment_empty(self):
        with self.assertRaises(FireHPCRuntimeError):
            self.load(DB).compatible_environment([])
