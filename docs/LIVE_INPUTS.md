# Live inputs: current adapters and protocol

NeuroScope's live path is a local acquisition bridge plus a browser preview. The
bridge has explicit synthetic, LSL, and BrainFlow modes. A connection failure
produces an error and disconnects; it never substitutes generated signals for a
requested physical source. Keep the acquisition software's recording or an XDF
recording as the original record. The browser keeps a bounded rolling preview,
not a complete recording or a guaranteed real-time control loop.

## Run locally

From the cloned repository, install the live extras and start the local interface:

```sh
python -m pip install -e '.[live]'
python -m neuroscope serve
```

Open `http://127.0.0.1:8766`. In a second terminal, choose **one** acquisition mode:

```sh
# Deterministic, explicitly labeled synthetic EEG demonstration.
python bridge.py --demo --fs 250

# Discover LSL streams; prints JSON and exits without starting the bridge server.
python bridge.py --list-lsl

# Select a stream by its exact name and/or source_id from discovery.
python bridge.py --lsl --source-id 'the-source-id-from-discovery'

# BrainFlow's synthetic board; no physical device is accessed.
python bridge.py --brainflow --board-id -1
```

Choose **Live source** in the interface and connect to
`ws://127.0.0.1:8765`. `--port` changes the bridge port; update the address in the
interface too. The `--fs` option applies only to `--demo`: physical sources retain
their declared nominal sampling rate.

LSL requires a working native liblsl runtime and an already running outlet. The
bridge filters discovered streams by the supplied `--name` and `--source-id`;
zero or multiple matches are errors. It does not choose the first amplifier it
finds. BrainFlow hardware additionally needs its board-specific drivers, device
permissions, configuration, and connection parameters. Installing a Python
package does not establish device compatibility.

### BrainFlow hardware interpretation

Use `--brainflow --board-id <id>` with the parameters required by the device.
The implemented connection options are `--serial-port`, `--ip-address`,
`--ip-port`, and `--mac-address`; `--preset` selects the BrainFlow preset. This is
a subset of BrainFlow's device configuration API, not a complete wrapper for
every board.

The bridge selects unique rows advertised as EEG, ECG, EMG, or EOG. If BrainFlow
advertises the same row for several sensor types, the bridge calls it `exg` and
retains `channel_type_candidates`. The physical hookup determines its actual
meaning. Supply `--channel-types` as a comma-separated type for **every selected
row**, in the emitted `source_rows` order, when that mapping is known.

