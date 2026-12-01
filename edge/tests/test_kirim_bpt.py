"""The dev sender: outbox events -> bpt.spbe.kirim -> outbox acks, against two fake servers."""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from spbe_edge.sync.kirim_bpt import Ringkasan, SenderError, main, satu_putaran

IDS = [f"019a8f3e-7c11-7a2b-9d1e-3f5a6b7c8d0{i}" for i in (1, 2, 3)]


def serve(handler: type[BaseHTTPRequestHandler]) -> Iterator[ThreadingHTTPServer]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def url(server: ThreadingHTTPServer) -> str:
    return f"http://127.0.0.1:{server.server_address[1]}"


def reply(h: BaseHTTPRequestHandler, status: int, body: dict[str, Any]) -> None:
    data = json.dumps(body).encode()
    h.send_response(status)
    h.send_header("Content-Type", "application/json")
    h.send_header("Content-Length", str(len(data)))
    h.end_headers()
    h.wfile.write(data)


def make_serah(kinds: list[str], seen: dict[str, Any]) -> type[BaseHTTPRequestHandler]:
    baris = [
        {"event_id": IDS[i], "seq": i + 1, "kind": k, "payload": {"id": IDS[i]}}
        for i, k in enumerate(kinds)
    ]

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a: Any) -> None:
            pass

        def do_GET(self) -> None:
            seen["get"] = (self.path, self.headers["Authorization"])
            reply(self, 200, {"events": [] if seen.get("tandai") else baris})

        def do_POST(self) -> None:
            seen["tandai"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            reply(self, 200, {"acknowledged": len(seen["tandai"]["event_ids"])})

    return H


def make_bpt(answers: list[dict[str, str]], seen: dict[str, Any]) -> type[BaseHTTPRequestHandler]:
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a: Any) -> None:
            pass

        def do_POST(self) -> None:
            seen["headers"] = {k.lower(): v for k, v in self.headers.items()}
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            reply(self, 200, {"message": {"versi": 1, "id": "0" * 16, "hasil": answers}})

    return H


def run(
    kinds: list[str], answers: list[dict[str, str]], **kw: Any
) -> tuple[dict[str, int], dict[str, Any], dict[str, Any]]:
    s_seen: dict[str, Any] = {}
    b_seen: dict[str, Any] = {}
    s_gen, b_gen = serve(make_serah(kinds, s_seen)), serve(make_bpt(answers, b_seen))
    s, b = next(s_gen), next(b_gen)
    try:
        counts = satu_putaran(
            url(s), "a" * 64, url(b), "k:s", host="bpt.localhost", gerbang="g" * 8, **kw
        )
    finally:
        for g in (s_gen, b_gen):
            next(g, None)
    return counts, s_seen, b_seen


def test_round_acks_only_baru_and_sudah(capsys: pytest.CaptureFixture[str]) -> None:
    answers = [
        {"event_id": IDS[0], "hasil": "baru"},
        {"event_id": IDS[1], "hasil": "tolak", "alasan": "field-asing"},
    ]
    ringkasan = Ringkasan()
    counts, s_seen, b_seen = run(
        ["companies", "vehicles"], answers, sertifikat="-----BEGIN-----\nx\n", ringkasan=ringkasan
    )
    assert counts == {"baru": 1, "tolak": 1}
    assert ringkasan.alasan == {"field-asing": 1}
    assert ringkasan.baris() == "baru=1 sudah=0 tolak=1 field-asing=1"
    assert s_seen["tandai"] == {"event_ids": [IDS[0]]}
    assert s_seen["get"] == ("/v1/outbox/events?limit=500", "Bearer " + "a" * 64)
    assert b_seen["headers"]["authorization"] == "token k:s"
    assert b_seen["headers"]["host"] == "bpt.localhost"
    assert b_seen["headers"]["x-bpt-gerbang-perangkat"] == "g" * 8
    assert b_seen["headers"]["x-bpt-sertifikat"] == "-----BEGIN-----%0Ax%0A"
    # the contract jenis, not the table name
    assert [(i["jenis"], i["data"]) for i in b_seen["body"]["kejadian"]] == [
        ("perusahaan", {"id": IDS[0]}),
        ("kendaraan", {"id": IDS[1]}),
    ]
    out = capsys.readouterr()
    assert "k:s" not in out.out + out.err
    assert "a" * 64 not in out.out + out.err


def test_an_escaped_certificate_file_is_not_escaped_twice() -> None:
    answers = [{"event_id": IDS[0], "hasil": "baru"}]
    _, _, b_seen = run(["companies"], answers, sertifikat="-----BEGIN-----%0Ax%0A")
    assert b_seen["headers"]["x-bpt-sertifikat"] == "-----BEGIN-----%0Ax%0A"


