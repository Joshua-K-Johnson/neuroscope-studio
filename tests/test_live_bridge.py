"""Scientific live-stream contract checks, without physical acquisition hardware.

LSL fixtures imitate the inlet API so they neither discover LAN devices nor need
multicast. The optional BrainFlow check uses its explicitly synthetic board.
"""

import asyncio
from contextlib import asynccontextmanager, suppress
import importlib.util
import json
import math
from pathlib import Path
import sys
import time
from types import SimpleNamespace

import pytest


pytest.importorskip("websockets")
_SPEC = importlib.util.spec_from_file_location(
    "neuroscope_live_bridge", Path(__file__).resolve().parents[1] / "bridge.py"
)
bridge = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(bridge)


class CaptureComplete(Exception):
    """End an otherwise unbounded source after a known number of messages."""


class CaptureSocket:
    def __init__(self, messages=3):
        self.messages = []
        self.limit = messages

    async def send(self, payload):
        self.messages.append(json.loads(payload))
        if len(self.messages) >= self.limit:
            raise CaptureComplete


def capture(source, messages=3):
    socket = CaptureSocket(messages)

    async def run():
        with pytest.raises(CaptureComplete):
            await asyncio.wait_for(source(socket), timeout=5)

    asyncio.run(run())
    return socket.messages


class XmlChannels:
    """Minimal read-only equivalent of pylsl's channel XML traversal."""

    def __init__(self, channels, index=0):
        self.channels = channels
        self.index = index

    def child(self, name):
        return self

    def child_value(self, name):
        if self.index >= len(self.channels):
            return ""
        return self.channels[self.index].get(name, "")

    def next_sibling(self):
        return XmlChannels(self.channels, self.index + 1)


class StreamInfo:
    def __init__(self, *, name="Lab EEG", source_id="fixture-eeg-1", kind="EEG",
                 fs=250, channels=None, channel_format=1):
        self._name, self._source_id, self._kind = name, source_id, kind
        self._fs, self._format = fs, channel_format
        self._channels = channels if channels is not None else [
            {"label": "Cz", "unit": "V", "type": "EEG"},
            {"label": "EOG1", "unit": "mV", "type": "EOG"},
        ]

    def name(self):
        return self._name

    def source_id(self):
        return self._source_id

    def type(self):
        return self._kind

    def nominal_srate(self):
        return self._fs

    def channel_format(self):
        return self._format

    def channel_count(self):
        return len(self._channels)

    def desc(self):
        return XmlChannels(self._channels)


def fake_lsl(monkeypatch, info=None, chunks=None, streams=None, offset=.375):
    info = info or StreamInfo()
    chunks = chunks if chunks is not None else [
        ([[.00001, -.02], [.00002, -.03]], [10., 10.004]),
        ([[.00003, -.04]], [10.008]),
    ]
    state = SimpleNamespace(created=[], closed=False)

    class Inlet:
        def __init__(self, selected, **kwargs):
            state.created.append((selected, kwargs))
            self.remaining = iter(chunks)

        def info(self):
            return info

        def time_correction(self, timeout):
            return offset

        def pull_chunk(self, **kwargs):
            return next(self.remaining, ([], []))

        def close_stream(self):
            state.closed = True

    monkeypatch.setitem(sys.modules, "pylsl", SimpleNamespace(
        StreamInlet=Inlet, resolve_streams=lambda timeout: streams if streams is not None else [info],
        cf_string=3,
    ))
    return state


def assert_numeric_chunk(message, channels):
    assert message["type"] == "samples"
    assert len(message["samples"]) == len(message["timestamps"]) > 0
    assert all(len(row) == channels for row in message["samples"])
    assert all(math.isfinite(v) for row in message["samples"] for v in row)
    assert all(math.isfinite(v) for v in message["timestamps"])


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_wire_encoder_rejects_nonfinite_numbers(value):
    with pytest.raises(ValueError):
        bridge.encode({"samples": [[value]]})


def test_header_retains_heterogeneous_units_and_channel_types():
    h = bridge.header(["Cz", "GazeX"], None, ["V", "px"], ["eeg", "eyegaze"],
                      "fixture", "source_monotonic_seconds")
    assert h["schema"] == "neuroscope.stream/1"
    assert h["orientation"] == "samples_first"
    assert h["channel_units"] == ["V", "px"]
    assert h["channel_types"] == ["eeg", "eyegaze"]
    assert h["units"] == h["modality"] == "mixed"
    assert h["fs"] is None
    assert h["reference"] == "unknown"
    assert h["synthetic"] is False


