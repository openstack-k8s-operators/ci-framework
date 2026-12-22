# devscripts

This role is a wrapper around the set of scripts provided by metal3 CI team
that automates deploying of OpenShift Container Platform on baremetal like
libvirt/kvm virtual machines.

## Privilege escalation

Yes, requires privilege escalation to install dependant packages on the system.
Along with performing network configuration, repository setup and libvirt
networks.

## Exposed tags

* `devscripts_prepare`: Selects tasks related to "preparing the host" and
  building the various needed files.
* `devscripts_deploy`: Overlaps with the previous tag, and adds the actual
  deployment of devscripts managed services.

## Parameters

* `cifmw_devscripts_artifacts_dir` (str) path to the directory to store the
  role artifacts.
* `cifmw_devscripts_config_overrides` (dict) key/value pairs to be used for
  overriding the default configuration. Refer to
  [section](#supported-keys-in-cifmw_devscripts_config_overrides) for more
  information.
* `cifmw_devscripts_config_overrides_patch.*`: (dict) key/value pair to be used
  for overriding the default configuration. Refer to
  [section](#supported-keys-in-cifmw_devscripts_config_overrides) for more
  information.
* `cifmw_devscripts_installer_timeout`: (int) number of second before deployment timeout.
  Defaults to 7200, 2 hours.
* `cifmw_devscripts_dry_run` (bool) If enabled, the workflow is evaluated.
* `cifmw_devscripts_src_dir` (str) The parent folder of dev-scripts repository.
* `cifmw_devscripts_repo` (str) URL of the dev-scripts repository.
* `cifmw_devscripts_repo_branch` (str) Git ref to check out. Defaults to the
  CI-validated commit `9116d288bb2885a29d3c9c9c4bf422305bef370d`. Callers
  may override it with another tested branch, tag, or commit.
* `cifmw_devscripts_remove_libvirt_net_default` (bool) Remove the default
  virtual network. Defaults to `false`.
* `cifmw_devscripts_enable_ocp_nodes_host_routing` (bool) Enable routing via
  host for OCP nodes in case of OVNKubernetes. Defaults to `false`.
* `cifmw_devscripts_enable_iscsi_on_ocp_nodes` (bool) Enable iSCSI services on
  the OpenShift nodes having role as `worker`. Defaults to `false`.
* `cifmw_devscripts_enable_multipath_on_ocp_nodes` (bool) Enable multipath
  services on the OpenShift nodes. Defaults to `false`.
* `cifmw_devscripts_limit_ocp_prometheus_storage` (bool) Install OpenShift with
  a `cluster-monitoring-config` that bounds the platform Prometheus storage. Its
  TSDB lives on the master root disk and, with the default 15d retention and no
  size limit, can fill it on long-lived clusters. Defaults to `false`.
* `cifmw_devscripts_ocp_prometheus_retention` (str) Platform Prometheus
  retention time. Defaults to `24h`.
* `cifmw_devscripts_ocp_prometheus_retention_size` (str) Platform Prometheus
  maximum TSDB size. Defaults to `10GB`.
* `cifmw_devscripts_create_logical_volume` (bool) Create a logical volume with
  the name cinder-volumes on all OCP nodes. Defaults to `false`.
* `cifmw_devscripts_host_bm_net_ip_addr` (str) The IP address of the host to be
  assigned. Must be from the specified external network.
* `cifmw_devscripts_use_static_ip_addr` (bool) Use static IP addresses for the
  OCP nodes. Defaults to `false`
* `cifmw_devscripts_external_net` (dict) Key/value pair containing information
  about the network infrastructure.
  Refer [section](#supported-keys-in-cifmw_devscripts_external_net).
* `cifmw_devscripts_ext_iface` (str) The network interface name used in the
  NMState static IP template for OCP nodes. Defaults to `enp2s0`. Override for
  bare metal hosts whose RHCOS interface name differs (e.g. `eno12399`).
* `cifmw_devscripts_cinder_volume_pvs` (list) a list of physical disks to be
  used for creating cinder-volumes volume-group. By default, the list contains
  `/dev/vda`.
* `cifmw_devscripts_cpu_passthrough` (bool) Enable host-passthrough cpu model
  to virtual machine instead of using QEMU on nested environment. Defaults
  to `false`.
* `cifmw_devscripts_sno` (bool) Enable Single Node OpenShift. Defaults to `false`.

### Secrets management

This role calls the [manage_secrets](./manage_secrets.md) role. It allows to
copy or create the needed secrets.

#### pull-secret

You **must** provide either `cifmw_manage_secrets_pullsecret_file` OR
`cifmw_manage_secrets_pullsecret_content`.

If you provide neither, or both, it will fail.

#### CI Token

You **must** provide either `cifmw_manage_secrets_citoken_file` OR
`cifmw_manage_secrets_citoken_content`.

If you provide neither, or both, it will fail.

The role sets `CI_REGISTRY` to `registry.ci.openshift.org`
(`cifmw_devscripts_config_defaults`). That registry is backed by `CI_SERVER`
(app.ci), so the `CI_TOKEN` is enough for the pull-secret login. The
dev-scripts default, `quay-proxy.ci.openshift.org`, authenticates against
core-ci since openshift/release#90798 and needs a separate
`CI_REGISTRY_TOKEN` that local deployments do not have; `validation.sh`
fails early when it is missing. To use it anyway, override the config:

```yaml
cifmw_devscripts_config_overrides:
  ci_registry: "quay-proxy.ci.openshift.org"
  ci_registry_token: "<core-ci token>"
```

##### Token-free (GA) deploys

dev-scripts normally requires a valid `app.ci` `CI_TOKEN`: `validation.sh`
aborts on an empty token, and `utils.sh` logs in to `app.ci` to fetch registry
credentials for the pull-secret. For a **GA** deploy this token is not needed to
pull images -- they come from the `pull-secret` (quay.io / registry.redhat.io),
not from `app.ci`.

dev-scripts already provides a documented token-free mode: `OPENSHIFT_CI=true`
(see `config_example.sh`). It skips both the `CI_TOKEN` validation and the
`app.ci` pull-secret login. Enable it via the config overrides and pass an empty
token:

```yaml
cifmw_devscripts_config_overrides:
  openshift_ci: "true"          # dev-scripts token-free mode
cifmw_manage_secrets_citoken_content: ''
```

`OPENSHIFT_CI=true` has one side effect that does not suit a single-host
reproducer: it forces an NFS-backed **persistent** image registry, but that NFS
storage is not provisioned here. Set
`cifmw_devscripts_skip_persistent_imageregistry: true` to patch that one
dev-scripts line so the in-cluster registry stays on `emptyDir`. Defaults to
`false`, keeping the upstream behaviour.

### Supported keys in cifmw_devscripts_config_overrides

The `openshift_version` value can be set to either a minor version "X.Y.Z" (e.g.
4.16.0) or a stable version "stable-X.Y" (e.g. stable-4.16), which would be
translated to the corresponding minor version.
Allowed values can be found [here](https://mirror.openshift.com/pub/openshift-v4/clients/ocp/)

| Key | Default Value | Description |
| --- | ------------- | ----------- |
| working_dir | `/home/dev-scripts` | Path to the directory to store script artifacts. |
| openshift_version | | The version of OpenShift to be deployed. |
| openshift_release_type | | Type of OpenShift release. Supported values are `nightly\|ga\|okd` |

#### General settings

| Key | Default Value | Description |
| --- | ------------- | ----------- |
| cluster_name | `ocp` | Name for the ocp cluster. |
| base_domain | `openstack.lab` | Base domain to be used for the cluster. |
| ssh_pub_key | | SSH public key to enable access to the nodes part of OCP cluster. |
| ntp_servers | `clock.corp.redhat.com` | NTP servers to be configured in the cluster. |

#### OpenShift networking

| Key | Default Value | Description |
| --- | ------------- | ----------- |
| ip_stack | `v4` | IP stack for the cluster. Supported values are `v4\|v6\|v6v4`. |
| network_type | `OVNKubernetes` | Sets the network type for the OpenShift cluster. Supported values are `OpenShiftSDN\|OVNKubernetes`. |
| provisioning_network_profile | `Managed` | Allow the script to manage the provisioning network. Supported values are `Disabled\|Managed`. |
| manage_pro_bridge | `y` | Allow dev-scripts to manage the provisioning bridge. Supported values are `y\|n`. |
| provisioning_network | | The subnet CIDR to be used for the provisioning network. |
| pro_if | | The network interface to be attached to the provisioning bridge. |
| manage_int_bridge | `y` | Allow dev-scripts to manage the internal bridge. Supported values are `y\n`. |
| int_if | | The network interface to be attached to the internal cluster bridge. |
| manage_br_bridge | `y` | Allow dev-scripts to manage the external bridge. Supported values are `y\|n`. |
| ext_if | | The network interface to be attached to the external bridge. |
| external_subnet_v4 | `192.168.111.0/24` | The external subnet CIDR part of IPv4 family. |
| external_subnet_v6 | | The external subnet CIDR belonging to IPv6 family required when IP stack is other than `v4`. |
| cluster_subnet_v4 | `192.168.16.0/20` | The cluster network cidr for the OpenShift cluster. |
| cluster_subnet_v6 | | The cluster network cidr belonging to IPv6 family. Required when IP stack is other than `v4`. |
| service_subnet_v4 | `172.30.0.0/16` | The service network cidr for the OpenShift cluster. |
| service_subnet_v6 | | The service network cidr from the IPv6 family. Required when IP stack is other than `v4`. |
| network_config_folder | | Absolute path to the folder containing custom network configuration to be applied for the nodes participating in the cluster. |
| bond_primary_interface | | The primary bond interface to be configured. Used when bond interface configuration is enabled. |

#### Virtual Machine

| Key | Default Value | Description |
| --- | ------------- | ----------- |
| num_masters | `3` | The number of VMs that would have OpenShift controller role. |
| master_memory | `32768` | The amount of memory to be set for each controller node. |
| master_disk | `100` | The disk size to be set for each controller node. |
| master_vcpu | `10` | The number of vCPUs to be configured for each controller node. |
| num_workers | `0` | The number of VMs that would have OpenShift worker role. |
| worker_memory_mb | | The amount of memory to be set for each worker node. |
| worker_disk | | The disk size to be set for each worker node. |
| worker_vcpu | | The number of vCPUs to be configured for each worker node. |
| num_extra_workers | | The number of additional VMs to be created that would act as OpenStack computes. |
| extra_worker_memory_mb | |  The amount of memory to be set for the extra nodes. |
| extra_worker_disk | | The disk size to be set for each extra nodes. |
| extra_worker_vcpu | | The number of vCPUs to be configured for each extra nodes. |

#### Registry and Image Mirroring

| Key | Default Value | Description |
| --- | ------------- | ----------- |
| mirror_images | `false` | When set to `true`, enables image mirroring to a local registry. This is useful for disconnected/air-gapped environments. **Note:** When enabled, the pull-secret and OperatorHub sources are automatically restored after installation to allow pulling images from external registries for operators and other workloads. |

**Important:** When `mirror_images` is enabled:
- During installation, only the local mirror registry credentials are used
- Post-installation, the original pull-secret is automatically merged with the local mirror credentials
- OperatorHub default sources are re-enabled to allow operator installation
- ImageContentSourcePolicy manifests remain in place to prefer the local mirror when available, with fallback to external registries

### Support keys in cifmw_devscripts_external_net

| Key | Description |
| --- | ----------- |
| gw | IP address of the external network gateway. |
| dns | IP address of the external DNS service. |

## Examples

* Sample config for deploying a compact OpenShift platform with extra nodes, existing external network,
  separate NIC for RH-OSP networks.

  ```yaml
  ---
  ...
  cifmw_use_libvirt: true
  cifmw_libvirt_manager_configuration:
    networks:
      osp_trunk: |
        <network>
          <name>osp_trunk</name>
          <forward mode='nat'/>
          <bridge name='osp_trunk' stp='on' delay='0'/>
          <ip family='ipv4' address='192.168.122.1' prefix='24'> </ip>
        </network>
    ocpbm: |
      <network>
        <name>ocpbm</name>
        <forward mode='nat'/>
        <bridge name='ocpbm' stp='on' delay='0'/>
        <dns enable="no"/>
        <ip family='ipv4' address='192.168.111.1' prefix='24'>
        </ip>
      </network>
    ocppr: |
      <network>
        <name>ocppr</name>
        <forward mode='bridge'/>
        <bridge name='ocppr'/>
      </network>
    vms:
      ocp:
        amount: 3
        admin_user: core
        image_local_dir: "{{ cifmw_basedir }}/images/"
        disk_file_name: "ocp_master"
        disksize: "100"
        disk_bus: virtio
        cpus: 16
        memory: 32
        extra_disks_num: 3
        extra_disks_size: 50G
        extra_disks_bus: scsi
        nets:
          - ocppr
          - ocpbm
          - osp_trunk
      worker:
        amount: 2
        admin_user: core
        image_local_dir: "{{ cifmw_basedir }}/images/"
        disk_file_name: "ocp_worker"
        disksize: "100"
        cpus: 8
        memory: 16
        extra_disks_num: 3
        extra_disks_size: 50G
        nets:
          - ocppr
          - ocpbm
          - osp_trunk

  cifmw_manage_secrets_citoken_file: "{{ lookup('env', 'HOME')/ci_token }}"
  cifmw_manage_secrets_pullsecret_file: "{{ lookup('env', 'HOME')/pull_secret }}"
  ...
  ```

* Sample custom variable file for customizing the deployment with add-on configurations.

  ```YAML
  cifmw_use_libvirt: true
  cifmw_libvirt_manager_configuration:
    networks:
      osp_trunk: |
        <network>
          <name>osp_trunk</name>
          <forward mode='nat'/>
          <bridge name='osp_trunk' stp='on' delay='0'/>
          <ip family='ipv4' address='192.168.122.1' prefix='24'> </ip>
        </network>
    ocpbm: |
      <network>
        <name>ocpbm</name>
        <forward mode='nat'/>
        <bridge name='ocpbm' stp='on' delay='0'/>
        <dns enable="no"/>
        <ip family='ipv4' address='192.168.111.1' prefix='24'>
        </ip>
      </network>
    ocppr: |
      <network>
        <name>ocppr</name>
        <forward mode='bridge'/>
        <bridge name='ocppr'/>
      </network>
    vms:
      ocp:
        amount: 3
        admin_user: core
        image_local_dir: "/home/dev-scripts/pool"
        disk_file_name: "ocp_master"
        disksize: "105"
        xml_paths:
          - /home/dev-scripts/ocp_master_0.xml
          - /home/dev-scripts/ocp_master_1.xml
          - /home/dev-scripts/ocp_master_2.xml
        nets:
          - ocppr
          - ocpbm
          - osp_trunk

  cifmw_manage_secrets_citoken_content: REDACTED
  cifmw_manage_secrets_pullsecret_content: |
    REDACTED
  cifmw_devscripts_enable_ocp_nodes_host_routing: true
  cifmw_devscripts_enable_iscsi_on_ocp_nodes: true
  cifmw_devscripts_enable_multipath_on_ocp_nodes: true
  cifmw_devscripts_create_logical_volume: true
  cifmw_devscripts_config_overrides:
    openshift_version: "4.16.0"
  ```

## References

* [dev-scripts](https://github.com/openshift-metal3/dev-scripts)
* [Additional overrides](https://github.com/openshift-metal3/dev-scripts/blob/master/config_example.sh)
