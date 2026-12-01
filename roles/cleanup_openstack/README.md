# cleanup_openstack

Cleans up openstack resources created by CIFMW by deleting CRs

## Privilege escalation
None

## Parameters
As this role is for cleanup it utilizes default vars from other roles which can be referenced at their role readme page: kustomize_deploy, deploy_bmh

* `cifmw_cleanup_openstack_detach_bmh`: (Boolean) Detach BMH when cleaning flag, this is used to avoid deprovision when is not required. Default: `true`
* `cifmw_cleanup_openstack_operators_wait_timeout`: (Integer) Seconds to wait for the operator CRs and the OpenStack namespace to be deleted before force-draining a namespace stuck in `Terminating`. Default: `300`
* `cifmw_cleanup_openstack_crs_wait_timeout`: (Integer) Seconds to wait for each operator CR deletion. Default: `600`
* `cifmw_cleanup_openstack_crs_retries`: (Integer) Retries for the operator CR deletion. Default: `3`
* `cifmw_cleanup_openstack_force_drain_wait_timeout`: (Integer) Seconds to keep retrying the force-drain of a namespace stuck in `Terminating` before failing. Default: `300`
