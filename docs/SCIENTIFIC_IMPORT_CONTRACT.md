# Scientific import contract

Contract revision: **0.1** · Requirements reviewed **2026-12-16**.

## What “correctly interpret” means

For a supported file variant, the application must recover the recorded quantities, their units, axes, timing and relevant spatial/experimental metadata—or explicitly say which parts remain unknown. It must not turn a successful file read into an unsupported scientific conclusion.

This document is a requirements contract and reference receipt profile. It is **not evidence that every requirement or format has already been implemented**. Consult the running capability registry, installed reader versions and reproducible tests for implementation status. The [coverage plan](FORMAT_COVERAGE.md) distinguishes formats, scientific objects and live transports.

## Invariants

1. **Preserve source meaning.** No automatic whitening, re-referencing, normalization, resampling, sign removal, missing-value replacement or undocumented channel exclusion.
2. **Separate decoding from analysis.** Digital-to-physical calibration and declared unit conversion are decoding operations and must be recorded. Filtering, artifact correction, resampling, referencing and statistical inference are separate operations with their own parameters and provenance.
3. **Unknown remains unknown.** Missing sample rate is not 250 Hz; missing voltage units are not microvolts; an unlabeled numeric matrix is not EEG; absent coordinates are not measured 10–20 locations.
4. **Reject or request metadata before guessing.** A file may be accepted for inspection while an analysis remains unavailable. An unsupported variant is an actionable result, not permission to reuse an approximately similar parser.
5. **Do not hide data loss.** Every bounded preview, selected stream, omitted annotation, excluded channel, resampling step and unsupported field must be visible in the receipt. Display limits must not masquerade as source recording duration.
6. **Keep original data immutable.** Working derivatives and plots point back to source identity and the ordered processing history. Scientific results must never depend only on an unlabeled screenshot.
7. **Scope validation precisely.** A passing example does not validate all files of a suffix, all variants of a manufacturer's export, every analysis method, or clinical use.

These are application design requirements informed by the primary sources below; the standards do not certify this application.

## Import lifecycle

1. **Discover:** identify the candidate encoding, format variant, object types, streams, companion files and size. Preserve bundle paths. A ZIP or HDF5 file is first a container.
2. **Select:** resolve ambiguous objects or streams with explicit user selection. Do not choose the first dataset or stream when several scientifically different choices exist.
3. **Decode:** use a named reader, its installed version and its declared variant support. Validate header structure, payload size, calibration and companion-file consistency.
4. **Validate semantics:** examine axes, units, timestamps, sampling regularity, channel identities/types, events, coordinates and processing level. Record missing fields and conflicts.
5. **Assess capabilities:** determine which views and operations are valid. Return reasons for disabled operations.
6. **Render a disclosed window:** use lazy/chunked reads where possible. Preserve original time/sample identity and return full-source versus preview dimensions separately.
7. **Export with provenance:** include relevant units, axes, geometry, event origins, selection and processing parameters along with the derivative.

## Minimum semantic requirements

