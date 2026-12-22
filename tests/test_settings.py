# Copyright (c) 2025 Rackslab
#
# This file is part of FireHPC.
#
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest
import argparse
import os
import copy
import re
import subprocess
import sys
import tempfile
from unittest import mock
from pathlib import Path

from firehpc.errors import FireHPCRuntimeError
from firehpc.settings import (
    ClusterSettings,
    ClusterRacksDBSettings,
    REMOTE_ENV_VAR,
    default_preferences_path,
    explicit_remote,
    load_runtime_settings,
    load_user_preferences,
    resolve_remote,
)

VENDOR_PATH = Path(__file__).parent.parent / "etc" / "vendor"

BASE_SETTINGS = {
    "os": "debian12",
    "environment": "ansible-latest",
    "slurm_emulator": False,
}


class TestClusterSettings(unittest.TestCase):
    def test_init(self):
        settings = ClusterSettings(
            os="debian12",
            environment="ansible-latest",
            slurm_emulator=False,
            racksdb=ClusterRacksDBSettings(),
        )
        self.assertEqual(settings.os, "debian12")
        self.assertEqual(settings.environment, "ansible-latest")
        self.assertIsInstance(settings.racksdb, ClusterRacksDBSettings)
        self.assertIsNone(settings.racksdb.db)
        self.assertIsNone(settings.racksdb.schema)
        self.assertFalse(settings.slurm_emulator)
        self.assertIsNone(settings.custom)

    def parse_args(self, args):
        parser = argparse.ArgumentParser(description="Testing argument parser")
        parser.add_argument(
            "--db",
            help="Path to RacksDB database",
            type=Path,
        )
        parser.add_argument(
            "--schema",
            help="Path to RacksDB schema",
            type=Path,
        )
        parser.add_argument(
            "-c",
            "--custom",
            help="Path of variables directories to customize FireHPC default",
            type=Path,
        )
        parser.add_argument(
            "--slurm-emulator",
            help="Enable Slurm emulator mode",
            action="store_true",
        )
        return parser.parse_args(args)

    def assertSerializing(self, settings):
        copy = ClusterSettings.deserialize(settings.serialize())
        self.assertEqual(settings.racksdb.db, copy.racksdb.db)
        self.assertEqual(settings.racksdb.schema, copy.racksdb.schema)
        self.assertEqual(settings.slurm_emulator, copy.slurm_emulator)
        self.assertEqual(settings.custom, copy.custom)

    def test_args_empty(self):
        args = self.parse_args([])
        settings = ClusterSettings.from_values(
            os="debian12",
            environment="ansible-latest",
            slurm_emulator=args.slurm_emulator,
            db=args.db,
            schema=args.schema,
            custom=args.custom,
        )
        self.assertEqual(settings.os, "debian12")
        self.assertEqual(settings.environment, "ansible-latest")
        self.assertIsNone(settings.racksdb.db)
        self.assertIsNone(settings.racksdb.schema)
        self.assertFalse(settings.slurm_emulator)
        self.assertIsNone(settings.custom)
        self.assertSerializing(settings)

    def test_args_custom(self):
        args = self.parse_args(["--custom", "/tmp/custom"])
        settings = ClusterSettings.from_values(
            os="debian12",
            environment="ansible-latest",
            slurm_emulator=args.slurm_emulator,
            db=args.db,
            schema=args.schema,
            custom=args.custom,
        )
        self.assertEqual(settings.os, "debian12")
        self.assertEqual(settings.environment, "ansible-latest")
        self.assertIsNone(settings.racksdb.db)
        self.assertIsNone(settings.racksdb.schema)
        self.assertFalse(settings.slurm_emulator)
        self.assertIsInstance(settings.custom, Path)
        self.assertEqual(str(settings.custom), "/tmp/custom")
        self.assertSerializing(settings)

    def test_args_custom_relative(self):
        cwd = os.getcwd()
        os.chdir("/tmp")
        args = self.parse_args(["--custom", "custom"])
        settings = ClusterSettings.from_values(
            os="debian12",
            environment="ansible-latest",
            slurm_emulator=args.slurm_emulator,
            db=args.db,
            schema=args.schema,
            custom=args.custom,
        )
        os.chdir(cwd)

        self.assertEqual(settings.os, "debian12")
        self.assertEqual(settings.environment, "ansible-latest")
        self.assertIsNone(settings.racksdb.db)
        self.assertIsNone(settings.racksdb.schema)
        self.assertFalse(settings.slurm_emulator)
        self.assertIsInstance(settings.custom, Path)
        self.assertEqual(str(settings.custom), "/tmp/custom")
        self.assertSerializing(settings)

    def test_args_racksdb(self):
        args = self.parse_args(["--db", "/tmp/db", "--schema", "/tmp/schema"])
        settings = ClusterSettings.from_values(
            os="debian12",
            environment="ansible-latest",
            slurm_emulator=args.slurm_emulator,
            db=args.db,
            schema=args.schema,
            custom=args.custom,
        )
        self.assertEqual(settings.os, "debian12")
        self.assertEqual(settings.environment, "ansible-latest")
        self.assertIsInstance(settings.racksdb.db, Path)
        self.assertEqual(str(settings.racksdb.db), "/tmp/db")
        self.assertIsInstance(settings.racksdb.schema, Path)
        self.assertEqual(str(settings.racksdb.schema), "/tmp/schema")
        self.assertFalse(settings.slurm_emulator)
        self.assertIsNone(settings.custom)
        self.assertSerializing(settings)

    def test_args_racksdb_relative(self):
        cwd = os.getcwd()
        os.chdir("/tmp")
        args = self.parse_args(["--db", "db", "--schema", "schema"])
        settings = ClusterSettings.from_values(
            os="debian12",
            environment="ansible-latest",
            slurm_emulator=args.slurm_emulator,
            db=args.db,
            schema=args.schema,
            custom=args.custom,
        )
        os.chdir(cwd)

        self.assertEqual(settings.os, "debian12")
        self.assertEqual(settings.environment, "ansible-latest")
        self.assertIsInstance(settings.racksdb.db, Path)
        self.assertEqual(str(settings.racksdb.db), "/tmp/db")
        self.assertIsInstance(settings.racksdb.schema, Path)
        self.assertEqual(str(settings.racksdb.schema), "/tmp/schema")
        self.assertFalse(settings.slurm_emulator)
        self.assertIsNone(settings.custom)
        self.assertSerializing(settings)

    def test_args_slurm_emulator(self):
        args = self.parse_args(["--slurm-emulator"])
        settings = ClusterSettings.from_values(
            os="debian12",
            environment="ansible-latest",
            slurm_emulator=args.slurm_emulator,
            db=args.db,
            schema=args.schema,
            custom=args.custom,
        )
        self.assertEqual(settings.os, "debian12")
        self.assertEqual(settings.environment, "ansible-latest")
        self.assertIsNone(settings.racksdb.db)
        self.assertIsNone(settings.racksdb.schema)
        self.assertTrue(settings.slurm_emulator)
        self.assertIsNone(settings.custom)
        self.assertSerializing(settings)

    def test_update_args_custom(self):
        content = copy.deepcopy(BASE_SETTINGS)
        content["custom"] = "/tmp/initial"
        settings = ClusterSettings.deserialize(content)
        self.assertIsInstance(settings.custom, Path)
        self.assertEqual(str(settings.custom), "/tmp/initial")

        args = self.parse_args(["--custom", "/tmp/from-args"])
        settings.update_from_args(args)

        # Check value has changed for custom
        self.assertIsInstance(settings.custom, Path)
        self.assertEqual(str(settings.custom), "/tmp/from-args")

        # Check values did not change for other parameters
        self.assertEqual(settings.os, "debian12")
        self.assertEqual(settings.environment, "ansible-latest")
        self.assertIsNone(settings.racksdb.db)
        self.assertIsNone(settings.racksdb.schema)
        self.assertFalse(settings.slurm_emulator)

    def test_update_args_custom_relative(self):
        content = copy.deepcopy(BASE_SETTINGS)
        content["custom"] = "/tmp/initial"
        settings = ClusterSettings.deserialize(content)
        self.assertIsInstance(settings.custom, Path)
        self.assertEqual(str(settings.custom), "/tmp/initial")

        cwd = os.getcwd()
        os.chdir("/tmp")
        args = self.parse_args(["--custom", "from-args"])
        settings.update_from_args(args)
        os.chdir(cwd)

        # Check value has changed for custom
        self.assertIsInstance(settings.custom, Path)
        self.assertEqual(str(settings.custom), "/tmp/from-args")

        # Check values did not change for other parameters
        self.assertEqual(settings.os, "debian12")
        self.assertEqual(settings.environment, "ansible-latest")
        self.assertIsNone(settings.racksdb.db)
        self.assertIsNone(settings.racksdb.schema)
        self.assertFalse(settings.slurm_emulator)

    def test_update_args_racksdb(self):
        content = copy.deepcopy(BASE_SETTINGS)
        content["racksdb"] = {"db": "/tmp/initial"}
        settings = ClusterSettings.deserialize(content)
        self.assertIsInstance(settings.racksdb.db, Path)
        self.assertEqual(str(settings.racksdb.db), "/tmp/initial")
        self.assertIsNone(settings.racksdb.schema)

        args = self.parse_args(
            ["--db", "/tmp/from-args", "--schema", "/tmp/schema-from-args"]
        )
        settings.update_from_args(args)

        # Check value has changed for racksdb parameters
        self.assertIsInstance(settings.racksdb.db, Path)
        self.assertEqual(str(settings.racksdb.db), "/tmp/from-args")
        self.assertIsInstance(settings.racksdb.schema, Path)
        self.assertEqual(str(settings.racksdb.schema), "/tmp/schema-from-args")

        # Check values did not change for other parameters
        self.assertEqual(settings.os, "debian12")
        self.assertEqual(settings.environment, "ansible-latest")
        self.assertIsNone(settings.custom)
        self.assertFalse(settings.slurm_emulator)

    def test_update_args_racksdb_relative(self):
        content = copy.deepcopy(BASE_SETTINGS)
        content["racksdb"] = {
            "db": "/tmp/initial",
        }
        settings = ClusterSettings.deserialize(content)
        self.assertIsInstance(settings.racksdb.db, Path)
        self.assertEqual(str(settings.racksdb.db), "/tmp/initial")
        self.assertIsNone(settings.racksdb.schema)

        cwd = os.getcwd()
        os.chdir("/tmp")
        args = self.parse_args(["--db", "from-args", "--schema", "schema-from-args"])
        settings.update_from_args(args)
        os.chdir(cwd)

        # Check value has changed for racksdb parameters
        self.assertIsInstance(settings.racksdb.db, Path)
        self.assertEqual(str(settings.racksdb.db), "/tmp/from-args")
        self.assertIsInstance(settings.racksdb.schema, Path)
        self.assertEqual(str(settings.racksdb.schema), "/tmp/schema-from-args")

        # Check values did not change for other parameters
        self.assertEqual(settings.os, "debian12")
        self.assertEqual(settings.environment, "ansible-latest")
        self.assertIsNone(settings.custom)
        self.assertFalse(settings.slurm_emulator)

    def test_update_args_slurm_emulator(self):
        content = copy.deepcopy(BASE_SETTINGS)
        settings = ClusterSettings.deserialize(content)
        self.assertFalse(settings.slurm_emulator)

        args = self.parse_args(["--slurm-emulator"])
        settings.update_from_args(args)

        # Check value has changed for slurm emulator
        self.assertTrue(settings.slurm_emulator)

        # Check values did not change for other parameters
        self.assertEqual(settings.os, "debian12")
        self.assertEqual(settings.environment, "ansible-latest")
        self.assertIsNone(settings.racksdb.db)
        self.assertIsNone(settings.racksdb.schema)
        self.assertIsNone(settings.custom)


