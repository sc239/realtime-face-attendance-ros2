"""scripts/dev_container.sh: the image is fa-dev unless IMAGE is set (D97). A stub `docker` on PATH prints its
arguments, so no container starts and no device or folder of the user is touched."""
import os
import shutil
import subprocess

import pytest

SCRIPT = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..', 'scripts', 'dev_container.sh')
if not os.path.exists(SCRIPT) or shutil.which('bash') is None:
    pytest.skip('scripts/ is not next to the package, or no bash', allow_module_level=True)


def _run(tmp_path, image=None):
    stub = tmp_path / 'bin'
    stub.mkdir(exist_ok=True)
    (stub / 'docker').write_text('#!/bin/sh\nfor a in "$@"; do echo "$a"; done\n')
    (stub / 'docker').chmod(0o755)
    env = {'PATH': f'{stub}:/usr/bin:/bin', 'HOME': str(tmp_path), 'VIDEO_DEVICE': str(tmp_path / 'no_video'),
           'CLIPS': str(tmp_path / 'clips'), 'BAGS': str(tmp_path / 'bags'), 'FA_DATA': str(tmp_path / 'fa')}
    if image is not None:
        env['IMAGE'] = image
    out = subprocess.run(['bash', SCRIPT, 'true'], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                         check=True)
    return out.stdout.splitlines()


def test_default_image_is_fa_dev(tmp_path):
    args = _run(tmp_path)
    assert args[-2:] == ['fa-dev', 'true']
    assert f'{tmp_path / "fa"}:/root/.ros/face_attendance' in args


def test_image_variable_picks_another_image(tmp_path):
    assert _run(tmp_path, 'fa-accept')[-2:] == ['fa-accept', 'true']