| Object | Required for meaningful interpretation | Behavior if unavailable |
| --- | --- | --- |
| Uniform numeric time series | Explicit axis layout, sample count, positive rate or verified timestamp spacing, channel identities, per-channel measurement types and units | Request mapping; sample-index inspection may be allowed, but no Hz axis or latency claims without a valid timebase. |
| Irregular time series | Actual timestamps with units and origin, channel/value meaning, missingness/gap policy | Preserve timestamps; disable ordinary FFT/ERP routines that assume a uniform grid until an explicit documented method is selected. |
| Mixed-rate recording | Native rate/timebase per stream or channel group | Keep separate groups, or explicitly request and log resampling; do not silently discard slower channels. |
| Epochs or averaged responses | Trial/channel/time axes, event/condition identity, pre/post-event timing, units, baseline and averaging history where known | Do not flatten trials into a continuous recording. Unknown preprocessing remains stated. |
| Events and annotations | Time or sample index with origin, duration, label/type, source stream/clock, condition identity | Do not claim event locking from unaligned arrival times or combine distinct conditions automatically. |
| EEG/iEEG/MEG | Calibrated units and channel type; reference as recorded/unknown; geometry and coordinate frame when spatial methods are requested | Raw-channel inspection may remain available; block spatial/source interpretation when required geometry is missing. |
| MRI and related images | Numeric datatype, scaling, dimension meaning, affine and coordinate convention, voxel spacing/units; TR/time units when time-series methods are requested | Use voxel-axis labels if anatomical orientation is unknown. Do not infer BOLD or temporal meaning from shape alone. |
| Surface/grayordinate data | Vertex/brain-model axes, hemisphere/structure, topology and coordinate space | Do not treat CIFTI/GIFTI as a conventional dense voxel image. |
| Optical measurements | Measurement type, wavelengths, source–detector mapping, time/units and geometry for spatial interpretation | Do not label intensity as HbO/HbR or apply an EEG voltage reference operation. |
| Spikes and extracellular data | Unit/electrode identity, point-event times, source segment, waveform units/rate if waveforms are present | A spike train is not a regularly sampled scalar voltage channel. |
| Generic arrays | Selected array/dataset, explicit dimension mapping, timebase, modality or per-channel types, units and processing-level declaration | Return `metadata_required`; discovery of an array alone is not semantic decoding. |
| Live stream | Schema/version, source identity, channel metadata, acquisition timestamps/clock domain, sequence/gap behavior, start/restart boundary | Buffer metadata until identified, or refuse ingestion; never borrow metadata from a previously displayed recording. |

## Reference receipt profile

The existing timeseries response shape uses `kind`, `data`, `warnings`, and a metadata receipt under `data.meta`. The profile below standardizes the meanings of those fields. Additional fields are **target extensions** unless the current adapter actually emits them. An absent target field means unknown/not reported; it does not mean the check passed.

### Core fields

| Field | Meaning |
| --- | --- |
| `kind` | Scientific representation, such as `timeseries`, `volume`, `selection`; other representations require their own schema. |
| `data.source` | Display-safe source name, not a claim of modality. |
| `data.type` / `channel_types` | Measurement family and per-channel types derived from metadata or explicitly supplied mapping. |
| `data.channels` | Ordered, unique identifiers. Generated `CH1` names must be marked generated and never imply sensor positions. |
| `data.channel_units` / `units` | Units of the returned numeric values. A global unit is only valid when channels share it. |
| `data.orientation` | Explicit array layout; the interchange time-series matrix is `channels_first`. |
| `data.fs` | Rate of the returned regular series; not proof of native or actual device rate unless established. |
| `data.timestamps` | Actual timestamp vector when provided; paired with an explicit origin/clock domain. |
| `data.events` | Events in the returned window's time convention; preserve source identity/absolute source timing in provenance. |
| `data.synthetic` | Whether the recording is generated demonstration data. This survives live transmission and exports. |
| `meta.source` / `source_sha256` | Source identity and byte digest when computed. Multi-file sources need a bundle manifest rather than one misleading hash. |
| `meta.reader` / `reader_version` | Actual decoder and installed version, not the application's preferred/default version. |
| `meta.window` | Source sample count, returned interval, request, preview limits and whether sample rate changed. Stop indices are exclusive. |
| `meta.time_origin` | Relationship between returned times, source samples and acquisition time. |
| `meta.regular_sampling` | Result of the regularity check, not merely presence of a nominal sampling rate. |
| `meta.reference` | Recorded or selected signal-reference information; `null` means unknown. |
| `meta.coordinates` / `coordinate_frame` | Supplied spatial metadata and frame; `null` means absent. Template positions must be identified as a template. |
| `meta.preprocessing_applied` | Ordered analysis operations applied by this import/derivative path. Empty does not establish that the source was never preprocessed. |
| `warnings` | Actionable, user-visible limitations. Warnings must also accompany saved exports/receipts. |

### Reference example: synthetic receipt, not a test result

The following is an illustrative JSON object. It is not evidence of loading an actual recording, and its source digest is deliberately unknown. It demonstrates that even a very small preview retains its full-source time/sample context.

