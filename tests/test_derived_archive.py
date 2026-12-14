"""Tests for deterministic derived archive packing, saving, restoring, and checks."""

from __future__ import annotations

import gzip
import hashlib
import importlib.util
import io
import json
import os
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_script(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


raw_store = _load_script("raw_store")
derived_archive = _load_script("derived_archive")


class FakeClient:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.puts = 0
        self.gets = 0
        self.fail_put = False

    def get(self, key: str) -> bytes | None:
        self.gets += 1
        return self.objects.get(key)

    def put(self, key: str, body: bytes, before_put, *, metadata=None) -> None:
        self.puts += 1
        if self.fail_put:
            raise ValueError("upload failed")
        self.objects[key] = body


def _fake_upload(client: FakeClient, key: str, body: bytes) -> None:
    existing = client.get(key)
    if existing is not None:
        if existing != body:
            raise ValueError(f"immutable object differs: {key}")
        return
    client.put(key, body, lambda: None)
    if client.get(key) != body:
        raise ValueError("read-back failed")


def _write_authors(root: Path, count: int, *, prefix: str = "A", version: int = 1) -> Path:
    folder = derived_archive._family_dir("california-authors", root)
    folder.mkdir(parents=True, exist_ok=True)
    for index in range(count):
        name = f"{prefix}{index:04d}.json"
        payload = json.dumps({"id": f"{prefix}{index:04d}", "v": version}) + "\n"
        (folder / name).write_text(payload, encoding="utf-8")
    return folder


def _snapshot(folder: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in sorted(folder.iterdir())}


def _craft_tar_gz(entries: list[tuple[tarfile.TarInfo, bytes | None]]) -> bytes:
    buf = io.BytesIO()
    with (
        gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0) as gz,
        tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tf,
    ):
        for info, data in entries:
            if data is None:
                tf.addfile(info)
            else:
                tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _reg_info(name: str, size: int) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type = tarfile.REGTYPE
    info.size = size
    info.mtime = 0
    info.uid = 0
    info.gid = 0
    info.uname = ""
    info.gname = ""
    info.mode = 0o644
    return info


def _install_archive(
    root: Path,
    client: FakeClient,
    body: bytes,
    *,
    files: int,
    tree_sha256: str,
) -> Path:
    sha = hashlib.sha256(body).hexdigest()
    key = f"derived/california-authors/{sha}.tar.gz"
    client.objects[key] = body
    pointer_path = derived_archive._pointer_path("california-authors", root)
    derived_archive._write_pointer(
        {
            "schema_version": 1,
            "family": "california-authors",
            "key": key,
            "sha256": sha,
            "bytes": len(body),
            "files": files,
            "tree_sha256": tree_sha256,
        },
        pointer_path,
    )
    return pointer_path


class _ZeroStream(io.RawIOBase):
    def __init__(self, total: int) -> None:
        self.remaining = total

    def readable(self) -> bool:
        return True

    def read(self, size: int = -1) -> bytes:
        if self.remaining <= 0:
            return b""
        take = self.remaining if size is None or size < 0 else min(size, self.remaining)
        self.remaining -= take
        return b"\x00" * take