Physical-board units start as `unknown`. Supply `--units` only after confirming
the units returned by the device's BrainFlow adapter. This flag labels the
existing numbers; it does **not** apply gain, calibration, or rescaling.
BrainFlow documents EXG output in microvolts where possible, which is not a
universal calibration guarantee. The synthetic board explicitly uses `µV` and
EEG types. Auxiliary fields such as PPG, accelerometry, temperature, and EDA are
listed as excluded when present; an auxiliary-only preset is rejected until it
has a sensor-specific adapter. [BrainFlow data format](https://brainflow.readthedocs.io/en/stable/DataFormatDesc.html)

### Local connection boundary

The included server binds to `127.0.0.1`. By default it accepts browser origins
`http://localhost:8766`, `http://127.0.0.1:8766`, and
`https://joshua-k-johnson.github.io`, plus clients without an Origin header.
`--allow-origin` adds an explicit origin and may be repeated. Opaque `null`
origins, including ordinary `file://` pages, are not enabled by default.

The workbench accepts only loopback WebSocket addresses. A public HTTPS page's
ability to connect to a local service also depends on browser mixed-content and
local-network permissions. Serving the workbench at the local address above is
the reproducible development path. GitHub Pages hosts the interface; it does
not run the Python bridge or connect directly to amplifiers.

## Wire contract: `neuroscope.stream/1`

Messages are UTF-8 JSON WebSocket messages. All numeric values must be finite.
The bridge sends a header before samples; channel identity, sample orientation,
units, types, and nominal rate are not changed within a connection. A new
interpretation requires a new connection.

Example header for two differently scaled channels:

```json
{
  "type": "header",
  "schema": "neuroscope.stream/1",
  "channels": ["Cz", "EOG1"],
  "fs": 250,
  "channel_units": ["V", "mV"],
  "channel_types": ["eeg", "eog"],
  "units": "mixed",
  "modality": "mixed",
  "orientation": "samples_first",
  "source": "Example LSL stream",
  "source_id": "example-source",
  "clock": "lsl_receiver_local_clock_seconds",
  "reference": "unknown",
  "synthetic": false
}
```

Example numeric chunk:

```json
{
  "type": "samples",
  "samples": [[0.00001, -0.02], [0.00002, -0.03]],
  "timestamps": [1000.0, 1000.004],
  "source_timestamps": [999.625, 999.629],
  "time_correction_seconds": 0.375,
  "sequence": 0
}
```

Each sample row has one value per header channel. Each row has a corresponding
timestamp in seconds. `sequence` is the zero-based source-row offset of the
**first row in the chunk**, not a chunk number. The next chunk in this example
starts at `sequence: 2`. Gaps are not represented by fabricated zero values.
Sequence counts rows delivered by this adapter; they are not hardware packet
counters and cannot independently detect losses upstream of the bridge.

LSL string streams, and streams typed `marker`, `markers`, or `events`, emit
`type: "markers"` with `events: [{"time": ..., "label": ...}]`. The original
field arrays are retained in `marker_samples`; multi-field rows are joined with
` | ` only for the display label. Marker sequence offsets
advance by the number of marker rows. An irregular source has `fs: null` and
`irregular: true`; no nominal sampling rate is invented. BrainFlow sends nonzero
marker-channel entries as inline `events` on numeric chunks.

On acquisition failure the server emits
`{"type":"error","message":"..."}` and closes with WebSocket code `1011`.
A missing dependency, missing source, invalid sample shape, or nonfinite value
does not select a demonstration mode. Closing a connection closes the LSL inlet
or stops and releases the BrainFlow session.

## Clock meanings

| Source | Header `clock` | Interpretation |
| --- | --- | --- |
| `--demo` | `source_monotonic_seconds` | Simulated sample spacing on the bridge process's monotonic clock. Not Unix time. |
| LSL | `lsl_receiver_local_clock_seconds` | `timestamps = source_timestamps + time_correction_seconds`; the receiver's LSL clock domain. Not Unix time. |
| BrainFlow | `brainflow_unix_seconds` | BrainFlow's Unix seconds. Timestamp generation can be on the device or receiving host, depending on the board. |
| Mapped Web Serial | `Device-provided seconds` | Meaning is declared by the device/user; the browser does not establish synchronization. |

The LSL inlet disables automatic timestamp postprocessing, preserves source
timestamps in each message, and applies a separately reported clock offset. It
refreshes that offset approximately every five seconds and does not dejitter or
resample. A clock-offset estimate is not a validation of stimulus latency,
amplifier delays, or cross-device synchronization. The bridge currently connects
one LSL stream per browser connection. [LSL time synchronization](https://labstreaminglayer.readthedocs.io/info/time_synchronization.html)

BrainFlow's timestamp origin is explicitly marked
`device_or_host_board_dependent`; per-board clock accuracy and device latency
require separate verification. [BrainFlow timestamp definition](https://brainflow.readthedocs.io/en/stable/DataFormatDesc.html)

## Browser behavior and remaining integrations

The numeric preview checks channel widths, finite numbers, increasing sample
times, source-row sequences, and unchanged metadata. Its rolling window targets
the latest 20 seconds by timestamp, capped at the smaller of 300,000 rows or one
million channel values. It retains at least two rows for plotting, so a very
sparse stream can span more than 20 seconds. It reports timing gaps and disables
uniform-rate analyses for irregular buffers. Incoming data reset the display
pipeline to the original reference with filters, detrending, and notch disabled.

The retained numeric rows keep aligned raw source timestamps and per-row clock
corrections when the bridge supplies them; otherwise their absence is explicit.
Inline events use the same clock as their numeric chunk and are retained within
the current window. A marker-only connection keeps the latest 5,000 events in a
typed report, including original marker fields, source/corrected timestamps,
clock offsets, and a disclosed time origin. These events are not automatically
joined to a different signal recording. Source IDs, board/preset metadata,
candidate channel types, and unit provenance remain in the retained stream
header.

| Input path | Current scope | Remaining limitation |
| --- | --- | --- |
| LSL numeric stream | Bridge preserves per-channel declarations and source/corrected timestamps. | Physical outlets and cross-device timing need device testing; unknown units remain unknown. |
| Irregular LSL numeric stream | `fs: null` and actual timestamps are retained; browser displays timestamped traces. | Filtering, spectra, event averaging, and other uniform-rate analyses stay disabled. |
| LSL marker stream | Bridge and browser retain fields, clock information, and a bounded marker report. | Automatic alignment to a separate physiological stream is not implemented. |
| BrainFlow EXG preset | Selected EEG/ECG/EMG/EOG candidate rows and same-clock inline markers are retained. | Hardware configuration and unit/type mapping remain device-specific; auxiliary sensors need their own adapters. |
| Web Serial | User-approved device; newline-separated `timestamp_seconds,value1,value2,...` with declared rate, labels, units, modality, baud rate. | This is a mapped CSV protocol, not automatic decoding of arbitrary USB/serial amplifier packets. |
| Vendor TCP/UDP/Bluetooth/USB SDK | Can be adapted to the documented local WebSocket protocol. | No universal vendor packet or Bluetooth characteristic decoder is included. |
| FieldTrip/real-time MEG buffers | Integration target. | No included buffer acquisition adapter. |
| Real-time MRI/fMRI/DICOM scanner output | Integration target. | No scanner connection, acquisition-completion detection, volume timing, or real-time reconstruction pipeline. |
| Simultaneous multimodal sources | Explicit clocks exist at the transport boundary. | No automatic multi-stream joining, synchronized recording, drift model, or latency guarantee. |

The UI is not a lossless recorder. Exports of a rolling preview do not replace a
complete vendor/XDF recording or its timing/calibration metadata.

## Validation evidence

`tests/test_live_bridge.py` exercises JSON finiteness, metadata consistency,
CLI validation, synthetic sample spacing, source-row sequences, fake LSL
metadata/clock correction/exact selection/string markers, BrainFlow ambiguity
and user mapping, actual BrainFlow synthetic-board acquisition and cleanup, and
a real loopback WebSocket origin/error handshake. These checks require no
physical sensor. LSL tests use API fixtures; they do not verify multicast
discovery, an actual outlet, or a physical amplifier. Web Serial and scanner
hardware have not been tested. See the project validation record for the tested
environment and latest suite results.

Implementation references: [bridge.py](../bridge.py),
[browser live parser](../io.js), [workbench live behavior](../app.js), and
[bridge contract tests](../tests/test_live_bridge.py).
