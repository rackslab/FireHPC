# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [unreleased]

### Added
- images: Add rocky10, opensuse15, opensuse16 and ubuntu2604.
- conf:
  - Add pkgs.rackslab.io packages repositories by default.
  - Support GPU gres without model in Slurm configuration.
  - Enable CRB repository on EL10.
  - Install Valkey instead of Redis on EL10.
  - Support openSUSE Leap 15 and 16.
  - Support Ubuntu 26.04 LTS.
  - Support optional shard GRES with `slurm_shards_per_gpu`, a map of RacksDB
    node type id to shards per GPU. The Slurm count is that value times the
    number of GPUs on the type. Omitted types and Slurm emulator mode keep GPU
    GRES only.
  - Set `AccountingStorageTRES` for GPU GRES when Slurm accounting is enabled
    and the cluster defines GPUs.
  - Add SSL/TLS certificate for Slurm-web with internal CA.
  - Support serving Slurm-web gateway in HTTP server subfolder.
  - Add support of slurm-quota (#52).
  - Add optional OpenLDAP memberOf overlay, disabled by default (#5). Set
    `ldap_with_memberof` before the first directory bootstrap. Secondary
    groups then also use `groupOfNames` and `member`, and `posixGroup` is
    auxiliary so both classes can share an entry. Groups that do not list
    members use `organizationalRole` as their structural class.
  - Add `nvidia-fake` role to emulate NVIDIA GPUs on compute nodes, with fake
    `nvidia-smi` and DCGM exporter. `nvidia_fake_dcgm_flavor` selects
    legacy, 4.8.4 or current DCGM metric names.
  - Add optional CEEMS exporter on compute nodes with `ceems_enabled`. Nodes
    with GPUs get fake NVIDIA GPUs from `nvidia-fake` role.
  - Deploy fake NVIDIA GPUs without CEEMS with `nvidia_fake_enabled` (#69).
  - Disable fake DCGM exporter with `nvidia_fake_dcgm_enabled` (#69).
  - Add fake GPU profile for NVIDIA RTX PRO 6000 Blackwell (#73).
  - Emulate NVIDIA MIG instances on fake GPUs with `nvidia_fake_mig_layouts`,
    declared as Slurm GPU GRES typed by MIG profile (#75).
  - Scrape CEEMS and DCGM exporters with Prometheus when CEEMS is enabled,
    and load CEEMS recording rules for NVIDIA GPUs.
  - Support Slurm account coordinators with `slurm_coordinators` variable.
  - Define an Ansible inventory group for every RacksDB node tag. Nodes outside
    admin, login and compute groups only get common, SSH and SSSD roles (#71).
- utils: Add `firehpc-nvidia-fake` package with `firehpc-nvidia-smi` and
  `firehpc-dcgm-exporter` programs, to emulate NVIDIA GPUs on cluster nodes.
  DCGM metrics follow the Slurm jobs allocated to the GPUs.
- utils: Report MIG instances in `firehpc-nvidia-smi` and
  `firehpc-dcgm-exporter` (#75).
- cli: Add `deploy --update-os-image` option to force download of base OS image
  when already present on host.
- cli: Add `deploy --os-per-tag` option to deploy nodes with different OS in
  one cluster, selected by RacksDB tags (#72).
- cli: Report OS of containers in `status` command (#72).
- pkgs: Add site configuration file `firehpc.ini` with commented default values.
- conf: Support running machinectl on the host of machines through a helper
  command in machinectl connection plugin, with
  `ansible_machinectl_remote_helper` variable.
- Deploy clusters containers on a remote host through SSH with Paramiko, with
  new `--remote` and `--local` general options, `FIREHPC_REMOTE` environment
  variable and `host` parameter in `[remote]` section of new user preferences
  file `~/.config/firehpc/firehpc.ini`. Remote host is saved in cluster
  settings. Ansible, cluster state, RacksDB database and custom variables stay
  on local host.
- Add `firehpc-agent` program to run machine providers on behalf of firehpc
  running on another host.
- cli: Add `deploy --users` option to set the number of generated users (#26).
- lib: Add `deploy --users` option in bash-completion.
- docs: Mention `deploy --users` option in manpage.
- load: Add random yet realistic job names.
- lib: Add `deploy --update-os-image` option in bash-completion.
- docs: Mention `deploy --update-os-image` option in manpage.
- cli: Add `clean --all` option to also remove cluster secrets.
- lib: Add `clean --all` option in bash-completion.
- docs: Mention `clean --all` option and kept secrets in manpage.

### Changed
- core: Manage logs with RFL.log (#35).
- core: Manage settings with RFL.settings (#4).
- pkgs: Replace vendor `firehpc.ini` by `firehpc.yml` and `preferences.yml`
  settings definitions.
- core: OS database declares deployment environments in `environments` list,
  ordered by compatibility, and OS in `os` mapping.
- conf: Do not deploy Slurm, RacksDB and ClusterShell on nodes outside admin,
  login and compute groups.
- conf: Enable Slurm JWT authentication by default, slurmrestd local
  authentication fails on Slurm 25.05 and later.
- conf: Confine Slurm jobs in cgroups outside emulator mode, with
  `TaskPlugin=task/cgroup,task/affinity` in `slurm.conf` and `ConstrainCores`
  and `ConstrainRAMSpace` in `cgroup.conf`. Jobs cgroups get their allocated
  CPUs and memory, so CEEMS no longer reports the whole node. Set
  `slurm_task_cgroup` to false to opt out. `TaskPlugin` in `slurm_params`
  takes precedence. Devices are not constrained.
- pkgs: Vendor Ansible machinectl connection plugin in
  `lib/ansible/connections`, from
  [ansible-connection-machinectl](https://github.com/tomeon/ansible-connection-machinectl)
  with FireHPC modifications. It used to be injected in packages as a
  supplementary source.
- core: Containers namespace is the name of the user running FireHPC instead of
  the login name of the controlling terminal, which is not available on remote
  host.
- conf: `slurm_gpus_models_map` values are records with `type` and `topology`.
  An omitted `topology` key defaults to true. Set `topology: false` for none.
- core: Remove the per-container task limit. `TasksMax=16384` is exhausted by
  the emulator compute container, where each virtual node runs its own slurmd,
  and `pthread_create` then fails.
- core: In Slurm emulator mode, start every node except compute nodes and a
  container named `compute`. Compute nodes from the database are virtual slurmd
  instances on that container.
- conf: Run one slurmd per virtual compute node with the `slurm-emulator`
  packages. Each instance gets its own TCP port, pid file and spool directory.
- docs: Describe the Slurm emulator layout in `firehpc(1)`.
- cli: Rename `deploy --users` option to `deploy --users-from`.
- lib: Rename `deploy --users` to `deploy --users-from` in bash-completion.
- docs: Rename `deploy --users` to `deploy --users-from` in manpage.
- conf:
  - Make prometheus connect to Slurm-web agent metrics with https. The
    certificate validation is disabled because it connects to localhost (not a
    security issue then) and localhost is obviously not declared in HTTP server
    host certicate SANs.
  - Skip ensuring nginx service is started in role tasks as it can fail when
    setup with https as dependency of other role before certificate and key are
    deployed. This should be handled by handlers only.
  - Move HTTP certificate boostrap and deployment from slurm-web to nginx role.
  - Refactor _slurm_ role to create system user/group in the first place,
    before slurmquota is possibly run.
  - Move _mariadb_ dependency from _slurm_ metadata to _server_ tasks in order
    to avoid this dependency from being triggered with system user/group
    creation.
- core: Cache base OS image locally to avoid systematic download on cluster
  deployment.
- load: Submit jobs with GPU types when GPU GRES are declared with types on
  nodes.
- cli: `clean` keeps cluster secrets (SSH keys, internal CA, passwords, munge,
  Slurm and JWT keys) in cluster state directory, so that next `deploy` of a
  cluster with the same name reuses them instead of regenerating them. Cleaned
  clusters with kept secrets are not reported by `list` command.

### Fixed
- conf: Exclude Slurm packages from EPEL repositories on RedHat based
  distributions, so that Slurm is always installed from hpck.it. EPEL ships
  Fedora-style Slurm packages with the same names, which dnf installed instead
  of hpck.it packages when EPEL version was higher (eg. on EL10, without
  `sackd.service`). On clusters already deployed with EPEL Slurm packages,
  remove them (`dnf repoquery --installed --qf '%{name} %{from_repo}\n'
  'slurm*'` lists their origin) and run `firehpc conf` again with `slurm` tag
  to install hpck.it packages.
- conf: Select authselect `sssd` profile on EL10, where images select the
  `local` profile which does not enable sss in nsswitch and PAM, so that LDAP
  users are resolved.
- conf: Refresh packages repositories metadata before installing
  `firehpc-nvidia-fake` package in `nvidia-fake` role, which failed when the
  role ran alone (eg. `firehpc conf --tags ceems`) with outdated cache.
- conf: Set `CgroupJobIdPaths=yes` in Slurm `cgroup.conf` on compute nodes
  with Slurm 26.05.2 and later when CEEMS is enabled, so that CEEMS exporter
  finds jobs cgroups named `job_<id>` instead of job SLUID
  (ceems-dev/ceems#654).
- conf: Run CEEMS exporter as the `ceems` user of the packaged service
  instead of root, which crashed at startup as it failed to set ACLs on its
  configuration on read-only `/etc`.
- conf: Expose allocated GPU indexes in the environment of jobs on fake GPU
  nodes (`SLURM_JOB_GPUS`, `SLURM_STEP_GPUS` and `CUDA_VISIBLE_DEVICES`), so
  that CEEMS and the fake DCGM exporter map GPUs to jobs. Each `/dev/nvidiaN`
  is a link to `/dev/null`, as Slurm ignores GPUs without device file, and
  fake GPUs get the `nvidia_gpu_env` flag.
- nspawn: Fail with an explicit error after a timeout of 60 seconds instead
  of waiting forever when containers do not get IP addresses, and stop
  duplicating addresses found while waiting.
- nspawn: Fix IPv6 addresses of containers with bytes lower than 0x10.
- cli: Do not save cluster settings when `deploy` fails to load RacksDB database
  or to reach the cluster host, so that a failed deployment does not leave a
  cluster state behind.
- conf: Merge latest upstream updates in machinectl connection plugin, to run
  `shell` commands with `TERM=dumb` in containers so that systemd 258 and later
  do not write OSC control sequences in commands output, to import text
  converters from their current location in Ansible and to fix error paths.
- conf:
  - Pin Ansible target Python interpreter to `/usr/bin/python3` instead of
    `auto_silent`, which could select an older interpreter (eg. Python 3.13)
    without distro-packaged modules such as `python3-ldap` on debian14.
  - Load LDAP bootstrap LDIF with `ldapadd` instead of `su`+`slapadd`, which
    failed on debian14 because the `openldap` system account is expired.
  - Slurm-web v5 JWT for slurmrestd authentification ownership.
  - Run Slurm-web agent as slurm special user when authentication is local.
  - Install `libnss-systemd` with slurmrestd on Debian so slurmrestd 26.11
    can resolve its systemd dynamic user in NSS.
  - Replace embedded Jinja templates by inline variable references in redis,
    ldap and users role.
  - Deploy Slurm JWT signing key when JWT authentication is enabled without
    slurmrestd (#87).
  - Create slurm system user and group on Debian before deploying slurm.conf.
    SchedMD upstream packages do not create this account, unlike legacy Debian
    slurm-wlm packages.
  - Enable nginx sites on Debian by fixing `os_family` comparison in the nginx
    role. Slurm-web and slurm-quota configs were deployed to
    `sites-available` but never symlinked into `sites-enabled`.
  - Generate Slurm-web gateway session key required by Slurm-web 7.1 and later,
    when `slurm-web-gen-session-key` is available. Without this key, the
    gateway fails to load and the UI and API return HTTP 500. The path can be
    changed with `slurmweb_session_key`.
  - Deploy fake GPUs before installing slurmd on compute nodes, to avoid GPU
    nodes drained for lower GRES count.
  - Name Grafana APT signing key with `.asc` extension, required by APT for
    ASCII-armored keys.
- lib: List OS in bash-completion with `firehpc images`, as `images.yml` file
  was renamed to `os/db.yml`.

## [1.2.0] - 2025-09-18

### Added
- images:
  - Add rocky9
  - Add debian13
  - Add debian14 (#42).
- Introduce `fhpc_namespace` extra variable with the name of containers
  namespace.
- Add bash-completion script for `firehpc` command (#12).
- Add `firehpc list` command to list clusters present in state directory (#16).
- Add `firehpc restore` command to restore a cluster after restart or IP
  addresses change (#11→#31).
- Save cluster settings on deployment so they can reused automatically in
  subsequent runs of `firehpc conf` and `firehpc restore` (#7).
- Report cluster settings in `firehpc status`.
- Introduce `firehpc update` command to change cluster settings.
- Introduce `firehpc bootstrap` command to create deployment environments.
- Add `firehpc {conf,deploy} --ansible-opts` option to append additional options
  to `ansible-playbook` command (#44).
- Integrated management of virtual environment to multiple versions of Ansible
  depending on targeted OS (#24).
- Add PIP requirements files to populate _ansible-latest_ and _ansible-2.16_
  deployment environments.
- load:
  - Submit jobs randomly in existing QOS and partitions.
  - Submit jobs of various sizes, with a power of 2 number (1, 2, 4, 8…) of
    cores or nodes, up to the full size of the cluster. A number of nodes is
    selected when Slurm SelectType plugin is linear, a number of cores is
    selected otherwise. Small jobs are more submitted than big jobs.
  - Select job partition randomly weighted by their number of resources to favor
    largest partitions.
  - Make some (about 1/10th) submitted jobs randomly fail (#9).
  - Submit jobs with random durations and timelimit with low probability for
    jobs to reach their timelimit (#10).
  - Support Slurm configuration without accounting service and QOS.
  - Reduce load by a factor outside of business hours to simulate humans
    submitting less jobs when not at work (#29).
  - Add `--time-off-factor` option to control by how much the load is divided
    outside of business hours.
  - Request GPUs allocations on partitions with gpu GRES.
- conf:
  - Add possibility to define additional QOS and alternative partitions in
    Slurm.
  - Add support for RHEL9 and compatibles distributions.
  - Add possibility to define custom site file name in nginx role.
  - Introduce metrics role to deploy prometheus, alloy and grafana.
  - Declare nodes in Slurm configuration with their socket/cores/memory
    configuration extracted from RacksDB.
  - Add `params` key in `slurm_partitions` parameter to give possibility to
    set any arbitrary Slurm partition configuration parameter in inventory.
  - Support Slurm native authentication in alternative to munge (#22).
  - Add possibility to disable deployment of SlurmDBD accounting service (#20).
  - Enable SlurmDBD regular archive and purge mechanism to avoid MariaDB
    database growing too much (#28). This can be disabled with
    `slurm_with_db_archive: false` in custom configuration.
  - Add restore playbook to update hosts file, restart Slurm services and resume
    unavailable nodes.
  - Add _mariadb_ and _dependencies_ tags on _mariadb_ role in _slurm_ role
    dependencies.
  - Support possibility to change priorities of hpck.it and Rackslab development
    repositories derivatives with `common_hpckit_priorities` and
    `common_devs_priorities`.
  - Add `slurm_restd_port` variable in inventory to control slurmrestd TCP/IP
    listening port.
  - Support all Slurm-web to slurmrestd JWT authentication modes.
  - Support gpu GRES in Slurm configuration (#39).
- docs:
  - Add sysctl `fs.inotify.max_user_instances` value increase recommendation in
    README.md to avoid weird issue when launching many containers.
  - Mention Metrics stack and Slurm-web optional features in README.md with URL
    to access Grafana and Slurm-web interfaces.
  - Explain in README.md Ansible core 2.16 requirement for both _rocky8_ and
    _debian13_ clusters with a method to install this version from PyPI
    repository.
  - Mention `firehpc list` command in manpage.
  - Mention `firehpc load` command in manpage.
  - Mention `firehpc restore` command in manpage.
  - Mention `firehpc bootstrap` command in manpage.
  - Mention cluster settings and `firehpc update` command in manpage.
  - Update README.md to mention bootstrap step in usage guide.
  - Mention `--ansible-opts` option in manpage.
- pkgs: Introduce tests extra package with dependencies required to run tests.

### Changed
- Replace `fhpc-emulate-slurm-usage` command by `firehpc load` (#13).
- Transform `fhpc_nodes` dictionary values from list of nodes to list of
  dictionaries to group nodes by type in RacksDB.
- `firehpc ssh <cluster>` now connects to _admin_ host by default (#8).
- Rename file `images.yml` to `os/db.yml` and name of deployment environment
  associated to all supported OS.
- Replace section `[images]` to `[os]` in system configuration with new `db` and
  `requirements` parameters.
- load:
  - Change pending jobs limit formula to avoid number of jobs growing as fast as
    the number of nodes.
  - Consider running jobs in addition to pending jobs when computing the number
    of new jobs to submit, in order to significantly reduce load on clusters out
    of working hours.
- conf:
  - Install `socat` package on all nodes in _common_ role.
  - Use packages list instead of loop to install MariaDB packages.
  - Enable `config_overrides` slurmd parameter in Slurm configuration to avoid
    compute nodes sockets/cores/memory matching configuration check.
  - Move `maxtime` and `state` Slurm partitions parameters in `params`
    sub-dictionary.
  - Rename `slurm_partitions` > `node`→`nodes` key.
  - Change default Slurm authentication plugin from munge to slurm. This can be
    changed by setting `slurm_with_munge: true` in Ansible inventory.
  - Launch `slurmrestd` with unprivileged system user when JWT authentication is
    enabled.
  - Adapt _slurm_ role to support Slurm upstream packages on Debian.
- docs:
  - Explain in manpage ssh command considers admin container by default.
  - Update documentation of `--db`, `--schema`, `--custom` and
    `--slurm-emulator` options of `conf` and `restore` commands with their new
    semantics regarding management of cluster settings.
  - Use standard `tomllib` instead of `tomlib` external library of documentation
    Makefile.

### Fixed
- core:
  - Properly handle DBus error when getting containers addresses.
  - Potential key conflict in dictionnary of SSH clients when multiple users
    connect to the same host with Paramiko library.
  - Set jobs time limit to partition time limit when set to avoid jobs that
    exceed partition time limit.
  - Remove cluster state on cluster clean.
  - Check ansible playbook RC code and stop execution on failure.
- lib: Fix `firehpc-storage-wrapper` start failure due to already existing
  cluster and home directories.
- load:
  - Order of partition/qos variables in job submission informational message.
  - Support of Slurm 24.05 `sacctmgr show qos --json` format to retrieve the
    list of defined QOS.
  - Redirect jobs output to `/dev/null` to avoid filling filesystems with tons
    of inodes (#27).
- conf:
  - Install mpi packages in parallel instead of sequential loop.
  - Configure system locale to `en_US.UTF-8` on rocky8.
  - Add SLURMRESTD_SECURITY=disable_user_check environment variable in
    slurmrestd service to allow running as slurm user.
  - Containers namespace missing in Slurm-web gateway `[ui]` > `host`.
  - Force creation of CA and LDAP certificates to override possibly existing
    certificates during bootstrap.
  - Ignore cluster creation error in slurmdbd, as it is now automatically
    created when slurmctld registers to accounting service.
  - Support Rackslab development repository derivatives on RHEL.
  - Add admin hostname with namespace in addition to just the admin hostname in
    Slurm-web nginx site server names.
  - Replace embedded templates by string concatenations.
- docs: Various formatting errors in manpage.

### Removed
- conf: Drop DSA SSH host keys.
- docs: Remove `fhpc-emulate-slurm-usage` manpage.

## [1.1.0] - 2024-05-07

### Added
- Integration with [RacksDB](https://github.com/rackslab/RacksDB) to extract
  emulated cluster topology (#1).
- Support for debian12 (Debian bookworm) in OS images sources YAML file.
- Introduce `fhpc_addresses`, `fhpc_nodes`, `fhpc_emulator_mode` and `fhpc_db`
  extra variables. The first is a hash with containers as keys and the list of
  IP addresses as values. The second is also a hash with node tags as keys and
  the list of nodes assigned with the tag in values. The third is a boolean set
  to true when `--slurm-emulator` option is set on `firehpc` command line. The
  fourth is the local absolute path to RacksDB database.
- Possibility to run command with SSH paramiko library in addition to ssh binary
  executable.
- Add example RacksDB database.
- Add possibility to deploy users directory extracted from another existing
  cluster to have the same user accounts on multiple clusters eventually.
- Generate and manage groups tree internally. Groups definitions are exported to
  ansible with `fhpc_groups` extra variable and can be dumped with
  `firehpc status` command.
- Support containers namespace to allow multiple users start the same virtual
  clusters on the same host without conflict.
- cli:
  - Support for tags to filter deployed configuration tasks.
  - Report cluster status in JSON format with `--json` option.
  - Add `--slurm-emulator` option to deploy and configure a cluster with
    emulated Slurm cluster nodes (only one admin node with up to 64k virtual
    compute nodes).
  - Add `--users` option on deploy command to extract users directory from
    another existing cluster.
  - Introduce `fhpc-emulate-slurm-usage` command to emulate random usage of
    Slurm cluster.
  - Add `start` and `stop` commands to respectively start and stop all
    containers of an emulated cluster.
- conf:
  - Optional support of Rackslab developement Deb and RPM repositories, disabled
    by default.
  - Introduce _racksdb_ role to install RacksDB and deploy database content.
  - Introduce _slurmweb_ role to install and setup Slurmweb, optional and
    disabled by default.
  - Support multiple Slurm accounts definitions with hierarchy and control of
    users membership.
  - Add tags on all roles.
  - Add variable for slurmrestd socket path in slurm role.
  - Support optional additional slurmdbd parameters.
  - Deploy SSH root private and public keys on admin.
  - Generate /etc/hosts with all cluster IP addresses and hostnames.
  - Add `nodeset_fold` and `nodeset_expand` Jinja2 filters.
  - Support Slurm emulation with fully virtual nodes (up to 64k).
  - Support optional secondary groups in LDAP directory.
  - Add possibility to deploy Redis server on admin host.
  - Use `fhpc_groups` for default `slurm_accounts` variable value and to define
    LDAP groups.
  - Use `fhpc_db` for default `racksdb_database` variable value and to define
    RacksDB database content.
  - Install `bach-completion` by default on all nodes with _common_ role.
  - Install `clustershell` on all nodes by default with new _clustershell_
    role (#3).
  - Introduce _nginx_ role.
- docs:
  - Mention `conf` command `--db`, `--schema` and `--tags` options in
    `firehpc(1)` manpage.
  - Mention `deploy` command `--db` and `--schema` options in `firehpc(1)`
    manpage.
  - Mention `status` command `--json` option in `firehpc(1)` manpage.
  - Mention new `start` and `stop` commands in `firehpc(1)` manpage.
  - Add manpage for `fhpc-emulate-slurm-usage`
  - Mention `conf` and `deploy` commands `--slurm-emulator` option in
    `firehpc(1)` manpage.
  - Mention `deploy` command `--users` option in `firehpc(1)` manpage.

### Changed
- Replaced notion of zone in favor of cluster, both in CLI options and
  configuration variables names.
- Removed extra directory from source tree. It used to contain ansible
  machinectl connection plugin as Git submodule. This dependency is now injected
  in FireHPC as a package supplementary source in packages built by Fatbuildr.
- conf:
  - Declare SSH host keys valid for both containers FQDN and short hostname
    in system known hosts file.
  - Split ssh role in 3 steps: localkeys for local bootstrap, bootstrap to
    initialize files on containers with machinectl and main for normal
    operations with SSH (known_hosts, SSH root keys).
  - Replace hardcoded admin hosts by selection of first admin group member for
    LDAP server hostname and Slurm server.
  - Generate Slurm nodes and partitions based RacksDB database content.
  - Split playbook by sections with hosts targets to avoid many skipped tasks.
- docs: Update after zone→cluster rename in CLI options.

### Fixed
- Check OS images argument in CLI against values available in OS images YAML
  file instead of hard-coded argparse choices.
- Storage service stop and removal.
- Start storage service with container when cluster is started.
- Retry SSH connections up to 3 times in case of failure.
- Wait some time before starting the second container to finish container
  private network setup and avoid the following container from erasing
  everything before completion.
- Handle RacksDB format and schema errors with correct error message.
- Wait for both IPv4 and IPv6 addresses when retrieving container addresses, to
  avoid retrieving only IPv6 before IPv4 address is finally available.
- Correctly handle and report DNS errors in SSH module.
- conf:
  - Open slurmd spool directory permissions to all users for running batch
    jobs scripts.
  - Manage home directories ownership and permissions, in addition to some their
    content.
  - Add missing common name in LDAP x509 TLS/SSL certificate.
  - Do not use cgroups with Slurm in emulator mode.
  - Force update of APT repositories metadata.
  - Install `en_US.UTF-8` locale on Debian, as well as done on RHEL by default.
  - Set `systemd-networkd` DHCP client identifier to mac on RHEL to avoid
    getting a different address than those obtained by NetworkManager at boot,
    which eventually result in IPv4 adresses in `/etc/hosts` being removed from
    network interfaces when initial leases reach their timeout.
- docs: Grammatical error and typos in `firehpc(1)` manpage
- lib: limit network devices names to 12 characters to avoid network zone name
  errors with `systemd-nspawn`.

## [1.0.0] - 2023-07-20

[unreleased]: https://github.com/rackslab/firehpc/compare/v1.2.0...HEAD
[1.2.0]: https://github.com/rackslab/firehpc/releases/tag/v1.2.0
[1.1.0]: https://github.com/rackslab/firehpc/releases/tag/v1.1.0
[1.0.0]: https://github.com/rackslab/firehpc/releases/tag/v1.0.0