@pytest.fixture
def repo(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(raw_store, "_upload", lambda c, k, b: _fake_upload(c, k, b))
    return tmp_path, FakeClient()


def test_pack_deterministic_and_ignores_mtimes(repo, capsys) -> None:
    root, _ = repo
    folder = _write_authors(root, 5)
    out1 = root / "first.tar.gz"
    out2 = root / "second.tar.gz"
    out3 = root / "touched.tar.gz"

    summary1 = derived_archive.pack("california-authors", out1, root=root)
    printed = json.loads(capsys.readouterr().out)
    assert set(printed) == {"bytes", "files", "sha256", "tree_sha256", "seconds"}
    assert printed == summary1

    summary2 = derived_archive.pack("california-authors", out2, root=root)
    assert out1.read_bytes() == out2.read_bytes()
    assert summary1["sha256"] == summary2["sha256"]
    assert summary1["tree_sha256"] == summary2["tree_sha256"]

    for offset, path in enumerate(sorted(folder.iterdir()), 1):
        os.utime(path, (1_700_000_000 + offset, 1_800_000_000 + offset))

    summary3 = derived_archive.pack("california-authors", out3, root=root)
    assert out3.read_bytes() == out1.read_bytes()
    assert summary3["sha256"] == summary1["sha256"]


def test_save_and_restore_roundtrip_byte_identical(repo) -> None:
    root, client = repo
    folder = _write_authors(root, 6)
    expected = _snapshot(folder)

    pointer = derived_archive.save("california-authors", root=root, client=client)
    assert client.puts == 1
    assert pointer["files"] == 6
    assert derived_archive._pointer_path("california-authors", root).is_file()
    derived_archive.check("california-authors", root=root)

    for file in folder.iterdir():
        file.unlink()
    folder.rmdir()

    derived_archive.restore("california-authors", root=root, client=client)
    assert _snapshot(folder) == expected
    derived_archive.check("california-authors", root=root)

    gets_before = client.gets
    derived_archive.restore("california-authors", root=root, client=client)
    assert client.gets == gets_before

    custom_dest = root / "custom_authors"
    derived_archive.restore("california-authors", dest=custom_dest, root=root, client=client)
    assert _snapshot(custom_dest) == expected
    derived_archive.check("california-authors", dest=custom_dest, root=root)


def test_second_save_equal_content_no_upload_and_lost_object_reupload(repo) -> None:
    root, client = repo
    folder = _write_authors(root, 4)

    first = derived_archive.save("california-authors", root=root, client=client)
    pointer_path = derived_archive._pointer_path("california-authors", root)
    original_pointer_bytes = pointer_path.read_bytes()
    assert client.puts == 1

    for path in folder.iterdir():
        os.utime(path, (1_750_000_000, 1_750_000_000))
    derived_archive.save("california-authors", root=root, client=client)
    assert client.puts == 1
    assert pointer_path.read_bytes() == original_pointer_bytes

    del client.objects[first["key"]]
    derived_archive.save("california-authors", root=root, client=client, dry_run=True)
    assert client.puts == 1
    derived_archive.save("california-authors", root=root, client=client)
    assert client.puts == 2
    assert first["key"] in client.objects
    assert pointer_path.read_bytes() == original_pointer_bytes

    _write_authors(root, 5, version=2)
    client.fail_put = True
    with pytest.raises(ValueError, match="upload failed"):
        derived_archive.save("california-authors", root=root, client=client)
    assert pointer_path.read_bytes() == original_pointer_bytes


def test_shrink_guard(repo) -> None:
    root, client = repo
    folder = _write_authors(root, 100)
    derived_archive.save("california-authors", root=root, client=client)
    pointer_path = derived_archive._pointer_path("california-authors", root)
    original_pointer = pointer_path.read_bytes()

    for index in range(3):
        (folder / f"A{index:04d}.json").unlink()
    with pytest.raises(ValueError, match="98%"):
        derived_archive.save("california-authors", root=root, client=client)
    assert client.puts == 1
    assert pointer_path.read_bytes() == original_pointer

    (folder / "A0002.json").write_text('{"id":"A0002","v":1}\n', encoding="utf-8")
    derived_archive.save("california-authors", root=root, client=client)
    assert client.puts == 2

    for index in range(2, 52):
        (folder / f"A{index:04d}.json").unlink()
    updated = derived_archive.save(
        "california-authors", allow_shrink=True, root=root, client=client
    )
    assert updated["files"] == 48  # 98 less the 50 deleted


def test_restore_failures_leave_old_folder_untouched(repo) -> None:
    root, client = repo
    folder = _write_authors(root, 3)
    pointer = derived_archive.save("california-authors", root=root, client=client)
    key = pointer["key"]
    valid_body = client.objects[key]

    for item in folder.iterdir():
        item.unlink()
    (folder / "keep.json").write_text('{"keep":true}\n', encoding="utf-8")
    kept = _snapshot(folder)

    del client.objects[key]
    with pytest.raises(ValueError, match="missing"):
        derived_archive.restore("california-authors", force=True, root=root, client=client)
    assert _snapshot(folder) == kept

    client.objects[key] = b"corrupt"
    with pytest.raises(ValueError, match="digest or size"):
        derived_archive.restore("california-authors", force=True, root=root, client=client)
    assert _snapshot(folder) == kept

    tampered = bytearray(valid_body)
    tampered[-1] ^= 0xFF
    client.objects[key] = bytes(tampered)
    with pytest.raises(ValueError, match="digest or size"):
        derived_archive.restore("california-authors", force=True, root=root, client=client)
    assert _snapshot(folder) == kept

    client.objects[key] = valid_body[: len(valid_body) // 2]
    with pytest.raises(ValueError, match="digest or size"):
        derived_archive.restore("california-authors", force=True, root=root, client=client)
    assert _snapshot(folder) == kept

    with pytest.raises(ValueError, match="invalid derived archive"):
        derived_archive._safe_unpack(
            valid_body[: len(valid_body) // 2],
            root / "staging_check",
            expected_files=pointer["files"],
            expected_tree_sha256=pointer["tree_sha256"],
        )

    siblings = [p.name for p in folder.parent.iterdir()]
    assert siblings == ["authors"]


def test_local_changed_folder_requires_force(repo) -> None:
    root, client = repo
    folder = _write_authors(root, 3)
    expected = _snapshot(folder)
    derived_archive.save("california-authors", root=root, client=client)

    (folder / "extra.json").write_text('{"extra":1}\n', encoding="utf-8")
    changed = _snapshot(folder)

    with pytest.raises(ValueError, match="non-empty"):
        derived_archive.restore("california-authors", root=root, client=client)
    assert _snapshot(folder) == changed

    with pytest.raises(ValueError, match="differs"):
        derived_archive.check("california-authors", root=root)

    derived_archive.restore("california-authors", force=True, root=root, client=client)
    assert _snapshot(folder) == expected

    for item in folder.iterdir():
        item.unlink()
    derived_archive.restore("california-authors", root=root, client=client)
    assert _snapshot(folder) == expected


@pytest.mark.parametrize(
    ("case_name", "entries", "expected_files", "expected_tree_sha"),
    [
        (
            "traversal",
            [(_reg_info("../evil.json", 2), b"{}")],
            1,
            "0" * 64,
        ),
        (
            "absolute",
            [(_reg_info("/abs.json", 2), b"{}")],
            1,
            "0" * 64,
        ),
        (
            "nested_dir_slash",
            [(_reg_info("sub/a.json", 2), b"{}")],
            1,
            "0" * 64,
        ),
        (
            "non_json",
            [(_reg_info("readme.txt", 2), b"hi")],
            1,
            "0" * 64,
        ),
        (
            "duplicate",
            [(_reg_info("a.json", 2), b"{}"), (_reg_info("a.json", 2), b"{}")],
            2,
            "0" * 64,
        ),
        (
            "too_many_files",
            [(_reg_info("a.json", 2), b"{}"), (_reg_info("b.json", 2), b"{}")],
            1,
            "0" * 64,
        ),
        (
            "fewer_files",
            [(_reg_info("a.json", 2), b"{}")],
            2,
            "0" * 64,
        ),
    ],
)
def test_rejects_unsafe_member_names_and_counts(
    repo,
    case_name: str,
    entries: list[tuple[tarfile.TarInfo, bytes | None]],
    expected_files: int,
    expected_tree_sha: str,
) -> None:
    root, client = repo
    folder = derived_archive._family_dir("california-authors", root)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "keep.json").write_text(f'{{"case":"{case_name}"}}\n', encoding="utf-8")
    kept = _snapshot(folder)

    body = _craft_tar_gz(entries)
    _install_archive(root, client, body, files=expected_files, tree_sha256=expected_tree_sha)
    with pytest.raises(ValueError):
        derived_archive.restore("california-authors", force=True, root=root, client=client)
    assert _snapshot(folder) == kept
    assert [p.name for p in folder.parent.iterdir()] == ["authors"]


def test_rejects_links_dirs_and_devices(repo) -> None:
    root, client = repo
    folder = derived_archive._family_dir("california-authors", root)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "keep.json").write_text('{"keep":1}\n', encoding="utf-8")
    kept = _snapshot(folder)

    sym = tarfile.TarInfo("link.json")
    sym.type = tarfile.SYMTYPE
    sym.linkname = "keep.json"

    hard = tarfile.TarInfo("hard.json")
    hard.type = tarfile.LNKTYPE
    hard.linkname = "keep.json"

    directory = tarfile.TarInfo("subdir.json")
    directory.type = tarfile.DIRTYPE

    fifo = tarfile.TarInfo("pipe.json")
    fifo.type = tarfile.FIFOTYPE

    for special in (sym, hard, directory, fifo):
        body = _craft_tar_gz([(special, None)])
        _install_archive(root, client, body, files=1, tree_sha256="0" * 64)
        with pytest.raises(ValueError, match="rejected"):
            derived_archive.restore("california-authors", force=True, root=root, client=client)
        assert _snapshot(folder) == kept
        assert [p.name for p in folder.parent.iterdir()] == ["authors"]


def test_rejects_oversize_archive_and_stops_while_reading(repo, monkeypatch) -> None:
    root, client = repo
    folder = derived_archive._family_dir("california-authors", root)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "keep.json").write_text('{"keep":1}\n', encoding="utf-8")
    kept = _snapshot(folder)

    oversize = derived_archive.MAX_UNPACKED_BYTES + 1024
    buf = io.BytesIO()
    with (
        gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0) as gz,
        tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tf,
    ):
        tf.addfile(_reg_info("bomb.json", oversize), _ZeroStream(oversize))
    _install_archive(root, client, buf.getvalue(), files=1, tree_sha256="0" * 64)

    with pytest.raises(ValueError, match="byte limit"):
        derived_archive.restore("california-authors", force=True, root=root, client=client)
    assert _snapshot(folder) == kept
    assert [p.name for p in folder.parent.iterdir()] == ["authors"]

    monkeypatch.setattr(derived_archive, "MAX_UNPACKED_BYTES", 1024)
    multi = _craft_tar_gz(
        [(_reg_info("a.json", 600), b"a" * 600), (_reg_info("b.json", 600), b"b" * 600)]
    )
    _install_archive(root, client, multi, files=2, tree_sha256="0" * 64)
    with pytest.raises(ValueError, match="byte limit"):
        derived_archive.restore("california-authors", force=True, root=root, client=client)
    assert _snapshot(folder) == kept