def test_header_rejects_inconsistent_channel_metadata():
    with pytest.raises(ValueError):
        bridge.header(["Cz", "Pz"], 250, ["V"], ["eeg", "eeg"], "fixture", "clock")


@pytest.mark.parametrize("argv", [
    [], ["--demo", "--lsl"], ["--brainflow"],
    ["--demo", "--fs", "0"], ["--demo", "--fs", "nan"],
    ["--demo", "--fs", "inf"], ["--demo", "--port", "0"],
    ["--demo", "--port", "65536"],
])
def test_cli_rejects_ambiguous_or_invalid_acquisition(argv):
    with pytest.raises(SystemExit):
        bridge.arguments(argv)


@pytest.mark.parametrize("fs", [250., 12.5])
def test_demo_preserves_sampling_clock_sequence_and_synthetic_identity(fs):
    before = time.monotonic()
    h, first, second = capture(lambda ws: bridge.synthetic(ws, fs))
    assert h["fs"] == fs
    assert h["synthetic"] is True
    assert h["channel_units"] == ["µV"] * len(h["channels"])
    assert "monotonic" in h["clock"]
    assert first["timestamps"][0] >= before
    assert first["sequence"] == 0
    assert second["sequence"] == len(first["samples"])
    for chunk in (first, second):
        assert_numeric_chunk(chunk, len(h["channels"]))
        assert chunk["synthetic"] is True
    timestamps = first["timestamps"] + second["timestamps"]
    assert [b - a for a, b in zip(timestamps, timestamps[1:])] == pytest.approx(
        [1 / fs] * (len(timestamps) - 1), abs=1e-7
    )


def test_lsl_numeric_source_preserves_values_metadata_and_corrects_only_clock(monkeypatch):
    state = fake_lsl(monkeypatch)
    args = bridge.arguments(["--lsl", "--source-id", "fixture-eeg-1"])
    h, first, second = capture(lambda ws: bridge.from_lsl(ws, args))
    assert h["channels"] == ["Cz", "EOG1"]
    assert h["channel_units"] == ["V", "mV"]
    assert h["channel_types"] == ["eeg", "eog"]
    assert h["fs"] == 250
    assert h["synthetic"] is False
    assert h["source_id"] == "fixture-eeg-1"
    assert state.created[0][1]["processing_flags"] == 0
    assert first["samples"] == [[.00001, -.02], [.00002, -.03]]
    assert first["source_timestamps"] == [10., 10.004]
    assert first["timestamps"] == pytest.approx([10.375, 10.379])
    assert first["time_correction_seconds"] == .375
    assert first["sequence"] == 0
    assert second["sequence"] == 2
    assert_numeric_chunk(second, 2)
    assert state.closed, "Disconnect/error must close the source inlet"


@pytest.mark.parametrize("kind", ["Markers", "Stimulus"])
def test_lsl_strings_keep_event_timing_and_advance_sequence(monkeypatch, kind):
    info = StreamInfo(name="Task events", kind=kind, fs=0, channel_format=3,
                      channels=[{"label": "event"}])
    state = fake_lsl(monkeypatch, info=info, chunks=[
        ([["word:你好"], ["response:left"]], [31., 31.17]),
        ([["trial:end"]], [32.5]),
    ])
    args = bridge.arguments(["--lsl"])
    h, first, second = capture(lambda ws: bridge.from_lsl(ws, args))
    assert h["marker_stream"] is True
    assert h["irregular"] is True
    assert h["fs"] is None
    assert first["type"] == second["type"] == "markers"
    assert first["events"] == [
        {"time": 31.375, "label": "word:你好"},
        {"time": 31.545, "label": "response:left"},
    ]
    assert first["source_timestamps"] == [31., 31.17]
    assert first["sequence"] == 0
    assert second["sequence"] == 2
    assert "samples" not in first
    assert state.closed


def test_irregular_lsl_numeric_source_never_invents_a_sampling_rate(monkeypatch):
    info = StreamInfo(kind="Gaze", fs=0, channels=[{"label": "x", "unit": "px"}])
    fake_lsl(monkeypatch, info=info, chunks=[([[3.], [4.]], [8., 8.11])])
    h, chunk = capture(lambda ws: bridge.from_lsl(ws, bridge.arguments(["--lsl"])), messages=2)
    assert h["fs"] is None and h["irregular"] is True
    assert h["channel_units"] == ["px"]
    assert h["channel_types"] == ["gaze"]
    assert chunk["source_timestamps"] == [8., 8.11]
    assert_numeric_chunk(chunk, 1)


