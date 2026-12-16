/* NeuroScope Studio: strict, dependency-free table IO and numerical helpers.
 * This module never guesses a recording's sample rate, units, or channel layout.
 * Complex scientific formats are interpreted by the optional local reader service.
 */
(function(root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NSIO = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function() {
  'use strict';
  class InputError extends Error {
    constructor(message, fields = []) { super(message); this.name = 'InputError'; this.fields = fields; }
  }
  const own = (obj, key) => Object.prototype.hasOwnProperty.call(obj, key);
  const sequence = x => Array.isArray(x) || ArrayBuffer.isView(x);
  function numeric(value, at) {
    if ((typeof value !== 'number' && typeof value !== 'string') || (typeof value === 'string' && !value.trim())) {
      throw new InputError(`Missing or non-numeric value at ${at}. No samples were replaced or discarded.`);
    }
    const out = Number(value);
    if (!Number.isFinite(out)) throw new InputError(`Non-finite value at ${at}. Handle missing samples explicitly before importing.`);
    return out;
  }
  function positive(value, field) {
    const n = numeric(value, field);
    if (!(n > 0)) throw new InputError(`${field} must be greater than zero.`, [field]);
    return n;
  }
  function declared(value, name) {
    if (value === undefined || value === null || String(value).trim() === '') {
      throw new InputError(`Declare ${name}; it cannot be inferred safely from these samples.`, [name]);
    }
    return String(value).trim();
  }
  function parseRecords(text, delimiter) {
    text = String(text).replace(/^\uFEFF/, '');
    const records = [];
    let row = [], cell = '', quoted = false, afterQuote = false, rowNumber = 1;
    const pushCell = () => { row.push(cell); cell = ''; afterQuote = false; };
    const pushRow = () => { pushCell(); records.push(row); row = []; rowNumber++; };
    for (let i = 0; i < text.length; i++) {
      const char = text[i];
      if (quoted) {
        if (char === '"') {
          if (text[i + 1] === '"') { cell += '"'; i++; }
          else { quoted = false; afterQuote = true; }
        } else cell += char;
      } else if (char === delimiter) pushCell();
      else if (char === '\n' || char === '\r') {
        if (char === '\r' && text[i + 1] === '\n') i++;
        pushRow();
      } else if (char === '"') {
        if (cell.length || afterQuote) throw new InputError(`Unexpected quote at row ${rowNumber}.`);
        quoted = true;
      } else {
        if (afterQuote) {
          if (/\s/.test(char)) continue;
          throw new InputError(`Characters after a quoted field at row ${rowNumber}.`);
        }
        cell += char;
      }
    }
    if (quoted) throw new InputError('Unclosed quoted field in table.');
    if (cell.length || row.length || afterQuote) pushRow();
    while (records.length && records[records.length - 1].every(x => x === '')) records.pop();
    if (!records.length) throw new InputError('The table is empty.');
    return records;
  }
  function delimiterFor(text, supplied) {
    if (supplied) return supplied === '\\t' ? '\t' : supplied;
    let quoted = false;
    const counts = { ',': 0, '\t': 0, ';': 0 };
    for (let i = 0; i < text.length; i++) {
      if (text[i] === '"') {
        if (quoted && text[i + 1] === '"') i++; else quoted = !quoted;
      } else if (!quoted && /[\r\n]/.test(text[i])) break;
      else if (!quoted && own(counts, text[i])) counts[text[i]]++;
    }
    return Object.keys(counts).sort((a, b) => counts[b] - counts[a])[0];
  }
  const timeScale = { s: 1, sec: 1, seconds: 1, ms: 1e-3, milliseconds: 1e-3, us: 1e-6, 'µs': 1e-6, ns: 1e-9 };
  function seconds(values, unit) {
    const scale = timeScale[String(unit).toLowerCase()];
    if (scale === undefined) throw new InputError('Declare time units as s, ms, us, or ns.', ['time_unit']);
    return Array.from(values, (v, i) => numeric(v, `timestamp ${i + 1}`) * scale);
  }
  function timing(timestamps, fs, strictRate = true) {
    if (fs !== undefined && fs !== null && fs !== '') fs = positive(fs, 'fs'); else fs = null;
    if (!timestamps) {
      if (fs === null) throw new InputError('A sampling rate is required when there is no timestamp column.', ['fs']);
      return { fs, timestamps: null, regular: true, jitter: null, origin: 0 };
    }
    const raw = Array.from(timestamps, (t, i) => numeric(t, `timestamp ${i + 1}`));
    if (raw.length < 2) throw new InputError('At least two timestamps are required.');
    const dt = raw.slice(1).map((v, i) => v - raw[i]);
    if (dt.some(x => x <= 0)) throw new InputError('Timestamps must be strictly increasing. Duplicate or reversed times were not discarded.');
    const sorted = dt.slice().sort((a, b) => a - b), median = sorted[Math.floor(sorted.length / 2)];
    const inferred = 1 / median;
    const jitter = dt.reduce((m, v) => Math.max(m, Math.abs(v / median - 1)), 0);
    if (strictRate && fs !== null && Math.abs(fs / inferred - 1) > 0.01) {
      throw new InputError(`Declared ${fs} Hz conflicts with timestamp spacing (${inferred.toPrecision(6)} Hz). Confirm time units and sample rate.`, ['fs', 'time_unit']);
    }
    return { fs: fs === null ? (jitter <= 0.001 ? inferred : null) : fs, timestamps: raw.map(t => t - raw[0]), regular: jitter <= 0.001, jitter, origin: raw[0], original: raw };
  }
  function listMetadata(value, fallback, count, name) {
    let arr = sequence(value) ? Array.from(value) : fallback !== undefined && fallback !== null && fallback !== '' ? Array(count).fill(fallback) : null;
    if (!arr || arr.length !== count || arr.some(x => x === null || String(x).trim() === '')) {
      throw new InputError(`Declare ${name} for every channel (${count} required).`, [name === 'channel_units' ? 'units' : name]);
    }
    return arr.map(String);
  }
  function validateTimeseries(input) {
    if (!input || typeof input !== 'object') throw new InputError('Expected a signal object.');
    if (input.orientation && input.orientation !== 'channels_first') throw new InputError('Signal schema requires channels_first values; declare array layout before import.', ['layout']);
    const values = input.values;
    if (!Array.isArray(values) || !values.length || !values.every(sequence)) throw new InputError('Expected a channel-first numeric matrix.');
    const channels = input.channels;
    if (!Array.isArray(channels) || channels.length !== values.length || channels.some(x => typeof x !== 'string' || !x.trim())) {
      throw new InputError('Channel labels must be supplied and match the numeric matrix.', ['channels']);
    }
    if (new Set(channels).size !== channels.length) throw new InputError('Duplicate channel names are ambiguous. Provide unique channel labels.');
    const n = values[0].length;
    if (n < 2) throw new InputError('At least two samples per channel are required.');
    if (values.some(a => a.length !== n)) throw new InputError('Channel lengths differ. No channel was truncated to hide a mismatch.');
    if (n * values.length > 6e6) throw new InputError('This browser view is limited to 6 million numeric samples. Request an explicit window through the local service.');
    const type = declared(input.type || input.modality, 'modality');
    const channel_units = listMetadata(input.channel_units, input.units, channels.length, 'channel_units');
    const channel_types = listMetadata(input.channel_types, type.toLowerCase() === 'mixed' ? undefined : type.toLowerCase(), channels.length, 'channel_types');
    const times = input.timestamps;
    if (times && times.length !== n) throw new InputError('Timestamp count must equal sample count.');
    const tm = timing(times, input.fs, input.meta?.regular_sampling !== false);
    const events = (input.events || []).map((e, i) => {
      if (!e || typeof e !== 'object' || !own(e, 'time')) throw new InputError(`Event ${i + 1} needs a time in seconds relative to the first sample.`);
      const time = numeric(e.time, `event ${i + 1} onset`), duration = e.duration === undefined ? 0 : numeric(e.duration, `event ${i + 1} duration`);
      if (duration < 0) throw new InputError(`Event ${i + 1} has a negative duration.`);
      return { ...e, time, duration, label: String(e.label ?? e.description ?? 'event') };
    });
    const meta = { ...(input.meta || input.metadata || {}) };
    const warnings = [...(input.warnings || []), ...(meta.warnings || [])].filter(x => typeof x === 'string');
    if (!tm.regular) warnings.push('Irregular sample times: waveform timestamps are preserved. Filtering, spectra and event averaging are disabled; no implicit resampling was performed.');
    meta.regular_sampling = meta.regular_sampling === false ? false : tm.regular;
    meta.time_origin = meta.time_origin ?? tm.origin;
    meta.timestamp_jitter_ratio = tm.jitter;
    meta.warnings = [...new Set(warnings)];
    return {
      ...input, type, channels: channels.slice(), channel_types, channel_units,
      values: values.map((arr, c) => Float64Array.from(arr, (v, i) => numeric(v, `channel ${channels[c]}, sample ${i + 1}`))),
      fs: input.fs === null && meta.regular_sampling === false ? null : tm.fs, units: new Set(channel_units).size === 1 ? channel_units[0] : 'per channel',
      orientation: 'channels_first', timestamps: tm.timestamps, events, meta,
      synthetic: input.synthetic === true
    };
  }
  function parseDelimited(text, options = {}, filename = 'recording.csv') {
    const rows = parseRecords(text, delimiterFor(text, options.delimiter));
    const first = rows[0], header = first.some(v => String(v).trim() === '' || !Number.isFinite(Number(v)));
    let labels;
    if (header) labels = first.map(v => v.trim());
    else {
      if (!Array.isArray(options.channels)) throw new InputError('A headerless table needs explicit column labels. Include a time-column name if present.', ['channels']);
      labels = options.channels.slice();
    }
    if (labels.some(x => !x) || new Set(labels).size !== labels.length) throw new InputError('Table headings must be non-empty and unique.');
    const dataRows = header ? rows.slice(1) : rows;
    if (dataRows.length < 2) throw new InputError('The table needs at least two data rows.');
    const timeNames = /^(time|timestamp|time_s|time_ms|time_us|time_ns|seconds|milliseconds|t)$/i;
    const timeColumns = labels.map((label, i) => timeNames.test(label) ? i : -1).filter(i => i >= 0);
    if (timeColumns.length > 1 && options.time_column === undefined) throw new InputError('More than one timestamp column found. Specify time_column in advanced metadata.', ['time_column']);
    let timeCol = options.time_column === undefined ? (timeColumns[0] ?? -1) : typeof options.time_column === 'number' ? options.time_column : labels.indexOf(options.time_column);
    if (options.time_column !== undefined && (timeCol < 0 || timeCol >= labels.length)) throw new InputError('time_column does not match any table column.');
    let indices = labels.map((_, i) => i).filter(i => i !== timeCol);
    if (options.signal_columns !== undefined) {
      const requested = options.signal_columns;
      if (!Array.isArray(requested) || !requested.length || new Set(requested).size !== requested.length || requested.some(name => !labels.includes(name) || labels.indexOf(name) === timeCol)) {
        throw new InputError('signal_columns must name unique numeric columns excluding the timestamp column.', ['signal_columns']);
      }
      indices = requested.map(name => labels.indexOf(name));
    }
    if (!indices.length) throw new InputError('No signal columns remain after the timestamp column.');
    const samples = indices.map(() => []), rawTimes = [];
    dataRows.forEach((row, r) => {
      if (row.length !== labels.length) throw new InputError(`Row ${r + (header ? 2 : 1)} has ${row.length} fields; expected ${labels.length}. No rows were skipped.`);
      indices.forEach((c, i) => samples[i].push(numeric(row[c], `row ${r + 2}, column ${labels[c]}`)));
      if (timeCol >= 0) rawTimes.push(numeric(row[timeCol], `row ${r + 2}, time`));
    });
    let times = null;
    if (timeCol >= 0) {
      const name = labels[timeCol].toLowerCase();
      const inferredUnit = name === 'seconds' || name === 'time_s' ? 's' : name === 'milliseconds' || name === 'time_ms' ? 'ms' : name === 'time_us' ? 'us' : name === 'time_ns' ? 'ns' : null;
      const unit = options.time_unit || inferredUnit;
      if (!unit) throw new InputError(`The '${labels[timeCol]}' column needs declared time units.`, ['time_unit']);
      if (inferredUnit && options.time_unit && options.time_unit !== inferredUnit) throw new InputError('Declared time units conflict with the timestamp-column label.', ['time_unit']);
      times = seconds(rawTimes, unit);
    }
    return validateTimeseries({
      source: filename, detail: 'Local table · metadata declared explicitly', type: options.modality,
      fs: options.fs, channels: indices.map(c => labels[c]), values: samples, units: options.units,
      channel_units: options.channel_units, channel_types: options.channel_types, timestamps: times,
      events: options.events || [], meta: { format: filename.endsWith('.tsv') ? 'TSV' : 'CSV', reader: 'NeuroScope strict table reader', reference: options.reference || 'unspecified',
        coordinates: options.coordinates || null, metadata_source: 'table header and user declarations', unit_policy: 'numeric values preserved in declared units', regular_sampling: true }
    });
  }
  function parseJSON(text, options = {}, filename = 'recording.json') {
    let input;
    try { input = JSON.parse(text); } catch { throw new InputError('Invalid JSON document.'); }
    if (!input || Array.isArray(input) || typeof input !== 'object') throw new InputError('Expected a JSON signal object, not an unnamed array.');
    if (input.kind === 'timeseries' && input.data) input = input.data;
    if (input.data && input.data.channels) input = { ...input.data, source: input.source || filename, type: input.modality || input.data.type, meta: { ...(input.data.meta || input.data.metadata), exported_processing: input.processing } };
    const matrix = input.values ?? input.samples;
    if (!Array.isArray(matrix) || !matrix.length || !matrix.every(sequence)) throw new InputError('JSON needs values or samples as a two-dimensional numeric array.');
    const layout = input.orientation || input.layout || options.layout || (own(input, 'samples') ? 'samples_first' : null);
    if (!['channels_first', 'samples_first'].includes(layout)) throw new InputError('Declare matrix layout as channels_first or samples_first.', ['layout']);
    const width = matrix[0].length;
    if (!width || matrix.some(row => row.length !== width)) throw new InputError('JSON matrix rows have different lengths.');
    const values = layout === 'channels_first' ? matrix : Array.from({ length: width }, (_, c) => matrix.map(row => row[c]));
    const channels = input.channels || input.channel_names || options.channels;
    const sourceFs = own(input, 'fs') ? input.fs : input.sfreq ?? input.sampling_rate;
    if (sourceFs !== undefined && options.fs !== undefined && Math.abs(Number(sourceFs) - Number(options.fs)) > 1e-8) {
      throw new InputError('Sampling-rate override conflicts with self-described JSON.', ['fs']);
    }
    let times = input.timestamps || input.time_s || null;
    if (times) times = seconds(times, input.time_s ? 's' : input.time_unit || options.time_unit || (String(input.schema || input.format || '').startsWith('neuroscope') ? 's' : undefined));
    return validateTimeseries({ ...input, source: input.source || filename, detail: 'Local JSON · validated signal schema', type: input.type || input.modality || options.modality,
      fs: sourceFs === undefined ? options.fs : sourceFs, orientation: 'channels_first', values, channels, units: input.units || options.units,
      channel_units: input.channel_units || options.channel_units, channel_types: input.channel_types || options.channel_types,
      timestamps: times, meta: { ...(input.meta || input.metadata), format: 'JSON', reader: 'NeuroScope strict JSON reader', source_orientation: layout, unit_policy: 'numeric values preserved in declared units' } });
  }
  function fft(re, im) {
    const n = re.length;
    if (n < 2 || (n & (n - 1))) throw new Error('FFT length must be a power of two.');
    for (let i = 1, j = 0; i < n; i++) {
      let bit = n >> 1;
      for (; j & bit; bit >>= 1) j ^= bit;
      j ^= bit;
      if (i < j) { [re[i], re[j]] = [re[j], re[i]]; [im[i], im[j]] = [im[j], im[i]]; }
    }
    for (let len = 2; len <= n; len <<= 1) {
      const angle = -2 * Math.PI / len, wr = Math.cos(angle), wi = Math.sin(angle);
      for (let i = 0; i < n; i += len) {
        let ur = 1, ui = 0;
        for (let k = 0; k < len / 2; k++) {
          const a = i + k, b = a + len / 2, vr = re[b] * ur - im[b] * ui, vi = re[b] * ui + im[b] * ur;
          re[b] = re[a] - vr; im[b] = im[a] - vi; re[a] += vr; im[a] += vi;
          const next = ur * wr - ui * wi; ui = ur * wi + ui * wr; ur = next;
        }
      }
    }
  }
  function welch(samples, fs, requested = 256, hop = null) {
    fs = positive(fs, 'fs');
    if (samples.length < 8) throw new InputError('At least 8 samples are needed for a spectrum.');
    const n = 2 ** Math.floor(Math.log2(Math.min(requested, samples.length)));
    hop = Math.min(n, Math.max(1, hop === null ? n / 2 : Math.floor(hop)));
    const power = new Float64Array(n / 2 + 1), window = Float64Array.from({ length: n }, (_, i) => 0.5 - 0.5 * Math.cos(2 * Math.PI * i / (n - 1)));
    const energy = window.reduce((s, v) => s + v * v, 0);
    let segments = 0;
    for (let start = 0; start + n <= samples.length; start += hop) {
      const re = new Float64Array(n), im = new Float64Array(n);
      let mean = 0;
      for (let i = 0; i < n; i++) mean += numeric(samples[start + i], `spectral sample ${start + i}`);
      mean /= n;
      for (let i = 0; i < n; i++) re[i] = (samples[start + i] - mean) * window[i];
      fft(re, im);
      for (let k = 0; k < power.length; k++) {
        const oneSided = k === 0 || k === n / 2 ? 1 : 2;
        power[k] += oneSided * (re[k] * re[k] + im[k] * im[k]) / (fs * energy);
      }
      segments++;
    }
    for (let k = 0; k < power.length; k++) power[k] /= segments;
    return { power, frequencies: Float64Array.from(power, (_, k) => k * fs / n), nfft: n, segments, resolution: fs / n };
  }
  function pearson(a, b) {
    if (a.length !== b.length || a.length < 2) return null;
    let ma = 0, mb = 0;
    for (let i = 0; i < a.length; i++) { ma += a[i]; mb += b[i]; }
    ma /= a.length; mb /= b.length;
    let va = 0, vb = 0, ab = 0;
    for (let i = 0; i < a.length; i++) { const da = a[i] - ma, db = b[i] - mb; va += da * da; vb += db * db; ab += da * db; }
    return va === 0 || vb === 0 ? null : Math.min(1, Math.max(-1, ab / Math.sqrt(va * vb)));
  }
  function parseLiveHeader(message, prior = {}) {
    const next = { ...prior };
    for (const key of ['fs', 'channels', 'units', 'channel_units', 'channel_types', 'modality', 'timestamp_unit', 'synthetic', 'time_source', 'reference', 'source', 'clock', 'timing', 'schema', 'orientation', 'source_id', 'board_id', 'preset', 'source_rows', 'channel_type_candidates', 'unit_source', 'excluded_auxiliary_fields', 'irregular', 'marker_stream']) if (own(message, key)) next[key] = message[key];
    if (next.schema && next.schema !== 'neuroscope.stream/1') throw new InputError('Unsupported live schema; use neuroscope.stream/1.');
    if (next.orientation && next.orientation !== 'samples_first') throw new InputError('Live bridge rows must be samples_first.');
    return next;
  }
  function liveFrame(message, header) {
    const rows = own(message, 'samples') ? message.samples : own(message, 'sample') ? [message.sample] : null;
    if (!rows) return null;
    if (!Array.isArray(rows) || !rows.length || !rows.every(sequence)) throw new InputError('Live data requires sample rows.');
    if (!Array.isArray(header.channels) || !header.channels.length) throw new InputError('Live header must declare channel labels before samples.');
    const count = header.channels.length;
    if (rows.some(row => row.length !== count)) throw new InputError('Live sample width changed. Start a new stream instead of changing existing channel identities.');
    const fs = header.fs === null ? null : positive(header.fs, 'fs');
    const units = listMetadata(header.channel_units, header.units, count, 'channel_units');
    const modality = declared(header.modality, 'modality');
    const types = listMetadata(header.channel_types, modality.toLowerCase(), count, 'channel_types');
    const samples = rows.map((row, i) => Array.from(row, (v, c) => numeric(v, `live row ${i + 1}, channel ${header.channels[c]}`)));
    let timestamps = null;
    if (own(message, 'timestamps')) {
      if (!sequence(message.timestamps) || message.timestamps.length !== rows.length) throw new InputError('Live timestamp count differs from sample count.');
      timestamps = seconds(message.timestamps, header.timestamp_unit || 's');
      for (let i = 1; i < timestamps.length; i++) if (timestamps[i] <= timestamps[i - 1]) throw new InputError('Live timestamps are not strictly increasing.');
    }
    return { samples, fs, channels: header.channels.slice(), channel_units: units, channel_types: types, modality, timestamps, synthetic: header.synthetic === true };
  }
  return { InputError, numeric, parseRecords, parseDelimited, parseJSON, validateTimeseries, timing, fft, welch, pearson, parseLiveHeader, liveFrame };
});
