#!/usr/bin/env python3
"""Re-save the bundled MiniFASNet weights in torch's zip format (D33).

The files from Minivision's Silent-Face-Anti-Spoofing use torch's legacy (non-zip) format. torch 2.16 refuses those
with weights_only=True, the safe default. This script documents the one-time conversion: it opens each original with
the full unpickler only after its SHA256 matches the value recorded below (and in docs/models.md), saves the state dict
in the zip format, reloads the result with weights_only=True and checks every tensor for exact equality.

Nothing in the package imports this script.

    python3 scripts/convert_weights.py ORIGINAL_DIR OUT_DIR
"""
import argparse
import collections
import hashlib
import os
import sys

# SHA256 of the original files (Silent-Face-Anti-Spoofing, commit b6d5f04, resources/anti_spoof_models).
ORIGINAL_SHA256 = {
    '2.7_80x80_MiniFASNetV2.pth': 'a5eb02e1843f19b5386b953cc4c9f011c3f985d0ee2bb9819eea9a142099bec0',
    '4_0_0_80x80_MiniFASNetV1SE.pth': '84ee1d37d96894d5e82de5a57df044ef80a58be2b218b5ed7cdfd875ec2f5990',
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def compare(a, b):
    """Return (tensors compared, list of differing keys) for two state dicts."""
    import torch
    bad = [k for k in a if k not in b or a[k].dtype != b[k].dtype or a[k].shape != b[k].shape
           or not torch.equal(a[k], b[k])]
    bad += [k for k in b if k not in a]
    return len(a), bad


def convert(src, dst):
    import torch
    name = os.path.basename(src)
    expected = ORIGINAL_SHA256.get(name)
    got = sha256(src)
    if expected is None or got != expected:
        raise SystemExit(f'{name}: SHA256 {got} does not match the recorded value; refusing to unpickle it')
    # The only full-unpickler load in the project, behind the hash check above.
    old = torch.load(src, map_location='cpu', weights_only=False)
    state = collections.OrderedDict((k, v.clone()) for k, v in old.items())
    torch.save(state, dst)  # zip format, the default since torch 1.6
    new = torch.load(dst, map_location='cpu', weights_only=True)
    n, bad = compare(old, new)
    for k, v in old.items():
        same = k in new and torch.equal(v, new[k]) and v.dtype == new[k].dtype
        print(f'  {k:60s} {str(tuple(v.shape)):18s} {str(v.dtype):14s} {"identical" if same else "DIFFERENT"}')
    print(f'{name}: {n} tensors, {len(bad)} different; new SHA256 {sha256(dst)}')
    return not bad


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('src_dir')
    p.add_argument('out_dir')
    a = p.parse_args(argv)
    os.makedirs(a.out_dir, exist_ok=True)
    ok = True
    for name in sorted(ORIGINAL_SHA256):
        ok &= convert(os.path.join(a.src_dir, name), os.path.join(a.out_dir, name))
    if not ok:
        sys.exit('conversion changed at least one tensor')
    print('all tensors identical')


if __name__ == '__main__':
    main()