def test_pointer_validation_is_strict(repo) -> None:
    root, client = repo
    _write_authors(root, 2)
    pointer = derived_archive.save("california-authors", root=root, client=client)
    pointer_path = derived_archive._pointer_path("california-authors", root)

    valid = json.loads(pointer_path.read_text(encoding="utf-8"))
    mutations: list[dict] = [
        {**valid, "extra": 1},
        {k: v for k, v in valid.items() if k != "tree_sha256"},
        {**valid, "schema_version": 2},
        {**valid, "schema_version": True},
        {**valid, "family": "other"},
        {**valid, "key": f"derived/other/{pointer['sha256']}.tar.gz"},
        {**valid, "key": "derived/california-authors/notasha.tar.gz"},
        {**valid, "sha256": "0" * 64},
        {**valid, "bytes": 0},
        {**valid, "bytes": True},
        {**valid, "files": -1},
        {**valid, "files": True},
        {**valid, "tree_sha256": "bad"},
    ]
    for bad in mutations:
        pointer_path.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(ValueError, match="invalid"):
            derived_archive.check("california-authors", root=root)
        with pytest.raises(ValueError, match="invalid"):
            derived_archive.restore("california-authors", root=root, client=client)

    pointer_path.write_text("{not-json", encoding="utf-8")
    with pytest.raises(ValueError):
        derived_archive.check("california-authors", root=root)

    pointer_path.unlink()
    with pytest.raises(ValueError, match="missing derived pointer"):
        derived_archive.check("california-authors", root=root)


def test_cli_errors_exit_one_with_single_stderr_line(tmp_path: Path, capsys) -> None:
    code = derived_archive.main(["check", "--family", "unknown-family"])
    captured = capsys.readouterr()
    assert code == 1
    assert len(captured.err.strip().splitlines()) == 1

    code = derived_archive.main(
        ["pack", "--family", "unknown-family", "--out", str(tmp_path / "x.tar.gz")]
    )
    captured = capsys.readouterr()
    assert code == 1
    assert len(captured.err.strip().splitlines()) == 1