def test_multifield_lsl_markers_preserve_original_fields_and_unicode(monkeypatch):
    rows = [["hello | world", "rare"], ["你好", "common"]]
    info = StreamInfo(name="Task fields", kind="Markers", fs=0, channel_format=3,
                      channels=[{"label": "stimulus"}, {"label": "condition"}])
    fake_lsl(monkeypatch, info=info, chunks=[(rows, [7., 8.])])
    h, chunk = capture(lambda ws: bridge.from_lsl(ws, bridge.arguments(["--lsl"])), messages=2)
    assert h["channels"] == ["stimulus", "condition"]
    assert chunk["marker_samples"] == rows
    assert chunk["events"][0]["label"] == "hello | world | rare"
    assert len(chunk["marker_samples"]) == len(chunk["source_timestamps"]) == len(chunk["events"])


def test_missing_lsl_channel_metadata_stays_explicitly_unknown():
    labels, units, kinds = bridge.lsl_metadata(StreamInfo(kind="", channels=[{}, {}]))
    assert labels == ["CH1", "CH2"]
    assert units == ["unknown", "unknown"]
    assert kinds == ["misc", "misc"]


@pytest.mark.parametrize("count", [0, 2])
def test_lsl_does_not_substitute_demo_or_guess_between_missing_ambiguous_streams(monkeypatch, count):
    streams = [StreamInfo(source_id=f"fixture-{i}") for i in range(count)]
    state = fake_lsl(monkeypatch, streams=streams)
    ws = CaptureSocket()
    with pytest.raises(ValueError, match=f"Found {count} matching streams"):
        asyncio.run(bridge.from_lsl(ws, bridge.arguments(["--lsl"])))
    assert ws.messages == []
    assert state.created == []


def test_lsl_exact_source_selection_avoids_same_name_collision(monkeypatch):
    wanted = StreamInfo(source_id="wanted")
    other = StreamInfo(source_id="other")
    state = fake_lsl(monkeypatch, info=wanted, streams=[other, wanted])
    h, _ = capture(lambda ws: bridge.from_lsl(ws, bridge.arguments(
        ["--lsl", "--name", "Lab EEG", "--source-id", "wanted"])), messages=2)
    assert h["source_id"] == "wanted"
    assert state.created[0][0] is wanted


def test_brainflow_synthetic_board_uses_declared_channel_rows_and_real_timestamps():
    board_api = pytest.importorskip("brainflow.board_shim")
    desc = board_api.BoardShim.get_board_descr(-1, 0)
    args = bridge.arguments(["--brainflow", "--board-id", "-1"])
    before = time.time()
    h, first, second = capture(lambda ws: bridge.from_brainflow(ws, args))
    after = time.time()
    assert h["synthetic"] is True
    assert h["board_id"] == -1
    assert h["fs"] == desc["sampling_rate"]
    assert h["source_rows"] == desc["eeg_channels"]
    assert h["channel_units"] == ["µV"] * len(h["channels"])
    assert first["sequence"] == 0
    assert second["sequence"] == len(first["samples"])
    for chunk in (first, second):
        assert_numeric_chunk(chunk, len(h["channels"]))
        assert chunk["synthetic"] is True
        assert all(before - 1 <= t <= after + 1 for t in chunk["timestamps"])
    # The adapter must release its source even when a subscriber disconnects.
    board = board_api.BoardShim(-1, board_api.BrainFlowInputParams())
    try:
        board.prepare_session()
        assert board.is_prepared()
    finally:
        if board.is_prepared():
            board.release_session()


def fake_brainflow(monkeypatch, desc=None):
    import numpy as np

    desc = desc if desc is not None else {
        "eeg_channels": [1, 2], "emg_channels": [1, 2], "ecg_channels": [1, 2],
        "accel_channels": [3], "sampling_rate": 100, "timestamp_channel": 4,
        "marker_channel": 5,
    }
    state = SimpleNamespace(prepared=False, released=False, started=False)
    data = np.array([[1, 2], [11, 12], [-4, -5], [99, 98],
                     [1700000000, 1700000000.01], [0, 7]], dtype=float)

    class Board:
        def __init__(self, *args):
            pass

        @staticmethod
        def get_board_descr(board_id, preset):
            return desc

        def prepare_session(self):
            state.prepared = True

        def start_stream(self, size):
            state.started = True

        def get_board_data(self, count, preset):
            return data.copy()

        def is_prepared(self):
            return state.prepared

        def stop_stream(self):
            state.started = False

        def release_session(self):
            state.prepared = False
            state.released = True

    monkeypatch.setitem(sys.modules, "brainflow.board_shim", SimpleNamespace(
        BoardShim=Board, BrainFlowInputParams=SimpleNamespace,
    ))
    return state


