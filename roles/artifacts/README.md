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
* `cifmw_artifacts_crawl_n_mask_dirs`: (List) Directories crawled by the masking module. Defaults to the `logs` and `artifacts` subdirectories of `cifmw_artifacts_basedir`.
* `cifmw_artifacts_crawl_n_mask_strict_masking`: (Boolean) Enables strict masking: files matching any of the strict patterns have their whole content replaced by a wipe marker, and the playbook fails once masking completes. Files that cannot be masked at all (e.g. files that are not valid UTF-8) are an exception: no strict pattern was detected in them, but to be on the safe side their whole content is still replaced by the wipe marker. Since detection did not happen, `strict_pattern_detected` stays `false` for them, so the playbook does not fail because of them. Defaults to `false`.
* `cifmw_artifacts_crawl_n_mask_strict_patterns`: (List) Pattern names (e.g. `plain_key_value`, `bearer`, `openai_secret`) that trigger strict masking. Only effective when `cifmw_artifacts_crawl_n_mask_strict_masking` is `true`; setting this on its own does not enable strict masking. Defaults to `null`, meaning the `crawl_n_mask` module default (all built-in patterns). Set to `[]` to disable pattern-based strict wiping; only files that cannot be masked at all are wiped then.
* `cifmw_artifacts_crawl_n_mask_exclude_dirs`: (List) Directory names excluded from the masking crawl. Defaults to `null`, meaning the `crawl_n_mask` module default. Set to `[]` to exclude nothing.
* `cifmw_artifacts_crawl_n_mask_exclude_files_re`: (List) File extension regexes excluded from masking. Defaults to `null`, meaning the `crawl_n_mask` module default. Set to `[]` to exclude nothing.
* `cifmw_artifacts_crawl_n_mask_ignore_errors`: (Boolean) Ignore errors of the masking task so that artifacts collection continues. Defaults to `true`.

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
