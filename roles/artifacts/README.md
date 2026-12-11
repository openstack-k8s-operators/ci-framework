# artifacts
This role allow to gather data from the environment. It will then output files
in the defined base directory.

## Privilege escalation
Optional service journal collection uses Ansible privilege escalation on selected nodes to run `journalctl`.

## Parameters
* `cifmw_artifacts_basedir`: (String) Base directory. Defaults to `cifmw_basedir` which defaults to `~/ci-framework-data`.
* `cifmw_artifacts_crc_host`: (String) Hostname of the CRC instance. Defaults to `api.crc.testing`.
* `cifmw_artifacts_crc_user`: (String) Username to connect to the CRC instance. Defaults to `core`.
* `cifmw_artifacts_crc_sshkey`: (String) Path to the private SSH key to connect to CRC. Defaults to `~/.crc/machines/crc/id_ecdsa`.
* `cifmw_artifacts_crc_sshkey_ed25519`: (String) Path to the private SSH key to connect to CRC (newer CRC images). Defaults to `~/.crc/machines/crc/id_ed25519`.
* `cifmw_artifacts_gather_logs`: (Boolean) Enables must-gather logs fetching. Defaults to `true`
* `cifmw_artifacts_gather_edpm_logs`: (Boolean) Enables edpm logs fetching. Defaults to `true`
* `cifmw_artifacts_service_logs`: (List) Systemd unit names whose journals to collect during CI log collection. Defaults to `[]`. Writes `~/zuul-output/logs/<unit>.log`, published as `<node>/<unit>.log` in Zuul. Set in Zuul job variables for all nodes. Collects journals only, not service log files.
* `cifmw_artifacts_mask_logs`: (Boolean) Enables artifacts and logs masking. Defaults to `true`
* `cifmw_artifacts_mask_secret_vars`: (List) Names of Ansible variables holding known secret values (e.g. `llm_credentials.api_key`, dotted paths supported) to redact from the collected logs, even when split across multiple lines. Every line holding a fragment of one of these secrets is replaced with a redaction marker. Only variable *names* belong here — never literal secret values. The role fails if any listed variable cannot be resolved to a non-empty string. Defaults to `[]`.

## Examples
Set the list in a Zuul job's `vars` to collect journals on all nodes:
```yaml
vars:
  cifmw_artifacts_service_logs:
    - edpm_nova_compute.service
    - ovs-vswitchd.service
```

Usually we'll import the role as-is at the very start of the playbook, and
import the tasks from `packages.yml` at the very end:
```YAML
---
- hosts: all
  gather_facts: false
  roles:
    - artifacts
    - (some other roles)
  tasks:
    - name: Do some other tasks
      block:
        - name: Tasks 1
          ansible.builtin.file:
            path: /tmp/foo
            state: present
        - (some other tasks)
      always:
        - name: Gather install packages
          ansible.builtin.import_role:
            name: artifacts
            tasks_from: packages.yml
```
