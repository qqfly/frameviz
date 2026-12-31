from pathlib import Path

import pytest
from frameviz._assets import mesh_source


@pytest.mark.parametrize("source,url", [
    ("ftp://example.org/a.stl", None), ("a.stl", "/a.stl"),
    ("http:///empty", None), (None, "file:///forbidden.stl"),
    (None, "//example.org/a.stl"),
])
def test_no_source_fallback(source, url):
    with pytest.raises(ValueError):
        mesh_source(source, url, None)


def test_path_object_and_root(tmp_path):
    outside = tmp_path / "asset.png"
    outside.write_bytes(b"texture")
    sub = tmp_path / "sub"
    sub.mkdir()
    model = sub / "中文 model.dae"
    model.write_text("<COLLADA><image><init_from>../asset.png</init_from></image>"
                     "<surface><init_from>ignored</init_from></surface></COLLADA>")
    with pytest.raises(ValueError, match="asset_root"):
        mesh_source(model, None, None)
    data = mesh_source(model, None, tmp_path)
    assert set(data["managed"]) == {"model.dae", "t0.png"}
    assert str(tmp_path) not in str(data)
    with pytest.raises(FileNotFoundError):
        mesh_source(Path("missing.stl"), None, None)