def test_a_refused_row_fetched_again_is_counted_once() -> None:
    answers = [
        {"event_id": IDS[0], "hasil": "tolak", "alasan": "field-asing"},
        {"event_id": IDS[1], "hasil": "tolak", "alasan": "field-asing"},
    ]
    s_gen = serve(make_serah(["companies", "mystery"], {}))
    b_gen = serve(make_bpt(answers[:1], {}))
    s, b = next(s_gen), next(b_gen)
    ringkasan = Ringkasan()
    try:
        rounds = [
            satu_putaran(url(s), "a" * 64, url(b), "k:s", ringkasan=ringkasan) for _ in range(3)
        ]
    finally:
        next(s_gen, None)
        next(b_gen, None)
    assert rounds == [{"lewati": 1, "tolak": 1}, {}, {}]
    assert ringkasan.baris() == "baru=0 sudah=0 tolak=1 lewati=1 field-asing=1"


def test_summary_is_printed_before_exit_1_on_a_temporary_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    answers = [
        {"event_id": IDS[0], "hasil": "baru"},
        {"event_id": IDS[1], "hasil": "tolak", "alasan": "tunda"},
    ]
    s_gen = serve(make_serah(["companies", "mystery", "vehicles"], {}))
    b_gen = serve(make_bpt(answers, {}))
    s, b = next(s_gen), next(b_gen)
    (tmp_path / "serah").write_text("a" * 64)
    (tmp_path / "bpt").write_text("k:s")
    try:
        code = main(
            ["--serah", url(s), "--serah-token-file", str(tmp_path / "serah"), "--bpt", url(b)]
            + ["--token-file", str(tmp_path / "bpt"), "--sekali"]
        )
    finally:
        next(s_gen, None)
        next(b_gen, None)
    out = capsys.readouterr()
    assert code == 1
    assert out.out.strip() == "baru=1 sudah=0 tolak=0 lewati=1"
    assert "tunda" in out.err and "k:s" not in out.out + out.err


def test_an_empty_token_file_is_an_error_not_an_assert(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "serah").write_text("")
    (tmp_path / "bpt").write_text("k:s")
    code = main(
        ["--serah-token-file", str(tmp_path / "serah"), "--bpt", "http://127.0.0.1:1"]
        + ["--token-file", str(tmp_path / "bpt"), "--sekali"]
    )
    out = capsys.readouterr()
    assert code == 1
    assert "file token kosong" in out.err


def test_unknown_kind_is_skipped_without_ack() -> None:
    answers = [{"event_id": IDS[1], "hasil": "sudah"}]
    counts, s_seen, b_seen = run(["mystery", "visits"], answers)
    assert counts == {"sudah": 1, "lewati": 1}
    assert [i["event_id"] for i in b_seen["body"]["kejadian"]] == [IDS[1]]
    assert s_seen["tandai"] == {"event_ids": [IDS[1]]}


@pytest.mark.parametrize("kind", ["crews", "transactions", "unloading_params", "qc_samplings"])
def test_a_retired_kind_is_never_sent(kind: str) -> None:
    answers = [{"event_id": IDS[1], "hasil": "baru"}]
    counts, s_seen, b_seen = run([kind, "visits"], answers)
    assert counts == {"baru": 1, "lewati": 1}
    assert [i["jenis"] for i in b_seen["body"]["kejadian"]] == ["visit"]
    assert s_seen["tandai"] == {"event_ids": [IDS[1]]}


def test_temporary_code_stops_the_round_after_acking_the_rest() -> None:
    answers = [
        {"event_id": IDS[0], "hasil": "baru"},
        {"event_id": IDS[1], "hasil": "tolak", "alasan": "tunda"},
    ]
    s_seen: dict[str, Any] = {}
    s_gen = serve(make_serah(["companies", "vehicles"], s_seen))
    b_gen = serve(make_bpt(answers, {}))
    s, b = next(s_gen), next(b_gen)
    try:
        with pytest.raises(SenderError, match="tunda"):
            satu_putaran(url(s), "a" * 64, url(b), "k:s")
    finally:
        next(s_gen, None)
        next(b_gen, None)
    assert s_seen["tandai"] == {"event_ids": [IDS[0]]}


def test_bpt_error_status_raises_without_leaking_the_token() -> None:
    class Bad(BaseHTTPRequestHandler):
        def log_message(self, *a: Any) -> None:
            pass

        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            reply(self, 403, {"exc": "nope"})

    s_gen, b_gen = serve(make_serah(["companies"], {})), serve(Bad)
    s, b = next(s_gen), next(b_gen)
    try:
        with pytest.raises(SenderError) as e:
            satu_putaran(url(s), "a" * 64, url(b), "k:s")
    finally:
        next(s_gen, None)
        next(b_gen, None)
    assert "k:s" not in str(e.value)
    assert "403" in str(e.value)