```json
{
  "kind": "timeseries",
  "data": {
    "source": "contract-example",
    "type": "EEG",
    "fs": 250,
    "channels": ["Fz", "Cz"],
    "channel_types": ["eeg", "eeg"],
    "channel_units": ["uV", "uV"],
    "units": "uV",
    "orientation": "channels_first",
    "values": [[1, 2, 3, 4], [4, 3, 2, 1]],
    "events": [],
    "synthetic": true,
    "meta": {
      "source": "contract-example",
      "reader": "illustrative-schema-example",
      "reader_version": "0.1",
      "source_sha256": null,
      "format": "explicit-array",
      "semantic_mapping": "example metadata",
      "regular_sampling": true,
      "reference": null,
      "coordinates": null,
      "coordinate_frame": null,
      "time_origin": {
        "kind": "sample_index",
        "source_sample": 0,
        "source_seconds": 0
      },
      "window": {
        "sample_start": 0,
        "sample_stop": 4,
        "source_samples": 2500,
        "start_seconds": 0,
        "returned_seconds": 0.016,
        "requested_seconds": 0.016,
        "returned_samples": 4,
        "is_preview": true,
        "bounded_by_point_limit": false,
        "sample_rate_changed": false
      },
      "preprocessing_applied": []
    }
  },
  "warnings": [
    "Synthetic contract example; no source file was read.",
    "Only four of the example's 2500 samples are represented.",
    "Reference and electrode coordinates are unknown."
  ]
}
```

### Target receipt extensions

These fields define the information needed for stronger future interchange; their presence must be verified, not assumed:

- `receipt_schema_version`, `application_version`, creation time and deterministic content IDs.
- A per-file `source_manifest` containing relative path, byte size, SHA-256 and role: signal, header, event, coordinates, sidecar or calibration.
- `format_variant`, reader arguments, dependencies and any explicit metadata overrides.
- Per-channel `original_unit`, `returned_unit`, gain/offset and exact unit conversion; `native_sample_rate` versus returned sample rate.
- `processing_level`: raw acquisition, filtered, re-referenced, normalized, whitened, epoched, averaged, derived, or unknown; separate **source history** from operations applied by NeuroScope.
- `validation_checks`: check ID, scope, outcome (`pass`, `fail`, `not_checked`, `unknown`) and evidence. A reader warning cannot be converted to `pass` merely because a chart rendered.
- `capabilities`: available operations and disabled operations with reasons.
- `selected_objects`, `excluded_objects` and explicit reasons; full data must never be implied when only one NWB/XDF stream or one image volume was selected.
- For images: affine, qform/sform codes, voxel/physical units, orientation, intent, reorientation/resampling transform and scale provenance.
- For live data: source/device ID, clock domain, raw and corrected timestamps, clock correction method/uncertainty, nominal/effective rate, sequence/drop counts and reconnect boundaries.

## Error and selection contract

Failures should state what was detected, what cannot be interpreted, and how to resolve it. Expected categories include `metadata_required`, `dependency_missing`, `invalid_recording`, `invalid_selection`, `unsupported_variant`, `missing_companion`, and `resource_limit`. These category names are a target taxonomy; adapters must document the actual codes they implement.

Example:

```json
{
  "error": {
    "code": "metadata_required",
    "message": "This numeric array has no verified sampling rate or units. Supply a mapping before frequency analysis.",
    "fields": ["fs", "units", "layout", "modality"]
  }
}
```

For a container with multiple objects, return a discovery/selection response with stable IDs and descriptive metadata. Do not silently take the first object. A successful selection must be recorded in the final receipt.

## High-priority interpretation rules

### Units, calibration and channel identity

MNE commonly returns voltage data in volts and MEG data in teslas or teslas/metre, while its plots use convenient scaled labels. The adapter must convert or label these consistently, once. Mixed ECG/EEG/status channels retain independent types and units. A missing source unit must not be backfilled from the expected amplitude. [R1]

Digital-to-physical gain/offset must be finite and valid; zero-width calibration ranges should fail. Preserve known hardware filtering and saturation/validity flags. Explicit metadata conflicts require resolution with a logged override; they are not fixed silently.

### Timing, gaps and events

MNE's EDF reader can upsample mixed-rate channels to the highest loaded rate. Either keep native-rate groups or document and explicitly authorize the resampling; do not advertise such data as untouched acquisition samples. [R2]

EDF+D records may be separated in time. Preserve the annotation-defined record timing or reject that variant until supported. [R3]

