"""
Security scan — HERE API key absence assertion.

Validates: Requirements 9.1, 9.2 (R9)
Design reference: Testing Strategy / Security (R9)

This test suite scans every source, configuration, and data file in the
project and asserts that no file contains a string that looks like a real
HERE API key.

Two complementary checks are performed:

1. **Pattern scan** — flags any token of 40+ consecutive alphanumeric /
   hyphen / underscore characters that is NOT a known safe placeholder or
   well-known non-secret string (e.g. a long base64 hash in a lock file).
   HERE API keys are long alphanumeric tokens; this heuristic catches them
   even if the variable name is obfuscated.

2. **Assignment scan** — flags any line that contains a key-like assignment
   pattern such as `HERE_API_KEY=<non-placeholder-value>` or
   `apiKey: <non-placeholder-value>`.

The scan intentionally excludes:
  - .venv / virtual-environment directories
  - __pycache__ and .pytest_cache directories
  - .git directory
  - Binary files (images, compiled artefacts)
  - This test file itself (which contains the regex patterns as string
    literals — those are not key values)
  - Known safe long strings (git commit SHAs, base64 hashes in lock files)

Requirements: R9.1, R9.2
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Iterator

import pytest

# ---------------------------------------------------------------------------
# Project root — two levels up from this test file
# (routeagent/test/ → routeagent/ → project root)
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

# Scan from the routeagent directory (source + config + gateway specs)
SCAN_ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# File extensions to scan
# ---------------------------------------------------------------------------
SCANNED_EXTENSIONS = {
    ".py", ".yaml", ".yml", ".json", ".toml", ".env",
    ".cfg", ".ini", ".txt", ".md",
}

# ---------------------------------------------------------------------------
# Directories to skip entirely
# ---------------------------------------------------------------------------
SKIP_DIRS = {
    ".venv", "venv", "__pycache__", ".pytest_cache",
    ".git", "node_modules", ".mypy_cache", ".tox",
    "routeagent.egg-info", ".cache", "cdk", ".cli",
}

# ---------------------------------------------------------------------------
# Files to skip (by name, not path) — known to contain long safe strings
# ---------------------------------------------------------------------------
SKIP_FILES = {
    # This file contains the regex patterns as string literals — not keys.
    "test_security.py",
    # Lock files may contain long hashes.
    "poetry.lock", "package-lock.json", "yarn.lock", "Pipfile.lock",
}

# ---------------------------------------------------------------------------
# Regex patterns
# ---------------------------------------------------------------------------

# Heuristic: a HERE API key is a long alphanumeric token (40+ chars).
# Real HERE API keys are mixed alphanumeric strings — they contain both
# letters and digits, and are NOT Python/YAML identifiers (which use
# underscores as word separators) or comment dividers (all hyphens/dashes).
#
# We exclude tokens that are clearly not keys:
#   - Pure hex strings of exactly 40 chars (git SHA-1)
#   - Pure hex strings of exactly 64 chars (SHA-256)
#   - Strings that are entirely digits
#   - Strings that are entirely hyphens/dashes (comment dividers)
#   - Python/YAML identifiers: tokens where underscores make up > 10% of
#     the characters (snake_case function names, YAML keys, etc.)
#   - Tokens that contain no digits (likely identifiers or prose words)
#   - Known placeholder strings
_KEY_PATTERN = re.compile(r"[A-Za-z0-9_\-]{40,}")
_HEX_40 = re.compile(r"^[0-9a-fA-F]{40}$")
_HEX_64 = re.compile(r"^[0-9a-fA-F]{64}$")
_ALL_DIGITS = re.compile(r"^\d+$")
_ALL_HYPHENS = re.compile(r"^[\-]+$")

# Known safe placeholder strings that should NOT be flagged.
# These are the exact placeholder values used in config/docs.
_SAFE_PLACEHOLDERS = {
    "HERE_API_KEY",
    "<HERE_API_KEY>",
    "here-api-key",
    "here_api_key",
    "YOUR_HERE_API_KEY",
    "<YOUR_HERE_API_KEY>",
    "PLACEHOLDER",
    "<PLACEHOLDER>",
}

# Assignment patterns that would indicate a key value is present.
# Matches lines like:
#   HERE_API_KEY=abc123...
#   apiKey: abc123...
#   "apiKey": "abc123..."
#   api_key = "abc123..."
_ASSIGNMENT_PATTERN = re.compile(
    r"""(?:here[_\-]?api[_\-]?key|apiKey|api[_\-]key)\s*[=:]\s*["']?([A-Za-z0-9_\-]{20,})["']?""",
    re.IGNORECASE,
)

