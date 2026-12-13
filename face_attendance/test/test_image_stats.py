"""Tests for the second pass over a recording (no models, no ROS)."""
import numpy as np
import pytest

from face_attendance import eval_clip
from face_attendance import evaluation as ev
from face_attendance import image_stats as st


def face(x=10, y=10, w=20, h=20, det=0.9, live=0.9):
    return ev.Face(w, det, 'alice', 0.3, live, x, y, h)


def image(background=100, box=200, x=10, y=10, w=20, h=20):
    img = np.full((60, 80, 3), background, np.uint8)
    img[y:y + h, x:x + w] = box
    return img


def test_measure_reads_only_the_box():
    m = st.measure(image(box=200), (10, 10, 20, 20))
    assert m['luma'] == pytest.approx(200) and m['contrast'] == pytest.approx(0)
    assert m['saturated'] == 0 and m['red_blue'] == pytest.approx(1.0)
    half = image(box=100)
    half[10:20, 10:30] = 255
    assert st.measure(half, (10, 10, 20, 20))['saturated'] == pytest.approx(0.5)


def test_measure_clips_the_box_to_the_image():
    assert st.measure(image(box=200, x=0, y=0), (-10, -10, 30, 30))['luma'] == pytest.approx(200)
    assert st.measure(image(), (-50, 0, 20, 20)) is None
    assert st.measure(image(), (100, 0, 20, 20)) is None


def test_red_blue_tells_warm_from_cold_light():
    img = image()
    img[10:30, 10:30] = (50, 80, 100)  # BGR
    assert st.measure(img, (10, 10, 20, 20))['red_blue'] == pytest.approx(2.0)


def test_motion_is_in_face_widths_per_second():
    # 2 px per frame at 10 fps is 20 px/s, one 20 px face width per second.
    frames = [ev.Frame(i, i / 10, [face(x=10 + 2 * i)]) for i in range(6)]
    speed = st.motion(frames)
    assert set(speed) == {2, 3, 4, 5}
    assert all(v == pytest.approx(1.0) for v in speed.values())


def test_motion_skips_gaps():
    frames = [ev.Frame(0, 0.0, [face()]), ev.Frame(1, 5.0, [face(x=50)]), ev.Frame(2, 5.2, [])]
    assert st.motion(frames) == {}


def test_frames_without_detection_use_a_recent_box(tmp_path):
    path = str(tmp_path / 'a_image.csv')
    frames = [ev.Frame(0, 0.0, [face()]), ev.Frame(1, 0.5, []), ev.Frame(2, 2.0, [])]
    images = [(fr.index, fr.t, image(box=200)) for fr in frames]
    assert st.write_stats(images, frames, path) == 2          # frame 2: the last box is too old
    samples = st.read_samples(frames, path, ev.Settings())
    assert [x.liveness for x in samples] == [0.9, None]
    assert samples[1].values['luma'] == pytest.approx(200)


def test_weak_detection_counts_as_no_face(tmp_path):
    path = str(tmp_path / 'a_image.csv')
    frames = [ev.Frame(0, 0.0, [face(det=0.4)])]
    st.write_stats([(0, 0.0, image())], frames, path)
    assert st.read_samples(frames, path, ev.Settings())[0].liveness is None
    assert st.read_samples(frames, path, ev.Settings(detector_confidence=0.3))[0].liveness == 0.9


def test_wrong_recording_is_refused(tmp_path):
    with pytest.raises(ValueError):
        st.write_stats([(0, 0.0, image())], [ev.Frame(0, 0.0, [face()]), ev.Frame(1, 0.1, [face()])],
                       str(tmp_path / 'a_image.csv'))


def test_clip_range():
    assert eval_clip._clip_range('/c/a') == ('/c/a', None, None)
    assert eval_clip._clip_range('/c/a:10-50') == ('/c/a', 10.0, 50.0)
    assert eval_clip._clip_range('/c/a:22-') == ('/c/a', 22.0, None)


def test_command_line_end_to_end(tmp_path, capsys):
    import cv2
    cv2.imwrite(str(tmp_path / 'one.png'), image(box=200))
    prefix = tmp_path / 'one'
    (tmp_path / 'one.csv').write_text('\n'.join([
        f'# input: {tmp_path / "one.png"}', ','.join(ev.RESULT_FIELDS),
        '0,0.0000,0,10,10,20,20,0.9,alice,0.3,0.8', '']))
    eval_clip.main(['image-stats', str(prefix)])
    eval_clip.main(['conditions', str(prefix)])
    out = capsys.readouterr().out
    assert 'one' in out and '1 of     1 (100 %)' in out and '200.00' in out
