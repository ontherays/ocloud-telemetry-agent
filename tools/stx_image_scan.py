#!/usr/bin/env python3
"""Find the images as the StarlingX upload does: in the chart values merged
with the static overrides of the app (overrides win), not in the rendered chart.
Usage: tools/stx_image_scan.py <values.yaml> <static overrides>
Prints "image scan: <image>[, <image>...]: passed". Exits 1 if no image is found
or a tag is empty: StarlingX then refuses the upload ("charts specify no docker images").
"""
import sys

import yaml


def merge(base, over):
    if isinstance(base, dict) and isinstance(over, dict):
        return {**base, **{k: merge(base.get(k), v) for k, v in over.items()}}
    return over


def images(node):
    """(repository, tag) of every key image: a string, or a map with repository."""
    if isinstance(node, list):
        for item in node:
            yield from images(item)
    elif isinstance(node, dict):
        for key, value in node.items():
            if key == "image" and isinstance(value, str):
                name, _, tag = value.rpartition(":") if ":" in value.rsplit("/", 1)[-1] else (value, "", "")
                yield name, tag
            elif key == "image" and isinstance(value, dict) and "repository" in value:
                yield value["repository"], str(value.get("tag") or "")
            else:
                yield from images(value)


def main(values_file, overrides_file):
    with open(values_file) as v, open(overrides_file) as o:
        found = list(images(merge(yaml.safe_load(v), yaml.safe_load(o) or {})))
    if not found or any(not tag for _, tag in found):
        print("image scan: no image with a tag in %s merged with %s: %s"
              % (values_file, overrides_file, found or "none"), file=sys.stderr)
        return 1
    print("image scan: %s: passed" % ", ".join("%s:%s" % i for i in found))
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
