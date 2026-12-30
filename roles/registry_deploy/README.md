# registry_deploy

An Ansible role to deploy local registry using registry:2 container image

## Parameters
* `cifmw_rp_registry_image`: (String) The registry2 container image url. Defaults to `docker.io/library/registry:2`.
* `cifmw_rp_registry_image_fallback`: (String) Alternate registry2 container image url. It will be used when `cifmw_rp_registry_image` fails. Defaults to `quay.rdoproject.org/openstack-k8s-operators/registry:2`
* `cifmw_rp_registry_ip:` (String) The registry IP address. Defaults to `0.0.0.0`.
* `cifmw_rp_registry_bind_ip`: (String) The address the registry binds. Defaults to `cifmw_rp_registry_ip`; set `0.0.0.0` on nodes behind NAT while keeping `cifmw_rp_registry_ip` as the advertised address.
* `cifmw_rp_registry_port:`: (Integer) The registry port. Defaults to `5001`.
* `cifmw_rp_registry_firewall`: (Bool) Configure nftables.

## Configure CRC registry access

The `configure_crc.yml` task entry point configures OpenShift registry sources
and CRI-O trust without deploying a registry. It accepts the existing
`content_provider_registry_ip`, `cifmw_crc_additional_allowed_registries`,
`cifmw_crc_additional_insecure_registries`, and `cifmw_crc_registry_mirror_content`
settings.

API calls use the current host and its `KUBECONFIG`. Optionally set
`cifmw_registry_deploy_crc_host` to an existing inventory host to delegate only
CRI-O configuration; otherwise it is applied to the current host. Call this
entry point from the controller-local deployment execution when CRC DNS and
SSH keys are controller-local.