def test_general_exg_board_preserves_ambiguity_unknown_units_and_source_rows(monkeypatch):
    state = fake_brainflow(monkeypatch)
    args = bridge.arguments(["--brainflow", "--board-id", "0"])
    h, chunk = capture(lambda ws: bridge.from_brainflow(ws, args), messages=2)
    assert h["synthetic"] is False
    assert h["channel_types"] == ["exg", "exg"]
    assert h["channel_units"] == ["unknown", "unknown"]
    assert h["source_rows"] == [1, 2]
    assert all(set(types) == {"eeg", "ecg", "emg"} for types in h["channel_type_candidates"])
    assert h["clock"] == "brainflow_unix_seconds"
    assert h["timing"]["timestamp_origin"] == "device_or_host_board_dependent"
    assert "accel_channels" in h["excluded_auxiliary_fields"]
    assert chunk["samples"] == [[11, -4], [12, -5]]
    assert chunk["events"] == [{"time": 1700000000.01, "label": "7.0"}]
    assert state.released and not state.started


def test_brainflow_explicit_sensor_mapping_is_not_a_numeric_rescale(monkeypatch):
    fake_brainflow(monkeypatch)
    args = bridge.arguments(["--brainflow", "--board-id", "0", "--units", "mV",
                             "--channel-types", "ECG,EMG"])
    h, chunk = capture(lambda ws: bridge.from_brainflow(ws, args), messages=2)
    assert h["channel_types"] == ["ecg", "emg"]
    assert h["channel_units"] == ["mV", "mV"]
    assert h["unit_source"] == "user mapping"
    assert chunk["samples"] == [[11, -4], [12, -5]]


def test_auxiliary_only_brainflow_preset_requires_its_own_sensor_adapter(monkeypatch):
    state = fake_brainflow(monkeypatch, desc={"ppg_channels": [1], "sampling_rate": 64})
    ws = CaptureSocket()
    with pytest.raises(ValueError, match="Auxiliary sensor presets"):
        asyncio.run(bridge.from_brainflow(ws, bridge.arguments(["--brainflow", "--board-id", "0"])))
    assert not state.prepared
    assert ws.messages == []


def test_websocket_loopback_origin_gate_and_acquisition_error_do_not_emit_fake_data(monkeypatch):
    """Exercise the real WebSocket handshake and error frame over loopback only."""
    websockets = bridge.websockets
    original_serve = websockets.serve

    async def fail_source(ws, args):
        raise ValueError("fixture source unavailable")

    monkeypatch.setattr(bridge, "from_lsl", fail_source)

    async def run():
        ready = asyncio.Event()
        servers = []

        @asynccontextmanager
        async def ephemeral_serve(handler, host, port, **kwargs):
            assert host == "127.0.0.1", "Acquisition must remain local by default"
            async with original_serve(handler, host, 0, **kwargs) as server:
                servers.append(server)
                ready.set()
                yield server

        monkeypatch.setattr(websockets, "serve", ephemeral_serve)
        task = asyncio.create_task(bridge.main(["--lsl"]))
        try:
            await asyncio.wait_for(ready.wait(), timeout=2)
            port = servers[0].sockets[0].getsockname()[1]
            uri = f"ws://127.0.0.1:{port}"
            with pytest.raises(websockets.exceptions.InvalidHandshake):
                async with websockets.connect(uri, origin="https://unrelated.example"):
                    pytest.fail("An unapproved remote page received acquisition access")
            async with websockets.connect(uri, origin="http://localhost:8766") as client:
                error = json.loads(await asyncio.wait_for(client.recv(), timeout=2))
                assert error == {"type": "error", "message": "fixture source unavailable"}
                with pytest.raises(websockets.ConnectionClosedError) as closed:
                    await client.recv()
                assert closed.value.rcvd.code == 1011
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    asyncio.run(run())