For tables, do not skip malformed rows and then reconstruct a gapless timeline. Reject, preserve a missingness mask with actual timestamps, or use a documented explicit repair operation. FFT and event-locked analyses should not proceed on an unverified uniform timebase.

BIDS event onsets are relative to the first stored point. Removing dummy volumes or cropping data changes that relationship; the receipt must retain the offset. Different event conditions must remain distinguishable. [R4]

LSL sample clocks, wall-clock arrival and browser receipt time are different. Preserve acquisition timestamps and any synchronization correction. Event alignment across devices requires evidence of a shared clock or a measured mapping. [R5]

### Spatial and image semantics

Channel ordering cannot establish physical adjacency. Bipolar pairs must be explicitly supplied or derived from verified geometry with the rule recorded. A template montage is acceptable only when labeled as template geometry. Missing digitization must not silently become subject-specific coordinates. [R6]

NIfTI scaling and affine/orientation metadata must survive decoding. Signed image values must be preserved; statistical negative effects must not turn positive. Axis permutations/flips and interpolation are separate transformations and must be logged. Use voxel-index plane names until anatomical orientation is verified. [R7, R8]

Diffusion gradients have an image-coordinate relationship and must remain matched to their volumes. A 4-D array can encode diffusion directions, echoes or another axis; it is not automatically a BOLD time series. [R9]

### Generic containers and derived signals

Require an explicit matrix/object mapping for arbitrary MAT/HDF5/NPY data. Disable untrusted pickle/object-array loading. The user's THINGS-EEG-style arrays additionally need trial/image/channel/time semantics and a declaration of whether spatial whitening has occurred. Whitened or normalized values must not be labeled physical scalp voltage unless a documented, valid inverse transformation restores those quantities. [R10]

NWB series and electrode metadata should be interpreted through the domain schema, not arbitrary dataset selection. SNIRF type fields must distinguish optical measurement variants; a continuous-wave importer must reject other unsupported types clearly. [R11–R13]

## Analysis gating

| View/operation | Required checks |
| --- | --- |
| Calibrated waveform | Numeric values, ordered channel IDs, units, valid timebase or explicitly labeled sample-index mode. |
| PSD / spectrogram / band power | Uniform sampling, known Hz rate, compatible channel type, declared window/normalization and no hidden discontinuity. |
| ERP / event-locked mean | Verified event timing and condition selection, sample offsets, complete epochs, explicit baseline and rejection policy. |
| Scalp topography | Actual scalp-electrode channels, interpretable voltage/reference, coordinate frame and measured/template position provenance. |
| Source localization | Geometry and transforms plus a declared forward/inverse model; a scalp interpolation is not localization. |
| Correlation/connectivity | Compatible timebases/channels, known preprocessing/reference, method and estimator scope. Correlation is not evidence of direction or causality. |
| MRI slices / overlays | Correct scaling and geometry, orientation conventions, compatible spaces and recorded registration for overlays. |
| fMRI statistical interpretation | Identified BOLD/time axis and acquisition timing, appropriate preprocessing/design/statistical model—not only a loaded NIfTI. |
| Cross-modal overlay | Explicit synchronization or registration mapping, uncertainty and provenance. Shared visual placement alone is not alignment. |
| Evidence Loom | Eligible regular samples, known band definitions and units/normalization; preserve descriptive status. Persistence dots are not p-values, replication or confidence estimates. |

## Verification matrix

Tests should verify scientific meaning, not merely that a file picker and chart work. The following is a **required test plan**. Individual items are not considered passed until their fixtures/results are recorded.

