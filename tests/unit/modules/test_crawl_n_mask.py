import os
import random
import string
import tempfile
from unittest.mock import MagicMock, patch

import pytest

from plugins.modules import crawl_n_mask as cnm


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
            # Test connection strings - credentials in URL get masked
            (
                "admin_password in mysql://user:password123@localhost:3306/db",
                "admin_password in mysql://**********:**********@:3306/db",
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


POD_LOG_PREFIX = "2026-11-11T03:44:20.730506648+00:00 stderr F "


def make_secret(length, seed=None):
    rng = random.Random(seed)
    return "".join(rng.choices(string.ascii_letters + string.digits, k=length))


def write_lines(lines):
    with tempfile.NamedTemporaryFile(
        mode="w", delete=False, suffix=".log", encoding="utf-8"
    ) as f:
        f.write("\n".join(lines) + "\n")
        return f.name


def mask_with_secrets(path, secret):
    """Run mask_file on path with the chunk list built from secret."""
    chunks = cnm.build_chunks([secret])
    old = cnm._SECRET_CHUNKS
    cnm._SECRET_CHUNKS = chunks
    try:
        changed = cnm.mask_file(path)
    finally:
        cnm._SECRET_CHUNKS = old
    return changed


class TestBuildChunks:
    def test_chunk_count_and_size(self):
        secret = make_secret(64, seed=1)
        chunks = cnm.build_chunks([secret])
        # (64 - 10) // 2 + 1 full chunks + tail (deduped via the set)
        assert 25 <= len(chunks) <= 30
        assert all(len(chunk) == 10 for chunk in chunks)
        assert all(isinstance(chunk, str) for chunk in chunks)

    def test_short_secret_is_single_literal(self):
        assert cnm.build_chunks(["shortsecret"]) == ["shortsecret"]

    def test_empty_and_invalid_entries_skipped(self):
        assert cnm.build_chunks([]) == []
        assert cnm.build_chunks(["", "   ", None]) == []

    def test_chunk_budget_respected(self):
        secret = make_secret(4000, seed=2)
        assert len(cnm.build_chunks([secret])) <= cnm.MAX_TOTAL_CHUNKS + 1

    def test_tail_chunk_indexed(self):
        secret = make_secret(64, seed=3)
        assert secret[-cnm.CHUNK_LEN :] in cnm.build_chunks([secret])

    def test_no_secrets_means_no_chunks(self):
        assert cnm.build_chunks([]) == []


class TestSecretLineRedaction:
    def test_incident_style_wrapped_secret_lines_redacted(self):
        secret = make_secret(108, seed=7)
        third = len(secret) // 3
        fragments = [secret[:third], secret[third : 2 * third], secret[2 * third :]]
        path = write_lines(
            [f"noise before {i}" for i in range(25)]
            + [POD_LOG_PREFIX + f for f in fragments]
            + [f"noise after {i}" for i in range(25)]
        )
        try:
            assert mask_with_secrets(path, secret)
            lines = open(path).read().splitlines()
            marker = cnm.REDACTION_LINE.strip()
            redacted = [i for i, l in enumerate(lines) if l.strip() == marker]
            # only the three lines holding fragments are redacted
            assert redacted == [25, 26, 27]
            # no fragment of the secret survives
            content = "\n".join(lines)
            for fragment in fragments:
                assert fragment not in content
            # surrounding noise lines are untouched
            assert lines[24] == "noise before 24"
            assert lines[28] == "noise after 0"
        finally:
            os.unlink(path)

    def test_full_secret_on_one_line_redacted(self):
        secret = make_secret(80, seed=10)
        path = write_lines(
            [f"header line {i}" for i in range(5)] + [POD_LOG_PREFIX + secret]
        )
        try:
            assert mask_with_secrets(path, secret)
            content = open(path).read()
            assert secret not in content
            assert cnm.REDACTION_LINE.strip() in content
        finally:
            os.unlink(path)

    def test_single_chunk_hit_redacts_the_line(self):
        secret = make_secret(60, seed=8)
        # a lone 10-char chunk (e.g. colliding with a hash) still redacts
        chunk = secret[10:20]
        path = write_lines(["harmless line", f"found {chunk} here", "another line"])
        try:
            assert mask_with_secrets(path, secret)
            lines = open(path).read().splitlines()
            assert lines[0] == "harmless line"
            assert lines[1] == cnm.REDACTION_LINE.strip()
            assert lines[2] == "another line"
        finally:
            os.unlink(path)

    def test_no_chunks_leak_into_output(self):
        secret = make_secret(60, seed=13)
        path = write_lines([POD_LOG_PREFIX + secret, "plain line"])
        try:
            mask_with_secrets(path, secret)
            content = open(path).read()
            for chunk in cnm.build_chunks([secret]):
                assert chunk not in content
        finally:
            os.unlink(path)

    def test_pattern_masking_still_applied_on_other_lines(self):
        secret = make_secret(60, seed=14)
        path = write_lines([POD_LOG_PREFIX + secret, "admin_password: SuperSecret123"])
        try:
            mask_with_secrets(path, secret)
            content = open(path).read()
            assert cnm.REDACTION_LINE.strip() in content
            assert "SuperSecret123" not in content
            assert "**********" in content
        finally:
            os.unlink(path)

    def test_no_secrets_leaves_behavior_unchanged(self):
        path = write_lines(["admin_password: SuperSecret123", "plain"])
        try:
            old = cnm._SECRET_CHUNKS
            cnm._SECRET_CHUNKS = None
            try:
                changed = cnm.mask_file(path)
            finally:
                cnm._SECRET_CHUNKS = old
            content = open(path).read()
            assert changed
            assert "SuperSecret123" not in content
            assert "plain" in content
        finally:
            os.unlink(path)


class TestDetectionProperty:
    @pytest.mark.parametrize("seed", range(20))
    def test_random_split_fragments_always_detected(self, seed):
        """Any line holding >= 12 consecutive secret chars is redacted."""
        rng = random.Random(seed)
        secret = make_secret(rng.randint(60, 200), seed=seed + 100)
        fragments = []
        pos = 0
        while pos < len(secret):
            frag_len = rng.randint(12, 40)
            fragments.append(secret[pos : pos + frag_len])
            pos += frag_len
        # merge a tiny trailing remainder so every fragment is >= 12 chars
        if len(fragments) > 1 and len(fragments[-1]) < 12:
            fragments[-2] += fragments[-1]
            fragments.pop()
        insert_at = rng.randint(5, 15)
        lines = []
        for i in range(60):
            if insert_at <= i < insert_at + len(fragments):
                lines.append(POD_LOG_PREFIX + fragments[i - insert_at])
            else:
                lines.append(
                    f"noise {i} sha256:{make_secret(64, seed=seed * 1000 + i + 9999)}"
                )
        path = write_lines(lines)
        try:
            assert mask_with_secrets(path, secret)
            content = open(path).read()
            for fragment in fragments:
                assert fragment not in content
            # every fragment line was redacted
            lines_after = content.splitlines()
            marker = cnm.REDACTION_LINE.strip()
            for i in range(insert_at, insert_at + len(fragments)):
                assert lines_after[i].strip() == marker
        finally:
            os.unlink(path)
