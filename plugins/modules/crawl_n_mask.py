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

author:
    - Amartya Sinha (@amartyasinha)
"""

EXAMPLES = r"""
- name: Mask secrets in all yaml/json/log files within /home/zuul/logs
  cifmw.general.crawl_n_mask:
    path: /home/zuul/logs
    isdir: True

- name: Mask my_secrets.yaml
  cifmw.general.crawl_n_mask:
    path: /home/zuul/logs/my_secrets.yaml

- name: Mask application.log
  cifmw.general.crawl_n_mask:
    path: /var/log/application.log
"""

RETURN = r"""
success:
    description: Status of the execution
    type: bool
    returned: always
    sample: true
"""

import os
import pathlib
import re
from multiprocessing import Pool, cpu_count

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
    "_timing_data_token",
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
    "authEncryptionKey",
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
    "cifmw_openshift_token",
    "CinderDatabasePassword",
    "CinderPassword",
    "client_secret",
    "clientSecret",
    "clientsecret",
    "ClientKey",
    "cloud_admin_user_password",
    "CloudKittyPassword",
    "CredentialKeys0",
    "CredentialKeys1",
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
    "htpasswd",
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
    "IRONIC_HTPASSWD",
    "IRONIC_RPC_HTPASSWD",
    "IronicDatabasePassword",
    "IronicInspectorDatabasePassword",
    "IronicInspectorPassword",
    "IronicPassword",
    "kek",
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
    "simplecryptokek",
    "slave_connection",
    "SPRING_DATASOURCE_PASSWORD",
    "sql_connection",
    "ssh-privatekey",
    "sshkey",
    "stack_domain_admin_password",
    "stackDomainAdminPassword",
    "staticPasswords",
    "SwiftPassword",
    "tls.key",
    "WatcherPassword",
    "X-Auth-Token",
]
# YAML block scalar indicators: the secret, if any, is on the following lines.
YAML_BLOCK_INDICATORS = frozenset(["|", "|-", "|+", ">", ">-", ">+"])
# CLI tools whose credential flags are masked. A flag such as --token or -p is
# only treated as a credential on a line that mentions one of these tools,
# because the same flags mean something else elsewhere (podman run -p 8080:80).
CLI_TOOLS = ["oc", "kubectl", "podman", "docker", "skopeo", "buildah", "helm"]
# Masking string
MASK_STR = "**********"

# regex of excluded file extensions
excluded_file_ext_regex = r"(^.*(%s).*)" % "|".join(EXCLUDED_FILE_EXT)

# Keywords for the quick pre-check. A key that contains another key
# ("adminpassword" contains "password") cannot change the result of a
# substring check, so it is left out to keep the check fast.
_LOWER_KEYS = {key.lower() for key in PROTECT_KEYS}
QUICK_KEYWORDS = frozenset(
    key
    for key in _LOWER_KEYS
    if not any(other_key != key and other_key in key for other_key in _LOWER_KEYS)
)

TOKEN_PREFIXES = frozenset(["sk-proj", "sk-admin", "sk-svcacct"])

_PROTECT_KEYS_RE = "|".join(re.escape(key) for key in PROTECT_KEYS)
_PRIVATE_KEY_LABEL_RE = r"(?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"
# A whole CLI argument (one shell word). Groups: 'single quoted', "double quoted"
# (with \ escapes), any other word, or an unterminated quote running to the end
# of the line. A word can mix escapes (\!, \<space>), quotes and plain characters,
# e.g. pa\ ss, "pa ss"word or pa'ss word'.
_CLI_QUOTED_END = r"(?=[\s;&|)]|$)"
_CLI_VALUE_RE = (
    r"(?:'([^']*)'"
    + _CLI_QUOTED_END
    + r"|\"((?:[^\"\\]|\\.)*)\""
    + _CLI_QUOTED_END
    + r"|((?:\\.|\\(?=\s|$)|'[^']*'|\"(?:[^\"\\]|\\.)*\"|[^\s'\"\\])+)(?=\s|$)"
    + r"|(\S*['\"].*$))"
)
# A value that already looks masked: all mask characters, 'ab**********yz' or
# 'sha256~**********'.
_MASKED_SHAPE_RE = re.compile(
    r"\*{6,}|(?:sha256~|.{0,2})" + re.escape(MASK_STR) + r".{0,2}"
)
# Templated or variable reference values, which are not secrets themselves:
# {{ var }}, $(cmd), ${name} and $UPPER_CASE. A bare $name is only a variable in
# upper case, so a password like $Secret123 or a hash like $y$j9T$salt$hash is
# still masked.
_TEMPLATED_RE = re.compile(
    r"\{\{|\$\(|\$\{[A-Za-z_][A-Za-z0-9_]*\}\Z|\$[A-Z_][A-Z0-9_]*\Z"
)

# Pre-compiled regex patterns for log file masking.
LOG_PATTERNS = {
    # Matches: 'password': 'value' OR \n'password': 'value'
    # Groups: (1=prefix, 2=", 3=key, 4=", 5=space-before, 6=sep, 7=space-after, 8=", 9=value, 10=")
    "python_dict_quoted": re.compile(
        r"((?:\s|\\n)*)(['\"])("
        + _PROTECT_KEYS_RE
        + r")(['\"])(\s*)([:=])(\s*)(['\"])([^'\"]+)(['\"])",
        re.IGNORECASE,
    ),
    # Matches: 'password': 123456789 OR \n'password': 123456789
    # Groups: (1=prefix, 2=", 3=key, 4=", 5=space-before, 6=sep, 7=space-after, 8=value)
    "python_dict_numeric": re.compile(
        r"((?:\s|\\n)*)(['\"])(" + _PROTECT_KEYS_RE + r")(['\"])(\s*)(:)(\s*)(\d{6,})",
        re.IGNORECASE,
    ),
    # Matches: password: value OR netapp_password=secret OR \npassword: value
    # Groups: (1=prefix, 2=key, 3=space-before, 4=sep, 5=space-after,
    # 6=open-quote(optional), 7=value, 8=close-quote(optional))
    "plain_key_value": re.compile(
        r"((?:\s|\\n)*)\b("
        + _PROTECT_KEYS_RE
        + r')\b(\s*)([:=])(\s*)(["\']?)([^\s\\"\']+)(["\']?)',
        re.IGNORECASE,
    ),
    # Matches: SHA256 tokens (OpenShift style)
    "sha256_token": re.compile(r"sha256~[A-Za-z0-9_-]+"),
    # Matches: Bearer <token>
    "bearer": re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]{20,}", re.IGNORECASE),
    # Matches: ://userinfo@ where userinfo is user:pass, :pass or a lone token.
    # The authority ends at the first / ? # or whitespace, so the host, path,
    # query and fragment are kept. Group 1 is the userinfo.
    "connection_string": re.compile(r"://([^/?#\s]+)@"),
    # Matches: JSON Web Tokens (header.payload.signature)
    "jwt": re.compile(
        r"eyJ[A-Za-z0-9_-]{5,}\.eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{10,}"
    ),
    # Matches: a whole private key on one line, e.g. in JSON with \\n escapes
    # Groups: (1=BEGIN marker, 2=key data and escaped newlines, 3=END marker)
    "private_key_inline": re.compile(
        r"(-----BEGIN "
        + _PRIVATE_KEY_LABEL_RE
        + r")(.+?)(-----END "
        + _PRIVATE_KEY_LABEL_RE
        + r")"
    ),
    "private_key_begin": re.compile(r"-----BEGIN " + _PRIVATE_KEY_LABEL_RE),
    "private_key_end": re.compile(r"-----END " + _PRIVATE_KEY_LABEL_RE),
    # Matches: a line of a multi-line private key body, keeping indentation and quotes
    # Groups: (1=indentation and open-quote, 2=key data, 3=close-quote and line ending)
    "private_key_body": re.compile(r"^(\s*['\"]?)([A-Za-z0-9+/=]+)(['\"]?,?\s*)$"),
    # Matches: PEM and PGP armor headers that follow a BEGIN line (before the key data)
    "private_key_header": re.compile(
        r"^\s*(?:Proc-Type|DEK-Info|Version|Comment|MessageID|Hash|Charset):.*$"
    ),
    # Matches: a CLI tool from CLI_TOOLS as a whole word, see CLI_TOOLS
    "cli_tool": re.compile(r"\b(?:%s)\b" % "|".join(CLI_TOOLS)),
    # Matches: --password X OR --token=X OR --creds user:X OR --src-creds=user:X
    # Groups: (1=flag and separator, 2=single-quoted, 3=double-quoted, 4=bare,
    # 5=unterminated quote to the end of the line)
    "cli_secret_flag": re.compile(
        r"((?<!\S)--(?:password|token|(?:src-|dest-)?creds)(?:=|\s+))" + _CLI_VALUE_RE
    ),
    # Matches: login ... -p X (-p is only a password for login subcommands)
    # Groups: (1=everything up to the value, 2-5=value as above)
    "cli_login_password": re.compile(
        r"(\blogin\b.*?(?<!\S)-p(?:=|\s+))" + _CLI_VALUE_RE
    ),
    "openai_secret": re.compile(r"sk\-svcacct\S+|sk\-proj\S+|sk\-admin\S+"),
}

# Available CPU-1, Max 8
NUM_WORKERS = min(cpu_count() - 1, 8)


def handle_walk_errors(e):
    raise e


def crawl(module, path) -> bool:
    """
    Crawler function which will crawl through the log directory
    and find eligible files for masking.
    """
    files_to_process = []
    base_path = os.path.normpath(path)
    results = []
    for root, _, files in os.walk(base_path, onerror=handle_walk_errors):
        # Get relative path from our base path
        rel_path = os.path.relpath(root, base_path)

        # Check if any parent directory (not the root) is excluded
        if any(part in EXCLUDED_DIRS for part in rel_path.split(os.sep)):
            continue
        for f in files:
            if not re.search(excluded_file_ext_regex, f):
                files_to_process.append(os.path.join(root, f))
    try:
        with Pool(processes=NUM_WORKERS) as pool:
            results = pool.map(mask_file, files_to_process)
    except Exception as e:
        module.fail_json(msg=f"Failed to mask files: {str(e)}")

    return any(results)


def _is_templated(value):
    return _TEMPLATED_RE.match(value) is not None


def _get_masked_string(value):
    # Not process empty strings
    if len(value.strip("'\"")) == 0:
        return value
    # A YAML block indicator (the value is on the next lines) or a template
    if value in YAML_BLOCK_INDICATORS or _is_templated(value):
        return value
    # Already masked: a value that only partly contains MASK_STR still has
    # something left to mask
    if _MASKED_SHAPE_RE.fullmatch(value):
        return value
    # A private key already masked in place, keeping its BEGIN and END markers
    if "-----BEGIN " in value and MASK_STR in value:
        return value
    if len(value) <= 4:
        return value[:2] + MASK_STR
    return value[:2] + MASK_STR + value[-2:]


def _mask_cli_argument(match):
    """
    Replaces the value matched by LOG_PATTERNS["cli_secret_flag"] or
    ["cli_login_password"] with MASK_STR. The whole shell word is replaced, and
    the quote style is kept when the value is one quoted string.
    """
    prefix = match.group(1)
    unterminated = match.group(5)
    if unterminated is not None:
        quote = unterminated[0] if unterminated[0] in "'\"" else ""
        return f"{prefix}{quote}{MASK_STR}"
    quotes_and_values = zip(("'", '"', ""), match.group(2, 3, 4))
    quote, value = next(
        (quote, value) for quote, value in quotes_and_values if value is not None
    )
    if not value or _is_templated(value):
        return match.group(0)
    return f"{prefix}{quote}{MASK_STR}{quote}"


def _mask_cli_flags(line):
    """
    Masks credentials passed as command line flags to CLI_TOOLS, e.g.
    oc login -p X, podman login --password=X, skopeo copy --creds user:X.
    The whole argument is replaced, including everything inside its quotes.
    Templated ({{ var }}) and environment variable ($VAR) values are kept.
    """

    if not LOG_PATTERNS["cli_tool"].search(line):
        return line

    line = LOG_PATTERNS["cli_secret_flag"].sub(_mask_cli_argument, line)
    if "login" in line:
        line = LOG_PATTERNS["cli_login_password"].sub(_mask_cli_argument, line)
    return line


def _mask_protected_keys(line):
    """
    Masks values of the keys listed in PROTECT_KEYS.
    """
    # Pattern 1: 'password': 'value'
    # Groups: (1=prefix, 2=", 3=key, 4=", 5=space-before, 6=sep, 7=space-after, 8=", 9=value, 10=")
    line = LOG_PATTERNS["python_dict_quoted"].sub(
        lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}{m.group(4)}{m.group(5)}{m.group(6)}{m.group(7)}{m.group(8)}{_get_masked_string(m.group(9))}{m.group(10)}",
        line,
    )

    # Pattern 2: 'password': 123456789
    # Groups: (1=prefix, 2=", 3=key, 4=", 5=space-before, 6=sep, 7=space-after, 8=value)
    line = LOG_PATTERNS["python_dict_numeric"].sub(
        lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}{m.group(4)}{m.group(5)}{m.group(6)}{m.group(7)}{_get_masked_string(m.group(8))}",
        line,
    )

    # Pattern 3: password: value OR password = value
    # Groups: (1=prefix, 2=key, 3=space-before, 4=sep, 5=space-after,
    # 6=open-quote(optional), 7=value, 8=close-quote(optional))
    line = LOG_PATTERNS["plain_key_value"].sub(
        lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}{m.group(4)}{m.group(5)}{m.group(6)}{_get_masked_string(m.group(7))}{m.group(8)}",
        line,
    )

    return line


def _mask_url_credentials(match):
    userinfo = match.group(1)
    password = userinfo.partition(":")[2] if ":" in userinfo else userinfo
    if _is_templated(password):
        return match.group(0)
    if ":" in userinfo:
        return f"://{MASK_STR}:{MASK_STR}@"
    return f"://{MASK_STR}@"


def _mask_inline_private_key(match):
    """
    Masks a private key written on one line, keeping the BEGIN and END
    markers and the (escaped) newlines around the key data so that JSON
    and YAML strings stay valid.
    """
    body = match.group(2)
    lead = re.match(r"(?:\\+n|\s)*", body).group(0)
    trail = re.search(r"(?:\\+n|\s)*$", body).group(0)
    if len(lead) >= len(body):
        return match.group(0)
    return f"{match.group(1)}{lead}{MASK_STR}{trail}{match.group(3)}"


def _sub(pattern, repl):
    return lambda line: pattern.sub(repl, line)


# Masking steps, run in order. Each is (needles, function): the function only
# runs when the line contains a needle, which is much cheaper than running every
# regex on every line. A needle must be text the step requires, so skipping a
# line never changes the result.
RULES = (
    # OpenAI secret tokens: sk-proj-XXX..., sk-svcacct-XXX..., sk-admin-XXX...
    # sk-proj-12345678-ABCDEFGH -> **********
    (tuple(TOKEN_PREFIXES), _sub(LOG_PATTERNS["openai_secret"], MASK_STR)),
    # JWT: eyJhbGci...eyJzdWIi...signature -> ey**********re
    (
        ("eyj",),
        _sub(LOG_PATTERNS["jwt"], lambda match: _get_masked_string(match.group(0))),
    ),
    # sha256~abc123... -> sha256~**********
    (("sha256~",), _sub(LOG_PATTERNS["sha256_token"], f"sha256~{MASK_STR}")),
    # Bearer abc123... -> Bearer **********
    (("bearer",), _sub(LOG_PATTERNS["bearer"], f"Bearer {MASK_STR}")),
    # mysql://user:pas123@localhost:3306/db -> mysql://**********:**********@localhost:3306/db
    (("://",), _sub(LOG_PATTERNS["connection_string"], _mask_url_credentials)),
    # "key": "-----BEGIN PRIVATE KEY-----\nMIIE...\n-----END PRIVATE KEY-----"
    (
        ("private key",),
        _sub(LOG_PATTERNS["private_key_inline"], _mask_inline_private_key),
    ),
    # oc login -p X, podman login --password=X, skopeo --creds u:X
    (("--", " -"), _mask_cli_flags),
    # password: X, 'token': 'X', ...
    (tuple(QUICK_KEYWORDS), _mask_protected_keys),
)


def mask_log_line(line: str) -> str:
    """
    Masks several secrets occurrence in a single line.
    Works good with big file with long lines and sparse secrets.

    Returns masked line with secrets replaced by MASK_STR
    """

    line_lower = line.lower()
    for needles, mask in RULES:
        if any(needle in line_lower for needle in needles):
            line = mask(line)
    return line


def should_skip_ansible_line(line: str) -> bool:
    """
    Identifies if the line is in an Ansible header for Tasks or Plays.

    Returns True for lines that should not be masked.
    """
    line_upper = line.upper()
    return any(pattern.upper() in line_upper for pattern in ANSIBLE_SKIP_PATTERNS)


# Where a line is relative to a multi-line private key block
_KEY_OUTSIDE, _KEY_HEADERS, _KEY_BODY = range(3)


def _starts_private_key_block(line):
    """
    True when the line opens a private key (-----BEGIN ... PRIVATE KEY-----)
    that is not closed on the same line. A key written on one line is masked
    by mask_log_line instead.
    """
    return (
        "PRIVATE KEY" in line
        and LOG_PATTERNS["private_key_begin"].search(line) is not None
        and LOG_PATTERNS["private_key_end"].search(line) is None
    )


def _mask_private_key_line(line, state):
    """
    Handles a line inside a multi-line private key block: key data is replaced
    by MASK_STR, and the END marker, blank lines and headers are kept.
    Armor headers (Version:, Proc-Type:, ...) are only accepted before the key
    data starts, so a truncated block cannot swallow the log lines after it.

    Returns (text, state). text is None when the line is not part of the key,
    which means the block is truncated and the line needs normal processing.
    """
    if LOG_PATTERNS["private_key_end"].search(line):
        return line, _KEY_OUTSIDE
    body = LOG_PATTERNS["private_key_body"].match(line)
    if body:
        return f"{body.group(1)}{MASK_STR}{body.group(3)}", _KEY_BODY
    if not line.strip():
        return line, state
    if state == _KEY_HEADERS and LOG_PATTERNS["private_key_header"].match(line):
        return line, state
    return None, _KEY_OUTSIDE


def mask_log_file_lines(infile, outfile, changed) -> bool:
    """
    Mask log file lines with skip logic.

    Lines between a private key BEGIN marker and its END marker are masked,
    keeping the markers. This needs state across lines, so it lives here and not
    in mask_log_line, which only sees one line at a time and lets a log of any
    size be processed line by line.
    """
    key_state = _KEY_OUTSIDE
    for line in infile:
        # Skip Ansible task headers
        if should_skip_ansible_line(line):
            outfile.write(line)
            continue

        if key_state != _KEY_OUTSIDE:
            text, key_state = _mask_private_key_line(line, key_state)
            if text is not None:
                changed = changed or text != line
                outfile.write(text)
                continue

        if _starts_private_key_block(line):
            key_state = _KEY_HEADERS

        masked_line = mask_log_line(line)
        if masked_line != line:
            changed = True
        outfile.write(masked_line)

    return changed


def mask_file(path) -> bool:
    """
    Create temporary file, replace sensitive string with masked,
    then replace the tmp file with original.
    The original file mode is kept, so scripts stay executable.
    Unlink temp file when failure.
    """

    changed = False
    file_path = pathlib.Path(path)
    temp_path = file_path.with_suffix(".tmp")
    try:
        with file_path.open("r", encoding="utf-8") as infile:
            with temp_path.open("w", encoding="utf-8") as outfile:
                changed = mask_log_file_lines(infile, outfile, changed)
        if changed:
            temp_path.chmod(file_path.stat().st_mode & 0o7777)
        replace_file(temp_path, file_path, changed)
        return changed
    except FileNotFoundError:
        print(f"Warning: File not found (possibly broken symlink): {file_path}")
        return False
    except Exception as e:
        print(f"An unexpected error occurred on masking file {file_path}: {e}")
        temp_path.unlink(missing_ok=True)
        return False


def replace_file(temp_path, file_path, changed):
    if changed:
        temp_path.replace(file_path)
    else:
        temp_path.unlink(missing_ok=True)


def run_module():
    # define available arguments/parameters a user can pass to the module
    module_args = dict(
        path=dict(type="path", required=True), isdir=dict(type="bool", default=False)
    )

    # seed the result dict in the object
    # we primarily care about changed and state
    # changed is if this module effectively modified the target
    # state will include any data that you want your module to pass back
    # for consumption, for example, in a subsequent task
    changed = False
    result = dict(changed=changed)

    # the AnsibleModule object will be our abstraction working with Ansible
    # this includes instantiation, a couple of common attr would be the
    # args/params passed to the execution, as well as if the module
    # supports check mode
    module = AnsibleModule(argument_spec=module_args, supports_check_mode=True)

    params = module.params
    path = params["path"]
    isdir = params["isdir"]

    # validate if the path exists and no wrong value of isdir and path is
    # provided
    if not os.path.exists(path):
        module.fail_json(msg="Provided path doesn't exist", path=path)
    if os.path.isdir(path) != isdir:
        module.fail_json(msg="Value of isdir/path is incorrect. Please check it")

    # if the user is working with this module in only check mode we do not
    # want to make any changes to the environment, just return the current
    # state with no modifications
    if module.check_mode:
        module.exit_json(**result)

    if isdir:
        # craw through the provided directly and then
        # process eligible files individually
        changed = crawl(module, path)

    if not isdir and not re.search(excluded_file_ext_regex, path):
        try:
            changed = mask_file(path)
        except Exception as e:
            module.fail_json(e)

    result.update(changed=changed)
    # in the event of a successful module execution, you will want to
    # simple AnsibleModule.exit_json(), passing the key/value results
    module.exit_json(**result)


if __name__ == "__main__":
    run_module()