| Case | What a passing test establishes |
| --- | --- |
| EDF/BDF physical calibration | Known digital min/max and positive/negative values recover the expected physical amplitudes; 24-bit sign extension is correct. |
| EDF mixed rates | Native channel rates are detected; unsupported mixing fails or explicit resampling is disclosed. No channels disappear silently. |
| EDF+D / annotation timing | Record gaps and fractional event onsets survive, or the unsupported variant is rejected before plotting. |
| BrainVision bundle | Exact companions, multiplexed/vectorized layout, channel resolution/units and one-based marker sample conversion are correct for the declared variant. |
| Epoched EEGLAB/FIF | Trials, conditions and time origins are preserved; epoch boundaries are not flattened into a false continuous stream. |
| Missing/ambiguous metadata | Unknown units, rate, axes or multiple candidate objects cause an actionable request/selection, not a guessed default. |
| Generic arrays | Channel-first versus sample-first is explicit; invalid shapes, object arrays and unsafe serialization fail; safe numeric arrays preserve values. |
| Missing values / corrupt rows | Gaps/invalid values are retained with policy or rejected, never silently converted to zero or removed from time. |
| Endianness / truncation | Supported byte orders decode identically; truncated payloads, impossible dimensions and invalid calibration fail. |
| NIfTI scaling and signed values | Slope/intercept are applied once; negative values remain negative; NIfTI-1/2 support is variant-specific. |
| NIfTI orientation | Known permutation/flip/oblique fixtures retain their affine and spatial labels; absent orientation cannot produce anatomical certainty. |
| CIFTI versus NIfTI volume | Grayordinate objects are recognized or explicitly rejected by a voxel-only path despite sharing a `.nii` suffix. |
| DICOM series | Known series selection, ordering, multiframe geometry and converted metadata match a documented converter/reference result. |
| SNIRF variants | Units, wavelength/source–detector indices and known geometry survive; unsupported FD/TD/DCS types do not masquerade as CW data. |
| NWB/HDF5 selection | Multiple series are listed; chosen series and electrode/time metadata are preserved; no implicit first-array import. |
| XDF / live clocks | Multi-stream rates, marker strings, timestamps, offsets, gaps and restarts survive; a nominal rate does not erase irregular timing. |
| Unit/type isolation | EEG voltage reference operations do not include ECG/status/fNIRS/MEG channels; unit conversions are explicit. |
| Bounds and large files | Full-source length and selected interval agree; memory limits are disclosed; no undocumented downsampling or clipping. |
| Export/reload | Values, channel order, units, timing, selected window and provenance survive the supported interchange round trip. |
| Browser/server parity | Shared supported fixtures yield equivalent numbers/metadata within specified tolerances across actual implemented paths. |

Reference-reader comparison should use an independent known fixture or golden values where possible. Generating and parsing a file with the same erroneous assumptions is not sufficient evidence. Record fixture provenance, license, checksums, decoder versions, tolerances and expected failures. Keep real participant identifiers and unrestricted laboratory recordings out of public test repositories.

## Primary references

- **R1 — MNE internal units:** https://mne.tools/stable/documentation/implementation.html
- **R2 — MNE EDF reader, including mixed-rate behavior:** https://mne.tools/stable/generated/mne.io.read_raw_edf.html
- **R3 — EDF+ timing/discontinuous specification:** https://edfplus.info/specs/edfplus.html
- **R4 — BIDS event timing:** https://bids-specification.readthedocs.io/en/stable/modality-agnostic-files/events.html
- **R5 — LSL synchronization:** https://labstreaminglayer.readthedocs.io/info/time_synchronization.html
- **R6 — MNE EEG import/geometry:** https://mne.tools/stable/auto_tutorials/io/20_reading_eeg_data.html
- **R7 — NiBabel NIfTI scaling/affines:** https://nipy.org/nibabel/nifti_images.html
- **R8 — NiBabel voxel orientation:** https://nipy.org/nibabel/image_orientation.html
- **R9 — BIDS MRI/diffusion metadata:** https://bids-specification.readthedocs.io/en/stable/modality-specific-files/magnetic-resonance-imaging-data.html
- **R10 — NumPy object-array loading:** https://numpy.org/doc/stable/reference/generated/numpy.load.html
- **R11 — PyNWB electrophysiology representation:** https://pynwb.readthedocs.io/en/stable/tutorials/domain/ecephys.html
- **R12 — SNIRF specification and measurement types:** https://fnirs.github.io/snirf/
- **R13 — MNE continuous-wave SNIRF reader:** https://mne.tools/stable/generated/mne.io.read_raw_snirf.html
- **R14 — dcm2niix conversion:** https://github.com/rordenlab/dcm2niix
- **R15 — NiBabel lazy image access:** https://nipy.org/nibabel/images_and_memory.html
- **R16 — MNE-LSL time series and timestamps:** https://mne.tools/mne-lsl/stable/generated/api/mne_lsl.stream.StreamLSL.html
