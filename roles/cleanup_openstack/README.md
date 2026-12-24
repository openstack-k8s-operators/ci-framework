# cleanup_openstack

Cleans up openstack resources created by CIFMW by deleting CRs

## Privilege escalation
None

## Parameters
As this role is for cleanup it utilizes default vars from other roles which can be referenced at their role readme page: kustomize_deploy, deploy_bmh

* `cifmw_cleanup_openstack_detach_bmh`: (Boolean) Detach BMH when cleaning flag, this is used to avoid deprovision when is not required. Default: `true`
* `cifmw_cleanup_openstack_pending_api_groups_regex`: (String) Regex matched against namespaced API resource names; objects of matching resources must not be pending deletion before the operators are removed (Phase 2). Default: `\.(openstack\.org|rabbitmq\.com)$`
* `cifmw_cleanup_openstack_pending_retries`: (Integer) Number of checks for objects pending deletion before failing. Default: `60`
* `cifmw_cleanup_openstack_pending_delay`: (Integer) Seconds between those checks. Default: `10`
