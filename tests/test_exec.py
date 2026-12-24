# Copyright (c) 2026 Rackslab
#
# This file is part of FireHPC.
#
# SPDX-License-Identifier: GPL-3.0-or-later

import contextlib
import io
import logging
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from firehpc.errors import FireHPCRuntimeError
from firehpc.cluster import clusters_list
from firehpc.exec import MIN_USERS, FireHPCExec
from firehpc.hosts import close_hosts
from firehpc.settings import REMOTE_ENV_VAR, ClusterSettings
from firehpc.state import ClusterState, UserState


class TestSetupLogger(unittest.TestCase):
    def setUp(self):
        root = logging.getLogger()
        self.addCleanup(root.setLevel, root.level)
        self.addCleanup(setattr, root, "handlers", root.handlers)
        root.handlers = []

    def logs(self, *args):
        """Return the messages logged on stderr with the given CLI arguments."""
        cli = FireHPCExec.__new__(FireHPCExec)
        cli.args = cli._parser().parse_args([*args, "list"])
        logging.getLogger().handlers = []
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            cli._setup_logger()
            for name in ("firehpc.test", "otherlib.test"):
                logging.getLogger(name).info("%s info", name)
                logging.getLogger(name).debug("%s debug", name)
        return [
            message
            for message in (
                "firehpc.test info",
                "firehpc.test debug",
                "otherlib.test info",
                "otherlib.test debug",
            )
            if message in stderr.getvalue()
        ]

    def test_default(self):
        self.assertEqual(self.logs(), ["firehpc.test info"])

    def test_debug(self):
        self.assertEqual(
            self.logs("--debug"), ["firehpc.test info", "firehpc.test debug"]
        )

    def test_show_libs_logs(self):
        self.assertEqual(
            self.logs("--show-libs-logs"), ["firehpc.test info", "otherlib.test info"]
        )

    def test_show_libs_logs_debug(self):
        self.assertEqual(
            self.logs("--debug", "--show-libs-logs"),
            [
                "firehpc.test info",
                "firehpc.test debug",
                "otherlib.test info",
                "otherlib.test debug",
            ],
        )


class TestArgs(unittest.TestCase):
    def parse_args(self, args):
        cli = FireHPCExec.__new__(FireHPCExec)
        return cli._parser().parse_args(args)

    def parse_deploy(self, args):
        return self.parse_args(
            ["deploy", "--os", "debian13", "--cluster", "hpc", *args]
        )

    def test_deploy_defaults(self):
        args = self.parse_deploy([])
        self.assertEqual(args.action, "deploy")
        self.assertEqual(args.users, 10)
        self.assertIsNone(args.users_from)

    def test_users_custom_count(self):
        args = self.parse_deploy(["--users", "20"])
        self.assertEqual(args.users, 20)

    def test_users_below_minimum(self):
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stderr(io.StringIO()):
                self.parse_deploy(["--users", str(MIN_USERS - 1)])

    def test_users_minimum_accepted(self):
        args = self.parse_deploy(["--users", str(MIN_USERS)])
        self.assertEqual(args.users, MIN_USERS)

    def test_os_per_tag(self):
        self.assertEqual(self.parse_deploy([]).os_per_tag, [])
        args = self.parse_deploy(
            ["--os-per-tag", "service=rocky9", "--os-per-tag", "gpu=debian12"]
        )
        self.assertEqual(args.os_per_tag, [("service", "rocky9"), ("gpu", "debian12")])

    def test_os_per_tag_invalid(self):
        for value in ("service", "=rocky9", "service="):
            with self.subTest(value=value):
                with self.assertRaises(SystemExit):
                    with contextlib.redirect_stderr(io.StringIO()):
                        self.parse_deploy(["--os-per-tag", value])


