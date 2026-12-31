"""Map a local mesh to a closed, bounded set of virtual files."""
import base64
import os
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.dom import minidom


def mesh_source(source, url, asset_root):
    if (source is None) == (url is None):
        raise ValueError("Specify exactly one file/source or url=")
    if url is not None or isinstance(source, str):
        text = source if url is None else url
        if not isinstance(text, str) or not text.strip() or "\0" in text:
            raise ValueError("Invalid mesh source")
        scheme = urlsplit(text).scheme
        drive = re.match(r"^[a-zA-Z]:", text)
        if url is not None or (scheme and not drive):
            parsed = urlsplit(text)
            if (asset_root is not None or "\\" in text or text.startswith("//")
                    or any(c.isspace() for c in text)
                    or (scheme and (scheme not in ("http", "https") or not parsed.hostname
                                    or parsed.username is not None))):
                raise ValueError("Expected HTTP(S) or explicit relative url without asset_root")
            _ = parsed.port
            return {"url": text}

    model = Path(os.fspath(source))
    root = (model.parent if asset_root is None else Path(asset_root)).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Expected a directory for asset_root")
    files, names = {}, {}
    total = 0

    def read(path):
        nonlocal total
        real = path.resolve()
        if root not in real.parents:
            raise ValueError(f"{path.name} outside approved directory. pass asset_root= with an approved directory")
        if not real.is_file():
            raise FileNotFoundError(f"Missing mesh resource: {path.name}")
        with real.open("rb") as f:
            data = f.read(4194305)
        total += len(data)
        if not data or len(data) > 4194304 or total > 6291456:
            raise ValueError("Empty file or mesh limit exceeded (4 MiB/file, 6 MiB total)")
        return data

    ext = model.suffix.lower()
    if ext not in (".stl", ".dae"):
        raise ValueError("Expected STL or DAE")
    data = read(model)
    if ext == ".stl" and len(data) >= 84 and len(data) == 84 + 50 * int.from_bytes(data[80:84], "little"):
        data = bytes(80) + data[80:]  # Drop unstructured binary exporter metadata.
    if ext == ".dae":
        xml = data.decode("utf-8-sig")
        if "<!DOCTYPE" in xml or "\0" in xml:
            raise ValueError("Expected UTF-8 DAE without DTD")
        try:
            doc = minidom.parseString(xml)
        except Exception as exc:
            raise ValueError("Invalid DAE XML") from exc
        for parent in [doc, *doc.getElementsByTagName("*")]:
            for child in list(parent.childNodes):
                if child.nodeType in (7, 8):
                    parent.removeChild(child)
        for tag in list(doc.getElementsByTagNameNS("*", "source_data")):
            tag.parentNode.removeChild(tag)
        for tag in doc.getElementsByTagNameNS("*", "init_from"):
            if tag.parentNode.localName != "image":
                continue
            if len(tag.childNodes) != 1 or tag.firstChild.nodeType not in (3, 4):
                raise ValueError("Expected a relative DAE image filename")
            ref = unquote(tag.firstChild.data.strip(), errors="strict").replace("\\", "/")
            image = model.parent / ref
            suffix = image.suffix.lower()
            if (ref.startswith("/") or any(c in ref for c in ":?#\0")
                    or suffix not in (".png", ".jpg", ".jpeg", ".webp")):
                raise ValueError("Expected a relative PNG, JPEG or WebP inside asset_root")
            if ref not in names:
                if len(files) >= 32:
                    raise ValueError("Mesh limit exceeded (32 textures)")
                name = f"t{len(files)}{suffix}"
                files[name] = base64.b64encode(read(image)).decode("ascii")
                names[ref] = name
            tag.firstChild.data = names[ref]
        data = doc.toxml(encoding="utf-8")
    url = "model" + ext
    files[url] = base64.b64encode(data).decode("ascii")
    return {"url": url, "managed": files}
