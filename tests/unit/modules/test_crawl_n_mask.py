import json
import os
import tempfile
from unittest.mock import MagicMock, patch

import pytest

from plugins.modules import crawl_n_mask as cnm

# Fake JWT (header.payload.signature) and its masked form
JWT = "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiJrb25mbHV4LWJvdC0wIn0.c2lnbmF0dXJlLXZhbHVlLWhlcmU"
MASKED_JWT = "ey**********mU"

# Fake private key and certificate bodies
KEY_LINES = [
    "MIIEowIBAAKCAQEAu1SU1LfVLPHCozMxH2Mo4lgOEePzNm0tRgeLezV6ffAt0gun",
    "VTLw7onLRnrq0/IzW7yWR7QkrmBL7jTKEn5u+qKhbwKfBstIs+bMY2Zkp18gnTxK",
    "LxoS2tFczGkPLPgizskuemMghRniWaoLcyehkd3qqGElvW/VDL5AaWTg0nLVkjRo",
]
CERT_LINES = [
    "MIIDazCCAlOgAwIBAgIUJ+WbvR3HcaGxGzVq5vBHzCQ0OlYwDQYJKoZIhvcNAQEL",
    "BQAwRTELMAkGA1UEBhMCQVUxEzARBgNVBAgMClNvbWUtU3RhdGUxITAfBgNVBAoM",
]


