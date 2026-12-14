# Copyright (c) 2026 Rackslab
#
# This file is part of FireHPC.
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Load the description of the fake GPUs of the node.

The configuration file is JSON, for example:

    {
      "driver_version": "570.86.15",
      "cuda_version": "12.8",
      "flavor": "4.8.4",
      "gpus": [
        {
          "index": 0,
          "uuid": "GPU-8a1c6a52-2f05-5c3e-a4a4-0c0f1b3b7a10",
          "pci_bus_id": "00000000:10:00.0",
          "name": "NVIDIA H100 80GB HBM3",
          "architecture": "Hopper",
          "memory_mib": 81559,
          "power_idle_w": 70,
          "power_max_w": 700,
          "mig_instances": [
            {
              "gpu_instance_id": 1,
              "compute_instance_id": 0,
              "profile": "3g.40gb",
              "uuid": "MIG-1c5d0f0e-7a07-5b1c-9d4e-2b0a3c4d5e6f",
              "memory_mib": 40192,
              "sm_count": 60
            }
          ]
        }
      ]
    }

The optional mig_instances list enables MIG on the GPU. Each instance is a
slot: an allocatable device for Slurm and CEEMS. Slots are ordered by GPU,
a GPU without MIG is one slot and a GPU with MIG gives one slot per instance,
in list order. This is the order of the CEEMS exporter GPU indexes.
"""

import json

DEFAULT_CONFIG_PATH = "/etc/firehpc/nvidia-fake.json"
DEFAULT_DRIVER_VERSION = "570.86.15"
DEFAULT_CUDA_VERSION = "12.8"

FLAVOR_LEGACY = "legacy"
FLAVOR_4_8_4 = "4.8.4"
FLAVOR_CURRENT = "current"
FLAVORS = (FLAVOR_LEGACY, FLAVOR_4_8_4, FLAVOR_CURRENT)
DEFAULT_FLAVOR = FLAVOR_4_8_4


class ConfigError(Exception):
    pass


class MIGInstance:
    """Static description of one MIG instance of a fake GPU."""

    def __init__(
        self,
        index,
        gpu_instance_id,
        compute_instance_id,
        profile,
        uuid,
        memory_mib,
        sm_count,
    ):
        # Position of the instance in the GPU, the MIG device index reported
        # by nvidia-smi.
        self.index = index
        self.gpu_instance_id = gpu_instance_id
        self.compute_instance_id = compute_instance_id
        self.profile = profile
        self.uuid = uuid
        self.memory_mib = memory_mib
        self.sm_count = sm_count

    @property
    def memory_bytes(self):
        return self.memory_mib * 2**20

    def __repr__(self):
        return "MIGInstance({}, {}, {})".format(
            self.gpu_instance_id, self.profile, self.uuid
        )


class Slot:
    """Allocatable device: a whole GPU, or one MIG instance of a GPU."""

    def __init__(self, index, gpu, instance=None):
        self.index = index
        self.gpu = gpu
        self.instance = instance

    @property
    def uuid(self):
        """UUID used to seed job profiles."""
        return self.instance.uuid if self.instance else self.gpu.uuid

    @property
    def memory_bytes(self):
        return self.instance.memory_bytes if self.instance else self.gpu.memory_bytes

    def __repr__(self):
        return "Slot({}, {}, {})".format(self.index, self.gpu, self.instance)


class GPU:
    """Static description of one fake GPU."""

    def __init__(
        self,
        index,
        uuid,
        pci_bus_id,
        name,
        architecture,
        memory_mib,
        power_idle_w,
        power_max_w,
        mig_instances=None,
    ):
        self.index = index
        self.uuid = uuid
        self.pci_bus_id = pci_bus_id
        self.name = name
        self.architecture = architecture
        self.memory_mib = memory_mib
        self.power_idle_w = power_idle_w
        self.power_max_w = power_max_w
        self.mig_instances = mig_instances or []

    @property
    def mig_enabled(self):
        return len(self.mig_instances) > 0

    @property
    def memory_bytes(self):
        return self.memory_mib * 2**20

    @property
    def device(self):
        return "nvidia{}".format(self.index)

    def __repr__(self):
        return "GPU({}, {}, {})".format(self.index, self.name, self.uuid)


class Config:
    def __init__(self, gpus, driver_version, cuda_version, flavor):
        self.gpus = gpus
        self.driver_version = driver_version
        self.cuda_version = cuda_version
        self.flavor = flavor
        self.slots = []
        for gpu in gpus:
            if gpu.mig_enabled:
                for instance in gpu.mig_instances:
                    self.slots.append(Slot(len(self.slots), gpu, instance))
            else:
                self.slots.append(Slot(len(self.slots), gpu))


def _require(entry, key, kind, position):
    """position is the GPU position, or a string describing the item."""
    if not isinstance(position, str):
        position = "GPU #{}".format(position)
    if key not in entry:
        raise ConfigError("{}: missing key {}".format(position, key))
    value = entry[key]
    # bool is a subclass of int, reject it explicitly.
    if isinstance(value, bool) or not isinstance(value, kind):
        raise ConfigError("{}: invalid value for {}: {!r}".format(position, key, value))
    return value


def _mig_instance_from_dict(entry, gpu_position, index):
    position = "GPU #{} MIG instance #{}".format(gpu_position, index)
    if not isinstance(entry, dict):
        raise ConfigError("{}: entry must be an object".format(position))
    instance = MIGInstance(
        index=index,
        gpu_instance_id=_require(entry, "gpu_instance_id", int, position),
        compute_instance_id=_require(entry, "compute_instance_id", int, position),
        profile=_require(entry, "profile", str, position),
        uuid=_require(entry, "uuid", str, position),
        memory_mib=_require(entry, "memory_mib", int, position),
        sm_count=_require(entry, "sm_count", int, position),
    )
    if instance.gpu_instance_id < 0 or instance.compute_instance_id < 0:
        raise ConfigError("{}: instance IDs must not be negative".format(position))
    if instance.memory_mib <= 0:
        raise ConfigError("{}: memory_mib must be positive".format(position))
    if instance.sm_count <= 0:
        raise ConfigError("{}: sm_count must be positive".format(position))
    return instance


def _mig_instances_from_list(entries, gpu_position, gpu_memory_mib):
    if not isinstance(entries, list):
        raise ConfigError("GPU #{}: mig_instances must be a list".format(gpu_position))
    instances = [
        _mig_instance_from_dict(entry, gpu_position, index)
        for index, entry in enumerate(entries)
    ]
    ids = [instance.gpu_instance_id for instance in instances]
    if len(set(ids)) != len(ids):
        raise ConfigError(
            "GPU #{}: MIG GPU instance IDs must be unique".format(gpu_position)
        )
    if sum(instance.memory_mib for instance in instances) > gpu_memory_mib:
        raise ConfigError(
            "GPU #{}: MIG instances memory exceeds GPU memory".format(gpu_position)
        )
    return instances


def _gpu_from_dict(entry, position):
    if not isinstance(entry, dict):
        raise ConfigError("GPU #{}: entry must be an object".format(position))
    gpu = GPU(
        index=_require(entry, "index", int, position),
        uuid=_require(entry, "uuid", str, position),
        pci_bus_id=_require(entry, "pci_bus_id", str, position),
        name=_require(entry, "name", str, position),
        architecture=_require(entry, "architecture", str, position),
        memory_mib=_require(entry, "memory_mib", int, position),
        power_idle_w=float(_require(entry, "power_idle_w", (int, float), position)),
        power_max_w=float(_require(entry, "power_max_w", (int, float), position)),
    )
    if gpu.memory_mib <= 0:
        raise ConfigError("GPU #{}: memory_mib must be positive".format(position))
    if not 0 <= gpu.power_idle_w < gpu.power_max_w:
        raise ConfigError(
            "GPU #{}: power_idle_w must be >= 0 and lower than power_max_w".format(
                position
            )
        )
    gpu.mig_instances = _mig_instances_from_list(
        entry.get("mig_instances", []), position, gpu.memory_mib
    )
    return gpu


def parse_config(data):
    """Build a Config from decoded JSON data."""
    if not isinstance(data, dict):
        raise ConfigError("configuration must be an object")
    flavor = data.get("flavor", DEFAULT_FLAVOR)
    if flavor not in FLAVORS:
        raise ConfigError(
            "unsupported flavor {!r}, expected one of {}".format(
                flavor, ", ".join(FLAVORS)
            )
        )
    entries = data.get("gpus", [])
    if not isinstance(entries, list):
        raise ConfigError("gpus must be a list")
    gpus = [_gpu_from_dict(entry, position) for position, entry in enumerate(entries)]
    # Indexes must be 0..N-1 in order: Slurm and CEEMS use the position of the
    # GPU as its index.
    for position, gpu in enumerate(gpus):
        if gpu.index != position:
            raise ConfigError(
                "GPU #{}: index {} does not match its position".format(
                    position, gpu.index
                )
            )
    uuids = [gpu.uuid for gpu in gpus]
    if len(set(uuids)) != len(uuids):
        raise ConfigError("GPU UUIDs must be unique")
    mig_uuids = [instance.uuid for gpu in gpus for instance in gpu.mig_instances]
    if len(set(mig_uuids)) != len(mig_uuids) or set(mig_uuids) & set(uuids):
        raise ConfigError("MIG instance UUIDs must be unique")
    return Config(
        gpus=gpus,
        driver_version=str(data.get("driver_version", DEFAULT_DRIVER_VERSION)),
        cuda_version=str(data.get("cuda_version", DEFAULT_CUDA_VERSION)),
        flavor=flavor,
    )


def load_config(path=DEFAULT_CONFIG_PATH):
    try:
        with open(path) as fh:
            data = json.load(fh)
    except OSError as err:
        raise ConfigError("unable to read {}: {}".format(path, err))
    except ValueError as err:
        raise ConfigError("invalid JSON in {}: {}".format(path, err))
    return parse_config(data)
