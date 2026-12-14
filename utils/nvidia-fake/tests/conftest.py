# Copyright (c) 2026 Rackslab
#
# This file is part of FireHPC.
#
# SPDX-License-Identifier: GPL-3.0-or-later

import json

import pytest

from firehpc_nvidia_fake.config import parse_config


def gpu_dict(index, name="NVIDIA H100 80GB HBM3", memory_mib=81559):
    return {
        "index": index,
        "uuid": "GPU-00000000-0000-0000-0000-00000000000{}".format(index),
        "pci_bus_id": "00000000:{:02X}:00.0".format(0x10 + index),
        "name": name,
        "architecture": "Hopper",
        "memory_mib": memory_mib,
        "power_idle_w": 70,
        "power_max_w": 700,
    }


@pytest.fixture
def config_data():
    return {
        "driver_version": "570.86.15",
        "cuda_version": "12.8",
        "flavor": "4.8.4",
        "gpus": [gpu_dict(0), gpu_dict(1), gpu_dict(2, name="NVIDIA H200")],
    }


def mig_instance_dict(gpu, gi_id, profile, memory_mib, sm_count):
    return {
        "gpu_instance_id": gi_id,
        "compute_instance_id": 0,
        "profile": profile,
        "uuid": "MIG-00000000-0000-0000-{:04d}-{:012d}".format(gpu, gi_id),
        "memory_mib": memory_mib,
        "sm_count": sm_count,
    }


@pytest.fixture
def mig_config_data(config_data):
    """Mixed node: GPU 0 with 3 MIG instances (slots 0-2), GPU 1 and 2 whole
    (slots 3 and 4)."""
    config_data["gpus"][0]["mig_instances"] = [
        mig_instance_dict(0, 7, "1g.10gb", 9856, 16),
        mig_instance_dict(0, 8, "1g.10gb", 9856, 16),
        mig_instance_dict(0, 2, "3g.40gb", 40192, 60),
    ]
    return config_data


@pytest.fixture
def mig_config(mig_config_data):
    return parse_config(mig_config_data)


@pytest.fixture
def mig_config_file(tmp_path, mig_config_data):
    path = tmp_path / "nvidia-fake.json"
    path.write_text(json.dumps(mig_config_data))
    return path


@pytest.fixture
def config(config_data):
    return parse_config(config_data)


@pytest.fixture
def config_file(tmp_path, config_data):
    path = tmp_path / "nvidia-fake.json"
    path.write_text(json.dumps(config_data))
    return path


def write_environ(proc_root, pid, environ):
    directory = proc_root / str(pid)
    directory.mkdir(parents=True)
    data = b"".join(
        "{}={}".format(key, value).encode() + b"\0" for key, value in environ.items()
    )
    (directory / "environ").write_bytes(data)
    return directory
