import gzip
import hashlib
import json

from atlas.publish.global_parity import MAX_DIFF_BYTES, MAX_FILE_LINES, compare_trees


def write(root, name, data):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def test_stamp_only_and_real_differences_are_separated(tmp_path):
    before, after, out = (tmp_path / part for part in ("before", "after", "out"))
    write(before, "countries.json", b'{"generated_at":"old","rows":[1]}')
    write(after, "countries.json", b'{"rows":[1],"generated_at":"new"}')
    write(before, "region/topics_timeseries.json", b'{"as_of":"old","generated_at":"old","x":1}')
    write(after, "region/topics_timeseries.json", b'{"as_of":"new","generated_at":"new","x":1}')
    write(before, "region/index.json", b'{"generated_at":"old","first_seen":"2020"}')
    write(after, "region/index.json", b'{"generated_at":"new","first_seen":"2021"}')
    summary, status = compare_trees(before, after, out)
    assert status == 1
    assert summary["counts"] == {
        "added": 0,
        "removed": 0,
        "changed": 1,
        "stamp_only": 2,
        "omitted": 0,
    }
    assert "first_seen" in (out / "diff.txt").read_text()


def test_graph_download_manifest_revalidates_and_normalizes_gexf_stamp(tmp_path):
    before, after, out = (tmp_path / part for part in ("before", "after", "out"))
    for root, stamp in ((before, "2026-01-01"), (after, "2026-02-02")):
        gexf = f'<gexf lastmodifieddate="{stamp}"><graph/></gexf>'.encode()
        compressed = gzip.compress(gexf, mtime=0)
        write(root, "global/graphs/a.gexf.gz", compressed)
        manifest = {
            "generated_at": stamp,
            "files": [
                {
                    "file": "a.gexf.gz",
                    "gzip": True,
                    "bytes": len(compressed),
                    "sha256": hashlib.sha256(compressed).hexdigest(),
                    "uncompressed_bytes": len(gexf),
                    "uncompressed_sha256": hashlib.sha256(gexf).hexdigest(),
                }
            ],
        }
        write(root, "global/graphs/manifest.json", json.dumps(manifest).encode())
    summary, status = compare_trees(before, after, out)
    assert status == 0
    assert summary["counts"]["stamp_only"] == 2
    assert not summary["validation_errors"]


def test_graph_checksum_mismatch_is_reported_and_outputs_are_written(tmp_path):
    before, after, out = (tmp_path / part for part in ("before", "after", "out"))
    write(before, "graphs/a.gexf", b'<gexf lastmodifieddate="old"/>')
    write(after, "graphs/a.gexf", b'<gexf lastmodifieddate="new"/>')
    write(
        before,
        "graphs/manifest.json",
        b'{"generated_at":"old","files":[{"file":"a.gexf","bytes":1,"sha256":"bad"}]}',
    )
    write(
        after,
        "graphs/manifest.json",
        b'{"generated_at":"new","files":[{"file":"a.gexf","bytes":1,"sha256":"bad"}]}',
    )
    summary, status = compare_trees(before, after, out)
    assert status == 1
    assert summary["validation_errors"]
    assert (out / "summary.json").is_file() and (out / "diff.txt").is_file()


def test_graphml_generated_at_stamp_is_normalized(tmp_path):
    before, after, out = (tmp_path / part for part in ("before", "after", "out"))
    for root, stamp in ((before, "2026-01-01"), (after, "2026-02-02")):
        write(
            root,
            "graphs/network.graphml",
            (
                '<graphml><key id="d0" for="graph" attr.name="generated_at" '
                f'attr.type="string"/><graph edgedefault="undirected"><data key="d0">{stamp}'
                "</data></graph></graphml>"
            ).encode(),
        )
    summary, status = compare_trees(before, after, out)
    assert status == 0
    assert summary["counts"]["stamp_only"] == 1


def test_diff_is_capped_by_file_lines_and_total_bytes(tmp_path, monkeypatch):
    before, after, out = (tmp_path / part for part in ("before", "after", "out"))
    write(before, "large.txt", ("old\n" * (MAX_FILE_LINES + 10)).encode())
    write(after, "large.txt", ("new\n" * (MAX_FILE_LINES + 10)).encode())
    for index in range(10):
        write(before, f"f{index}.txt", b"a" * 100)
        write(after, f"f{index}.txt", b"b" * 100)
    summary, _ = compare_trees(before, after, out)
    diff = (out / "diff.txt").read_bytes()
    assert len(diff) <= MAX_DIFF_BYTES
    assert summary["counts"]["omitted"] >= 1
