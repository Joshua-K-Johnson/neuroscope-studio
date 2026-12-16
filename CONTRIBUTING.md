# Contributing a reader

The project aims at broad interoperability, not a blanket “all files” claim. Preserve the original measurement meaning and fail explicitly when it cannot be established.

1. Add a typed adapter in `neuroscope/readers/`; register detection and capabilities separately from the scientific reader.
2. Identify content and companion files. An extension can be ambiguous. Never load pickle, execute scripts embedded in documents, follow external HDF5 links or leave the staged upload directory.
3. Retain calibrated values, per-channel units/types, native timing, events, sensor/image coordinate frames and processing provenance.
4. Request explicit selection for streams, runs, series and arrays. Never choose the first numeric dataset silently.
5. Do not resample, whiten, re-reference, filter, fill gaps or silently truncate during import. A bounded preview needs exact original/returned dimensions and start/stop provenance.
6. Add known-value and adverse-case tests. Verify scale, signs, endian handling, timestamps, event offsets, coordinate transforms and companion failures.
7. Report exactly which variants and acquisition systems were tested. A package import or successful parse alone is not scientific validation.
8. Keep rendering separate from interpretation. New object kinds must not fall back to the scalp EEG renderer.

See `docs/SCIENTIFIC_IMPORT_CONTRACT.md` and `docs/FORMAT_COVERAGE.md`.

No private or identifiable participant recordings in issues, tests or commits. Use generated fixtures or properly authorized public reference datasets. Licensing terms for this new repository remain an owner decision.
