from __future__ import absolute_import, division, print_function

import re
import yaml
from ansible.parsing.yaml.dumper import AnsibleDumper
from ansible.utils.display import Display

_ANCHOR_RE = re.compile(r"(?<![\w])([&*])id(\d+)")


def _dump_error(obj):
    try:
        yaml.dump(
            obj, Dumper=AnsibleDumper, allow_unicode=True, default_flow_style=False
        )
        return None
    except Exception as exc:
        return str(exc).replace("\n", " ")[:500]


_DISPLAY = Display()
_WARNED_KEYS = set()
_SKIPPED_COUNT = [0]
_MAX_KEY_WARNINGS = 5


def _warn_skipped_key(key, exc):
    name = str(key)
    if name in _WARNED_KEYS:
        return
    _WARNED_KEYS.add(name)
    _SKIPPED_COUNT[0] += 1
    if _SKIPPED_COUNT[0] <= _MAX_KEY_WARNINGS:
        _DISPLAY.warning(
            "cifmw_faithful_yaml: skipped non-serialisable key %r: %s"
            % (name, str(exc).replace("\n", " ")[:200])
        )
    elif _SKIPPED_COUNT[0] == _MAX_KEY_WARNINGS + 1:
        _DISPLAY.warning(
            "cifmw_faithful_yaml: more keys were skipped, "
            "see the generated file for the full list"
        )


def cifmw_yaml_failures(params):
    out = []
    if not isinstance(params, dict):
        return out
    for key, value in params.items():
        err = _dump_error({key: value})
        if err:
            out.append(
                "%s :: key_type=%s value_type=%s :: %s"
                % (key, type(key).__name__, type(value).__name__, err)
            )
    whole = _dump_error(params)
    if whole:
        out.append("__WHOLE_DICT__ :: entries=%d :: %s" % (len(params), whole))
    return out


def cifmw_faithful_yaml(params):
    if not isinstance(params, dict):
        return "{}\n"
    chunks = []
    any_ok = False
    for idx, key in enumerate(sorted(params.keys(), key=lambda k: str(k))):
        try:
            text = yaml.dump(
                {key: params[key]},
                Dumper=AnsibleDumper,
                allow_unicode=True,
                default_flow_style=False,
                indent=4,
            )
        except Exception as exc:
            _warn_skipped_key(key, exc)
            chunks.append(
                "# skipped non-serialisable key %r: %s\n"
                % (key, str(exc).replace("\n", " ")[:200])
            )
            continue
        text = _ANCHOR_RE.sub(
            lambda m: "%sk%d_%s" % (m.group(1), idx, m.group(2)), text
        )
        chunks.append(text)
        any_ok = True
    if not any_ok:
        return "{}\n"
    return "".join(chunks)


class FilterModule(object):
    def filters(self):
        return {
            "cifmw_yaml_failures": cifmw_yaml_failures,
            "cifmw_faithful_yaml": cifmw_faithful_yaml,
        }