class TestClusterSettingsRemote(unittest.TestCase):
    def test_default_local(self):
        settings = ClusterSettings.deserialize(copy.deepcopy(BASE_SETTINGS))
        self.assertIsNone(settings.remote)
        self.assertNotIn("remote", settings.serialize())

    def test_serialize_remote(self):
        settings = ClusterSettings.from_values(
            os="debian12",
            environment="ansible-latest",
            slurm_emulator=False,
            remote="user@server",
        )
        self.assertEqual(settings.serialize()["remote"], "user@server")
        copy_ = ClusterSettings.deserialize(settings.serialize())
        self.assertEqual(copy_.remote, "user@server")

    def test_empty_remote(self):
        settings = ClusterSettings.from_values(
            os="debian12",
            environment="ansible-latest",
            slurm_emulator=False,
            remote="",
        )
        self.assertIsNone(settings.remote)


class TestClusterSettingsContainersOS(unittest.TestCase):
    def test_containers_os(self):
        settings = ClusterSettings.from_values(
            os="rocky9", environment="ansible-latest", slurm_emulator=False
        )
        self.assertNotIn("containers_os", settings.serialize())
        settings.containers_os = {"admin": "rocky9", "srv01": "debian13"}
        copy_ = ClusterSettings.deserialize(settings.serialize())
        self.assertEqual(copy_.containers_os, settings.containers_os)
        self.assertEqual(copy_.container_os("srv01"), "debian13")

    def test_container_os_default(self):
        # Clusters deployed before OS were saved per container
        settings = ClusterSettings.deserialize(copy.deepcopy(BASE_SETTINGS))
        self.assertEqual(settings.containers_os, {})
        self.assertEqual(settings.container_os("admin"), "debian12")