class TestCrawlNMask:

    @pytest.mark.parametrize(
        "test_dir, expected_files",
        [
            ("/test", [("/test", [], ["file.yaml"])]),
            ("/controller", [("/controller", [], ["another.yaml"])]),
        ],
    )
    def test_crawl_true(self, test_dir, expected_files):
        with patch("os.walk") as mock_walk, patch(
            "plugins.modules.crawl_n_mask.Pool"
        ) as mock_pool:
            mock_walk.return_value = expected_files
            # Mock the Pool context manager and map method
            mock_pool_instance = MagicMock()
            mock_pool.return_value.__enter__.return_value = mock_pool_instance
            mock_pool_instance.map.return_value = [True]  # At least one file changed
            module = MagicMock()
            changed = cnm.crawl(module, test_dir)
            assert changed

    @pytest.mark.parametrize(
        "test_dir, expected_files",
        [
            ("/tmp", [("/tmp", [], ["ignore.yaml"])]),
            ("/controller", [("/controller", [], ["notyaml.log"])]),
            ("venv", [("venv", [], ["should_be_skipped.yaml"])]),
            ("crc", [("crc", [], ["skip_me_venv.yaml"])]),
        ],
    )
    def test_crawl_false(self, test_dir, expected_files):
        with patch("os.walk") as mock_walk, patch(
            "plugins.modules.crawl_n_mask.Pool"
        ) as mock_pool:
            mock_walk.return_value = expected_files
            # Mock the Pool context manager and map method
            mock_pool_instance = MagicMock()
            mock_pool.return_value.__enter__.return_value = mock_pool_instance
            mock_pool_instance.map.return_value = [False]  # No files changed
            module = MagicMock()
            changed = cnm.crawl(module, test_dir)
            assert not changed

    def test_get_masked_string_scenario_1(self):
        example_value = "test1234"
        expected_value = "te**********34"
        test_value = cnm._get_masked_string(example_value)
        assert expected_value == test_value

    def test_get_masked_string_scenario_2(self):
        example_value = "examplea_keytab"
        expected_value = "ex**********ab"
        test_value = cnm._get_masked_string(example_value)
        assert expected_value == test_value

    def test_get_masked_string_scenario_3(self):
        example_value = ""
        expected_value = ""
        test_value = cnm._get_masked_string(example_value)
        assert expected_value == test_value

    def test_get_masked_string_scenario_4(self):
        example_value = "test"
        expected_value = "te**********"
        test_value = cnm._get_masked_string(example_value)
        assert expected_value == test_value

    @pytest.mark.parametrize(
        "input_line, expected_output",
        [
            # Test python dict quoted pattern
            (
                "'admin_password': 'SuperSecret123'",
                "'admin_password': 'Su**********23'",
            ),
            (
                '"AdminPassword": "MyP@ssw0rd"',
                '"AdminPassword": "My**********rd"',
            ),
            # Test numeric passwords
            (
                "'db-password': 123456789",
                "'db-password': 12**********89",
            ),
            # Test empty value
            (
                "password: ''",
                "password: ''",
            ),
            # Test plain key-value pattern
            (
                "admin_password: secret123",
                "admin_password: se**********23",
            ),
            (
                'password: "abc123"',
                'password: "ab**********23"',
            ),
            (
                "password: 'abc123'",
                "password: 'ab**********23'",
            ),
            (
                "mysql_root_password=MyPassword",
                "mysql_root_password=My**********rd",
            ),
            # Test SHA256 tokens - treated as plain key:value
            (
                "X-Auth-Token sha256~abc123def456ghi789",
                "X-Auth-Token sha256~**********",
            ),
            # Test Bearer tokens - value gets masked
            (
                "bearerToken: eyJhbGciOiJIU2d12ansnR5cCI6IkpXVCJ9",
                "bearerToken: ey**********J9",
            ),
            # Test connection strings - credentials in URL get masked, host is kept
            (
                "admin_password in mysql://user:password123@localhost:3306/db",
                "admin_password in mysql://**********:**********@localhost:3306/db",
            ),
            # Test line without secrets - should remain unchanged
            (
                "This is a normal log line without secrets",
                "This is a normal log line without secrets",
            ),
            # Test multiple secrets in one line
            (
                "'admin_password': 'secret1' and 'db-password'= 'secret2'",
                "'admin_password': 'se**********t1' and 'db-password'= 'se**********t2'",
            ),
            # Test additional keys from PROTECT_KEYS
            (
                "redis_password: myRedisSecret",
                "redis_password: my**********et",
            ),
            (
                "clientSecret:oauth2secret",
                "clientSecret:oa**********et",
            ),
            (
                "postgresPassword :dbP@ssw0rd!",
                "postgresPassword :db**********d!",
            ),
            (
                "'BARBICAN_SIMPLE_CRYPTO_ENCRYPTION_KEY' : 'sE12312341==48943y21'",
                "'BARBICAN_SIMPLE_CRYPTO_ENCRYPTION_KEY' : 'sE**********21'",
            ),
            # test OpenAI secret masking
            (
                "This is a secret token sk-svcacct-12345678-ABCDEFGHJIJK",
                "This is a secret token **********",
            ),
            (
                "This is a secret token sk-admin-12345678-ABCDEFGHJIJK",
                "This is a secret token **********",
            ),
            (
                "This is a secret token sk-proj-12345678-ABCDEFGHJIJK",
                "This is a secret token **********",
            ),
        ],
    )
    def test_mask_log_line(self, input_line, expected_output):
        result = cnm.mask_log_line(input_line)
        assert result == expected_output

    @pytest.mark.parametrize(
        "input_line, expected_output",
        [
            # URL credentials in a line without any PROTECT_KEYS keyword
            (
                "timing_data_repo: https://user:glpat-Ab1Cd2Ef3@gitlab.example.com/ci/timing-data",
                "timing_data_repo: https://**********:**********@gitlab.example.com/ci/timing-data",
            ),
            # Password with . ~ + = - and username with a dot
            (
                "url=https://first.last:pa.ss~w+rd=-x@example.com/path",
                "url=https://**********:**********@example.com/path",
            ),
            # Empty username
            (
                "redis_url: redis://:hunter22@redis.example.com:6379/0",
                "redis_url: redis://**********:**********@redis.example.com:6379/0",
            ),
            # Token in the username slot, no password
            (
                "git clone https://ghp_AbC123@github.com/org/repo.git",
                "git clone https://**********@github.com/org/repo.git",
            ),
            (
                "url: ssh://git@github.com/org/repo",
                "url: ssh://**********@github.com/org/repo",
            ),
            # Host, port, path, query and fragment are kept
            (
                "https://ghp_AbC123@host.example.com:8443/p/q?ref=main&x=1#frag",
                "https://**********@host.example.com:8443/p/q?ref=main&x=1#frag",
            ),
            (
                "https://user:pa.ss@host.example.com/p?token=abc#frag",
                "https://**********:**********@host.example.com/p?token=abc#frag",
            ),
            (
                "https://user:pa.ss@host.example.com?ref=main",
                "https://**********:**********@host.example.com?ref=main",
            ),
            # "@" inside the password
            (
                "https://user:p@ss@host.example.com/x",
                "https://**********:**********@host.example.com/x",
            ),
            # "@" after the authority is not credentials
            (
                "https://github.com/org/repo@v1.0",
                "https://github.com/org/repo@v1.0",
            ),
            (
                "https://host.example.com?user=a@b.com",
                "https://host.example.com?user=a@b.com",
            ),
            # Templated credentials are kept
            (
                "https://{{ token }}@host.example.com/x",
                "https://{{ token }}@host.example.com/x",
            ),
            (
                "https://${TOKEN}@host.example.com/x",
                "https://${TOKEN}@host.example.com/x",
            ),
            (
                "https://$TOKEN@host.example.com/x",
                "https://$TOKEN@host.example.com/x",
            ),
            (
                "https://user:$y$j9T$salt$hash@host.example.com/x",
                "https://**********:**********@host.example.com/x",
            ),
            (
                'timing_data_repo: "https://user:{{ _timing_data_token }}@gitlab.example.com/ci"',
                'timing_data_repo: "https://user:{{ _timing_data_token }}@gitlab.example.com/ci"',
            ),
            # URLs without credentials are kept
            (
                "image: docker://quay.io:443/org/image@sha256:0123456789abcdef",
                "image: docker://quay.io:443/org/image@sha256:0123456789abcdef",
            ),
            (
                "cifmw_openshift_api: https://api.ocp.openstack.lab:6443",
                "cifmw_openshift_api: https://api.ocp.openstack.lab:6443",
            ),
            # sha256~ and Bearer tokens in lines without a keyword
            (
                "oc whoami -t returned sha256~AbCdEf123_-xyz456",
                "oc whoami -t returned sha256~**********",
            ),
            (
                "cifmw_openshift_token: sha256~AbCdEf123_-xyz456",
                "cifmw_openshift_token: sha256~**********",
            ),
            (
                "Authorization: Bearer abcdefghijklmnopqrstuvwxyz012345",
                "Authorization: Bearer **********",
            ),
            (
                f"Authorization: Bearer {JWT}",
                f"Authorization: Bearer {MASKED_JWT}",
            ),
        ],
    )
    def test_mask_log_line_value_patterns(self, input_line, expected_output):
        assert cnm.mask_log_line(input_line) == expected_output

    @pytest.mark.parametrize(
        "input_line, expected_output",
        [
            # JWT under a username key, unquoted and quoted
            (f"    ci-bot-0: {JWT}", f"    ci-bot-0: {MASKED_JWT}"),
            (
                f"    1234567|service-account: '{JWT}'",
                f"    1234567|service-account: '{MASKED_JWT}'",
            ),
            # JWT in JSON and in escaped JSON
            (
                f'{{"registry.stage.redhat.io":{{"1234567|service-account":"{JWT}"}}}}',
                f'{{"registry.stage.redhat.io":{{"1234567|service-account":"{MASKED_JWT}"}}}}',
            ),
            (
                f'\\"ci-bot-0\\":\\"{JWT}\\"',
                f'\\"ci-bot-0\\":\\"{MASKED_JWT}\\"',
            ),
            # JWT passed as a CLI flag
            (
                f"oc login --token={JWT} https://api.example.com:6443",
                "oc login --token=********** https://api.example.com:6443",
            ),
            # A single base64 segment starting with eyJ is not a JWT
            (
                "data: eyJhdXRocyI6e30K",
                "data: eyJhdXRocyI6e30K",
            ),
        ],
    )
    def test_mask_log_line_jwt(self, input_line, expected_output):
        assert cnm.mask_log_line(input_line) == expected_output

    @pytest.mark.parametrize(
        "input_line, expected_output",
        [
            (
                "oc login -u kubeadmin -p Abc12-xyZ  https://api.ocp.openstack.lab:6443",
                "oc login -u kubeadmin -p **********  https://api.ocp.openstack.lab:6443",
            ),
            (
                "podman login --password=hunter22 registry.example.com",
                "podman login --password=********** registry.example.com",
            ),
            (
                "podman login -u user --password 'hunter22' registry.example.com",
                "podman login -u user --password '**********' registry.example.com",
            ),
            (
                "oc get pods --token abcdefgh12345678",
                "oc get pods --token **********",
            ),
            (
                "skopeo copy --src-creds myuser:S3cr3tVal docker://a docker://b",
                "skopeo copy --src-creds ********** docker://a docker://b",
            ),
            (
                "skopeo inspect --creds=u:topsecret docker://quay.io/x",
                "skopeo inspect --creds=********** docker://quay.io/x",
            ),
            # The whole quoted argument is replaced, including spaces and quotes
            (
                "podman login --password 'my secret pass' registry.example.com",
                "podman login --password '**********' registry.example.com",
            ),
            (
                'podman login --password "pa\'ss word" registry.example.com',
                'podman login --password "**********" registry.example.com',
            ),
            (
                r'podman login --password "pa\"ss word" registry.example.com',
                'podman login --password "**********" registry.example.com',
            ),
            (
                "oc login --token='abc def' https://api.example.com:6443",
                "oc login --token='**********' https://api.example.com:6443",
            ),
            (
                "oc login -u admin -p 'my pass word' https://api.example.com:6443",
                "oc login -u admin -p '**********' https://api.example.com:6443",
            ),
            # Shell escapes are part of the argument
            (
                r"podman login --password \!SuperSecret123 registry.example.com",
                "podman login --password ********** registry.example.com",
            ),
            (
                r"podman login --password my\ secret\ pass registry.example.com",
                "podman login --password ********** registry.example.com",
            ),
            (
                r"podman login --password=pa\$\$word registry.example.com",
                "podman login --password=********** registry.example.com",
            ),
            (
                r"oc login -u admin -p \!Secret1 https://api.example.com:6443",
                "oc login -u admin -p ********** https://api.example.com:6443",
            ),
            # A word can mix quotes, escapes and plain characters
            (
                "podman login --password pa'ss word'x registry.example.com",
                "podman login --password ********** registry.example.com",
            ),
            (
                'podman login --password "pa ss"word registry.example.com',
                "podman login --password ********** registry.example.com",
            ),
            # An unterminated quote after plain characters is masked to the end
            (
                "podman login --password ab'cd ef",
                "podman login --password **********",
            ),
            # An unterminated quote (truncated log) is masked to the end of the line
            (
                "podman login --password 'abc def",
                "podman login --password '**********",
            ),
            # Empty values are kept
            (
                "podman login --password '' registry.example.com",
                "podman login --password '' registry.example.com",
            ),
            # Templates, environment variables and non-credential flags are kept
            (
                'podman login --password "{{ cifmw_pass }}" registry.example.com',
                'podman login --password "{{ cifmw_pass }}" registry.example.com',
            ),
            (
                "podman login -u {{ user }} -p {{ cifmw_pass }} registry.example.com",
                "podman login -u {{ user }} -p {{ cifmw_pass }} registry.example.com",
            ),
            (
                'podman login -u user -p "{{ cifmw_pass }}" registry.example.com',
                'podman login -u user -p "{{ cifmw_pass }}" registry.example.com',
            ),
            (
                "podman login -p $REGISTRY_PASSWORD registry.example.com",
                "podman login -p $REGISTRY_PASSWORD registry.example.com",
            ),
            (
                "podman login --password-stdin registry.example.com",
                "podman login --password-stdin registry.example.com",
            ),
            (
                "oc patch etcd/cluster --type=merge -p '{\"spec\": {}}'",
                "oc patch etcd/cluster --type=merge -p '{\"spec\": {}}'",
            ),
            (
                "podman run -p 8080:80 --user 1000:1000 image",
                "podman run -p 8080:80 --user 1000:1000 image",
            ),
        ],
    )
    def test_mask_log_line_cli_flags(self, input_line, expected_output):
        assert cnm.mask_log_line(input_line) == expected_output

    @pytest.mark.parametrize(
        "input_line, expected_output",
        [
            (
                "  CloudKittyPassword: c2VjcmV0MTIz",
                "  CloudKittyPassword: c2**********Iz",
            ),
            ("  SwiftPassword: c2VjcmV0MTIz", "  SwiftPassword: c2**********Iz"),
            (
                '"WatcherPassword": "c2VjcmV0MTIz"',
                '"WatcherPassword": "c2**********Iz"',
            ),
            (
                "_timing_data_token: Zoqabc123def456",
                "_timing_data_token: Zo**********56",
            ),
            (
                "stackDomainAdminPassword: abcdef123456",
                "stackDomainAdminPassword: ab**********56",
            ),
            ("IRONIC_HTPASSWD=admin:$2y$05$abcdef", "IRONIC_HTPASSWD=ad**********ef"),
            ("kek = dGhpc2lzYWtla3ZhbHVl==", "kek = dG**********=="),
            (
                "            simplecryptokek: dGhpc2lz",
                "            simplecryptokek: dG**********lz",
            ),
            (
                "            authEncryptionKey: abcdef123456",
                "            authEncryptionKey: ab**********56",
            ),
            ("  CredentialKeys0: Zm9vYmFy", "  CredentialKeys0: Zm**********Fy"),
            ("  tls.key: LS0tLS1CRUdJTiBSU0E=", "  tls.key: LS**********E="),
            # Keys are matched literally ("." is not a regex wildcard)
            ("  tlsXkey: LS0tLS1CRUdJTiBSU0E=", "  tlsXkey: LS0tLS1CRUdJTiBSU0E="),
            # Non-secret keys are kept
            ("secretName: foo", "secretName: foo"),
            (
                "ovn_sb_private_key = /etc/pki/tls/private/ovndb.key",
                "ovn_sb_private_key = /etc/pki/tls/private/ovndb.key",
            ),
            # Templated and environment variable values are kept, not mangled
            (
                "\"_timing_data_token\": \"{{ lookup('file', '/home/zuul/t', errors='ignore') }}\",",
                "\"_timing_data_token\": \"{{ lookup('file', '/home/zuul/t', errors='ignore') }}\",",
            ),
            (
                "cifmw_openshift_token={{ cifmw_openshift_login_token | default(omit) }}",
                "cifmw_openshift_token={{ cifmw_openshift_login_token | default(omit) }}",
            ),
            ("password: $REGISTRY_PASSWORD", "password: $REGISTRY_PASSWORD"),
            ("password: ${REGISTRY_PASSWORD}", "password: ${REGISTRY_PASSWORD}"),
            # Hashes and passwords starting with "$" are not variables
            ("htpasswd: $2y$05$abcdefghijkl", "htpasswd: $2**********kl"),
            (
                "password: $y$j9T$salt$abcdefghijklmnopqrstuv",
                "password: $y**********uv",
            ),
            ("password: $6$rounds$abcdefghijkl", "password: $6**********kl"),
            ("password: $argon2id$v=19$m=65536", "password: $a**********36"),
            # A bare $name is only a variable in upper case
            ("password: $Secret123", "password: $S**********23"),
            ("password: $secret", "password: $s**********et"),
            ("password: ${my_var}", "password: ${my_var}"),
            ("password: $(cat /run/secret)", "password: $(cat /run/secret)"),
            # Values that are already masked are kept (masking is idempotent)
            ("password: ************", "password: ************"),
            ("password: ab**********yz", "password: ab**********yz"),
            (
                "cifmw_openshift_token: sha256~**********",
                "cifmw_openshift_token: sha256~**********",
            ),
            # A value that only partly contains the mask still has a secret left
            (
                "password: ab**********yz:s3cretvalue",
                "password: ab**********ue",
            ),
            # YAML block indicator is kept, the block is handled line by line
            ("    private_key: |", "    private_key: |"),
        ],
    )
    def test_mask_log_line_key_names(self, input_line, expected_output):
        assert cnm.mask_log_line(input_line) == expected_output

    def test_mask_log_line_control_plane_secret(self):
        keys = [
            "AdminPassword",
            "AodhDatabasePassword",
            "AodhPassword",
            "BarbicanDatabasePassword",
            "BarbicanPassword",
            "BarbicanSimpleCryptoKEK",
            "CeilometerPassword",
            "CinderDatabasePassword",
            "CinderPassword",
            "CloudKittyPassword",
            "DatabasePassword",
            "DbRootPassword",
            "DesignateDatabasePassword",
            "DesignatePassword",
            "GlanceDatabasePassword",
            "GlancePassword",
            "HeatAuthEncryptionKey",
            "HeatDatabasePassword",
            "HeatPassword",
            "IronicDatabasePassword",
            "IronicInspectorDatabasePassword",
            "IronicInspectorPassword",
            "IronicPassword",
            "KeystoneDatabasePassword",
            "ManilaDatabasePassword",
            "ManilaPassword",
            "MetadataSecret",
            "NeutronDatabasePassword",
            "NeutronPassword",
            "NovaAPIDatabasePassword",
            "NovaCell0DatabasePassword",
            "NovaCell1DatabasePassword",
            "NovaPassword",
            "OctaviaDatabasePassword",
            "OctaviaHeartbeatKey",
            "OctaviaPassword",
            "PlacementDatabasePassword",
            "PlacementPassword",
            "SwiftPassword",
            "WatcherPassword",
        ]
        for key in keys:
            line = f"  {key}: c2VjcmV0dmFsdWUxMjM0NQ==\n"
            assert cnm.mask_log_line(line) == f"  {key}: c2**********==\n", key

    @pytest.mark.parametrize(
        "input_line, expected_output",
        [
            # Generic field name, so detection does not depend on PROTECT_KEYS
            (
                '{"key":"-----BEGIN PRIVATE KEY-----\\n%s\\n-----END PRIVATE KEY-----"}'
                % "\\n".join(KEY_LINES),
                '{"key":"-----BEGIN PRIVATE KEY-----\\n**********\\n-----END PRIVATE KEY-----"}',
            ),
            (
                '{"data":"-----BEGIN RSA PRIVATE KEY-----\\n%s\\n-----END RSA PRIVATE KEY-----\\n","other":"x"}'
                % "\\n".join(KEY_LINES),
                '{"data":"-----BEGIN RSA PRIVATE KEY-----\\n**********\\n-----END RSA PRIVATE KEY-----\\n","other":"x"}',
            ),
            # Key under a protected key name keeps its markers too
            (
                '{"private_key":"-----BEGIN PRIVATE KEY-----\\n%s\\n-----END PRIVATE KEY-----"}'
                % KEY_LINES[0],
                '{"private_key":"-----BEGIN PRIVATE KEY-----\\n**********\\n-----END PRIVATE KEY-----"}',
            ),
            # Spaces instead of newlines
            (
                "key: -----BEGIN OPENSSH PRIVATE KEY----- %s -----END OPENSSH PRIVATE KEY-----"
                % KEY_LINES[0],
                "key: -----BEGIN OPENSSH PRIVATE KEY----- ********** -----END OPENSSH PRIVATE KEY-----",
            ),
            # Two keys on one line
            (
                "a=-----BEGIN PRIVATE KEY-----%s-----END PRIVATE KEY----- b=-----BEGIN PRIVATE KEY-----%s-----END PRIVATE KEY-----"
                % (KEY_LINES[0], KEY_LINES[1]),
                "a=-----BEGIN PRIVATE KEY-----**********-----END PRIVATE KEY----- b=-----BEGIN PRIVATE KEY-----**********-----END PRIVATE KEY-----",
            ),
            # A key with no data between the markers has nothing to mask
            (
                '{"key":"-----BEGIN PRIVATE KEY-----\\n-----END PRIVATE KEY-----"}',
                '{"key":"-----BEGIN PRIVATE KEY-----\\n-----END PRIVATE KEY-----"}',
            ),
            # Certificates are not masked
            (
                '{"crt":"-----BEGIN CERTIFICATE-----\\n%s\\n-----END CERTIFICATE-----"}'
                % CERT_LINES[0],
                '{"crt":"-----BEGIN CERTIFICATE-----\\n%s\\n-----END CERTIFICATE-----"}'
                % CERT_LINES[0],
            ),
        ],
    )
    def test_mask_log_line_inline_private_key(self, input_line, expected_output):
        assert cnm.mask_log_line(input_line) == expected_output

    def test_mask_log_line_inline_private_key_stays_valid_json(self):
        line = (
            '{"key":"-----BEGIN PRIVATE KEY-----\\n%s\\n-----END PRIVATE KEY-----"}'
            % ("\\n".join(KEY_LINES))
        )
        assert json.loads(cnm.mask_log_line(line)) == {
            "key": "-----BEGIN PRIVATE KEY-----\n**********\n-----END PRIVATE KEY-----"
        }

    def test_mask_file_inline_private_key(self):
        line = (
            '{"key":"-----BEGIN PRIVATE KEY-----\\n%s\\n-----END PRIVATE KEY-----"}'
            % ("\\n".join(KEY_LINES))
        )
        changed, result = self._mask_content(line + "\nnext: line\n", suffix=".json")
        assert changed
        assert result == (
            '{"key":"-----BEGIN PRIVATE KEY-----\\n**********\\n-----END PRIVATE KEY-----"}\n'
            "next: line\n"
        )

    def _mask_content(self, content, suffix=".yaml"):
        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=suffix) as f:
            f.write(content)
            temp_path = f.name
        try:
            changed = cnm.mask_file(temp_path)
            with open(temp_path, "r") as f:
                return changed, f.read()
        finally:
            os.unlink(temp_path)

    def test_mask_file_private_key_yaml_block(self):
        content = "\n".join(
            [
                "spec:",
                "  tls:",
                "    certificate: |",
                "      -----BEGIN CERTIFICATE-----",
                *[f"      {line}" for line in CERT_LINES],
                "      -----END CERTIFICATE-----",
                "    key: |",
                "      -----BEGIN RSA PRIVATE KEY-----",
                *[f"      {line}" for line in KEY_LINES],
                "      -----END RSA PRIVATE KEY-----",
                "    termination: edge",
                "",
            ]
        )
        expected = "\n".join(
            [
                "spec:",
                "  tls:",
                "    certificate: |",
                "      -----BEGIN CERTIFICATE-----",
                *[f"      {line}" for line in CERT_LINES],
                "      -----END CERTIFICATE-----",
                "    key: |",
                "      -----BEGIN RSA PRIVATE KEY-----",
                *["      **********" for _ in KEY_LINES],
                "      -----END RSA PRIVATE KEY-----",
                "    termination: edge",
                "",
            ]
        )
        changed, result = self._mask_content(content)
        assert changed
        assert result == expected

    def test_mask_file_private_key_whole_file(self):
        content = "\n".join(
            [
                "-----BEGIN OPENSSH PRIVATE KEY-----",
                *KEY_LINES,
                "-----END OPENSSH PRIVATE KEY-----",
                "",
            ]
        )
        changed, result = self._mask_content(content, suffix="")
        assert changed
        assert result == "\n".join(
            [
                "-----BEGIN OPENSSH PRIVATE KEY-----",
                *["**********" for _ in KEY_LINES],
                "-----END OPENSSH PRIVATE KEY-----",
                "",
            ]
        )

    def test_mask_file_private_key_under_private_key_block(self):
        content = "\n".join(
            [
                "    private_key: |",
                "      -----BEGIN PRIVATE KEY-----",
                *[f"      {line}" for line in KEY_LINES],
                "      -----END PRIVATE KEY-----",
                "",
            ]
        )
        changed, result = self._mask_content(content)
        assert changed
        assert result.splitlines()[0] == "    private_key: |"
        for line in KEY_LINES:
            assert line not in result

    def test_mask_file_private_key_truncated(self):
        content = "\n".join(
            [
                "      -----BEGIN RSA PRIVATE KEY-----",
                f"      {KEY_LINES[0]}",
                "    termination: edge",
                "    normal_config: some_value",
                "",
            ]
        )
        changed, result = self._mask_content(content)
        assert changed
        assert result == "\n".join(
            [
                "      -----BEGIN RSA PRIVATE KEY-----",
                "      **********",
                "    termination: edge",
                "    normal_config: some_value",
                "",
            ]
        )

    def test_mask_file_private_key_pem_headers(self):
        content = "\n".join(
            [
                "-----BEGIN RSA PRIVATE KEY-----",
                "Proc-Type: 4,ENCRYPTED",
                "DEK-Info: AES-128-CBC,0123456789ABCDEF0123456789ABCDEF",
                "",
                *KEY_LINES,
                "-----END RSA PRIVATE KEY-----",
                "after: line",
                "",
            ]
        )
        changed, result = self._mask_content(content, suffix="")
        assert changed
        assert result == "\n".join(
            [
                "-----BEGIN RSA PRIVATE KEY-----",
                "Proc-Type: 4,ENCRYPTED",
                "DEK-Info: AES-128-CBC,0123456789ABCDEF0123456789ABCDEF",
                "",
                *["**********" for _ in KEY_LINES],
                "-----END RSA PRIVATE KEY-----",
                "after: line",
                "",
            ]
        )

    @pytest.mark.parametrize(
        "header",
        ["Version: GnuPG v2", "Comment: key", "Hash: SHA256", "Charset: utf-8"],
    )
    def test_mask_file_private_key_pgp_armor(self, header):
        content = "\n".join(
            [
                "-----BEGIN PGP PRIVATE KEY BLOCK-----",
                header,
                "",
                *KEY_LINES,
                "=AbCd",
                "-----END PGP PRIVATE KEY BLOCK-----",
                "",
            ]
        )
        changed, result = self._mask_content(content, suffix="")
        assert changed
        assert result == "\n".join(
            [
                "-----BEGIN PGP PRIVATE KEY BLOCK-----",
                header,
                "",
                *["**********" for _ in KEY_LINES],
                "**********",
                "-----END PGP PRIVATE KEY BLOCK-----",
                "",
            ]
        )

    def test_mask_file_private_key_header_after_key_data_is_not_a_header(self):
        content = "\n".join(
            [
                "-----BEGIN PRIVATE KEY-----",
                KEY_LINES[0],
                "Version: not part of the key",
                "password: hunter22",
                "",
            ]
        )
        changed, result = self._mask_content(content, suffix="")
        assert changed
        assert result == "\n".join(
            [
                "-----BEGIN PRIVATE KEY-----",
                "**********",
                "Version: not part of the key",
                "password: hu**********22",
                "",
            ]
        )

    def test_mask_file_private_key_truncated_after_headers(self):
        content = "\n".join(
            [
                "-----BEGIN PGP PRIVATE KEY BLOCK-----",
                "Version: GnuPG v2",
                "password: hunter22",
                "",
            ]
        )
        changed, result = self._mask_content(content, suffix="")
        assert changed
        assert result.splitlines()[-1] == "password: hu**********22"

    def test_mask_file_certificate_unchanged(self):
        content = "\n".join(
            [
                "-----BEGIN CERTIFICATE-----",
                *CERT_LINES,
                "-----END CERTIFICATE-----",
                "",
            ]
        )
        changed, result = self._mask_content(content, suffix=".pem")
        assert not changed
        assert result == content

    def test_should_skip_ansible_line(self):
        assert cnm.should_skip_ansible_line("TASK [Install packages]") == True
        assert cnm.should_skip_ansible_line("TASK: Configure database") == True
        assert cnm.should_skip_ansible_line("PLAY [Deploy application]") == True
        assert cnm.should_skip_ansible_line("Some regular log line") == False

    def test_mask_file_with_real_file(self):
        # Create a temporary file with secrets
        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".yaml") as f:
            f.write("admin_password: SuperSecret123\n")
            f.write(
                "db_connection: admin_password in mysql://user:pass123@localhost/db\n"
            )
            f.write("normal_config: some_value\n")
            temp_path = f.name

        try:
            # Mask the file
            changed = cnm.mask_file(temp_path)

            # Verify it was changed
            assert changed == True

            # Read the masked file
            with open(temp_path, "r") as f:
                content = f.read()

            # Verify secrets are masked
            assert "SuperSecret123" not in content
            assert "pass123" not in content
            assert "**********" in content

            # Verify normal content is preserved
            assert "normal_config: some_value" in content

        finally:
            # Clean up
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_mask_file_no_changes(self):
        # Create a temporary file without secrets
        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".yaml") as f:
            f.write("normal_config: some_value\n")
            f.write("another_config: another_value\n")
            temp_path = f.name

        try:
            # Mask the file
            changed = cnm.mask_file(temp_path)

            # Verify it was not changed
            assert changed == False

            # Read the file
            with open(temp_path, "r") as f:
                content = f.read()

            # Verify content is unchanged
            assert "normal_config: some_value" in content
            assert "another_config: another_value" in content

        finally:
            # Clean up
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_mask_file_preserves_ansible_task_headers(self):
        # Create a temporary file with Ansible task headers
        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".log") as f:
            f.write("TASK [Setup admin_password variable]\n")
            f.write("admin_password: SuperSecret123\n")
            f.write("PLAY [Configure mysql_root_password]\n")
            temp_path = f.name

        try:
            # Mask the file
            changed = cnm.mask_file(temp_path)

            # Read the masked file
            with open(temp_path, "r") as f:
                content = f.read()

            # Verify task headers are preserved exactly
            assert "TASK [Setup admin_password variable]" in content
            assert "PLAY [Configure mysql_root_password]" in content

            # Verify the actual secret is masked
            assert "SuperSecret123" not in content
            assert "**********" in content

        finally:
            # Clean up
            if os.path.exists(temp_path):
                os.unlink(temp_path)
