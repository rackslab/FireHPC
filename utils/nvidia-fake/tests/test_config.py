# Copyright (c) 2026 Rackslab
#
# This file is part of FireHPC.
#
# SPDX-License-Identifier: GPL-3.0-or-later

import pytest

from firehpc_nvidia_fake.config import ConfigError, load_config, parse_config


def test_load(config_file):
    config = load_config(str(config_file))
    assert config.flavor == "4.8.4"
    assert config.driver_version == "570.86.15"
    assert [gpu.index for gpu in config.gpus] == [0, 1, 2]
    assert config.gpus[0].memory_bytes == 81559 * 2**20
    assert config.gpus[2].device == "nvidia2"


def test_defaults():
    config = parse_config({})
    assert config.gpus == []
    assert config.flavor == "4.8.4"


def test_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="unable to read"):
        load_config(str(tmp_path / "missing.json"))


def test_invalid_json(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{")
    with pytest.raises(ConfigError, match="invalid JSON"):
        load_config(str(path))


def test_invalid_flavor(config_data):
    config_data["flavor"] = "5.0"
    with pytest.raises(ConfigError, match="unsupported flavor"):
        parse_config(config_data)


def test_missing_key(config_data):
    del config_data["gpus"][1]["uuid"]
    with pytest.raises(ConfigError, match="GPU #1: missing key uuid"):
        parse_config(config_data)


def test_bool_rejected(config_data):
    config_data["gpus"][0]["memory_mib"] = True
    with pytest.raises(ConfigError, match="invalid value for memory_mib"):
        parse_config(config_data)


def test_index_position(config_data):
    config_data["gpus"][1]["index"] = 5
    with pytest.raises(ConfigError, match="does not match its position"):
        parse_config(config_data)


def test_duplicate_uuid(config_data):
    config_data["gpus"][1]["uuid"] = config_data["gpus"][0]["uuid"]
    with pytest.raises(ConfigError, match="unique"):
        parse_config(config_data)


def test_power_bounds(config_data):
    config_data["gpus"][0]["power_idle_w"] = 800
    with pytest.raises(ConfigError, match="power_idle_w"):
        parse_config(config_data)


def test_no_mig(config):
    assert not any(gpu.mig_enabled for gpu in config.gpus)
    assert [(slot.index, slot.gpu.index, slot.instance) for slot in config.slots] == [
        (0, 0, None),
        (1, 1, None),
        (2, 2, None),
    ]


def test_mig_slots(mig_config):
    gpu = mig_config.gpus[0]
    assert gpu.mig_enabled
    assert not mig_config.gpus[1].mig_enabled
    assert [instance.index for instance in gpu.mig_instances] == [0, 1, 2]
    assert gpu.mig_instances[2].memory_bytes == 40192 * 2**20
    slots = [
        (
            slot.index,
            slot.gpu.index,
            slot.instance.gpu_instance_id if slot.instance else None,
        )
        for slot in mig_config.slots
    ]
    assert slots == [(0, 0, 7), (1, 0, 8), (2, 0, 2), (3, 1, None), (4, 2, None)]
    assert mig_config.slots[1].uuid == gpu.mig_instances[1].uuid
    assert mig_config.slots[3].uuid == mig_config.gpus[1].uuid
    assert mig_config.slots[0].memory_bytes == 9856 * 2**20


def test_mig_missing_key(mig_config_data):
    del mig_config_data["gpus"][0]["mig_instances"][1]["sm_count"]
    with pytest.raises(ConfigError, match="GPU #0 MIG instance #1: missing key"):
        parse_config(mig_config_data)


def test_mig_not_list(config_data):
    config_data["gpus"][0]["mig_instances"] = {}
    with pytest.raises(ConfigError, match="mig_instances must be a list"):
        parse_config(config_data)


def test_mig_duplicate_gi_id(mig_config_data):
    instances = mig_config_data["gpus"][0]["mig_instances"]
    instances[1]["gpu_instance_id"] = instances[0]["gpu_instance_id"]
    with pytest.raises(ConfigError, match="GPU instance IDs must be unique"):
        parse_config(mig_config_data)


def test_mig_duplicate_uuid(mig_config_data):
    instances = mig_config_data["gpus"][0]["mig_instances"]
    instances[1]["uuid"] = instances[0]["uuid"]
    with pytest.raises(ConfigError, match="MIG instance UUIDs must be unique"):
        parse_config(mig_config_data)


def test_mig_memory_exceeded(mig_config_data):
    mig_config_data["gpus"][0]["mig_instances"][2]["memory_mib"] = 80000
    with pytest.raises(ConfigError, match="exceeds GPU memory"):
        parse_config(mig_config_data)


def test_mig_positive_sm_count(mig_config_data):
    mig_config_data["gpus"][0]["mig_instances"][0]["sm_count"] = 0
    with pytest.raises(ConfigError, match="sm_count must be positive"):
        parse_config(mig_config_data)
