# NeuroScope Studio

**A multimodal research workbench that makes signal interpretation explicit.**

NeuroScope combines a browser interface with an optional local scientific reader service. The browser preserves a recording's measurement context; the service uses established libraries for complex scientific formats. Original data are not whitened, filtered, resampled or re-referenced during import.

- **Source:** https://github.com/Joshua-K-Johnson/neuroscope-studio
- **Live interface:** https://joshua-k-johnson.github.io/neuroscope-studio/ — see [deployment instructions](DEPLOY.md).
- **Status:** research preview 0.2. Reader adapters and fixture tests are not a guarantee of every vendor variant or a validated clinical pipeline.

## Run locally with scientific readers

Python 3.11+ is recommended. In a clone of this repository:

```bash
python -m venv .venv
# macOS/Linux:
source .venv/bin/activate
# Windows PowerShell instead:
# .venv\Scripts\Activate.ps1
python -m pip install -e '.[scientific,live,test]'
python -m neuroscope serve --port 8766
```

Open **http://127.0.0.1:8766**. This serves both the interface and the reader API from your own computer. A GitHub Pages deployment only serves the browser client; it does not run Python or access an amplifier.

To try the visual interface without Python, open `index.html`. Demonstration data are visibly marked synthetic. Table/JSON imports work in the browser with sufficient metadata; complex formats use the local service. When the app asks for units, sample rate, matrix layout or modality, supply them from the acquisition documentation rather than guessing.

## What “support” means

An accepted extension is not proof of correct scientific interpretation. The [coverage inventory](docs/FORMAT_COVERAGE.md) distinguishes the target input families from implemented readers and hardware integrations. The [scientific import contract](docs/SCIENTIFIC_IMPORT_CONTRACT.md) defines what must be preserved and which analyses are allowed.

| Layer | Responsibility |
|---|---|
| Browser-native table reader | Quote-aware CSV/TSV and explicit JSON matrices, metadata requirements, rectangular numeric data and timestamp checks |
| Local scientific service | Content/variant detection, companion-file handling, stream/run selection, established readers, calibration, typed channels, coordinate information and provenance |
| Live acquisition bridge | Device or stream metadata, timestamps, source identity, sample sequence and explicit failures |
| Visualization | Enable only views that make sense for the imported object and metadata; label descriptive preview methods |

### Implemented reader families

The actual installed reader/dependency status is returned by **GET `/api/capabilities`**. Support varies by format variant and is intentionally narrower than some format specifications.

- **Electrophysiology:** MNE adapters for FIF, EDF/BDF, BrainVision, EEGLAB, and multiple EEG/MEG vendor families. Mixed-rate EDF/BDF channels require an explicit native-rate group. Discontinuous EDF+D is rejected until a timekeeping-aware path is available.
- **Optical recordings:** supported SNIRF and other configured MNE fNIRS readers. This does not imply every time-domain, frequency-domain or diffuse-correlation SNIRF variant.
- **MRI:** NiBabel readers for supported image formats, with intensity scaling, signed values, affine/orientation metadata, and disclosed volume selection. CIFTI, GIFTI and tractograms keep their own typed structures rather than masquerading as scalp EEG or ordinary volumes.
- **Containers:** explicit MAT/HDF5/NumPy array mapping; XDF stream selection and timestamps; NWB series selection. Numeric containers do not establish units or modality by themselves. Pickled NumPy objects are not loaded.
- **DICOM:** conservative series interpretation. Unsupported multiframe/vendor/dimensional variants are rejected; this is not a universal scanner converter.
- **BIDS:** EEG/iEEG/MEG folder import through MNE-BIDS, including supported sidecars. This is not full BIDS-validator coverage, and it does not imply complete MRI/fNIRS/diffusion BIDS ingestion.

Some adapters have fixture tests; others are implemented but need representative vendor recordings. Consult [validation status](docs/VALIDATION.md) before relying on a specific format.

### What is preserved

Every decoded signal includes per-channel types and units, native sampling/timing information, events, the selected data window, source identification, decoder/version, and warnings. Where available, sensor geometry, coordinate frames, bad-channel labels and acquisition filter/reference metadata are retained.

The service returns a bounded preview (normally 20 seconds for time series) without downsampling, with the original dimensions and exact returned window in the receipt. A preview is never represented as the complete file. Unknown or unsupported semantics lead to a metadata request, selection, or explicit error.

## Live sources

```bash
python bridge.py --demo
python bridge.py --list-lsl
python bridge.py --lsl --name MyExactStreamName
python bridge.py --brainflow --board-id -1
```

Connect to **ws://127.0.0.1:8765** from the app's live-source dialog. The last command uses BrainFlow's synthetic board, not physical hardware.

For a real BrainFlow board, pass the appropriate `--board-id` and connection arguments, and confirm physical units with `--units` when known. Shared EXG rows remain `exg` unless the actual hookup is mapped with `--channel-types`. Auxiliary sensor presets need their own unit-aware adapter; they are not automatically treated as EEG. LSL string/marker streams remain events. Clock correction is recorded separately from raw source timestamps.

See [live-input contract](docs/LIVE_INPUTS.md) for messages, clock limitations and device validation. HTTPS Pages to HTTP/WS localhost can be restricted by browser network policy; running the app and service together locally is the reliable path.

## Visualizations and processing

The interface includes stacked traces, event-related averages, spectra/spectrograms, spatial inspection, descriptive channel associations, MRI slices, processing comparison and the experimental **Evidence Loom**.

Evidence Loom combines time, frequency band and channel in a coordinated view. It is a proposed descriptive visualization, not a proven original invention, significance test, or measure of reproducibility. Its utility needs comparison with conventional views in an expert evaluation.

Processing controls preserve the original import and document the derivative. Preview filters are not a replacement for a validated MNE/EEGLAB analysis pipeline. Physical scalp mapping requires appropriate units and coordinate metadata. A channel name alone does not establish measured sensor location. Whitened/normalized research arrays must not be interpreted as scalp voltage.

## Exports

- PNG visualization
- SVG container (currently an embedded raster image, not fully editable vector traces)
- PDF via the browser's print/save dialog
- CSV signal derivative
- JSON recording/session and interpretation metadata

Current exports are research previews; they do not claim BIDS-derivative conformance or lossless round trips into every input format.

## Development and tests

```bash
python -m pytest tests -q
node --test tests/js*.test.cjs
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the adapter contract. New readers must include known-value fixtures, negative cases, semantic metadata checks and documented limitations before being labeled tested.

## Privacy and licensing

The default static interface does not upload your files to a public server. Scientific imports are sent only to the reader service explicitly selected in the interface; the recommended service runs on localhost. Public repository contents contain code, documentation and generated test data, not private recordings. Do not commit participant data.

This project currently has **no general open-source license grant**. The owner's licensing decision is pending. Dependencies retain their own licenses. Public source visibility makes review possible but is not a substitute for reuse permission.
