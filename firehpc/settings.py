# Copyright (c) 2023-2025 Rackslab
#
# This file is part of FireHPC.
#
# SPDX-License-Identifier: GPL-3.0-or-later

import configparser
import logging
import dataclasses
import os
from pathlib import Path
import typing as t

# RFL.settings uses urllib.parse without importing this submodule, see:
# https://github.com/rackslab/RFL/issues/121
import urllib.parse  # noqa: F401

from rfl.settings import RuntimeSettings
from rfl.settings.errors import SettingsError

from .errors import FireHPCRuntimeError

logger = logging.getLogger(__name__)

# Definitions of settings, with their default values
SETTINGS_DEFINITION = Path("/usr/share/firehpc/firehpc.yml")
PREFERENCES_DEFINITION = Path("/usr/share/firehpc/preferences.yml")
# Optional site specific configuration file
SITE_SETTINGS = Path("/etc/firehpc/firehpc.ini")


def default_preferences_path() -> Path:
    """Returns the default path to the user preferences file, through
    XDG_CONFIG_HOME environment variable if it is set."""
    return (
        Path(os.getenv("XDG_CONFIG_HOME", "~/.config")).expanduser()
        / "firehpc"
        / "firehpc.ini"
    )


def _load_settings(definition: Path, path: Path) -> RuntimeSettings:
    """Load settings definition, overridden by optional INI file."""
    logger.debug("Loading settings definition file %s", definition)
    try:
        settings = RuntimeSettings.yaml_definition(definition)
    except SettingsError as err:
        raise FireHPCRuntimeError(
            f"Unable to load settings definition {definition}: {err}"
        ) from err
    if path.exists():
        logger.debug("Loading configuration file %s", path)
        try:
            settings.override_ini(path)
        # Interpolation errors are not converted by RFL.settings, see:
        # https://github.com/rackslab/RFL/issues/122
        except (SettingsError, configparser.Error) as err:
            raise FireHPCRuntimeError(
                f"Unable to load configuration file {path}: {err}"
            ) from err
    return settings


def load_runtime_settings() -> RuntimeSettings:
    """Return settings overridden by optional site specific configuration file."""
    return _load_settings(SETTINGS_DEFINITION, SITE_SETTINGS)


def load_user_preferences(path: t.Optional[Path] = None) -> RuntimeSettings:
    """Return user preferences from optional user configuration file."""
    return _load_settings(PREFERENCES_DEFINITION, path or default_preferences_path())


REMOTE_ENV_VAR = "FIREHPC_REMOTE"


def explicit_remote(args) -> t.Optional[str]:
    """Return the remote host explicitly requested with command line arguments or
    environment variable, or None. An empty string means local host has been
    explicitly requested."""
    if getattr(args, "local", False):
        return ""
    if getattr(args, "remote", None):
        return args.remote
    return os.getenv(REMOTE_ENV_VAR)


def resolve_remote(args, preferences: RuntimeSettings) -> t.Optional[str]:
    """Return the remote host to use for new clusters, with the following
    precedence: command line arguments, environment variable, user preferences.
    Returns None when local host must be used."""
    remote = explicit_remote(args)
    if remote is None:
        remote = preferences.remote.host
    return remote or None


def optional_absolute_path(path: t.Optional[t.Union[Path, str]]) -> t.Optional[Path]:
    if path is None:
        return None
    if isinstance(path, str):
        path = Path(path)
    return path.absolute()


def optional_path(path: t.Optional[str]) -> t.Optional[Path]:
    if path is None:
        return None
    return Path(path)


@dataclasses.dataclass
class ClusterRacksDBSettings:
    db: t.Optional[Path] = None
    schema: t.Optional[Path] = None

    @classmethod
    def deserialize(cls, content: t.Optional[dict[str, str]]):
        if not content:
            return cls()
        return cls(
            optional_absolute_path(content.get("db")),
            optional_absolute_path(content.get("schema")),
        )

    def update_from_args(self, args):
        if args.db:
            self.db = optional_absolute_path(args.db)
        if args.schema:
            self.schema = optional_absolute_path(args.schema)

    def serialize(self):
        if self.db is None and self.schema is None:
            return None
        result = {}
        if self.db:
            result["db"] = str(self.db)
        if self.schema:
            result["schema"] = str(self.schema)
        return result


@dataclasses.dataclass
class ClusterSettings:
    os: str
    environment: str
    slurm_emulator: bool
    racksdb: ClusterRacksDBSettings
    custom: t.Optional[Path] = None
    remote: t.Optional[str] = None
    # OS of containers selected at deployment, indexed by container name
    containers_os: dict[str, str] = dataclasses.field(default_factory=dict)

    @classmethod
    def from_values(
        cls,
        os: str,
        environment: str,
        slurm_emulator: bool,
        db: t.Optional[t.Union[Path, str]] = None,
        schema: t.Optional[t.Union[Path, str]] = None,
        custom: t.Optional[t.Union[Path, str]] = None,
        remote: t.Optional[str] = None,
    ):
        return cls(
            os,
            environment,
            slurm_emulator,
            ClusterRacksDBSettings(
                optional_absolute_path(db), optional_absolute_path(schema)
            ),
            optional_absolute_path(custom),
            remote or None,
        )

    @classmethod
    def deserialize(cls, content: dict[str, t.Any]):
        return cls(
            content["os"],
            content["environment"],
            content["slurm_emulator"],
            ClusterRacksDBSettings.deserialize(content.get("racksdb")),
            optional_absolute_path(content.get("custom")),
            content.get("remote") or None,
            dict(content.get("containers_os") or {}),
        )

    def container_os(self, name: str) -> str:
        """Return the OS of the given container. Containers of clusters deployed
        before OS were saved per container have the default OS."""
        return self.containers_os.get(name, self.os)

    def update_from_args(self, args):
        self.slurm_emulator = args.slurm_emulator
        if args.custom:
            self.custom = optional_absolute_path(args.custom)
        self.racksdb.update_from_args(args)

    def serialize(self):
        result = {
            "os": self.os,
            "environment": self.environment,
            "slurm_emulator": self.slurm_emulator,
        }
        racksdb = self.racksdb.serialize()
        if racksdb:
            result["racksdb"] = racksdb
        if self.custom:
            result["custom"] = str(self.custom)
        if self.remote:
            result["remote"] = self.remote
        if self.containers_os:
            result["containers_os"] = dict(self.containers_os)
        return result