class TestRemoteArgs(unittest.TestCase):
    def parse_args(self, args):
        cli = FireHPCExec.__new__(FireHPCExec)
        return cli._parser().parse_args(args)

    def test_remote_exec(self):
        args = self.parse_args(
            ["--remote", "server", "remote", "exec", "--", "machinectl", "--version"]
        )
        self.assertEqual(args.remote, "server")
        self.assertEqual(args.remote_action, "exec")
        self.assertEqual(args.cmd, ["--", "machinectl", "--version"])

    def test_remote_transfers(self):
        for action in ("upload", "download"):
            with self.subTest(action=action):
                args = self.parse_args(["remote", action, "/src", "/dst"])
                self.assertEqual(args.remote_action, action)
                self.assertEqual((args.source, args.destination), ("/src", "/dst"))

    def test_remote_hidden_from_help(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            self.parse_args(["--help"])
        self.assertNotIn("remote}", out.getvalue())
        self.assertNotIn(",remote", out.getvalue())


class TestDeployState(unittest.TestCase):
    """Errors before deployment must not leave a cluster state."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.addCleanup(close_hosts)
        self.cli = FireHPCExec.__new__(FireHPCExec)
        self.cli.args = self.cli._parser().parse_args(
            ["--remote", "server", "deploy", "--os", "debian13", "--cluster", "hpc"]
        )
        self.cli.user_state = UserState(Path(self.tmpdir.name))
        self.cli.preferences = mock.Mock(**{"remote.host": None})
        self.cli.runtime_settings = mock.Mock()
        os_db = mock.patch("firehpc.exec.OSDatabase").start().return_value
        os_db.supported.return_value = True
        os_db.compatible_environment.return_value = "ansible-latest"
        os_db.url.return_value = "https://images.example.org/debian13.tar.xz"
        self.select_os = mock.patch("firehpc.exec.EmulatedCluster.select_os").start()
        self.addCleanup(mock.patch.stopall)
        self.state = Path(self.tmpdir.name) / "clusters" / "hpc"

    def test_unreachable_host(self):
        mock.patch.object(FireHPCExec, "_load_racksdb").start()
        mock.patch(
            "firehpc.exec.EmulatedCluster.check_host",
            side_effect=FireHPCRuntimeError("Unable to connect to remote host"),
        ).start()
        with self.assertRaises(FireHPCRuntimeError):
            self.cli._execute_deploy()
        self.assertFalse(self.state.exists())

    def test_invalid_racksdb(self):
        mock.patch.object(
            FireHPCExec, "_load_racksdb", side_effect=SystemExit(1)
        ).start()
        check_host = mock.patch("firehpc.exec.EmulatedCluster.check_host").start()
        with self.assertRaises(SystemExit):
            self.cli._execute_deploy()
        check_host.assert_not_called()
        self.assertFalse(self.state.exists())

    def test_settings_saved_after_checks(self):
        mock.patch.object(FireHPCExec, "_load_racksdb").start()
        mock.patch("firehpc.exec.EmulatedCluster.check_host").start()
        deploy = mock.patch(
            "firehpc.exec.EmulatedCluster.deploy",
            side_effect=lambda *args: self.assertTrue(
                (self.state / "settings.yml").exists()
            ),
        ).start()
        mock.patch("firehpc.exec.EmulatedCluster.conf").start()
        self.cli._execute_deploy()
        deploy.assert_called_once()

    def deploy_settings(self):
        mock.patch.object(FireHPCExec, "_load_racksdb").start()
        mock.patch("firehpc.exec.EmulatedCluster.check_host").start()
        mock.patch("firehpc.exec.EmulatedCluster.deploy").start()
        mock.patch("firehpc.exec.EmulatedCluster.conf").start()
        self.cli._execute_deploy()
        return ClusterState(self.cli.user_state, "hpc").load()

    def test_os_per_tag(self):
        self.cli.args.os_per_tag = [("service", "rocky8")]
        compatible = self.cli_os_db().compatible_environment
        compatible.return_value = "ansible-2.16"
        settings = self.deploy_settings()
        compatible.assert_called_once_with(["debian13", "rocky8"])
        self.select_os.assert_called_once_with(mock.ANY, {"service": "rocky8"})
        self.assertEqual(settings.os, "debian13")
        self.assertEqual(settings.environment, "ansible-2.16")

    def test_os_per_tag_unsupported(self):
        self.cli.args.os_per_tag = [("service", "unknown")]
        self.cli_os_db().supported.side_effect = lambda _os: _os != "unknown"
        with self.assertRaises(SystemExit):
            self.cli._execute_deploy()
        self.assertFalse(self.state.exists())

    def test_os_per_tag_duplicate(self):
        self.cli.args.os_per_tag = [("service", "rocky8"), ("service", "rocky9")]
        with self.assertRaisesRegex(FireHPCRuntimeError, "multiple OS"):
            self.cli._execute_deploy()
        self.assertFalse(self.state.exists())

    def cli_os_db(self):
        from firehpc import exec as exec_module

        return exec_module.OSDatabase.return_value


class TestClean(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.user_state = UserState(Path(self.tmpdir.name))
        self.addCleanup(mock.patch.stopall)

    def execute_clean(self, args):
        cli = FireHPCExec.__new__(FireHPCExec)
        cli.args = cli._parser().parse_args(["clean", "--cluster", "hpc", *args])
        cli.user_state = self.user_state
        cli.preferences = mock.Mock(**{"remote.host": None})
        cli.runtime_settings = mock.Mock()
        clean = mock.patch("firehpc.exec.EmulatedCluster.clean").start()
        clean_secrets = mock.patch("firehpc.exec.EmulatedCluster.clean_secrets").start()
        cli._execute_clean()
        return clean, clean_secrets

    def test_agent_command_from_preferences(self):
        cli = FireHPCExec.__new__(FireHPCExec)
        cli.args = cli._parser().parse_args(["status", "--cluster", "hpc"])
        cli.user_state = self.user_state
        cli.preferences = mock.Mock(**{"remote.agent": "/opt/firehpc-agent"})
        cli.runtime_settings = mock.Mock()
        state = ClusterState(self.user_state, "hpc")
        state.create()
        state.save(
            ClusterSettings.from_values(
                "debian13", "ansible-latest", False, remote="server"
            )
        )
        self.addCleanup(close_hosts)
        with mock.patch.dict("os.environ", {REMOTE_ENV_VAR: "server"}):
            host = cli._load_cluster("hpc").host
        self.assertEqual(host.remote, "server")
        self.assertEqual(host.agent_command, "/opt/firehpc-agent")

    def test_clean_without_settings_on_requested_host(self):
        self.addCleanup(close_hosts)
        clusters = []
        mock.patch(
            "firehpc.exec.EmulatedCluster.__init__",
            autospec=True,
            side_effect=lambda *args: clusters.append(args),
        ).start()
        with mock.patch.dict("os.environ", {REMOTE_ENV_VAR: "server"}):
            self.execute_clean([])
        self.assertEqual(clusters[0][4].remote, "server")

    def test_load_on_clusters_hosts(self):
        self.addCleanup(close_hosts)
        cli = FireHPCExec.__new__(FireHPCExec)
        cli.args = cli._parser().parse_args(["load", "local", "distant"])
        cli.user_state = self.user_state
        cli.preferences = mock.Mock()
        cli.runtime_settings = mock.Mock()
        for name, remote in (("local", None), ("distant", "server")):
            state = ClusterState(self.user_state, name)
            state.create()
            state.save(
                ClusterSettings.from_values(
                    "debian13", "ansible-latest", False, remote=remote
                )
            )
        load_clusters = mock.patch("firehpc.exec.load_clusters").start()
        cli._execute_load()
        clusters = load_clusters.call_args.args[0]
        self.assertEqual(
            [(cluster.name, cluster.host.remote) for cluster in clusters],
            [("local", None), ("distant", "server")],
        )
        # Fail when another host is explicitly requested
        load_clusters.reset_mock()
        with mock.patch.dict("os.environ", {REMOTE_ENV_VAR: "server"}):
            with self.assertRaisesRegex(
                FireHPCRuntimeError,
                "^Cluster local is deployed on local host, not on server$",
            ):
                cli._execute_load()
        load_clusters.assert_not_called()

    def test_clean_keeps_secrets_by_default(self):
        clean, clean_secrets = self.execute_clean([])
        clean.assert_called_once_with()
        clean_secrets.assert_not_called()

    def test_clean_all(self):
        clean, clean_secrets = self.execute_clean(["--all"])
        clean.assert_called_once_with()
        clean_secrets.assert_called_once_with()

    def test_list_skips_kept_secrets(self):
        deployed = ClusterState(self.user_state, "deployed")
        deployed.create()
        deployed.settings.touch()
        cleaned = ClusterState(self.user_state, "cleaned")
        cleaned.create()
        (cleaned.path / "ssh").mkdir()
        self.assertEqual(clusters_list(self.user_state.path), ["deployed"])
