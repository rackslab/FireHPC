# Copyright (c) 2023-2026 Rackslab
#
# This file is part of FireHPC.
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Manage OS YAML database."""

from __future__ import annotations
from typing import TYPE_CHECKING, Iterable
import logging

import yaml

from .errors import FireHPCRuntimeError

if TYPE_CHECKING:
    from .settings import RuntimeSettings

logger = logging.getLogger(__name__)


class OSDatabase:
    def __init__(self, settings: RuntimeSettings) -> OSDatabase:
        logger.debug("Loading OS database file %s", settings.os.db)
        with open(settings.os.db) as fh:
            self._load(yaml.safe_load(fh), settings.os.db)

    def _load(self, content, path) -> None:
        if (
            not isinstance(content, dict)
            or not isinstance(content.get("environments"), list)
            or not isinstance(content.get("os"), dict)
        ):
            raise FireHPCRuntimeError(
                f"OS database {path} must define environments list and os mapping"
            )
        # Deployment environments, ordered by compatibility with target OS
        self.environments: list[str] = content["environments"]
        self.content: dict[str, dict] = content["os"]
        for os, value in self.content.items():
            if value["environment"] not in self.environments:
                raise FireHPCRuntimeError(
                    f"Environment {value['environment']} of OS {os} is not "
                    f"declared in environments of OS database {path}"
                )

    def supported(self, os: str) -> bool:
        return os in self.content.keys()

    def url(self, os: str) -> str:
        return self.content[os]["url"]

    def environment(self, os: str) -> str:
        return self.content[os]["environment"]

    def compatible_environment(self, os_list: Iterable[str]) -> str:
        """Return the deployment environment compatible with all given OS: the
        first environment required by these OS in the order of the database."""
        required = {self.environment(os) for os in os_list}
        for environment in self.environments:
            if environment in required:
                return environment
        raise FireHPCRuntimeError("Unable to select deployment environment without OS")

    def __str__(self):
        result = ""
        for os, value in self.content.items():
            result += f"{os:10s}: {value['url']}\n"
        return result
