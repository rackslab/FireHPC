# Copyright (c) 2026 Rackslab
#
# This file is part of FireHPC.
#
# SPDX-License-Identifier: GPL-3.0-or-later

import io
import re
import xml.etree.ElementTree as ET

import pytest

from firehpc_nvidia_fake.smi import list_gpus, query_xml, run


def _parse(text):
    # Drop the DOCTYPE line, ElementTree does not need the DTD.
    return ET.fromstring("\n".join(text.splitlines()[2:]))


def test_query_xml_ceems_fields(config):
    root = _parse(query_xml(config))
    assert root.tag == "nvidia_smi_log"
    assert root.findtext("driver_version") == "570.86.15"
    assert root.findtext("attached_gpus") == "3"
    gpus = root.findall("gpu")
    assert len(gpus) == 3
    # CEEMS uses the position in the XML as GPU index.
    for position, (element, gpu) in enumerate(zip(gpus, config.gpus)):
        assert element.get("id") == gpu.pci_bus_id
        assert element.findtext("product_name") == gpu.name
        assert element.findtext("product_brand") == "NVIDIA"
        assert element.findtext("product_architecture") == "Hopper"
        assert element.findtext("mig_mode/current_mig") == "Disabled"
        assert element.findtext("gpu_virtualization_mode/virtualization_mode") == "None"
        assert element.findtext("gpu_virtualization_mode/host_vgpu_mode") == "N/A"
        assert element.findtext("uuid") == gpu.uuid
        assert element.findtext("minor_number") == str(position)
        assert element.findtext("fb_memory_usage/total") == "81559 MiB"


def test_query_xml_header(config):
    lines = query_xml(config).splitlines()
    assert lines[0] == '<?xml version="1.0" ?>'
    assert lines[1].startswith("<!DOCTYPE nvidia_smi_log")


def test_list_gpus(config):
    lines = list_gpus(config).splitlines()
    assert lines == [
        "GPU {}: {} (UUID: {})".format(gpu.index, gpu.name, gpu.uuid)
        for gpu in config.gpus
    ]


@pytest.mark.parametrize(
    "argv",
    [["--query", "--xml-format"], ["-q", "-x"], ["-qx"]],
)
def test_run_query(config_file, argv):
    out = io.StringIO()
    assert run(["--config", str(config_file)] + argv, out) == 0
    assert len(_parse(out.getvalue()).findall("gpu")) == 3


@pytest.mark.parametrize("argv", [["-L"], ["--list-gpus"]])
def test_run_list(config_file, argv):
    out = io.StringIO()
    assert run(["--config", str(config_file)] + argv, out) == 0
    assert out.getvalue().startswith("GPU 0: NVIDIA H100 80GB HBM3 (UUID: GPU-")


def test_run_summary(config_file):
    out = io.StringIO()
    assert run(["--config", str(config_file)], out) == 0
    assert "Driver Version: 570.86.15" in out.getvalue()
    assert "00000000:12:00.0" in out.getvalue()


def test_run_query_without_xml(config_file):
    assert run(["--config", str(config_file), "-q"], io.StringIO()) == 2


def test_run_unknown_option(config_file):
    with pytest.raises(SystemExit) as exc:
        run(["--config", str(config_file), "--query-gpu=name"], io.StringIO())
    assert exc.value.code != 0


def test_run_missing_config(tmp_path):
    assert run(["--config", str(tmp_path / "missing"), "-L"], io.StringIO()) == 9


# Regular expressions of the CEEMS exporter (pkg/collector/gpu.go) to parse
# nvidia-smi -L output.
FULL_GPU_RE = re.compile(r"^GPU (\d+):.*\(UUID: (GPU-[\w\-]+)\)$")
MIG_GPU_RE = re.compile(r"\s+MIG (?:.*)\s+Device\s+(\d+): \(UUID: (MIG-[\w\-]+)\)")


def test_query_xml_mig(mig_config):
    gpus = _parse(query_xml(mig_config)).findall("gpu")
    assert gpus[0].findtext("mig_mode/current_mig") == "Enabled"
    assert gpus[1].findtext("mig_mode/current_mig") == "Disabled"
    assert gpus[1].findtext("mig_devices") == "None"
    devices = gpus[0].findall("mig_devices/mig_device")
    instances = mig_config.gpus[0].mig_instances
    assert len(devices) == len(instances)
    for element, instance in zip(devices, instances):
        assert element.findtext("index") == str(instance.index)
        assert element.findtext("gpu_instance_id") == str(instance.gpu_instance_id)
        assert element.findtext("compute_instance_id") == "0"
        assert element.findtext("device_attributes/shared/multiprocessor_count") == str(
            instance.sm_count
        )
        assert element.findtext("fb_memory_usage/total") == "{} MiB".format(
            instance.memory_mib
        )


def test_list_gpus_mig(mig_config):
    lines = list_gpus(mig_config).splitlines()
    assert len(lines) == 6
    match = FULL_GPU_RE.match(lines[0])
    assert match.group(2) == mig_config.gpus[0].uuid
    for line, instance in zip(lines[1:4], mig_config.gpus[0].mig_instances):
        match = MIG_GPU_RE.match(line)
        assert match, line
        assert match.group(1) == str(instance.index)
        assert match.group(2) == instance.uuid
        assert instance.profile in line
    assert FULL_GPU_RE.match(lines[4]).group(1) == "1"


def test_run_summary_mig(mig_config_file):
    out = io.StringIO()
    assert run(["--config", str(mig_config_file)], out) == 0
    assert "MIG 3g.40gb" in out.getvalue()
