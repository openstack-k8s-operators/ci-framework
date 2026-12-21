#!/usr/bin/python

# Copyright Red Hat, Inc.
# All Rights Reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License"); you may
# not use this file except in compliance with the License. You may obtain
# a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
# WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
# License for the specific language governing permissions and limitations
# under the License.

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
---
module: verify_pulled_report_crio

short_description: Enrich pulled_images_report with CRI-O pull evidence

description:
  - Reads the YAML produced by the env_op_images pulled-images report role task.
  - "Parses CRI-O journal lines for both C(msg=\"Trying to access\") and
    C(msg=\"Pulled image: ...@sha256:...\") entries."
  - "CRI-O versions >= 4.22 log pull completions as
    C(msg=\"Pulled image: <bare image id>\") without the reference URI or
    manifest digest.  For those, the post-pull
    C(msg=\"Checking image status: ...@sha256:...\") line is used as the
    completion signal; a completion inferred from it is revoked when a
    C(... not found) line for the same digest follows (cache-miss probe
    or retried pull)."
  - "CRI-O always reports the canonical source registry in C(Pulled image)
    lines even when the image was fetched from a mirror.  The
    C(Trying to access) lines show which registries CRI-O actually
    contacted.  This module uses the last C(Trying to access) URI for
    a given digest as the authoritative pull-source evidence."
  - Adds per-row verification fields using trusted mirror domains from
    C(summary.mirror_rules).
  - When images carry a C(node) field, evidence is matched against the
    specific node's CRI-O log first.  If the digest is only found on a
    different node the entry is counted as a cross-node mismatch.
  - Log files are expected to follow the C(<node-name>.crio.log) naming
    convention produced by the role task.

options:
  report_path:
    description: Path to C(pulled_images_report.yaml) (input).
    required: true
    type: str
  output_path:
    description: Path for the enriched YAML report (output).
    required: true
    type: str
  log_paths:
    description:
      - Explicit list of log files to parse (e.g. per-node CRI-O logs).
      - Combined with files found under I(log_dir) when set.
    required: false
    type: list
    elements: str
    default: []
  log_dir:
    description:
      - Directory containing CRI-O log files matching I(log_glob).
    required: false
    type: str
  log_glob:
    description: Glob under I(log_dir). Used only when I(log_dir) is set.
    required: false
    default: "\\*.crio.log"
    type: str

author:
  - Nemanja Marjanovic (@nemarjan)

notes:
  - Requires PyYAML on the controller (same as other cifmw.general modules).
"""

EXAMPLES = r"""
- name: Enrich pulled report using fetched node logs
  cifmw.general.verify_pulled_report_crio:
    report_path: "{{ cifmw_env_op_images_pulled_report_path }}"
    log_dir: "{{ cifmw_env_op_images_crio_logs_dir }}"
    output_path: "{{ cifmw_env_op_images_verified_report_path }}"
"""

RETURN = r"""
changed:
  description: Whether the output file was written.
  type: bool
  returned: always
trusted_mirrors:
  description: Hostnames extracted from mirror rules in the report summary.
  type: list
  elements: str
  returned: always
log_files:
  description: Number of log files read.
  type: int
  returned: always
entries_with_digest:
  description: Image rows that had a sha256 digest in C(image_id).
  type: int
  returned: always
cross_node_entries:
  description: >-
    Image rows where evidence was found only on a different node
    than where the pod ran.
  type: int
  returned: always
nodes_with_evidence:
  description: >-
    Node names that had at least one C(Trying to access) or
    C(Pulled image) log entry.
  type: list
  elements: str
  returned: always
"""

import glob
import os
import re

import yaml
from ansible.module_utils.basic import AnsibleModule

PULLED_PATTERN = re.compile(
    r'msg="Pulled image: (?P<pulled_uri>[^@\s]+)@(?P<id>sha256:[a-f0-9]+)"'
)
TRYING_PATTERN = re.compile(
    r'msg="Trying to access \\"(?P<tried_uri>[^@\s]+)@(?P<id>sha256:[a-f0-9]+)\\"'
)
# CRI-O >= 4.22 logs pull completions as `Pulled image: <bare image id>`
# without the reference URI or the manifest digest, so PULLED_PATTERN never
# matches them.  The post-pull `Checking image status: <uri>@<digest>` line
# carries the canonical reference and fires right after such a completion,
# so it serves as the completion signal for those CRI-O versions.
CHECKING_PATTERN = re.compile(
    r'msg="Checking image status: '
    r'(?P<checked_uri>[^@\s"]+)@(?P<id>sha256:[a-f0-9]+)"'
)
# A `Checking image status` probe for an image not present on the node yet
# (the cache-miss check that precedes a pull attempt) is immediately
# followed by a `... not found` line.  Those lines revoke a tentative
# completion inferred from a checking probe, so a pull that was retried
# after a failure is not misreported as successful.
NOT_FOUND_PATTERN = re.compile(r'@(?P<id>sha256:[a-f0-9]+) (?:not )?found"')
SHA256_PATTERN = re.compile(r"sha256:[a-f0-9]+")


def _node_from_path(path):
    """Derive node name from the ``<node>.crio.log`` naming convention."""
    basename = os.path.basename(path)
    suffix_pos = basename.find(".crio.log")
    if suffix_pos > 0:
        return basename[:suffix_pos]
    return os.path.splitext(basename)[0]


def _domain_from_uri(uri):
    """Return the registry host (+ optional port) from an image URI."""
    return uri.split("/")[0].strip()


def _apply_evidence(img, evidence, evidence_node, trusted_mirrors):
    """Set verification fields on an image row that has log evidence.

    The *evidence* dict carries ``tried_uri`` (from "Trying to access") and/or
    ``pulled_uri`` (from "Pulled image").  The tried URI is authoritative for
    determining origin because CRI-O always reports the canonical source name
    in "Pulled image" even when it fetched from a mirror.

    When only ``tried_uri`` exists without a ``pulled_uri``, the pull was
    attempted but never confirmed successful -- origin is ``pull_failed``.
    """
    tried_uri = evidence.get("tried_uri")
    pulled_uri = evidence.get("pulled_uri")

    if tried_uri and not pulled_uri:
        img["node_verified_image_origin"] = "pull_failed"
        img["verification_reason"] = "CRI-O tried registries but pull never succeeded"
        img["image_fetched_from"] = None
        img["image_canonical_name"] = None
        img["log_evidence_node"] = evidence_node
        return None

    authoritative_uri = tried_uri or pulled_uri
    actual_domain = _domain_from_uri(authoritative_uri)
    origin = "mirror" if actual_domain in trusted_mirrors else "source"
    img["node_verified_image_origin"] = origin

    if tried_uri:
        img["verification_reason"] = "CRI-O contacted {0} and pull succeeded".format(
            origin
        )
    else:
        img["verification_reason"] = (
            "Pull confirmed via Pulled image log only"
            " (no registry contact attempt logged)"
        )

    img["image_fetched_from"] = tried_uri
    img["image_canonical_name"] = pulled_uri
    img["log_evidence_node"] = evidence_node


def _collect_log_evidence(paths, module):
    """Parse CRI-O logs into per-node and global evidence dicts.

    Each digest maps to ``{"tried_uri": ..., "pulled_uri": ...}``.
    "Trying to access" is the authoritative source for which registry was
    contacted; "Pulled image" always carries the canonical name.  On CRI-O
    versions that log ``Pulled image: <bare image id>`` (no URI/digest), the
    post-pull ``Checking image status: <uri>@<digest>`` line is used as the
    completion signal instead; a completion inferred that way is revoked if
    a ``... not found`` line for the same digest follows (cache-miss probe
    or a retried pull).

    Returns:
        per_node: ``{node_name: {digest: {"tried_uri": str|None, "pulled_uri": str|None}}}``
        global_evidence: ``{digest: (evidence_dict, node_name)}``
    """
    per_node = {}
    global_evidence = {}
    for path in paths:
        node = _node_from_path(path)
        node_ev = per_node.setdefault(node, {})
        try:
            with open(path, "r") as f:
                for line in f:
                    trying = TRYING_PATTERN.search(line)
                    if trying:
                        digest = trying.group("id")
                        node_entry = node_ev.setdefault(
                            digest, {"tried_uri": None, "pulled_uri": None}
                        )
                        node_entry["tried_uri"] = trying.group("tried_uri")
                        global_entry = global_evidence.setdefault(
                            digest, [{"tried_uri": None, "pulled_uri": None}, node]
                        )
                        global_entry[0]["tried_uri"] = trying.group("tried_uri")
                        global_entry[1] = node
                        continue

                    pulled = PULLED_PATTERN.search(line)
                    if pulled:
                        digest = pulled.group("id")
                        node_entry = node_ev.setdefault(
                            digest, {"tried_uri": None, "pulled_uri": None}
                        )
                        node_entry["pulled_uri"] = pulled.group("pulled_uri")
                        node_entry.pop("_pulled_via_check", None)
                        global_entry = global_evidence.setdefault(
                            digest, [{"tried_uri": None, "pulled_uri": None}, node]
                        )
                        global_entry[0]["pulled_uri"] = pulled.group("pulled_uri")
                        global_entry[0].pop("_pulled_via_check", None)
                        if global_entry[1] is None:
                            global_entry[1] = node
                        continue

                    checking = CHECKING_PATTERN.search(line)
                    if checking:
                        digest = checking.group("id")
                        # Only trust a "Checking image status" line for a
                        # digest whose pull attempt was already seen: the
                        # cache-miss probe that precedes a pull happens
                        # before any "Trying to access" line for that
                        # digest, while the post-pull check happens after.
                        node_entry = node_ev.get(digest)
                        if node_entry is not None:
                            node_entry["pulled_uri"] = checking.group("checked_uri")
                            node_entry["_pulled_via_check"] = True
                            global_entry = global_evidence.get(digest)
                            if global_entry is not None:
                                global_entry[0]["pulled_uri"] = checking.group(
                                    "checked_uri"
                                )
                                global_entry[0]["_pulled_via_check"] = True
                        continue

                    not_found = NOT_FOUND_PATTERN.search(line)
                    if not_found:
                        digest = not_found.group("id")
                        node_entry = node_ev.get(digest)
                        if node_entry is not None and node_entry.pop(
                            "_pulled_via_check", False
                        ):
                            node_entry["pulled_uri"] = None
                        global_entry = global_evidence.get(digest)
                        if global_entry is not None and global_entry[0].pop(
                            "_pulled_via_check", False
                        ):
                            global_entry[0]["pulled_uri"] = None
        except IOError as exc:
            module.fail_json(
                msg="Cannot read CRI-O log file {0}: {1}".format(path, str(exc))
            )
    # Strip the internal book-keeping key before handing evidence back.
    for node_ev_dict in per_node.values():
        for entry in node_ev_dict.values():
            entry.pop("_pulled_via_check", None)
    for entry_and_node in global_evidence.values():
        entry_and_node[0].pop("_pulled_via_check", None)
    return per_node, global_evidence


def run_module():
    module_args = dict(
        report_path=dict(type="str", required=True),
        output_path=dict(type="str", required=True),
        log_paths=dict(type="list", required=False, elements="str", default=[]),
        log_dir=dict(type="str", required=False),
        log_glob=dict(type="str", required=False, default="*.crio.log"),
    )

    module = AnsibleModule(argument_spec=module_args, supports_check_mode=True)

    report_path = module.params["report_path"]
    output_path = module.params["output_path"]
    log_paths = module.params["log_paths"] or []
    log_dir = module.params["log_dir"]
    log_glob = module.params["log_glob"]

    paths = list(log_paths)
    if log_dir:
        paths.extend(sorted(glob.glob(os.path.join(log_dir, log_glob))))

    if not paths:
        module.fail_json(
            msg="No CRI-O log files: set log_paths and/or log_dir with matching files."
        )

    try:
        with open(report_path, "r") as f:
            data = yaml.safe_load(f)
    except IOError as exc:
        module.fail_json(
            msg="Cannot read report {0}: {1}".format(report_path, str(exc))
        )
    except yaml.YAMLError as exc:
        module.fail_json(msg="Invalid YAML in report: {0}".format(str(exc)))

    if not isinstance(data, dict):
        module.fail_json(msg="Report root must be a mapping (dict).")

    trusted_mirrors = set()
    summary_section = data.get("summary") or {}
    for rule in summary_section.get("mirror_rules") or []:
        if not isinstance(rule, dict):
            continue
        mirror_url = rule.get("mirror")
        if mirror_url:
            domain = _domain_from_uri(mirror_url)
            if domain:
                trusted_mirrors.add(domain)

    per_node_evidence, global_evidence = _collect_log_evidence(paths, module)

    images_list = data.get("images") or []
    entries_with_digest = 0
    cross_node_entries = 0
    for img in images_list:
        if not isinstance(img, dict):
            continue
        image_id = img.get("image_id") or ""
        sha_match = SHA256_PATTERN.search(image_id)
        if not sha_match:
            continue
        entries_with_digest += 1
        img_sha = sha_match.group(0)
        img_node = img.get("node") or ""

        node_local_hit = (
            img_node
            and img_node in per_node_evidence
            and img_sha in per_node_evidence[img_node]
        )

        if node_local_hit:
            evidence = per_node_evidence[img_node][img_sha]
            _apply_evidence(img, evidence, img_node, trusted_mirrors)
        elif img_sha in global_evidence:
            evidence, evidence_node = global_evidence[img_sha]
            _apply_evidence(img, evidence, evidence_node, trusted_mirrors)
            if img_node:
                cross_node_entries += 1
        else:
            img["node_verified_image_origin"] = "cached/unknown"
            img["verification_reason"] = "No CRI-O log evidence found for this digest"
            img["image_fetched_from"] = None
            img["image_canonical_name"] = None
            img["log_evidence_node"] = None

    nodes_with_evidence = sorted(n for n, ev in per_node_evidence.items() if ev)
    result = dict(
        changed=False,
        trusted_mirrors=sorted(trusted_mirrors),
        log_files=len(paths),
        entries_with_digest=entries_with_digest,
        cross_node_entries=cross_node_entries,
        nodes_with_evidence=nodes_with_evidence,
    )

    if module.check_mode:
        result["changed"] = True
        module.exit_json(**result)

    try:
        with open(output_path, "w") as f:
            yaml.dump(data, f, default_flow_style=False, sort_keys=False)
    except IOError as exc:
        module.fail_json(
            msg="Cannot write verified report {0}: {1}".format(output_path, str(exc))
        )

    result["changed"] = True
    module.exit_json(**result)


def main():
    run_module()


if __name__ == "__main__":
    main()
