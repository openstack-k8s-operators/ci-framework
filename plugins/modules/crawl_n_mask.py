#!/usr/bin/python

# Copyright Red Hat, Inc.
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

# core logic borrowed from https://github.com/openstack-k8s-operators/openstack-must-gather/blob/main/pyscripts/mask.py
# and modified to a module according to our requirement
from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
---
module: crawl_n_mask

short_description: This module mask secrets in yaml/json/log files/dirs

version_added: "1.0.0"

description:
    - This module crawls over a directory (default) and find yaml/json/log files which may have secrets in it, and proceeds with masking it.
    - If you pass a directory, it will crawl the directory and find eligible files to mask.
    - When strict masking is enabled, files matching one of the strict patterns have their whole content replaced by a wipe marker and the module reports strict_pattern_detected.

options:
    path:
        description:
            - This is the target file/dir you want to mask.
        required: true
        type: path
    isdir:
        description:
            - Tells if the path is dir or not.
            - Supported options are True and False.
            - Set value to False if path is file, else True.
            - Defaults to False.
        required: false
        default: False
        type: bool
    strict_masking:
        description:
            - Enable strict masking.
            - Files where any of the strict patterns masks content have
              their whole content replaced by a wipe marker, and the module
              reports strict_pattern_detected so the caller can fail the job.
            - Files that cannot be masked are wiped as well.
        required: false
        default: False
        type: bool
    strict_patterns:
        description:
            - Names of the masking patterns that trigger strict masking.
            - Built-in patterns are bearer, connection_string,
              openai_secret, plain_key_value, python_dict_numeric,
              python_dict_quoted and sha256_token.
            - Note that setting strict_patterns does not enable strict
              masking. You need to enable it by setting strict_masking
              to true.
        required: false
        default:
            - bearer
            - connection_string
            - openai_secret
            - plain_key_value
            - python_dict_numeric
            - python_dict_quoted
            - sha256_token
        type: list
        elements: str
    exclude_dirs:
        description:
            - Directory names excluded from the masking crawl.
            - Any parent directory (except the root) with a matching
              name is skipped together with its content.
        required: false
        default:
            - openstack-k8s-operators-openstack-must-gather
            - tmp
            - venv
            - .git
            - .github
        type: list
        elements: str
    exclude_files_re:
        description:
            - Regular expressions for file names excluded from masking.
        required: false
        default:
            - .py
            - .html
            - .DS_Store
            - .tar.*
            - .rpm
            - .zip
            - .j2
            - .subunit
            - .tmp
        type: list
        elements: str

author:
    - Amartya Sinha (@amartyasinha)
"""

EXAMPLES = r"""
- name: Mask secrets in all yaml/json/log files within /home/zuul/logs
  cifmw.general.crawl_n_mask:
    path: /home/zuul/logs
    isdir: True

- name: Strictly mask secrets in all yaml/json/log files within /home/zuul/logs
  cifmw.general.crawl_n_mask:
    path: /home/zuul/logs
    isdir: True
    strict_masking: True
  register: crawl_n_mask_result

- name: Fail the job when secrets were detected
  ansible.builtin.fail:
    when: crawl_n_mask_result.strict_pattern_detected

- name: Mask secrets, skipping the venv and .git directories
  cifmw.general.crawl_n_mask:
    path: /home/zuul/logs
    isdir: True
    exclude_dirs:
      - venv
      - .git

- name: Mask my_secrets.yaml
  cifmw.general.crawl_n_mask:
    path: /home/zuul/logs/my_secrets.yaml

- name: Mask application.log
  cifmw.general.crawl_n_mask:
    path: /var/log/application.log
"""

RETURN = r"""
changed:
    description: Whether the module masked anything.
    type: bool
    returned: always
    sample: true
strict_pattern_detected:
    description:
        - Whether any of the strict patterns masked content in a file.
        - Only meaningful when strict masking is enabled.
    type: bool
    returned: always
    sample: false
