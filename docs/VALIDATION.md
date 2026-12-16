# Validation record — NeuroScope Studio 0.2

Development verification: **16 December 2026**. These results establish behavior for the listed fixtures and software paths. They do not establish universal file compatibility, physical-device performance, diagnostic validity or scientific validity of a downstream analysis.

## Reproduce

From a repository checkout with Python 3.12 and the scientific/live/test extras installed:

```bash
python -m pytest tests -q
node --test tests/js-*.test.cjs
```

The final local run passed **69 Python tests** and **27 JavaScript tests**. The Python suite consists of 37 scientific-reader/API tests, 3 BIDS tests and 29 live-bridge tests. The JavaScript suite covers strict import contracts, numerical functions and application runtime paths using a lightweight DOM harness. Browser visual checks are separate.

Python output included two third-party deprecation warnings and the expected MNE warning produced while generating an acquisition-gap fixture. The gap test verifies that the imported signal is not misrepresented as an uninterrupted uniform recording.

## Evidence by input family

| Family | What was tested | Important limit |
|---|---|---|
| CSV / JSON | Known samples, required units/rates/axes, timestamp units, irregular timing and malformed input rejection | Explicit metadata remains necessary; a numerical column name does not prove modality or units |
| EDF / BDF | Physical calibration, signed 24-bit values, native-rate selection, rejection of discontinuity/truncation | Continuous supported variants only; EDF+D/BDF+D are blocked |
| BrainVision | Header/binary/marker bundle, calibrated values, event timing, escaping companion rejection | Generated fixtures; acquisition-system exports still need regression examples |
| FIF | Mixed SI units, nonzero first sample, gaps, split-file reference checks, epochs and evoked condition selection | Objects retain their original type; this does not validate every vendor conversion into FIF |
| EEGLAB companion handling | Malicious external `.fdt` reference rejected before waveform decoding | Full representative continuous and epoched EEGLAB acquisition files remain a validation gap |
| SNIRF | Generated continuous-wave data, metadata and values | Advanced optical modes, multiple blocks and irregular timing are rejected |
| NIfTI-1 / NIfTI-2 | Signed intensity scaling, affine-aware orientation, unknown geometry and fourth-axis semantics | 3D/4D scalar volume preview; a fourth dimension is not automatically fMRI time |
| CIFTI / GIFTI | Typed axes, brain-model/series semantics, intents and coordinates | Current interface retains a typed report/export, not a complete specialized surface viewer |
| MAT / HDF5 / NumPy | Explicit numeric mapping, dataset selection, missing metadata, pickle/external-link rejection | Structured/cell/object research dictionaries need a domain-specific adapter |
| NWB | Electrical conversion/offset, true timestamp reference, spike times, text-series rejection | Selected schema objects and bounded previews; not every NWB extension |
| DICOM | Generated classic single-frame MR series, physical slice order, signed scaling, LPS-to-RAS geometry, inconsistent/repeated geometry rejection | Enhanced, mosaic, multi-timepoint and scanner-specific fMRI/diffusion variants need a validated converter |
| BIDS | Generated MEG/FIF dataset with events and SI units; descriptor and derivative rejection | EEG/iEEG/MEG reader integration; full BIDS validation and other BIDS modalities are separate |
| XDF | Stream selection, clock/timestamp semantics and irregularity through a mocked upstream decoder | No real acquisition XDF file was used in this session |
| Live WebSocket | Actual loopback handshake, origin rejection, error closure without substituted data | Protocol tests, not amplifier/scanner validation |
| BrainFlow | Native synthetic-board acquisition and cleanup; board/type/unit mapping fixtures | No physical board, firmware or electrode setup was tested |
| LSL | API fixtures for source selection, raw/corrected timestamps, irregular streams and Unicode marker fields | No LAN multicast discovery or physical LSL source was tested |

Other configured MNE/NiBabel vendor adapters remain **implemented but awaiting representative fixtures**. GDF, NSx and EyeLink are explicitly blocked pending native-rate/gap/unit audits. MEF, additional spike-vendor formats, advanced optical modes and scanner-specific live acquisition remain declared coverage gaps. See [FORMAT_COVERAGE.md](FORMAT_COVERAGE.md) and the runtime `/api/capabilities` response.

## Numerical and application invariants

The JavaScript suite verifies known sinusoidal power under the implemented Welch PSD, correct DC/Nyquist treatment, exact Pearson correlation, finite-value/shape validation, preservation of per-channel units, source-preserving reference operations, and rejection of incompatible mixed-channel referencing.

Application tests cover all implemented synthetic signal views, typed API models, derivative export provenance, source-index live sequencing, overlaps/gaps, source-clock metadata freezing, irregular streams, marker fields and inline events. The DOM harness does not replace a real browser file chooser, browser printing or a device acquisition test.

## Browser verification

The published GitHub Pages interface was opened in connected Chrome and an independent cloud browser. The overview, spectral, ERP, spatial, correlation, processing and Evidence Loom views rendered and navigated successfully with synthetic data. Startup produced no captured browser errors, and screenshots were visually inspected. MRI's empty state correctly requested an interpreted volume instead of inventing an image.

A complete real-browser file-upload test, narrow-screen test and print/download test were not completed: the connected browser file-access setting blocked file upload, its connection later stalled, and a cloud file-chooser attempt lost its tab. The cloud browser could not reach the local Python service. Parser/API tests and application DOM-harness tests therefore remain distinct from end-to-end browser, hardware and device validation.

## Verified environment

| Dependency | Version used |
|---|---|
| Python | 3.12.16 |
| NumPy | 2.3.5 |
| MNE | 1.13.2 |
| MNE-BIDS | 0.21.0 |
| NiBabel | 5.5.0 |
| SciPy | 1.17.0 |
| h5py | 3.16.0 |
| pyxdf | 1.18.0 |
| PyNWB | 4.2.0 |
| pydicom | 3.0.2 |
| pylsl | 1.20.1 |
| BrainFlow | 5.24.0 |
| FastAPI | 0.141.1 |
| pytest | 9.2.0 |

The import receipt records the reader/version actually installed. The package ranges allow compatible releases; the table above identifies the versions exercised here.

## Next evidence needed

Before declaring a specific lab workflow dependable, add a de-identified representative recording and compare calibrated values, event timings, channel types, coordinates, units and segment boundaries against the acquisition software or an independently trusted reader. Test physical live sources with their actual clock and dropout behavior. Validate any intended analysis separately from file decoding.
