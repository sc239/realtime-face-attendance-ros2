"""The bundled MiniFASNet weights load with weights_only=True, and nothing in the package unpickles freely (D33)."""
import glob
import os
import zipfile

import pytest

HERE = os.path.dirname(__file__)
WEIGHTS = sorted(glob.glob(os.path.join(HERE, '..', 'models', 'anti_spoof', '*.pth')))
PACKAGE = os.path.join(HERE, '..', 'face_attendance')


def test_two_bundled_weight_files_in_zip_format():
    assert [os.path.basename(p) for p in WEIGHTS] == ['2.7_80x80_MiniFASNetV2.pth', '4_0_0_80x80_MiniFASNetV1SE.pth']
    assert all(zipfile.is_zipfile(p) for p in WEIGHTS)


@pytest.mark.parametrize('path', WEIGHTS, ids=os.path.basename)
def test_weights_load_with_weights_only(path):
    torch = pytest.importorskip('torch')
    state = torch.load(path, map_location='cpu', weights_only=True)
    assert len(state) > 300
    assert all(isinstance(v, torch.Tensor) for v in state.values())


def test_legacy_file_is_refused_with_the_conversion_hint(tmp_path):
    torch = pytest.importorskip('torch')
    from face_attendance.liveness import load_state_dict
    legacy = tmp_path / 'legacy.pth'
    torch.save({'w': torch.zeros(2)}, legacy, _use_new_zipfile_serialization=False)
    with pytest.raises(ValueError, match='scripts/convert_weights.py'):
        load_state_dict(str(legacy), torch, 'cpu')


def test_package_never_disables_weights_only():
    offenders = []
    for path in glob.glob(os.path.join(PACKAGE, '**', '*.py'), recursive=True):
        with open(path, encoding='utf-8') as f:
            if 'weights_only=False' in f.read().replace(' ', ''):
                offenders.append(os.path.relpath(path, PACKAGE))
    assert offenders == []
