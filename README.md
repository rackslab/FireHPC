# FireHPC: Instantly fire up container-based emulated HPC cluster

## Description

FireHPC is a tool designed to quickly deploy a tiny emulated HPC cluster based
on Linux containers, ready to run non-intensive MPI jobs with
[Slurm](https://slurm.schedmd.com/overview.html).

Obviously, FireHPC does not aim at performances as you get better performances
out of your computer without containers overhead.

The purposes are the following:

- Setup development, CI and tests environments
- Learn tools and software in breakable environment
- Testing and discovering new technologies in isolated environment

FireHPC aims to emulate HPC clusters with multiple distributions. It supports
running multiple emulated HPC clusters in parallel on the same host, each
cluster running in its dedicated virtual network.

The following services are automatically deployed in the emulated cluster:

- Slurm workload manager
- SlurmDBD accounting with MariaDB backend
- Slurmrestd REST API
- LDAP directory with TLS
- SSH with public keys
- OpenMPI

Additional components can be also be deployed, such as:

- [Slurm-web](https://slurm-web.com)
- Metrics stack with Prometheus, Grafana and Grafana Alloy

## Architecture

FireHPC requires Python >= 3.9.

FireHPC relies on:

- [RacksDB](https://github.com/rackslab/RacksDB) to get emulated clusters
  description.
- [`systemd-nspawn`](https://www.freedesktop.org/software/systemd/man/systemd-nspawn.html)
  containers controlled with `systemd-{networkd,machined}`
- [Ansible](https://docs.ansible.com/ansible/latest/index.html) automation tool

## Quickstart

Download and install Rackslab packages repository signing keyring:

```console
$ curl -sS https://pkgs.rackslab.io/keyring.asc | gpg --dearmor | sudo tee /usr/share/keyrings/rackslab.gpg > /dev/null
```

Create `/etc/apt/sources.list.d/rackslab.sources`:

* For Debian 12 _Bookworm_:

```
Types: deb
URIs: https://pkgs.rackslab.io/deb
Suites: bookworm
Components: main
Architectures: amd64
Signed-By: /usr/share/keyrings/rackslab.gpg
```

* For Debian 13 _Trixie_:

```
Types: deb
URIs: https://pkgs.rackslab.io/deb
Suites: trixie
Components: main
Architectures: amd64
Signed-By: /usr/share/keyrings/rackslab.gpg
```

* For Debian 14 _Forky_:

```
Types: deb
URIs: https://pkgs.rackslab.io/deb
Suites: forky
Components: main
Architectures: amd64
Signed-By: /usr/share/keyrings/rackslab.gpg
```

* For Debian _sid_:

```
Types: deb
URIs: https://pkgs.rackslab.io/deb
Suites: sid
Components: main
Architectures: amd64
Signed-By: /usr/share/keyrings/rackslab.gpg
```

Update packages database and install `firehpc`:

```console
$ sudo apt update && sudo apt install firehpc
```

Add your user in `firehpc` system group:

```console
$ sudo usermod -a -G firehpc ${USERNAME}
```

Import [hpck.it](https://hpck.it/) repository keyring to verify container images
signatures:

```console
$ curl -s https://hpck.it/keyring.asc | \
  sudo gpg --no-default-keyring --keyring=/etc/systemd/import-pubring.gpg --import
gpg: key F2EB7900E8151A0D: public key "HPCk.it team <contact@hpck.it>" imported
gpg: Total number processed: 1
gpg:               imported: 1
```

Enable and start `systemd-networkd` service:

```
$ sudo systemctl enable --now systemd-networkd.service
```

It is also recommended to increase maximum inotify instances from default 128 to
1024 for instance to avoid weird issues when starting a large number of
containers:

```console
# sysctl fs.inotify.max_user_instances=1024
```

Without this modification, the `mymachines` service is basically ignored by the
_return_ action on `resolve` service. For reference, see `nss-mymachines(8)`.

This can be made persistent with:

```console
# echo fs.inotify.max_user_instances=1024 > /etc/sysctl.d/99-firehpc.conf
```

## Usage

### Bootstrap

First, bootstrap deployment environments:

```console
$ firehpc bootstrap
```

> [!NOTE]
> This command creates multiple Python virtual environments with all versions of
> Ansible required for all supported target OS.

### Deploy

For a quick start, copy the simple example RacksDB database:

```console
$ cp /usr/share/doc/firehpc/examples/db/racksdb.yml racksdb.yml
```

This file can optionally be modified to add nodes or change hostnames.
Every node tag defines an Ansible inventory group. Nodes tagged `admin`,
`login` and `compute` form the Slurm cluster. Nodes with other tags, for
example `service`, only get base configuration (network, SSH, LDAP users
through SSSD), without Slurm. Custom Ansible variables can target these
groups.

With your regular user, run FireHPC with a cluster name and an OS in arguments.
For example:

```
$ firehpc deploy --db racksdb.yml --cluster hpc --os debian13
```

The available OS are reported by this command:

```
$ firehpc images
```

### Status

When it is deployed, check the status of the emulated cluster:

```
$ firehpc status --cluster hpc
```

This reports the started containers and the randomly generated user accounts.

### MPI

You can connect to cluster with this command:

```
$ firehpc ssh hpc
```

Connect with a generated user account on the login node:

```
$ firehpc ssh <user>@login.hpc
```

Then run MPI job in Slurm job:

> [!NOTE]
> On some OS, OpenMPI commands are not in default `PATH`. Add their directory
> in `PATH` before compiling:
>
> - `rocky8`: `/usr/lib64/openmpi/bin`
> - `opensuse15`: `/usr/lib64/mpi/gcc/openmpi4/bin`
> - `opensuse16`: `/usr/lib64/mpi/gcc/openmpi5/bin`

```
[<user>@login ~]$ curl --silent https://raw.githubusercontent.com/mpitutorial/mpitutorial/gh-pages/tutorials/mpi-hello-world/code/mpi_hello_world.c -o helloworld.c
[<user>@login ~]$ mpicc -o helloworld helloworld.c
[<user>@login ~]$ salloc -N 2
salloc: Granted job allocation 2
[<user>@login ~]$ mpirun helloworld
Hello world from processor cn1.hpc, rank 0 out of 4 processors
Hello world from processor cn1.hpc, rank 1 out of 4 processors
Hello world from processor cn2.hpc, rank 2 out of 4 processors
Hello world from processor cn2.hpc, rank 3 out of 4 processors
```

You can also try Slurm REST API:

```
[<user>@login ~]$ export $(scontrol token)
[<user>@login ~]$ curl -H "X-SLURM-USER-NAME: ${USER}" -H "X-SLURM-USER-TOKEN: ${SLURM_JWT}" http://admin:6820/slurm/v0.0.39/nodes
```

### Slurm-web

When Slurm-web is enabled, it is available at: http://admin.hpc/

### Metrics

When the metrics stack is enabled, Grafana is available at:
http://admin.hpc:3000/

Grafana is setup with a _Slurm_ dashboard showing diagrams of nodes states and
job queue by default.

### CEEMS and fake GPUs

With `ceems_enabled: true` in cluster custom variables, the
[CEEMS](https://ceems.dev) exporter is deployed on compute nodes. On nodes with
GPUs, FireHPC installs the `firehpc-nvidia-fake` package, which provides:

- `firehpc-nvidia-smi`, the subset of `nvidia-smi` that CEEMS uses to discover
  GPUs,
- `firehpc-dcgm-exporter`, a fake NVIDIA DCGM exporter on port 9400. GPUs
  allocated to Slurm jobs report activity, the other GPUs stay idle.

With `metrics_enabled: true`, Prometheus scrapes both exporters and loads the
CEEMS recording rules for NVIDIA GPUs, which give GPU metrics per job (eg.
`uuid:ceems_gpu_usage:ratio{uuid="<job id>"}`).

DCGM renamed most of its metrics in versions 4.6 and 4.7. The
`nvidia_fake_dcgm_flavor` variable selects the metric names emitted by the fake
exporter, and used in the recording rules:

- `legacy`: names and `Hostname` label of dcgm-exporter before 4.8.3,
- `4.8.4` (default): legacy names with `hostname` label, like dcgm-exporter
  4.8.3 and 4.8.4, or 4.9.0 and later with the counters CSV recommended by
  CEEMS,
- `current`: new names and units of dcgm-exporter 4.9.0 and later with its
  default counters CSV.

Slurm 26.05 and later name cgroup v2 jobs cgroups by job SLUID, which the CEEMS
exporter does not recognize
([ceems#654](https://github.com/ceems-dev/ceems/issues/654)). When CEEMS is
enabled with these Slurm versions, FireHPC sets `CgroupJobIdPaths=yes` in
`cgroup.conf` on compute nodes to keep `job_<id>` cgroups. Jobs started before
this change are not tracked by CEEMS.

CEEMS reads the CPUs and memory of jobs in their cgroups. Outside Slurm emulator
mode, FireHPC confines jobs with `TaskPlugin=task/cgroup,task/affinity` and
`ConstrainCores` and `ConstrainRAMSpace` in `cgroup.conf`. Without these
constraints, CEEMS reports all the CPUs and memory of the node for every job.
Set `slurm_task_cgroup: false` to opt out. Devices are not constrained, as all
fake GPUs are links to `/dev/null`.

Fake GPUs can also be deployed without CEEMS with `nvidia_fake_enabled: true`,
for example to test the deployment of CEEMS or DCGM exporters on GPU nodes.
With `nvidia_fake_dcgm_enabled: false`, the fake DCGM exporter is not started,
leaving port 9400 free.

Fake GPUs can have NVIDIA MIG instances, declared per RacksDB node type with
`nvidia_fake_mig_layouts`. GPUs are indexed on the node in the order of their
models, then their count. GPUs not listed stay whole:

```yaml
nvidia_fake_mig_layouts:
  gpu-mig:
  - gpu: 0
    instances: [1g.10gb, 1g.10gb, 2g.20gb, 3g.40gb]
```

Profiles are those of the GPU model in `nvidia_fake_models_profiles` (H100,
H200, A100 and RTX PRO 6000 support MIG). Each instance is a Slurm GPU GRES
typed by its profile (eg. `gpu:1g.10gb:2`), so jobs can request an instance
with `--gres=gpu:1g.10gb:1`. The fake DCGM exporter reports instances
separately, with `GPU_I_ID` and `GPU_I_PROFILE` labels, each following the job
allocated to it. As MIG instances are typed GPUs with topology, the other GPU
models of a node type with MIG need a `type` in `slurm_gpus_models_map`, with
topology. Shards are not supported on node types with MIG.

CEEMS and fake GPUs are not supported in Slurm emulator mode. The fake tools are
developed in [`utils/nvidia-fake`](utils/nvidia-fake).

### Remote host

FireHPC can deploy clusters containers on a remote host reached through SSH,
while Ansible, cluster state, RacksDB database and custom variables stay on the
local host. FireHPC must be installed on both hosts.

```
$ firehpc --remote user@server deploy --db db/racksdb.yml --cluster hpc --os debian12
```

The remote host can also be defined with `FIREHPC_REMOTE` environment variable
or in the user preferences file `~/.config/firehpc/firehpc.ini`:

```ini
[remote]
host = user@server
```

The remote host is saved in cluster settings, all other commands on this
cluster (`conf`, `status`, `ssh`, `clean`, etc) automatically use it. Please
refer to `firehpc(1)` manpage for more details.

### Clean

When you are done, you can clean up everything for a cluster with this command:

```
$ firehpc clean --cluster hpc
```

## Authors

FireHPC is developed by [Rackslab](https://rackslab.io).

## License

FireHPC is distributed under the terms of the GNU General Public License v3.0 or
later (GPLv3+).
