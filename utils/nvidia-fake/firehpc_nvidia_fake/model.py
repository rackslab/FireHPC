# Copyright (c) 2026 Rackslab
#
# This file is part of FireHPC.
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Simulated activity of a fake GPU.

A GPU allocated to a job follows a bounded random walk around a workload
profile drawn from the job ID, so values look stable during a job and differ
between jobs. A GPU without job decays smoothly towards idle values.

With MIG, each instance has its own workload, drawn from the job holding the
instance. Board quantities (power, temperatures, clocks, energy) follow the
utilization of the instances weighted by their number of SMs.

Quantities are kept in base units: ratios in [0, 1], bytes, watts, joules,
hertz and degrees Celsius. The metric catalog converts them to the units of
each DCGM exporter flavor.
"""

import math
import random

# Time constants (seconds) of the exponential smoothing towards targets.
TAU_LOAD = 5.0
TAU_MEMORY = 3.0
TAU_TEMPERATURE = 30.0

# Busy GPU utilization bounds.
UTIL_MIN = 0.40
UTIL_MAX = 1.0
# Standard deviation of the random walk per sqrt(second).
WALK_SIGMA = 0.03
WALK_BOUND = 0.25

IDLE_TEMPERATURE = 30.0
MAX_TEMPERATURE_RISE = 50.0
MEMORY_TEMPERATURE_OFFSET = 4.0
SM_CLOCK_IDLE_HZ = 345e6
SM_CLOCK_MAX_HZ = 1980e6
MEMORY_CLOCK_HZ = 2619e6
FB_RESERVED_RATIO = 0.006


def _clamp(value, low, high):
    return max(low, min(high, value))


class JobProfile:
    """Workload characteristics of a job on a GPU."""

    def __init__(self, job_id, uuid):
        """uuid is the UUID of the GPU, or of the MIG instance."""
        # String seeds are hashed with SHA-512, the profile is stable across
        # runs and Python versions.
        rng = random.Random("{}:{}".format(job_id, uuid))
        self.job_id = job_id
        self.util = rng.uniform(0.55, 0.95)
        self.sm_ratio = rng.uniform(0.85, 0.98)
        self.occupancy = rng.uniform(0.25, 0.70)
        self.tensor = rng.uniform(0.10, 0.70)
        self.fp64 = rng.uniform(0.0, 0.30)
        self.fp32 = rng.uniform(0.20, 0.60)
        self.fp16 = rng.uniform(0.05, 0.50)
        self.dram = rng.uniform(0.30, 0.80)
        self.fb = rng.uniform(0.30, 0.90)
        self.pcie_tx = rng.uniform(0.5e9, 4e9)
        self.pcie_rx = rng.uniform(0.5e9, 4e9)
        self.nvlink_tx = rng.uniform(0, 20e9)
        self.nvlink_rx = rng.uniform(0, 20e9)
        # Drawn last to keep the other values of existing profiles.
        self.gr_ratio = rng.uniform(0.90, 1.0)


class LoadModel:
    """Workload of a whole GPU or of one MIG instance."""

    def __init__(self, uuid, memory_bytes, rng):
        self.uuid = uuid
        self.memory_bytes = memory_bytes
        self.rng = rng
        self.job_id = None
        self.profile = None
        self.walk = 0.0
        self.util = 0.0
        self.fb_used = 0.0

    def update(self, job_id, dt):
        if job_id != self.job_id:
            self.job_id = job_id
            self.walk = 0.0
            if job_id is not None:
                self.profile = JobProfile(job_id, self.uuid)
            # On job end, keep the last profile so that ratios derived from
            # utilization decay smoothly.

        if self.job_id is not None:
            self.walk = _clamp(
                self.walk + self.rng.gauss(0.0, WALK_SIGMA * math.sqrt(dt)),
                -WALK_BOUND,
                WALK_BOUND,
            )
            util_target = _clamp(self.profile.util + self.walk, UTIL_MIN, UTIL_MAX)
            fb_target = self.profile.fb * self.memory_bytes
        else:
            util_target = 0.0
            fb_target = 0.0

        self.util += (util_target - self.util) * _alpha(dt, TAU_LOAD)
        self.fb_used += (fb_target - self.fb_used) * _alpha(dt, TAU_MEMORY)

    def _profile_ratio(self, name):
        if self.profile is None:
            return 0.0
        return _clamp(getattr(self.profile, name) * self.util, 0.0, 1.0)

    def values(self):
        total = float(self.memory_bytes)
        # Framebuffer sizes are whole MiB, so MiB and bytes values are both
        # integers.
        mib = 2**20
        reserved = math.floor(total * FB_RESERVED_RATIO / mib) * mib
        used = math.floor(_clamp(self.fb_used, 0.0, total - reserved) / mib) * mib
        sm_active = self._profile_ratio("sm_ratio")
        if self.profile is not None:
            nvlink_tx = self.profile.nvlink_tx * self.util
            nvlink_rx = self.profile.nvlink_rx * self.util
            pcie_tx = self.profile.pcie_tx * self.util
            pcie_rx = self.profile.pcie_rx * self.util
        else:
            nvlink_tx = nvlink_rx = pcie_tx = pcie_rx = 0.0
        return {
            "util": _clamp(self.util, 0.0, 1.0),
            "memory_util": self._profile_ratio("dram"),
            "enc_util": 0.0,
            "dec_util": 0.0,
            "gr_engine_active": self._profile_ratio("gr_ratio"),
            "sm_active": sm_active,
            "sm_occupancy": _clamp(
                sm_active * (self.profile.occupancy if self.profile else 0.0), 0.0, 1.0
            ),
            "tensor_active": self._profile_ratio("tensor"),
            "fp64_active": self._profile_ratio("fp64"),
            "fp32_active": self._profile_ratio("fp32"),
            "fp16_active": self._profile_ratio("fp16"),
            "dram_active": self._profile_ratio("dram"),
            "fb_total": total,
            "fb_used": float(used),
            "fb_reserved": float(reserved),
            "fb_free": total - used - reserved,
            "pcie_tx": pcie_tx,
            "pcie_rx": pcie_rx,
            "nvlink_tx": nvlink_tx,
            "nvlink_rx": nvlink_rx,
            "nvlink_total": nvlink_tx + nvlink_rx,
            "zero": 0.0,
        }


def _alpha(dt, tau):
    return 1.0 - math.exp(-dt / tau)


class GPUModel:
    """State of one simulated GPU.

    A GPU without MIG has one load, a GPU with MIG has one load per
    instance, in the order of its instances.
    """

    def __init__(self, gpu, rng=None):
        self.gpu = gpu
        self.rng = rng if rng is not None else random.Random()
        if gpu.mig_enabled:
            self.loads = [
                LoadModel(instance.uuid, instance.memory_bytes, self.rng)
                for instance in gpu.mig_instances
            ]
            total_sms = float(sum(instance.sm_count for instance in gpu.mig_instances))
            self.weights = [
                instance.sm_count / total_sms for instance in gpu.mig_instances
            ]
        else:
            self.loads = [LoadModel(gpu.uuid, gpu.memory_bytes, self.rng)]
            self.weights = [1.0]
        self.last_time = None
        self.util = 0.0
        self.power = gpu.power_idle_w
        self.temperature = IDLE_TEMPERATURE
        self.energy = 0.0

    @property
    def job_id(self):
        return self.loads[0].job_id

    @property
    def profile(self):
        return self.loads[0].profile

    def update(self, job_ids, now):
        """Advance the simulation to time now (seconds). job_ids is the job
        holding the GPU, or None. With MIG, it is the list of jobs holding
        each instance (or None), in the order of the instances."""
        if not isinstance(job_ids, (list, tuple)):
            job_ids = [job_ids]
        if len(job_ids) != len(self.loads):
            raise ValueError(
                "{} jobs given for {} loads".format(len(job_ids), len(self.loads))
            )
        dt = 0.0 if self.last_time is None else max(0.0, now - self.last_time)
        self.last_time = now
        # Energy uses the power during the elapsed interval.
        self.energy += self.power * dt

        for load, job_id in zip(self.loads, job_ids):
            load.update(job_id, dt)

        self.util = sum(
            load.util * weight for load, weight in zip(self.loads, self.weights)
        )
        span = self.gpu.power_max_w - self.gpu.power_idle_w
        self.power = self.gpu.power_idle_w + span * 0.95 * self.util
        temperature_target = IDLE_TEMPERATURE + MAX_TEMPERATURE_RISE * (
            (self.power - self.gpu.power_idle_w) / span
        )
        self.temperature += (temperature_target - self.temperature) * _alpha(
            dt, TAU_TEMPERATURE
        )

    def values(self, load=0):
        """Return the current quantities in base units, for the GPU or for
        MIG instance at position load."""
        result = self.loads[load].values()
        power_jitter = self.rng.uniform(-0.02, 0.02) * self.gpu.power_max_w * self.util
        result.update(
            {
                "power": self.power,
                "power_instant": max(0.0, self.power + power_jitter),
                "energy": self.energy,
                "gpu_temp": self.temperature,
                "memory_temp": self.temperature + MEMORY_TEMPERATURE_OFFSET,
                "sm_clock": SM_CLOCK_IDLE_HZ
                + (SM_CLOCK_MAX_HZ - SM_CLOCK_IDLE_HZ) * min(1.0, self.util * 1.5),
                "memory_clock": MEMORY_CLOCK_HZ,
            }
        )
        return result
