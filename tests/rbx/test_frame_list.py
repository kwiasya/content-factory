import pytest

from cf.rbx.blender.clock import frame_list


@pytest.mark.parametrize(("value", "frames"), [
    ("0-59", set(range(60))),
    ("12", {12}),
    ("0,15,40-42", {0, 15, 40, 41, 42}),
    (" 3 , 7-8 ", {3, 7, 8}),
])
def test_frames_take_single_frames_ranges_and_lists(value, frames):
    assert frame_list(value) == frames


@pytest.mark.parametrize("value", ["", "a", "5-2", "-3", "1,,2", "1.5"])
def test_bad_frames_are_refused(value):
    with pytest.raises(ValueError, match="frames"):
        frame_list(value)