"""

import os
import pathlib
import re
from multiprocessing import Pool, cpu_count
from typing import TypedDict
from pathlib import Path

from ansible.module_utils.basic import AnsibleModule

# ### To debug ###
# #  playbook:
#    ---
#    - name: test
#      hosts: localhost
#      tasks:
#        - name: Mask secrets in yaml log files
#          timeout: 3600
#          crawl_n_mask:
#            path: "/tmp/logs/"
#            isdir: true
#
# # args.json:
#   {"ANSIBLE_MODULE_ARGS": {"path": "/tmp/logs/", "isdir": true}}
#
# # execute:
#   python3 plugins/modules/crawl_n_mask.py ./args.json
################

# dirs which we do not want to scan
EXCLUDED_DIRS = [
    "openstack-k8s-operators-openstack-must-gather",
    "tmp",
    "venv",
    ".git",
    ".github",
]
# Used to skip Ansible task headers from txt/log masked files
ANSIBLE_SKIP_PATTERNS = [
    "TASK [",
    "TASK: ",
    "PLAY [",
]
# File extensions which we do not want to process
EXCLUDED_FILE_EXT = [
    ".py",
    ".html",
    ".DS_Store",
    ".tar.*",
    ".rpm",
    ".zip",
    ".j2",
    ".subunit",
    ".tmp",
]
# keys in files whose values need to be masked
PROTECT_KEYS = [
    "_client_cert_passphrase",
    "_client_key_passphrase",
    "_local_rsync_password",
    "_pwd",
    "_PWD",
    "_secret_content",
    "abotrabbitmq",
    "accessSecret",
    "adcCredentialSecret",
    "admin_password",
    "adminPassword",
    "AdminPassword",
    "ADMIN_PASSWORD",
    "adminPasswordSecretKeyRef",
    "alt_password",
    "AodhDatabasePassword",
    "AodhPassword",
    "api_secret",
    "auth_encryption_key",
    "authCertSecret",
    "Authkey",
    "authkey",
    "aws_secret_access_key",
    "BARBICAN_SIMPLE_CRYPTO_ENCRYPTION_KEY",
    "BarbicanDatabasePassword",
    "BarbicanPassword",
    "BarbicanSimpleCryptoKEK",
    "BarbicanSimpleCryptoKek",
    "bearerToken",
    "bind_password",
    "bindPassword",
    "bootstrapPassword",
    "bootstrapToken",
    "ca_secret",
    "caSecret",
    "CeilometerPassword",
    "CephClientKey",
    "CephClusterFSID",
    "CephRgwKey",
    "chap_password",
    "cifmw_openshift_login_password",
    "cifmw_openshift_login_token",
    "cifmw_openshift_password",
    "CinderDatabasePassword",
    "CinderPassword",
    "client_secret",
    "clientSecret",
    "clientsecret",
    "ClientKey",
    "cloud_admin_user_password",
    "database_connection",
    "databasePassword",
    "DatabasePassword",
    "db-password",
    "DB_ROOT_PASSWORD",
    "DbRootPassword",
    "defaultAdminPassword",
    "DesignateDatabasePassword",
    "DesignatePassword",
    "DesignateRndcKey",
    "docker-password",
    "EMAIL_HOST_PASSWORD",
    "ENCRYPTION_KEY",
    "encryption_key",
    "erlang_cookie",
    "fernet_keys",
    "fromConnectionSecretKey",
    "git-password",
    "GlanceDatabasePassword",
    "GlancePassword",
    "HashSuffix",
    "HEAT_AUTH_ENCRYPTION_KEY",
    "HeatAuthEncryptionKey",
    "HeatDatabasePassword",
    "HeatPassword",
    "heartbeat_key",
    "http_basic_password",
    "idp_password",
    "idp_test_user_password",
    "iibpassword",
    "ilo_password",
    "image_alt_ssh_password",
    "image_password",
    "image_server_password",
    "image_ssh_password",
    "infoblox_password",
    "ipmi_password",
    "IronicDatabasePassword",
    "IronicInspectorDatabasePassword",
    "IronicInspectorPassword",
    "IronicPassword",
    "key-password",
    "key-store-password",
    "key_password",
    "keyPassword",
    "keystoreKeyPassword",
    "keystoreKeypassword",
    "keystorePassword",
    "keyStorePassword",
    "KeystoneCredential",
    "KeystoneDatabasePassword",
    "KEYSTONE_FEDERATION_CLIENT_SECRET",
    "KeystoneFernetKey",
    "KeystoneFernetKeys",
    "keytab_base64",
    "LibvirtPassword",
    "licenseSecret",
    "literals",
    "managementPassword",
    "ManilaDatabasePassword",
    "ManilaPassword",
    "MARIADB_PASSWORD",
    "master-password",
    "masterPassword",
    "MASTER_PASSWORD",
    "metadata_proxy_shared_secret",
    "MetadataSecret",
    "METADATA_SHARED_SECRET",
    "MONGODB_BACKUP_PASSWORD",
    "MONGODB_CLUSTER_ADMIN_PASSWORD",
    "MONGODB_CLUSTER_MONITOR_PASSWORD",
    "MONGODB_DATABASE_ADMIN_PASSWORD",
    "MONGODB_USER_ADMIN_PASSWORD",
    "mqpassword",
    "mysql_root_password",
    "mysql_zabbix_password",
    "netapp_password",
    "NeutronDatabasePassword",
    "NeutronPassword",
    "nexusInitialPassword",
    "NodeRootPassword",
    "NovaAPIDatabasePassword",
    "NovaCell0DatabasePassword",
    "NovaCell1DatabasePassword",
    "NovaPassword",
    "oc_login_command",
    "OctaviaDatabasePassword",
    "OctaviaHeartbeatKey",
    "OctaviaPassword",
    "Passphrase",
    "passphrase",
    "PASSPHRASE",
    "Password",
    "password",
    "PASSWORD",
    "pgpassword",
    "pgreplpassword",
    "pg_restic_password",
    "pgRewindPassword",
    "PlacementDatabasePassword",
    "PlacementPassword",
    "postgresPassword",
    "postgresqlPassword",
    "private_key",
    "privatekey",
    "proxy_password",
    "rabbit",
    "rabbitmqPassword",
    "RabbitCookie",
    "redfish_password",
    "redis_password",
    "remote_image_user_password",
    "scimAdminPassword",
    "Secret",
    "secret",
    "SECRET",
    "secret_key",
    "server-ca-passphrase",
    "ServicePassword",
    "slave_connection",
    "SPRING_DATASOURCE_PASSWORD",
    "sql_connection",
    "ssh-privatekey",
    "sshkey",
    "stack_domain_admin_password",
    "staticPasswords",
    "X-Auth-Token",
]
# Masking string
MASK_STR = "**********"

def _excluded_file_ext_regex(exclude_files_re):
    # regex of excluded file extensions
    return r"(^.*(%s).*)" % "|".join(exclude_files_re)

QUICK_KEYWORDS = frozenset([key.lower() for key in PROTECT_KEYS])


class Result(TypedDict):
    """Result returned by the crawl_n_mask module"""

    changed: bool
    strict_pattern_detected: bool


# Pre-compiled regex patterns for log file masking.
LOG_PATTERNS = {
    # Matches: 'password': 'value' OR \n'password': 'value'
    # Groups: (1=prefix, 2=", 3=key, 4=", 5=space-before, 6=sep, 7=space-after, 8=", 9=value, 10=")
    "python_dict_quoted": re.compile(
        r"((?:\s|\\n)*)(['\"])("
        + "|".join(PROTECT_KEYS)
        + r")(['\"])(\s*)([:=])(\s*)(['\"])([^'\"]+)(['\"])",
        re.IGNORECASE,
    ),
    # Matches: 'password': 123456789 OR \n'password': 123456789
    # Groups: (1=prefix, 2=", 3=key, 4=", 5=space-before, 6=sep, 7=space-after, 8=value)
    "python_dict_numeric": re.compile(
        r"((?:\s|\\n)*)(['\"])("
        + "|".join(PROTECT_KEYS)
        + r")(['\"])(\s*)(:)(\s*)(\d{6,})",
        re.IGNORECASE,
    ),
    # Matches: password: value OR netapp_password=secret OR \npassword: value
    # Groups: (1=prefix, 2=key, 3=space-before, 4=sep, 5=space-after,
    # 6=open-quote(optional), 7=value, 8=close-quote(optional))
    "plain_key_value": re.compile(
        r"((?:\s|\\n)*)\b("
        + "|".join(PROTECT_KEYS)
        + r')\b(\s*)([:=])(\s*)(["\']?)([^\s\\"\']+)(["\']?)',
        re.IGNORECASE,
    ),
    # Matches: SHA256 tokens (OpenShift style)
    "sha256_token": re.compile(r"sha256~[A-Za-z0-9_-]+"),
    # Matches: Bearer <token>
    "bearer": re.compile(r"Bearer\s+[a-zA-Z0-9_-]{20,}", re.IGNORECASE),
    # Matches: ://user:pass@host
    "connection_string": re.compile(
        r"://([a-zA-Z0-9_-]+):([a-zA-Z0-9_@!#$%^&*]+)@([a-zA-Z0-9.-]+)"
    ),
    "openai_secret": re.compile(r"sk\-svcacct\S+|sk\-proj\S+|sk\-admin\S+"),
}

# Available CPU-1, Max 8
NUM_WORKERS = min(cpu_count() - 1, 8)


def handle_walk_errors(e):
    raise e


def crawl(module, params: dict) -> Result:
    """
    Crawler function which will crawl through the log directory
    and find eligible files for masking.
    """
    mask_file_args = []
    base_path = os.path.normpath(params["path"])
    excluded_file_ext_regex = _excluded_file_ext_regex(params["exclude_files_re"])
    results = []
    for root, _, files in os.walk(base_path, onerror=handle_walk_errors):
        # Get relative path from our base path
        rel_path = os.path.relpath(root, base_path)

        # Check if any parent directory (not the root) is excluded
        if any(part in params["exclude_dirs"] for part in rel_path.split(os.sep)):
            continue
        for f in files:
            if not re.search(excluded_file_ext_regex, f):
                mask_file_args.append(
                    [
                        {
                            "path": os.path.join(root, f),
                            "strict_patterns": params["strict_patterns"],
                            "strict_masking": params["strict_masking"],
                        }
                    ]
                )
    try:
        with Pool(processes=NUM_WORKERS) as pool:
            results = pool.starmap(mask_file, mask_file_args)
    except Exception as e:
        module.fail_json(msg=f"Failed to mask files: {str(e)}")

    return Result(
        changed=any(r["changed"] for r in results),
        strict_pattern_detected=any(r["strict_pattern_detected"] for r in results),
    )


def _get_masked_string(value):
    # Not process empty strings
    if len(value.strip("'\"")) == 0:
        return value
    if len(value) <= 4:
        return value[:2] + MASK_STR
    return value[:2] + MASK_STR + value[-2:]


def mask_log_line(line: str) -> tuple[str, set[str]]:
    """
    Masks several secrets occurrence in a single line.
    Works good with big file with long lines and sparse secrets.
    """
    masked_patterns = set()

    new_line, count = LOG_PATTERNS["openai_secret"].subn(MASK_STR, line)
    if count and new_line != line:
        masked_patterns.add("openai_secret")
    line = new_line

    line_lower = line.lower()
    has_keyword = any(kw in line_lower for kw in QUICK_KEYWORDS)

    if not has_keyword:
        return line, masked_patterns

    # Pattern 1: 'password': 'value'
    # Groups: (1=prefix, 2=", 3=key, 4=", 5=space-before, 6=sep, 7=space-after, 8=", 9=value, 10=")
    new_line, count = LOG_PATTERNS["python_dict_quoted"].subn(
        lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}{m.group(4)}{m.group(5)}{m.group(6)}{m.group(7)}{m.group(8)}{_get_masked_string(m.group(9))}{m.group(10)}",
        line,
    )
    if count and new_line != line:
        masked_patterns.add("python_dict_quoted")
    line = new_line

    # Pattern 2: 'password': 123456789
    # Groups: (1=prefix, 2=", 3=key, 4=", 5=space-before, 6=sep, 7=space-after, 8=value)
    new_line, count = LOG_PATTERNS["python_dict_numeric"].subn(
        lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}{m.group(4)}{m.group(5)}{m.group(6)}{m.group(7)}{_get_masked_string(m.group(8))}",
        line,
    )
    if count and new_line != line:
        masked_patterns.add("python_dict_numeric")
    line = new_line

    # Pattern 3: password: value OR password = value
    # Groups: (1=prefix, 2=key, 3=space-before, 4=sep, 5=space-after,
    # 6=open-quote(optional), 7=value, 8=close-quote(optional))
    new_line, count = LOG_PATTERNS["plain_key_value"].subn(
        lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}{m.group(4)}{m.group(5)}{m.group(6)}{_get_masked_string(m.group(7))}{m.group(8)}",
        line,
    )
    if count and new_line != line:
        masked_patterns.add("plain_key_value")
    line = new_line

    # SHA256 tokens
    # sha256~abc123... -> sha256~**********
    new_line, count = LOG_PATTERNS["sha256_token"].subn(f"sha256~{MASK_STR}", line)
    if count and new_line != line:
        masked_patterns.add("sha256_token")
    line = new_line

    # Bearer tokens
    # Bearer abc123... -> Bearer **********
    new_line, count = LOG_PATTERNS["bearer"].subn(f"Bearer {MASK_STR}", line)
    if count and new_line != line:
        masked_patterns.add("bearer")
    line = new_line

    # Connection_string tokens
    # mysql://user:pas123@localhost:3306/db -> mysql://*****:*******@:3306/db"
    new_line, count = LOG_PATTERNS["connection_string"].subn(
        f"://{MASK_STR}:{MASK_STR}@", line
    )
    if count and new_line != line:
        masked_patterns.add("connection_string")
    line = new_line

    return line, masked_patterns


def should_skip_ansible_line(line: str) -> bool:
    """
    Identifies if the line is in an Ansible header for Tasks or Plays.

    Returns True for lines that should not be masked.
    """
    line_upper = line.upper()
    return any(pattern.upper() in line_upper for pattern in ANSIBLE_SKIP_PATTERNS)


def mask_log_file_lines(infile, outfile, params) -> Result:
    """
    Mask log file lines with skip logic.

    """
    result = Result(changed=False, strict_pattern_detected=False)
    strict_patterns = (
        set(params["strict_patterns"]) if params["strict_masking"] else set()
    )
    for line in infile:
        # Skip Ansible task headers
        if should_skip_ansible_line(line):
            outfile.write(line)
            continue

        masked_line, masked_patterns = mask_log_line(line)
        if masked_line != line:
            result["changed"] = True

        if strict_patterns & masked_patterns:
            outfile.seek(0)
            outfile.truncate()
            outfile.write("**** (file masked due to strict pattern match) ****\n")
            return Result(changed=True, strict_pattern_detected=True)

        outfile.write(masked_line)

    return result


def handle_strictly_mask_file_exception(file_path: Path, temp_path: Path):
    mode = file_path.stat().st_mode & 0o7777
    temp_path.write_text(
        "**** (file masked due to strict pattern match) ****\n", encoding="utf-8"
    )
    temp_path.chmod(mode)
    temp_path.replace(file_path)


def mask_file(params: dict) -> Result:
    """
    Create temporary file, replace sensitive string with masked,
    then replace the tmp file with original.
    The original file mode is kept, so scripts stay executable.
    Unlink temp file when failure.
    """

    file_path = pathlib.Path(params["path"])
    temp_path = file_path.with_suffix(".tmp")
    try:
        with file_path.open("r", encoding="utf-8") as infile:
            with temp_path.open("w", encoding="utf-8") as outfile:
                result = mask_log_file_lines(infile, outfile, params)
        if result["changed"]:
            temp_path.chmod(file_path.stat().st_mode & 0o7777)
        replace_file(temp_path, file_path, result["changed"])
        return result
    except FileNotFoundError:
        print(f"Warning: File not found (possibly broken symlink): {file_path}")
        return Result(changed=False, strict_pattern_detected=False)
    except Exception:
        print(f"An unexpected error occurred on masking file {file_path}")
        temp_path.unlink(missing_ok=True)
        if params["strict_masking"]:
            handle_strictly_mask_file_exception(file_path, temp_path)
            return Result(changed=True, strict_pattern_detected=False)

        return Result(changed=False, strict_pattern_detected=False)


def replace_file(temp_path, file_path, changed):
    if changed:
        temp_path.replace(file_path)
    else:
        temp_path.unlink(missing_ok=True)


def run_module():
    # define available arguments/parameters a user can pass to the module
    module_args = dict(
        path=dict(type="path", required=True),
        isdir=dict(type="bool", default=False),
        strict_masking=dict(type="bool", default=False),
        strict_patterns=dict(
            type="list",
            elements="str",
            choices=list(LOG_PATTERNS.keys()),
            default=list(LOG_PATTERNS.keys()),
        ),
        exclude_dirs=dict(type="list", elements="str", default=EXCLUDED_DIRS),
        exclude_files_re=dict(type="list", elements="str", default=EXCLUDED_FILE_EXT),
    )

    # seed the result dict in the object
    # we primarily care about changed and strict_pattern_detected
    result = Result(changed=False, strict_pattern_detected=False)

    # the AnsibleModule object will be our abstraction working with Ansible
    # this includes instantiation, a couple of common attr would be the
    # args/params passed to the execution, as well as if the module
    # supports check mode
    module = AnsibleModule(argument_spec=module_args, supports_check_mode=True)

    params = module.params

    # validate if the path exists and no wrong value of isdir and path is
    # provided
    if not os.path.exists(params["path"]):
        module.fail_json(msg="Provided path doesn't exist", path=params["path"])
    if os.path.isdir(params["path"]) != params["isdir"]:
        module.fail_json(msg="Value of isdir/path is incorrect. Please check it")

    # if the user is working with this module in only check mode we do not
    # want to make any changes to the environment, just return the current
    # state with no modifications
    if module.check_mode:
        module.exit_json(**result)

    if params["isdir"]:
        # craw through the provided directly and then
        # process eligible files individually
        result = crawl(module, module.params)

    if not params["isdir"] and not re.search(
        _excluded_file_ext_regex(params["exclude_files_re"]), params["path"]
    ):
        try:
            result = mask_file(module.params)
        except Exception as e:
            module.fail_json(e)

    # in the event of a successful module execution, you will want to
    # simple AnsibleModule.exit_json(), passing the key/value results
    module.exit_json(**result)


if __name__ == "__main__":
    run_module()