# Placeholder values that are safe in assignment context.
_SAFE_ASSIGNMENT_VALUES = {
    "here-api-key",
    "here_api_key",
    "HERE_API_KEY",
    "<HERE_API_KEY>",
    "YOUR_HERE_API_KEY",
    "PLACEHOLDER",
    "null",
    "none",
    "",
    # AgentCore Identity credential provider reference name (not a key value)
    "here-api-key",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_safe_token(token: str) -> bool:
    """Return True if the token is a known-safe long string (not a key)."""
    if token in _SAFE_PLACEHOLDERS:
        return True
    if _HEX_40.match(token):
        return True
    if _HEX_64.match(token):
        return True
    if _ALL_DIGITS.match(token):
        return True
    if _ALL_HYPHENS.match(token):
        return True  # comment separator lines like # ----...----

    # Tokens with no digits are almost certainly identifiers or prose, not keys.
    # Real HERE API keys always contain digits.
    if not any(c.isdigit() for c in token):
        return True

    # Python/YAML snake_case identifiers: if underscores make up > 10% of
    # the token, it's almost certainly an identifier, not a key.
    underscore_ratio = token.count("_") / len(token)
    if underscore_ratio > 0.10:
        return True

    # Base64-like strings in YAML anchors / encoded data are common in
    # lock files and build artefacts; skip files with those extensions above.
    return False


def _iter_files(root: Path) -> Iterator[Path]:
    """Yield all scannable files under *root*, skipping excluded dirs/files."""
    for dirpath, dirnames, filenames in os.walk(root):
        # Prune excluded directories in-place so os.walk doesn't descend.
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for filename in filenames:
            if filename in SKIP_FILES:
                continue
            filepath = Path(dirpath) / filename
            if filepath.suffix.lower() in SCANNED_EXTENSIONS:
                yield filepath


def _scan_file(filepath: Path) -> list[str]:
    """
    Scan a single file and return a list of violation descriptions.

    Each violation is a human-readable string describing the finding.
    An empty list means the file is clean.
    """
    violations: list[str] = []
    try:
        text = filepath.read_text(encoding="utf-8", errors="replace")
    except (OSError, PermissionError) as exc:
        # Can't read the file — report as a warning, not a violation.
        return [f"WARNING: could not read {filepath}: {exc}"]

    for lineno, line in enumerate(text.splitlines(), start=1):
        # --- Check 1: long-token heuristic ---
        for match in _KEY_PATTERN.finditer(line):
            token = match.group(0)
            if not _is_safe_token(token):
                violations.append(
                    f"{filepath}:{lineno}: suspicious long token "
                    f"({len(token)} chars) — possible API key: "
                    f"{token[:8]}...{token[-4:]}"
                )

        # --- Check 2: assignment pattern ---
        for match in _ASSIGNMENT_PATTERN.finditer(line):
            value = match.group(1).strip().strip("'\"")
            if value.lower() not in {v.lower() for v in _SAFE_ASSIGNMENT_VALUES}:
                violations.append(
                    f"{filepath}:{lineno}: key-like assignment detected — "
                    f"value starts with: {value[:8]}..."
                )

    return violations


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestNoHereApiKeyInSourceFiles:
    """
    Assert that no HERE API key value appears in any scanned project file.

    Validates: Requirements 9.1, 9.2
    """

    def test_no_key_pattern_in_python_files(self):
        """No .py file contains a long alphanumeric token that looks like a key."""
        violations = []
        for filepath in _iter_files(SCAN_ROOT):
            if filepath.suffix == ".py":
                violations.extend(_scan_file(filepath))
        assert not violations, (
            "Potential HERE API key found in Python source files:\n"
            + "\n".join(violations)
        )

    def test_no_key_pattern_in_yaml_files(self):
        """No .yaml/.yml file contains a long alphanumeric token that looks like a key."""
        violations = []
        for filepath in _iter_files(SCAN_ROOT):
            if filepath.suffix in {".yaml", ".yml"}:
                violations.extend(_scan_file(filepath))
        assert not violations, (
            "Potential HERE API key found in YAML config/spec files:\n"
            + "\n".join(violations)
        )

    def test_no_key_pattern_in_toml_files(self):
        """No .toml file contains a long alphanumeric token that looks like a key."""
        violations = []
        for filepath in _iter_files(SCAN_ROOT):
            if filepath.suffix == ".toml":
                violations.extend(_scan_file(filepath))
        assert not violations, (
            "Potential HERE API key found in TOML files:\n"
            + "\n".join(violations)
        )

    def test_no_key_pattern_in_env_files(self):
        """No .env file contains a long alphanumeric token that looks like a key."""
        violations = []
        for filepath in _iter_files(SCAN_ROOT):
            if filepath.suffix == ".env" or filepath.name.startswith(".env"):
                violations.extend(_scan_file(filepath))
        assert not violations, (
            "Potential HERE API key found in .env files:\n"
            + "\n".join(violations)
        )

    def test_no_key_assignment_in_any_scanned_file(self):
        """
        No scanned file contains a key-like assignment
        (e.g. HERE_API_KEY=<real-value> or apiKey: <real-value>).
        """
        violations = []
        for filepath in _iter_files(SCAN_ROOT):
            for lineno, line in enumerate(
                filepath.read_text(encoding="utf-8", errors="replace").splitlines(),
                start=1,
            ):
                for match in _ASSIGNMENT_PATTERN.finditer(line):
                    value = match.group(1).strip().strip("'\"")
                    if value.lower() not in {
                        v.lower() for v in _SAFE_ASSIGNMENT_VALUES
                    }:
                        violations.append(
                            f"{filepath}:{lineno}: key assignment with "
                            f"non-placeholder value: {value[:8]}..."
                        )
        assert not violations, (
            "HERE API key assignment with real value detected:\n"
            + "\n".join(violations)
        )

    def test_bedrock_agentcore_yaml_has_no_key_value(self):
        """
        .bedrock_agentcore.yaml must not contain a real HERE API key value.
        The credential_providers section must reference the identity store
        by name only, with no plaintext key value.
        """
        config_path = SCAN_ROOT / ".bedrock_agentcore.yaml"
        assert config_path.exists(), (
            f".bedrock_agentcore.yaml not found at {config_path}"
        )
        text = config_path.read_text(encoding="utf-8")

        # Must reference the credential provider by name
        assert "here-api-key" in text, (
            ".bedrock_agentcore.yaml must reference the 'here-api-key' "
            "credential provider"
        )

        # Must NOT contain a credential_value with a real key
        # (a real key would be a long alphanumeric string)
        lines = text.splitlines()
        for lineno, line in enumerate(lines, start=1):
            if "credential_value" in line.lower():
                # Extract the value part
                value_match = re.search(r"credential_value\s*[=:]\s*(.+)", line, re.IGNORECASE)
                if value_match:
                    value = value_match.group(1).strip().strip("'\"")
                    if value and value.lower() not in {"null", "none", "", "~"}:
                        pytest.fail(
                            f".bedrock_agentcore.yaml line {lineno}: "
                            f"credential_value must be null/absent, "
                            f"not a real key value"
                        )

    def test_gateway_py_has_no_key_value(self):
        """
        gateway.py must not contain any real HERE API key value.
        It should only reference the credential provider by name.
        """
        gateway_path = SCAN_ROOT / "src" / "gateway.py"
        assert gateway_path.exists(), f"gateway.py not found at {gateway_path}"

        text = gateway_path.read_text(encoding="utf-8")

        # Must reference the credential provider name
        assert "here-api-key" in text, (
            "gateway.py must reference the 'here-api-key' credential provider name"
        )

        # Must not contain a long token that looks like a real key
        violations = _scan_file(gateway_path)
        assert not violations, (
            "gateway.py contains a suspicious long token:\n"
            + "\n".join(violations)
        )

    def test_full_project_scan_passes(self):
        """
        Full scan of all scanned file types in the project.
        This is the comprehensive assertion that no key appears anywhere.
        """
        all_violations = []
        for filepath in _iter_files(SCAN_ROOT):
            all_violations.extend(_scan_file(filepath))

        assert not all_violations, (
            f"Security scan found {len(all_violations)} potential HERE API key "
            f"occurrence(s) across the project:\n"
            + "\n".join(all_violations)
        )


class TestGatewayConfigStructure:
    """
    Structural tests for the GatewayConfig and related helpers in gateway.py.
    These verify the configuration is correct without touching any key values.
    """

    def setup_method(self):
        # Ensure src/ is importable
        src_dir = str(SCAN_ROOT / "src")
        if src_dir not in sys.path:
            sys.path.insert(0, src_dir)

    def test_gateway_config_has_two_targets(self):
        """GatewayConfig must define exactly two targets (routing + browse)."""
        from gateway import HERE_GATEWAY_CONFIG
        assert len(HERE_GATEWAY_CONFIG.targets) == 2

    def test_routing_target_present(self):
        """The here-routing-v8 target must be present."""
        from gateway import HERE_GATEWAY_CONFIG
        names = [t.name for t in HERE_GATEWAY_CONFIG.targets]
        assert "here-routing-v8" in names

    def test_browse_target_present(self):
        """The here-browse-v1 target must be present."""
        from gateway import HERE_GATEWAY_CONFIG
        names = [t.name for t in HERE_GATEWAY_CONFIG.targets]
        assert "here-browse-v1" in names

    def test_all_targets_use_same_credential_provider(self):
        """All targets must reference the same credential provider name."""
        from gateway import HERE_GATEWAY_CONFIG
        providers = {t.credential_provider_name for t in HERE_GATEWAY_CONFIG.targets}
        assert providers == {"here-api-key"}, (
            f"Expected all targets to use 'here-api-key', got: {providers}"
        )

    def test_all_targets_inject_via_query_param(self):
        """All targets must inject the credential as a query parameter."""
        from gateway import HERE_GATEWAY_CONFIG
        for target in HERE_GATEWAY_CONFIG.targets:
            assert target.credential_location == "QUERY_PARAM", (
                f"Target '{target.name}' must use QUERY_PARAM credential injection"
            )
            assert target.credential_param_name == "apiKey", (
                f"Target '{target.name}' must use 'apiKey' as the param name"
            )

    def test_routing_target_endpoint(self):
        """The routing target must point to the correct HERE endpoint."""
        from gateway import HERE_GATEWAY_CONFIG
        routing = next(
            t for t in HERE_GATEWAY_CONFIG.targets if t.name == "here-routing-v8"
        )
        assert routing.endpoint == "https://router.hereapi.com"

    def test_browse_target_endpoint(self):
        """The browse target must point to the correct HERE endpoint."""
        from gateway import HERE_GATEWAY_CONFIG
        browse = next(
            t for t in HERE_GATEWAY_CONFIG.targets if t.name == "here-browse-v1"
        )
        assert browse.endpoint == "https://browse.search.hereapi.com"

    def test_get_credential_provider_name(self):
        """get_credential_provider_name() must return the identity reference name."""
        from gateway import get_credential_provider_name
        name = get_credential_provider_name()
        assert name == "here-api-key"
        # Must not look like a real key (too short to be a key, but let's be explicit)
        assert len(name) < 40, (
            "Credential provider name should be a short reference, not a key value"
        )

    def test_assert_no_key_in_value_raises_on_long_token(self):
        """assert_no_key_in_value() must raise on a long alphanumeric token
        that resembles a real HERE API key (mixed letters + digits, no underscores)."""
        from gateway import assert_no_key_in_value
        # A realistic fake key: 40 chars, mixed letters and digits, no underscores.
        # HERE API keys are alphanumeric mixed-case strings.
        # Build it programmatically to avoid off-by-one counting errors.
        fake_key = ("aB3dE6gH9j" * 4)  # 40 chars: letters + digits, no underscores
        assert len(fake_key) == 40, f"test setup error: fake_key is {len(fake_key)} chars"
        with pytest.raises(ValueError, match="Potential HERE API key"):
            assert_no_key_in_value(fake_key)

    def test_assert_no_key_in_value_passes_on_short_string(self):
        """assert_no_key_in_value() must not raise on a short, normal string."""
        from gateway import assert_no_key_in_value
        assert_no_key_in_value("some-normal-value")  # should not raise

    def test_openapi_schema_files_exist(self):
        """Both OpenAPI schema files referenced in GatewayConfig must exist on disk."""
        from gateway import HERE_GATEWAY_CONFIG
        for target in HERE_GATEWAY_CONFIG.targets:
            schema_path = SCAN_ROOT / target.openapi_schema
            assert schema_path.exists(), (
                f"OpenAPI schema file not found: {schema_path} "
                f"(referenced by target '{target.name}')"
            )
