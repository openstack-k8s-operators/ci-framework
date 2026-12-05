"""Filters to make the ci_framework_params debug dump resilient.

cifmw_safe_yaml renders an object tree using only exact builtin types
(str/int/float/bool/list/dict, anything else str()), then yaml.safe_dump, so the
custom-params debug artifact can always be written even when a hostvar holds a
value AnsibleDumper cannot serialise.

cifmw_yaml_failures is informational: it reports which entries and the whole
mapping fail AnsibleDumper (written to a side artifact) and never raises.
"""
from __future__ import absolute_import, division, print_function

import yaml
from ansible.parsing.yaml.dumper import AnsibleDumper


def _dump_error(obj):
    try:
        yaml.dump(obj, Dumper=AnsibleDumper, allow_unicode=True,
                  default_flow_style=False)
        return None
    except Exception as exc:  # noqa: BLE001 - informational helper
        return str(exc).replace("\n", " ")[:500]


def cifmw_yaml_failures(params):
    out = []
    if not isinstance(params, dict):
        return out
    for key, value in params.items():
        err = _dump_error({key: value})
        if err:
            out.append("%s :: key_type=%s value_type=%s :: %s"
                       % (key, type(key).__name__, type(value).__name__, err))
    whole = _dump_error(params)
    if whole:
        out.append("__WHOLE_DICT__ :: entries=%d :: %s" % (len(params), whole))
    return out


def _plain(value):
    if isinstance(value, dict):
        return {_plain_key(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_plain(x) for x in value]
    if value is None:
        return None
    if isinstance(value, bool):
        return bool(value)
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        return float(value)
    if isinstance(value, str):
        return str(value)
    return str(value)


def _plain_key(key):
    if isinstance(key, str):
        return str(key)
    if isinstance(key, (int, float, bool)):
        return key
    return str(key)


def cifmw_safe_yaml(params):
    return yaml.safe_dump(_plain(params), allow_unicode=True,
                          default_flow_style=False, indent=4)


class FilterModule(object):
    def filters(self):
        return {"cifmw_yaml_failures": cifmw_yaml_failures,
                "cifmw_safe_yaml": cifmw_safe_yaml}
