from cf.rbx import series_root
from cf.rbx.actions import library_dir
from cf.rbx.cast import default_cast_root
from cf.rbx.props import props_path


def test_every_lane_resolves_the_series_root_from_the_local_root(monkeypatch, tmp_path):
    monkeypatch.setenv("CF_LOCAL_ROOT", str(tmp_path))
    series = tmp_path / "channels" / "roblox-family"
    assert series_root() == series
    assert library_dir() == series / "actions"
    assert default_cast_root() == series / "cast"
    assert props_path() == series / "props" / "manifest.json"