class TestRuntimeSettings(unittest.TestCase):
    def setUp(self):
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        self.site = Path(tmpdir.name) / "firehpc.ini"
        self.patch("SETTINGS_DEFINITION", VENDOR_PATH / "firehpc.yml")
        self.patch("SITE_SETTINGS", self.site)

    def patch(self, name, value):
        patcher = mock.patch(f"firehpc.settings.{name}", value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def assertSiteError(self, content, regex):
        self.site.write_text(content)
        with self.assertRaisesRegex(
            FireHPCRuntimeError,
            f"^Unable to load configuration file {self.site}: {regex}",
        ):
            load_runtime_settings()

    def test_import_alone(self):
        """Check module can be imported in a new interpreter, without the modules
        already loaded by tests runner."""
        subprocess.run([sys.executable, "-c", "import firehpc.settings"], check=True)

    def test_defaults(self):
        settings = load_runtime_settings()
        self.assertEqual(settings.ansible.path, Path("/usr/share/firehpc/conf"))
        self.assertEqual(settings.ansible.args, "--diff")
        self.assertEqual(settings.os.db, Path("/usr/share/firehpc/os/db.yml"))
        self.assertEqual(
            settings.os.requirements, Path("/usr/share/firehpc/os/requirements")
        )

    def test_site_override(self):
        self.site.write_text("[ansible]\npath = /opt/conf\n\n[os]\ndb = /opt/db.yml\n")
        settings = load_runtime_settings()
        self.assertEqual(settings.ansible.path, Path("/opt/conf"))
        self.assertEqual(settings.os.db, Path("/opt/db.yml"))
        # Other parameters keep their default values
        self.assertEqual(settings.ansible.args, "--diff")
        self.assertEqual(
            settings.os.requirements, Path("/usr/share/firehpc/os/requirements")
        )

    def test_site_file(self):
        """Check provided site configuration file is valid and declares all
        parameters, commented with their default values."""
        defaults = load_runtime_settings()
        content = (VENDOR_PATH.parent / "site" / "firehpc.ini").read_text()
        self.site.write_text(content)
        load_runtime_settings()
        self.site.write_text(re.sub(r"^#(?=\w)", "", content, flags=re.MULTILINE))
        settings = load_runtime_settings()
        for section in ("ansible", "os"):
            for name, origin in getattr(settings, section)._origin.items():
                with self.subTest(section=section, name=name):
                    self.assertEqual(origin, f"site:ini:{self.site}")
                    self.assertEqual(
                        getattr(getattr(settings, section), name),
                        getattr(getattr(defaults, section), name),
                    )

    def test_unknown_section(self):
        self.assertSiteError("[fail]\npath = /opt\n", "Section fail .*")

    def test_unknown_parameter(self):
        self.assertSiteError("[os]\nfail = /opt\n", "Parameter fail .*")

    def test_malformed(self):
        self.assertSiteError("path = /opt\n", "File contains no section headers.*")

    def test_bad_interpolation(self):
        self.assertSiteError("[os]\ndb = ${fail}/db.yml\n", "Bad value substitution.*")

    def test_missing_definition(self):
        self.patch("SETTINGS_DEFINITION", Path("/nonexistent/firehpc.yml"))
        with self.assertRaisesRegex(
            FireHPCRuntimeError,
            "^Unable to load settings definition /nonexistent/firehpc.yml: .*",
        ):
            load_runtime_settings()


class TestUserPreferences(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch(
            "firehpc.settings.PREFERENCES_DEFINITION", VENDOR_PATH / "preferences.yml"
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.tmpdir = tempfile.TemporaryDirectory()
        self.path = Path(self.tmpdir.name) / "firehpc" / "firehpc.ini"

    def tearDown(self):
        self.tmpdir.cleanup()

    def write(self, content):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(content)

    def test_default_path_xdg(self):
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.tmpdir.name}):
            self.assertEqual(default_preferences_path(), self.path)

    def test_missing_file(self):
        preferences = load_user_preferences(self.path)
        self.assertIsNone(preferences.remote.host)
        self.assertEqual(preferences.remote.agent, "firehpc-agent")

    def test_remote(self):
        self.write("[remote]\nhost = user@server\nagent = /opt/bin/firehpc-agent\n")
        preferences = load_user_preferences(self.path)
        self.assertEqual(preferences.remote.host, "user@server")
        self.assertEqual(preferences.remote.agent, "/opt/bin/firehpc-agent")

    def test_empty_host(self):
        self.write("[remote]\nhost =\n")
        preferences = load_user_preferences(self.path)
        args = argparse.Namespace(remote=None, local=False)
        with mock.patch.dict(os.environ, clear=True):
            self.assertIsNone(resolve_remote(args, preferences))

    def test_unknown_parameter(self):
        self.write("[remote]\nhosts = user@server\n")
        with self.assertRaisesRegex(
            FireHPCRuntimeError,
            f"^Unable to load configuration file {self.path}: Parameter hosts .*",
        ):
            load_user_preferences(self.path)


class TestResolveRemote(unittest.TestCase):
    def setUp(self):
        self.preferences = mock.Mock(**{"remote.host": "prefs"})

    def args(self, remote=None, local=False):
        return argparse.Namespace(remote=remote, local=local)

    def test_preferences(self):
        with mock.patch.dict(os.environ, clear=True):
            self.assertIsNone(explicit_remote(self.args()))
            self.assertEqual(resolve_remote(self.args(), self.preferences), "prefs")

    def test_env_over_preferences(self):
        with mock.patch.dict(os.environ, {REMOTE_ENV_VAR: "env"}, clear=True):
            self.assertEqual(explicit_remote(self.args()), "env")
            self.assertEqual(resolve_remote(self.args(), self.preferences), "env")

    def test_args_over_env(self):
        with mock.patch.dict(os.environ, {REMOTE_ENV_VAR: "env"}, clear=True):
            self.assertEqual(
                resolve_remote(self.args(remote="cli"), self.preferences), "cli"
            )

    def test_local(self):
        with mock.patch.dict(os.environ, {REMOTE_ENV_VAR: "env"}, clear=True):
            self.assertEqual(explicit_remote(self.args(local=True)), "")
            self.assertIsNone(resolve_remote(self.args(local=True), self.preferences))

    def test_nothing(self):
        self.preferences.remote.host = None
        with mock.patch.dict(os.environ, clear=True):
            self.assertIsNone(resolve_remote(self.args(), self.preferences))
