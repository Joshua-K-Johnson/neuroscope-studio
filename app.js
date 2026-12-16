/* NeuroScope Studio research-preview client. No remote data upload. */
'use strict';
const $ = id=>document.getElementById(id);
const color={bg:'#0b1828',grid:'#25374c',muted:'#7990aa',text:'#dceaf4',mint:'#77e5d2',purple:'#aa96ff',blue:'#6dbcf3',amber:'#f3c17d',red:'#ff879b'};
const names=['Fp1','Fp2','F7','F3','Fz','F4','F8','FC5','FC1','FC2','FC6','T7','C3','Cz','C4','T8','CP5','CP1','CP2','CP6','P7','P3','Pz','P4','P8','PO3','POz','PO4','O1','Oz','O2','Iz'];
const positions={Fp1:[-.46,.84],Fp2:[.46,.84],F7:[-.85,.52],F3:[-.43,.51],Fz:[0,.54],F4:[.43,.51],F8:[.85,.52],FC5:[-.68,.26],FC1:[-.23,.28],FC2:[.23,.28],FC6:[.68,.26],T7:[-.96,0],C3:[-.45,0],Cz:[0,0],C4:[.45,0],T8:[.96,0],CP5:[-.68,-.25],CP1:[-.23,-.27],CP2:[.23,-.27],CP6:[.68,-.25],P7:[-.83,-.5],P3:[-.43,-.5],Pz:[0,-.54],P4:[.43,-.5],P8:[.83,-.5],PO3:[-.4,-.73],POz:[0,-.76],PO4:[.4,-.73],O1:[-.35,-.9],Oz:[0,-.92],O2:[.35,-.9],Iz:[0,-.99]};
const pages={overview:['Explore what lies beneath the signal.','A unified place to inspect, transform, and make sense of multi-modal brain data.','SIGNAL OVERVIEW','Multi-channel signal explorer','Inspect channels, time windows, event markers and signal morphology.'],signals:['Trace every detail.','Interact with channel traces, amplitudes, time windows and experimental events.','TIME DOMAIN','Signal explorer','Stacked and overlaid channels. Values preserve the selected processing context.'],spectral:['See signals in frequency and time.','Inspect spectral power and short-time frequency structure.','SPECTRAL ANALYSIS','Power spectrum & spectrogram','Welch-style PSD and STFT time-frequency views for exploratory inspection.'],erp:['Align responses to events.','Compute descriptive event-locked averages from annotated triggers and compare channels.','EVENT-RELATED POTENTIALS','Event-locked waveform averages','Trial averaging with a 200 ms pre-stimulus baseline where data permit.'],topo:['Understand the spatial landscape.','Map known electrode positions and voltage differences across the scalp.','SPATIAL ANALYSIS','Sensor topography','Schematic inverse-distance interpolation; valid electrode coordinates are essential.'],connectivity:['Reveal relationships between channels.','Inspect descriptive pairwise correlations within the selected recording.','CHANNEL ASSOCIATIONS','Connectivity matrix','Pearson correlation is not causal connectivity or source localization.'],loom:['Follow an effect through every dimension.','An exploratory time × channel × frequency map with persistence markings.','EXPERIMENTAL · EVIDENCE LOOM','Evidence Loom','Local band-power deviations with temporal-persistence markers—not statistical significance.'],mri:['Inspect volumes and spatial structure.','Explore NIfTI volume slices; use true BOLD volumes and acquisition metadata for inference.','NEUROIMAGING','MRI volume explorer','Axial raw-voxel slices with selectable depth and time volume.'],processing:['Make every transformation visible.','Set reference, detrend and preview filters without changing the original recording.','PROCESSING PIPELINE','Processing effects','All operations are applied to a working copy; exports document their parameters.'],formats:['Bring your data together.','Review compatible inputs and device connections without pretending every format is identical.','INPUTS & INTEROPERABILITY','Supported sources & formats','Local importers and integration pathways for electrophysiology and neuroimaging.']};

const IO = NSIO;
const state = {
  view: 'overview', data: null, volume: null, artifact: null, processed: null,
  channel: 0, window: 4, offset: 0, modality: 'EEG', ref: 'original', filter: 'none',
  detrend: false, notch: false, ws: null, serial: null, serialReader: null,
  live: false, liveTimer: null, liveHeader: {}, liveTimestamps: [], streamWarnings: [],
  serviceUrl: '', serviceCapabilities: null, pendingFiles: [], pendingMetadata: {},
  readerConnected: false, importedFiles: [], eventLabel: null
};
let toastTimer, lastFocus;
function notify(message) {
  const toast = $('toast'); toast.textContent = message; toast.classList.add('show');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => toast.classList.remove('show'), 6500);
}
function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]));
}
function fmt(value, digits = 3) {
  return Number.isFinite(value) ? (value !== 0 && (Math.abs(value) < 0.01 || Math.abs(value) > 1e5) ? value.toExponential(2) : Number(value.toPrecision(digits)).toString()) : '—';
}
function generateDemo() {
  let seed = 1137;
  const rnd = () => { seed = (Math.imul(1664525, seed) + 1013904223) >>> 0; return seed / 4294967296; };
  const fs = 250, n = fs * 12;
  const values = names.map((_, c) => {
    const arr = new Float64Array(n); let noise = 0;
    for (let i = 0; i < n; i++) {
      const t = i / fs, phase = c * .38, erp = t % 2;
      noise = .83 * noise + (rnd() - .5) * 8.2;
      const p1 = 11 * Math.exp(-Math.pow((erp - .19 - (c % 5) * .008) / .07, 2)), p2 = -14 * Math.exp(-Math.pow((erp - .33) / .12, 2));
      arr[i] = 7 * Math.sin(2 * Math.PI * (8.7 + .11 * (c % 4)) * t + phase) + 2.4 * Math.sin(2 * Math.PI * 19 * t + phase) + noise + p1 * (c % 8 < 4 ? 1 : .5) + p2 * (c % 6 < 4 ? 1 : .55);
    }
    return arr;
  });
  return { type: 'EEG', source: 'Synthetic EEG', detail: 'Generated locally · no human data', fs,
    channels: names.slice(), channel_types: names.map(() => 'eeg'), channel_units: names.map(() => 'µV'),
    values, units: 'µV', events: Array.from({ length: 6 }, (_, i) => ({ time: i * 2, label: 'Stimulus', duration: 0 })), synthetic: true,
    meta: { format: 'Synthetic demonstration', reader: 'Deterministic signal generator', reference: 'Synthetic acquisition reference',
      regular_sampling: true, channel_types_verified: true, geometry_source: 'Illustrative 2D scalp layout',
      warnings: ['Generated signals and sensor layout are illustrative, not human measurements or a forward model.'] } };
}
function setData(input, keepConnection = false) {
  const data = IO.validateTimeseries(input); // Validate before mutating current workspace.
  if (!keepConnection) disconnectLive(false);
  state.data = data; state.volume = null; state.artifact = null; state.channel = 0; state.offset = 0;
  state.modality = data.type; state.ref = 'original'; state.filter = 'none'; state.detrend = false; state.notch = false;
  state.processed = null; state.eventLabel = data.events[0]?.label || null;
  $('refSelect').value = 'original'; $('filterSelect').value = 'none';
  $('detrendCheck').checked = false; $('notchCheck').checked = false;
  if (state.view === 'mri') state.view = 'overview';
  refreshChannels(); updateControls(); applyProcessing(false); updateStats(); switchPage(state.view);
}
function setVolume(volume) {
  if (!Array.isArray(volume?.dims) || (volume.dims.length < 3 || volume.dims.length > 4) || !volume.dims.every(n => Number.isInteger(n) && n > 0)) throw new Error('Reader returned an invalid volume shape.');
  const dims = volume.dims.slice(0, 4); while (dims.length < 4) dims.push(1);
  const length = dims.reduce((n, v) => n * v, 1);
  if (!Array.isArray(volume.values) || volume.values.length !== length) throw new Error('Voxel count does not match volume dimensions.');
  if (volume.values.some(value => value !== null && (typeof value !== 'number' || !Number.isFinite(value)))) throw new Error('Voxel values must be finite numbers or explicit null masks. Invalid values were not converted to zero.');
  if (volume.affine && (!Array.isArray(volume.affine) || volume.affine.length !== 4 || volume.affine.some(row => !Array.isArray(row) || row.length !== 4 || row.some(value => typeof value !== 'number' || !Number.isFinite(value))))) throw new Error('Volume affine must be a finite 4 × 4 matrix.');
  if (length > 24e6) throw new Error('Volume exceeds this viewer’s memory limit. Choose a smaller explicit volume window.');
  disconnectLive(false);
  state.volume = { ...volume, dims, values: Float64Array.from(volume.values, x => x === null ? NaN : Number(x)),
    slice: Number.isInteger(volume.slice) ? volume.slice : Math.floor(dims[2] / 2), volume: 0 };
  state.data = null; state.processed = null; state.artifact = null; state.modality = volume.meta?.modality || 'MRI';
  updateControls(); updateStats(); switchPage('mri');
}
function refreshChannels() {
  const select = $('channelSelect'); select.innerHTML = '';
  (state.processed?.channels || state.data?.channels || []).forEach((name, i) => {
    const option = document.createElement('option'); option.value = i; option.textContent = name; select.appendChild(option);
  });
  select.value = String(state.channel);
}
function regularSignal() { return !!state.data && state.data.meta.regular_sampling !== false && Number.isFinite(state.data.fs) && state.data.fs > 0; }
function electrophysiologyTypes() {
  const d = state.data;
  return !!d && d.meta.channel_types_verified !== false && d.channel_types.every(type => ['eeg', 'ecog', 'seeg', 'ieeg'].includes(type.toLowerCase()));
}
function referenceEligible() {
  const d = state.data;
  return electrophysiologyTypes() && d.channels.length > 1 && new Set(d.channel_units).size === 1 && /^(v|mv|uv|µv|μv|nv)$/i.test(d.channel_units[0]);
}
function updateControls() {
  const modality = $('modalitySelect'); modality.innerHTML = '';
  const option = document.createElement('option'); option.value = state.modality; option.textContent = state.modality + ' · from input metadata'; modality.appendChild(option); modality.disabled = true;
  const regular = regularSignal();
  $('filterSelect').disabled = !regular; $('detrendCheck').disabled = !regular; $('notchCheck').disabled = !regular || state.data.fs <= 100;
  $('refSelect').disabled = !referenceEligible();
  for (const option of $('refSelect').options) {
    if (option.value === 'cz') option.disabled = !state.data?.channels.some(x => x.toLowerCase() === 'cz');
    if (option.value === 'bipolar') option.disabled = true;
  }
  const eventSelect = $('eventSelect');
  if (eventSelect) {
    eventSelect.innerHTML = '';
    [...new Set((state.data?.events || []).map(event => event.label))].forEach(label => { const option = document.createElement('option'); option.value = label; option.textContent = label; eventSelect.appendChild(option); });
    eventSelect.value = state.eventLabel || ''; eventSelect.parentElement.hidden = state.view !== 'erp';
  }
}
function recordingDuration() {
  const d = state.data;
  if (!d) return 0;
  return d.timestamps?.length ? d.timestamps[d.timestamps.length - 1] - d.timestamps[0] : (d.values[0].length - 1) / d.fs;
}
function updateStats() {
  const d = state.data, v = state.volume;
  if (v) {
    $('metricSource').textContent = v.meta?.format || 'Volume'; $('metricSourceDetail').textContent = v.source || 'Local reader';
    $('metricChannels').textContent = v.dims.slice(0, 2).join(' × '); $('metricChannelsDetail').textContent = 'Voxel grid · first two axes';
    $('metricRate').innerHTML = `${v.dims[2]} <em>slices</em>`; $('metricRateDetail').textContent = v.meta?.spatial_unit || v.meta?.units?.space || 'Spatial units in import report';
    $('metricDuration').innerHTML = `${v.dims[3]} <em>vol.</em>`; $('metricDurationDetail').textContent = 'Loaded volume window';
  } else if (d) {
    $('metricSource').textContent = d.source; $('metricSourceDetail').textContent = d.detail || d.meta?.format || 'Local recording';
    $('metricChannels').textContent = d.channels.length; $('metricChannelsDetail').textContent = d.type + ' · ' + d.units;
    $('metricRate').innerHTML = Number.isFinite(d.fs) ? `${fmt(d.fs, 6)} <em>Hz</em>` : 'Irregular';
    $('metricRateDetail').textContent = regularSignal() ? 'Regular sample spacing' : 'Source timestamps preserved';
    $('metricDuration').innerHTML = `${fmt(recordingDuration(), 5)} <em>s</em>`; $('metricDurationDetail').textContent = d.values[0].length.toLocaleString() + ' loaded samples';
  } else if (state.artifact) {
    $('metricSource').textContent = state.artifact.kind; $('metricSourceDetail').textContent = 'Typed artifact · import report';
    $('metricChannels').textContent = '—'; $('metricChannelsDetail').textContent = 'Signal chart not applicable';
    $('metricRate').textContent = '—'; $('metricRateDetail').textContent = 'Axes preserved by reader';
    $('metricDuration').textContent = '—'; $('metricDurationDetail').textContent = 'See interpreted metadata';
  }
  $('workspaceSub').textContent = v?.source || d?.source || state.artifact?.kind || 'Workspace';
  $('watermarkType').textContent = state.modality;
  $('watermarkMode').textContent = d?.synthetic ? 'SYNTHETIC DEMO' : state.live ? 'LIVE PREVIEW' : 'IMPORTED DATA';
  const warnings = d?.meta?.warnings || v?.meta?.warnings || state.artifact?.warnings || state.artifact?.meta?.warnings || [];
  const report = $('importReport');
  report.hidden = !d && !v && !state.artifact;
  $('importSummary').textContent = d?.synthetic ? 'Synthetic demonstration · explore the interface with generated signals' : `${d?.meta?.reader || v?.meta?.reader || 'Scientific reader'} · ${warnings.length ? warnings.length + ' interpretation note' + (warnings.length === 1 ? '' : 's') : 'metadata preserved'}`;
}
function switchPage(page) {
  state.view = page;
  document.querySelectorAll('[data-view]').forEach(button => button.classList.toggle('active', button.dataset.view === page));
  const info = pages[page];
  $('pageTitle').innerHTML = info[0].replace(/\.$/, '<span>.</span>'); $('pageSubtitle').textContent = info[1];
  $('chartKicker').textContent = info[2]; $('chartTitle').textContent = info[3]; $('chartDesc').textContent = info[4]; $('currentCrumb').textContent = info[3];
  $('channelSelect').disabled = page === 'mri' || page === 'formats' || !state.data;
  $('windowSelect').disabled = ['mri', 'formats'].includes(page) || !state.data;
  const legend = { spectral: 'PSD density / time–frequency power', erp: 'One event class · baseline-corrected averages', topo: 'Descriptive sensor voltage', connectivity: 'Pearson r · no causal interpretation', loom: 'Within-row power deviation', mri: 'Scaled voxel intensities', formats: 'Input families and interpretation status', processing: 'Original / preview derivative' };
  $('chartLegend').textContent = legend[page] || 'Traces normalized per channel · units shown at each row';
  updateControls(); updateStats(); render();
}
function detrend(values) {
  const n = values.length, xmid = (n - 1) / 2;
  let mean = 0; for (const v of values) mean += v; mean /= n;
  let numerator = 0, denominator = 0;
  for (let i = 0; i < n; i++) { numerator += (i - xmid) * (values[i] - mean); denominator += (i - xmid) ** 2; }
  const slope = denominator ? numerator / denominator : 0;
  return values.map((v, i) => v - mean - slope * (i - xmid));
}
function lowpass(values, cutoff, fs) { const alpha = 1 - Math.exp(-2 * Math.PI * cutoff / fs); let y = values[0]; return values.map(v => (y += alpha * (v - y))); }
function highpass(values, cutoff, fs) { const alpha = Math.exp(-2 * Math.PI * cutoff / fs); let previous = values[0], y = 0; return values.map(v => { y = alpha * (y + v - previous); previous = v; return y; }); }
function notchFilter(values, cutoff, fs) {
  if (!(cutoff < fs / 2)) throw new Error('Notch cutoff must be below the Nyquist frequency.');
  const w = 2 * Math.PI * cutoff / fs, alpha = Math.sin(w) / (2 * 28), a0 = 1 + alpha;
  const b0 = 1 / a0, b1 = -2 * Math.cos(w) / a0, b2 = b0, a1 = b1, a2 = (1 - alpha) / a0;
  let x1 = values[0], x2 = x1, y1 = x1, y2 = x1;
  return values.map(v => { const y = b0 * v + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2; x2 = x1; x1 = v; y2 = y1; y1 = y; return y; });
}
function applyProcessing(showToast = true) {
  const d = state.data; if (!d) return;
  if (state.ref !== 'original' && !referenceEligible()) throw new Error('Re-referencing requires explicitly typed voltage channels with a common unit.');
  if (!regularSignal() && (state.detrend || state.notch || state.filter !== 'none')) throw new Error('This preview does not filter irregular or discontinuous time series.');
  let values = d.values.map(arr => Float64Array.from(arr));
  if (state.ref === 'average') {
    const bad = new Set(d.meta.bad_channels || []);
    const included = d.channels.map((name, i) => bad.has(name) ? -1 : i).filter(i => i >= 0);
    if (included.length < 2) throw new Error('Common average needs at least two channels not marked bad in the source.');
    for (let i = 0; i < values[0].length; i++) { const mean = included.reduce((sum, c) => sum + values[c][i], 0) / included.length; for (const v of values) v[i] -= mean; }
  } else if (state.ref === 'cz') {
    const c = d.channels.findIndex(name => name.toLowerCase() === 'cz');
    if (c < 0) throw new Error('Cz is not present.');
    if ((d.meta.bad_channels || []).includes(d.channels[c])) throw new Error('Cz is marked bad in the source and cannot be used as a reference.');
    const originalReference = values[c].slice(); values = values.map(arr => arr.map((v, i) => v - originalReference[i]));
  } else if (state.ref !== 'original') throw new Error('Explicit anatomical bipolar pairs are required; array-neighbor differences are disabled.');
  if (state.detrend) values = values.map(detrend);
  if (state.notch) values = values.map(arr => notchFilter(arr, 50, d.fs));
  if (state.filter !== 'none') {
    const [lo, hi] = state.filter.split(',').map(Number);
    if (!(lo > 0 && hi > lo && hi < d.fs / 2)) throw new Error('The selected filter exceeds this recording’s Nyquist frequency.');
    values = values.map(arr => lowpass(highpass(arr, lo, d.fs), hi, d.fs));
  }
  state.processed = { values, channels: d.channels.slice(), channel_types: d.channel_types.slice(), channel_units: d.channel_units.slice(), fs: d.fs, units: d.units, timestamps: d.timestamps };
  state.channel = Math.min(state.channel, values.length - 1); refreshChannels();
  if (showToast) notify('Preview transformation applied; acquisition values preserved.'); render();
}
function syncControls() {
  const old = { ref: state.ref, filter: state.filter, detrend: state.detrend, notch: state.notch };
  Object.assign(state, { ref: $('refSelect').value, filter: $('filterSelect').value, detrend: $('detrendCheck').checked, notch: $('notchCheck').checked });
  try { applyProcessing(true); } catch (err) {
    Object.assign(state, old); $('refSelect').value = old.ref; $('filterSelect').value = old.filter;
    $('detrendCheck').checked = old.detrend; $('notchCheck').checked = old.notch; notify(err.message);
  }
}
function download(filename, data, mime = 'application/octet-stream') {
  const blob = data instanceof Blob ? data : new Blob([data], { type: mime }), url = URL.createObjectURL(blob);
  const anchor = document.createElement('a'); anchor.href = url; anchor.download = filename; document.body.appendChild(anchor); anchor.click(); anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
function csvCell(value) { const text = String(value); return /[\n,\r"]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text; }
function exportCSV() {
  if (state.data) applyProcessing(false); // Synchronize with any newly received live samples.
  const p = state.processed, d = state.data; if (!p || !d) return notify('A time-series recording is required.');
  let csv = 'time_s,' + p.channels.map(csvCell).join(',') + '\n';
  for (let i = 0; i < p.values[0].length; i++) csv += String(p.timestamps ? p.timestamps[i] : i / p.fs) + ',' + p.values.map(arr => String(arr[i])).join(',') + '\n';
  download('neuroscope-processed.csv', csv, 'text/csv');
  notify('Exported all loaded samples. Session JSON includes units, source window and processing provenance.');
}
function processingSummary() {
  const steps = [];
  if (state.ref !== 'original') steps.push(state.ref === 'average' ? 'Common average reference' : 'Cz reference');
  if (state.detrend) steps.push('Linear detrend');
  if (state.notch) steps.push('50 Hz notch');
  if (state.filter !== 'none') steps.push(state.filter.replace(',', '–') + ' Hz causal filter');
  return steps.length ? steps.join(' → ') : 'No additional preview transforms';
}
function sessionJSON() {
  if (state.data) applyProcessing(false); // Export the latest complete live buffer, not a stale display copy.
  const d = state.data, p = state.processed;
  const changed = state.ref !== 'original' || state.detrend || state.notch || state.filter !== 'none';
  const processing = { reference: state.ref, detrend: state.detrend, notch50: state.notch, filter: state.filter,
    order: ['reference', 'linear_detrend', '50_Hz_notch', 'bandpass'], summary: processingSummary(),
    implementation: 'Causal display-preview IIR, not a validated publication pipeline',
    source_values_included: false, original_preserved_in_workspace: true,
    values_stage: changed ? 'preview_derivative' : 'imported_window' };
  if (d && state.ref === 'average') processing.reference_channels = d.channels.filter(name => !(d.meta.bad_channels || []).includes(name));
  const reference = state.ref === 'original' ? d?.meta.reference : { kind: 'preview_applied', name: state.ref === 'average' ? 'Common average' : 'Cz', channels: processing.reference_channels || ['Cz'] };
  return { schema: 'neuroscope.session.v0.2', created: new Date().toISOString(), modality: state.modality, source: d?.source || state.volume?.source,
    processing: d ? processing : undefined,
    data: d ? { ...d, values: p.values.map(arr => Array.from(arr)), timestamps: p.timestamps ? Array.from(p.timestamps) : null,
      orientation: 'channels_first', time_unit: 's', meta: { ...d.meta, reference,
        acquisition_reference: d.meta.acquisition_reference ?? d.meta.reference,
        source_files: state.importedFiles, values_stage: processing.values_stage,
        preview_processing_history: [...(d.meta.preview_processing_history || []), ...(changed ? [processing] : [])] } } : undefined,
    volume: state.volume ? { ...state.volume, values: Array.from(state.volume.values, n => Number.isFinite(n) ? n : null) } : undefined,
    artifact: state.artifact || undefined };
}
function exportJSON() { if (state.data || state.volume || state.artifact) download('neuroscope-session.json', JSON.stringify(sessionJSON()), 'application/json'); }
function exportPNG() { $('chartCanvas').toBlob(blob => { if (blob) download('neuroscope-' + state.view + '.png', blob); }, 'image/png'); }
function exportSVG() {
  const canvas = $('chartCanvas');
  download('neuroscope-' + state.view + '.svg', `<svg xmlns="http://www.w3.org/2000/svg" width="${canvas.width}" height="${canvas.height}"><title>NeuroScope ${escapeHtml(state.view)} raster figure</title><image href="${canvas.toDataURL('image/png')}" width="${canvas.width}" height="${canvas.height}"/></svg>`, 'image/svg+xml');
  notify('SVG container includes a raster figure; traces are not editable vectors.');
}
function modal(title, html) {
  if ($('modalLayer').classList.contains('hidden')) lastFocus = document.activeElement;
  $('modalTitle').textContent = title; $('modalBody').innerHTML = html; $('modalLayer').classList.remove('hidden');
  $('closeModal').focus();
}
function closeModal() { $('modalLayer').classList.add('hidden'); if (lastFocus?.isConnected) lastFocus.focus(); }
function showExport() {
  modal('Export analysis', `<p>Export the loaded data window or the current view. Session JSON includes the loaded output values, units, timestamps, event classes and processing provenance. Original source arrays remain in this workspace; transformed exports do not include a second copy of those arrays.</p>
    <div class="import-grid"><button class="import-tile" id="exPng"><strong>PNG image</strong><small>Current canvas at display resolution</small></button><button class="import-tile" id="exSvg"><strong>SVG image container</strong><small>Embedded raster figure, not vector traces</small></button><button class="import-tile" id="exPdf"><strong>PDF report</strong><small>Browser Print → Save as PDF</small></button><button class="import-tile" id="exCsv"><strong>Processed CSV</strong><small>All loaded samples; use JSON for units and provenance</small></button><button class="import-tile" id="exJson"><strong>Session JSON</strong><small>Data, events, units and source metadata</small></button></div>`);
  for (const [id, fn] of [['exPng', exportPNG], ['exSvg', exportSVG], ['exCsv', exportCSV], ['exJson', exportJSON], ['exPdf', () => { closeModal(); window.print(); }]]) $(id).onclick = () => { fn(); closeModal(); };
  $('exCsv').disabled = !state.data;
  $('exPng').disabled = state.view === 'formats' || !$('chartEmpty').hidden;
  $('exSvg').disabled = state.view === 'formats' || !$('chartEmpty').hidden;
}
function showHelp() {
  modal('Methods & interpretation', `<p>NeuroScope is a research workbench. Scientific file readers preserve the source interpretation; the browser’s analytical plots remain exploratory.</p><div class="notice">The displayed dataset retains original units, channel types, timestamps and an import report. The app does not add whitening, silently resample data or label unknown sensor geometry as a measured scalp map.</div>
    <p><strong>Preview processing:</strong> causal filters affect phase and latency. Re-referencing requires compatible, explicitly typed voltage channels. Source localization, clinical inference and diagnostic reporting are outside this release.</p>
    <p><strong>Evidence Loom:</strong> within-row band-power deviations and neighboring-window persistence are descriptive. They are not statistical significance, cross-subject replication or a validated novelty claim.</p>
    <p><a href="https://mne.tools/stable/index.html" target="_blank" rel="noreferrer">MNE-Python</a> · <a href="https://nipy.org/nibabel/" target="_blank" rel="noreferrer">NiBabel</a> · <a href="https://bids-specification.readthedocs.io/" target="_blank" rel="noreferrer">BIDS</a></p>`);
}
function compactReport(value, depth = 0) {
  if (Array.isArray(value) || ArrayBuffer.isView(value)) {
    if (value.length > 40) return { count: value.length, preview: Array.from(value).slice(0, 8).map(item => compactReport(item, depth + 1)), note: 'Values abbreviated for display; the session export preserves the entire loaded artifact.' };
    return Array.from(value, item => compactReport(item, depth + 1));
  }
  if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, compactReport(item, depth + 1)]));
  return value;
}
function referenceSummary(reference) {
  if (!reference) return 'Unspecified in source';
  if (typeof reference === 'string') return reference;
  return reference.name || reference.kind || 'See source reference metadata';
}
function showImportReport() {
  const d = state.data, v = state.volume, artifact = state.artifact;
  const summary = d ? { modality: d.type, channels: d.channels, channel_types: d.channel_types, channel_units: d.channel_units, sampling_rate_hz: d.fs,
    sample_count: d.values[0].length, timestamps: d.timestamps ? { count: d.timestamps.length, first: d.timestamps[0], last: d.timestamps.at(-1) } : 'Sample indices / declared frequency',
    events: d.events, metadata: d.meta } : v ? { dimensions: v.dims, affine: v.affine, orientation: v.orientation, metadata: v.meta } : artifact;
  modal('Import interpretation report', `<p>Review how this dataset was decoded before interpreting its plots. Missing acquisition metadata remains explicitly unspecified.</p><pre class="method-code report-code">${escapeHtml(JSON.stringify(compactReport(summary), null, 2))}</pre><button class="modal-btn" id="saveImportReport">Save metadata JSON</button>`);
  $('saveImportReport').onclick = () => download('neuroscope-import-report.json', JSON.stringify(summary, null, 2), 'application/json');
}

const INPUT_FAMILIES = [
  ['Tables & interchange', 'CSV, TSV, schema-described JSON', 'Browser reader', 'Sample rate or timestamp units, signal units, modality and column layout must be declared.'],
  ['EEG · iEEG · sleep', 'EDF/EDF+, BDF/BDF+, BrainVision, EEGLAB, FIF, CNT, GDF, EGI, Nicolet, Nihon Kohden, Persyst', 'Local scientific reader', 'Companion files, physical calibration, annotations, per-channel rates and channel types. Reader availability depends on installed packages.'],
  ['MEG · OPM', 'FIFF, CTF .ds, KIT/Yokogawa, BTi/4D, OPM-vendor exports', 'Local reader / device adapter', 'Sensor geometry, coordinate frame, calibration, head-position and auxiliary streams. OPM is a modality, not one file format.'],
  ['MRI · fMRI · diffusion', 'NIfTI-1/2, DICOM series, Analyze/MGH/MGZ, BIDS MRI', 'Local scientific reader', 'Affine, qform/sform, scaling, voxel spacing, temporal units, full image series, b-values/vectors. No activation inferred from intensities.'],
  ['Surfaces · grayordinates', 'GIFTI, CIFTI, FreeSurfer surfaces / labels', 'Typed reader or adapter', 'Brain-model axes, mesh topology, hemisphere, coordinate system and parcel semantics; never interpreted as EEG channels.'],
  ['fNIRS', 'SNIRF, NIRx / other vendor directories, Homer .nirs', 'Local reader / explicit mapping', 'Wavelengths, source-detector geometry, units, optical density vs haemoglobin concentrations.'],
  ['Multimodal research', 'NWB, XDF, MAT, HDF5, BIDS folders', 'Selection / explicit mapping', 'Select streams and datasets; HDF5 and MAT do not themselves identify a physiological signal.'],
  ['Peripheral physiology', 'ECG, EOG, EMG, EDA, PPG, respiration, motion', 'Table / container / vendor reader', 'Per-channel modality, units and clock. EEG-specific operations remain unavailable for incompatible data.'],
  ['Eye tracking · behavior', 'Gaze, pupil, triggers, responses, audio/video sync', 'Mapped tables / event streams', 'Coordinate units, missing gaze, timestamp origin and event timing. Video/audio decoding is not implemented.'],
  ['Spikes · extracellular', 'NWB, Neuralynx, Blackrock, Plexon, Open Ephys, Intan', 'Specialist adapter', 'Sample waveforms, sorted units, probe geometry, acquisition segments and clock; specialist readers are not all implemented.'],
  ['Live electrophysiology', 'LSL, BrainFlow / vendor SDK, serial, TCP/UDP via bridge', 'Timestamped WebSocket bridge', 'A declared stream header, channel units/types and sample timestamps. Browser drivers do not directly access every amplifier.'],
  ['Live scanner & imaging', 'Real-time DICOM, rt-fMRI, MEG buffers, acquisition APIs', 'Acquisition integration required', 'Series completion, scanner clocks, motion and latency. No direct scanner acquisition in this release.']
];
function tableOfFormats() {
  return `<div class="format-table-wrap"><table class="format-table"><thead><tr><th>Input family</th><th>Formats & sources</th><th>Interpretation route</th></tr></thead><tbody>${INPUT_FAMILIES.map(row => `<tr><th scope="row">${escapeHtml(row[0])}</th><td>${escapeHtml(row[1])}<small>${escapeHtml(row[3])}</small></td><td>${escapeHtml(row[2])}</td></tr>`).join('')}</tbody></table></div>`;
}
function showFormatInfo() {
  modal('Input families & reader support', `<p>This catalogue covers the main input families. A format is supported only when its reader decodes its content and required metadata. The service reports actual installed readers; unsupported variants stop before analysis.</p>${tableOfFormats()}<button class="modal-btn" id="inspectReaders">Check local readers</button><div id="readerList"></div>`);
  $('inspectReaders').onclick = async () => {
    try {
      const capabilities = await connectReader(state.serviceUrl || defaultServiceUrl());
      $('readerList').innerHTML = `<h3>Local reader capabilities</h3><pre class="method-code">${escapeHtml(JSON.stringify(capabilities, null, 2))}</pre>`;
    } catch (err) { $('readerList').innerHTML = `<p class="error-text">${escapeHtml(err.message)}</p>`; }
  };
}
function defaultServiceUrl() {
  return ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname) && location.port === '8766' ? location.origin : 'http://127.0.0.1:8766';
}
function checkedServiceUrl(url) {
  const parsed = new URL(url || defaultServiceUrl());
  if (!['http:', 'https:'].includes(parsed.protocol) || !['localhost', '127.0.0.1', '[::1]'].includes(parsed.hostname) || parsed.username || parsed.password || parsed.search || parsed.hash || !['', '/'].includes(parsed.pathname)) {
    throw new Error('Use a local reader origin such as http://127.0.0.1:8766. Remote upload endpoints are disabled in this build.');
  }
  return parsed.origin;
}
async function connectReader(url) {
  const base = checkedServiceUrl(url), controller = new AbortController(), timer = setTimeout(() => controller.abort(), 6000);
  try {
    const response = await fetch(base + '/api/capabilities', { signal: controller.signal, credentials: 'omit' });
    if (!response.ok) throw new Error(`Reader returned HTTP ${response.status}.`);
    const data = await response.json();
    if (!data || typeof data !== 'object') throw new Error('Invalid reader capability document.');
    state.serviceUrl = base; state.serviceCapabilities = data; state.readerConnected = true; return data;
  } catch (error) {
    state.readerConnected = false;
    throw new Error(`Local reader unavailable. Run python -m neuroscope serve --port 8766 and open its local URL. Hosted HTTPS pages may require explicit local-network/CORS permission. ${error.name === 'AbortError' ? 'Connection timed out.' : error.message}`);
  } finally { clearTimeout(timer); }
}
function showImport(files = null, message = '') {
  if (files) { state.pendingFiles = Array.from(files); state.pendingMetadata = {}; }
  const selected = state.pendingFiles.length ? state.pendingFiles.map(file => `<li>${escapeHtml(file.webkitRelativePath || file.name)} <small>${(file.size / 1024).toFixed(1)} KB</small></li>`).join('') : '<li>No files selected</li>';
  modal('Import & interpret data', `<div class="dropzone compact-drop" id="modalDrop"><strong>Choose a recording and its companion files</strong><p>Tables decode in the browser. Scientific binary files go only to your explicitly connected local reader.</p><button class="modal-btn secondary-btn" id="browseFiles">Choose files</button><button class="modal-btn secondary-btn" id="browseFolder">Choose folder</button></div>
    <ul class="selected-files" id="selectedFiles">${selected}</ul><div class="import-error" id="importError" role="alert">${escapeHtml(message)}</div>
    <details class="metadata-fields" ${message ? 'open' : ''}><summary>Metadata for tables or unspecified input</summary><p>Leave self-described fields empty. Missing information is requested; the app never invents a sampling rate or unit.</p>
    <div class="form-grid"><label class="modal-field">Sampling rate (Hz)<input id="importFs" type="number" min="0.00001" step="any" placeholder="Required if no timestamps" /></label>
    <label class="modal-field">Signal units<input id="importUnits" placeholder="µV, V, T, mM, a.u.…" /></label>
    <label class="modal-field">Modality<select id="importModality"><option value="">From file metadata</option>${['EEG','iEEG','MEG','fNIRS','fMRI','ECG','EMG','EOG','EDA','PPG','respiration','motion','eye_tracking','mixed','other'].map(x => `<option>${x}</option>`).join('')}</select></label>
    <label class="modal-field">Timestamp units<select id="importTimeUnit"><option value="">From declared header</option><option value="s">Seconds</option><option value="ms">Milliseconds</option><option value="us">Microseconds</option><option value="ns">Nanoseconds</option></select></label>
    <label class="modal-field">Array layout<select id="importLayout"><option value="">From schema</option><option value="channels_first">Channels × samples</option><option value="samples_first">Samples × channels</option></select></label>
    <label class="modal-field">Channel labels (headerless arrays)<input id="importChannels" placeholder="Fz, Cz, O1" /></label></div>
    <label class="modal-field">Additional reader metadata (JSON)<textarea id="advancedMetadata" rows="3" placeholder='{"channel_types":["eeg","eog"],"channel_units":["V","V"]}'></textarea></label></details>
    <details class="metadata-fields"><summary>Local scientific reader</summary><p>Preserves calibration, sidecars, image geometry and stream semantics using installed specialist libraries. Files are sent to this local address only after you choose Import.</p><label class="modal-field">Reader address<input id="readerUrl" value="${escapeHtml(state.serviceUrl || defaultServiceUrl())}" /></label><button class="modal-btn secondary-btn" id="testReader">Check connection</button><span id="readerStatus" class="small-status"></span></details>
    <div class="modal-action-row"><button class="modal-btn" id="performImport">Import selected data</button><button class="modal-btn secondary-btn" id="openFormats">View supported families</button></div>
    <button class="text-link" id="importSynthetic">Explore a synthetic demonstration</button>`);
  restoreMetadataFields();
  $('browseFiles').onclick = () => { storeMetadataFields(); $('fileInput').click(); };
  $('browseFolder').onclick = () => { storeMetadataFields(); $('folderInput').click(); };
  $('modalDrop').ondragover = event => { event.preventDefault(); event.currentTarget.classList.add('over'); };
  $('modalDrop').ondragleave = event => event.currentTarget.classList.remove('over');
  $('modalDrop').ondrop = event => { event.preventDefault(); showImport(Array.from(event.dataTransfer.files)); };
  $('performImport').onclick = importSelected;
  $('openFormats').onclick = showFormatInfo;
  $('importSynthetic').onclick = () => { state.importedFiles = []; setData(generateDemo()); closeModal(); };
  $('testReader').onclick = async () => {
    try { await connectReader($('readerUrl').value); $('readerStatus').textContent = 'Connected · capabilities available'; }
    catch (error) { $('readerStatus').textContent = error.message; }
  };
}
function restoreMetadataFields() {
  const metadata = state.pendingMetadata || {};
  for (const [id, key] of [['importFs','fs'],['importUnits','units'],['importModality','modality'],['importTimeUnit','time_unit'],['importLayout','layout']]) if (metadata[key] !== undefined) $(id).value = metadata[key];
  if (metadata.channels) $('importChannels').value = metadata.channels.join(', ');
  const advanced = { ...metadata }; for (const key of ['fs','units','modality','time_unit','layout','channels']) delete advanced[key];
  if (Object.keys(advanced).length) $('advancedMetadata').value = JSON.stringify(advanced, null, 2);
}
function storeMetadataFields() {
  if (!$('importFs')) return state.pendingMetadata;
  let metadata = {};
  if ($('advancedMetadata').value.trim()) {
    try { metadata = JSON.parse($('advancedMetadata').value); } catch { throw new Error('Additional metadata is not valid JSON.'); }
    if (!metadata || Array.isArray(metadata) || typeof metadata !== 'object') throw new Error('Additional metadata must be a JSON object.');
  }
  for (const [id, key] of [['importFs','fs'],['importUnits','units'],['importModality','modality'],['importTimeUnit','time_unit'],['importLayout','layout']]) {
    const value = $(id).value.trim(); if (value) metadata[key] = key === 'fs' ? Number(value) : value;
  }
  if ($('importChannels').value.trim()) metadata.channels = $('importChannels').value.split(',').map(s => s.trim());
  state.pendingMetadata = metadata;
  if ($('readerUrl').value.trim()) state.serviceUrl = checkedServiceUrl($('readerUrl').value.trim());
  return metadata;
}
function readableError(body, status) {
  const detail = body?.detail || body?.error || body?.message;
  if (typeof detail === 'string') return detail;
  if (detail && typeof detail === 'object') return detail.message || detail.error || JSON.stringify(detail);
  return `Import failed (HTTP ${status}).`;
}
const REPORT_KINDS = new Set(['surface', 'grayordinates', 'events', 'container', 'metadata', 'tractography', 'tractogram', 'epochs', 'evoked', 'spikes', 'multidimensional']);

async function importSelected() {
  const button = $('performImport'); if (button) { button.disabled = true; button.textContent = 'Interpreting…'; }
  try {
    const metadata = storeMetadataFields(), files = state.pendingFiles;
    if (!files.length) throw new Error('Choose files first.');
    const native = files.length === 1 && /\.(csv|tsv|txt|json)$/i.test(files[0].name);
    if (native) {
      const file = files[0]; if (file.size > 50e6) throw new Error('Large tables need a bounded preview from the local reader. Choose a smaller explicit segment or use the reader CLI.');
      const text = await file.text();
      if (/\.json$/i.test(file.name)) {
        let obj; try { obj = JSON.parse(text); } catch { throw new Error('Invalid JSON document.'); }
        if (obj.kind === 'timeseries' || obj.kind === 'volume' || REPORT_KINDS.has(obj.kind)) acceptReaderResult(obj);
        else if (obj.schema === 'neuroscope.session.v0.2' && obj.volume) setVolume(obj.volume);
        else if (obj.schema === 'neuroscope.session.v0.2' && obj.artifact) loadArtifact(obj.artifact);
        else setData(IO.parseJSON(text, metadata, file.name));
      } else setData(IO.parseDelimited(text, metadata, file.name));
      state.importedFiles = files.map(file => ({ name: file.webkitRelativePath || file.name, bytes: file.size })); closeModal(); notify('Imported with explicit metadata. View the interpretation report to inspect units and timing.');
    } else await sendReaderImport(files, metadata);
  } catch (error) {
    if ($('importError')) { $('importError').textContent = error.message; $('importError').scrollIntoView({ block: 'nearest' }); }
    else notify(error.message);
    if (error.fields?.length) document.querySelector('.metadata-fields')?.setAttribute('open', '');
  } finally {
    if ($('performImport')) { $('performImport').disabled = false; $('performImport').textContent = 'Import selected data'; }
  }
}
async function sendReaderImport(files, metadata) {
  const base = checkedServiceUrl(state.serviceUrl || defaultServiceUrl());
  const form = new FormData();
  for (const file of files) form.append('files', file, file.webkitRelativePath || file.name);
  form.append('metadata', JSON.stringify(metadata));
  const controller = new AbortController(), timer = setTimeout(() => controller.abort(), 180000);
  let response;
  try { response = await fetch(base + '/api/import', { method: 'POST', body: form, credentials: 'omit', signal: controller.signal }); }
  catch (error) { throw new Error(error.name === 'AbortError' ? 'Import timed out. Choose a smaller explicit preview window.' : 'Cannot reach the local reader. Open http://127.0.0.1:8766 after starting it; a hosted page may be blocked by browser local-network policy.'); }
  finally { clearTimeout(timer); }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new IO.InputError(readableError(body, response.status), body.error?.fields || body.detail?.fields || []);
  if (body.kind === 'selection') return showSelection(body);
  acceptReaderResult(body);
  state.importedFiles = files.map(file => ({ name: file.webkitRelativePath || file.name, bytes: file.size }));
  closeModal(); updateStats(); notify('Scientific reader completed. Inspect import notes and the loaded window before analysis.');
}
function acceptReaderResult(body) {
  if (!body || typeof body !== 'object') throw new Error('Reader response is not a data object.');
  if (body.kind === 'timeseries') {
    if (!body.data) throw new Error('Reader response is missing its signal object.');
    const data = { ...body.data, meta: { ...(body.data.meta || {}), warnings: [...(body.data.meta?.warnings || []), ...(body.warnings || [])] } };
    setData(data);
  } else if (body.kind === 'volume') {
    if (!body.volume) throw new Error('Reader response is missing its volume object.');
    const volume = { ...body.volume, meta: { ...(body.volume.meta || {}), warnings: [...(body.volume.meta?.warnings || []), ...(body.warnings || [])] } };
    setVolume(volume);
  } else if (REPORT_KINDS.has(body.kind)) loadArtifact(body);
  else throw new Error('Reader returned an unrecognized data model. Its content was not forced into an EEG view.');
}

function showSelection(result) {
  const selection = result.selection;
  if (!selection?.field || !Array.isArray(selection.options)) throw new Error('Reader selection response is incomplete.');
  modal('Choose the dataset to interpret', `<p>${escapeHtml(selection.reason || 'The container has multiple compatible datasets. Select one explicitly.')}</p><label class="modal-field">${escapeHtml(selection.field)}<select id="readerSelection">${selection.options.map(option => `<option value="${escapeHtml(option.id)}">${escapeHtml(option.label || option.id)}</option>`).join('')}</select></label><pre class="method-code" id="selectionDetails"></pre><button class="modal-btn" id="continueSelection">Interpret selected dataset</button><button class="modal-btn secondary-btn" id="backToImport">Back</button><div id="selectionError" class="import-error"></div>`);
  const describe = () => { const option = selection.options.find(o => String(o.id) === $('readerSelection').value); $('selectionDetails').textContent = JSON.stringify(option?.metadata || {}, null, 2); };
  $('readerSelection').onchange = describe; describe();
  $('continueSelection').onclick = async () => {
    const button = $('continueSelection'); button.disabled = true;
    state.pendingMetadata[selection.field] = $('readerSelection').value;
    try { await sendReaderImport(state.pendingFiles, state.pendingMetadata); }
    catch (error) { if ($('selectionError')) $('selectionError').textContent = error.message; }
    finally { if ($('continueSelection')) $('continueSelection').disabled = false; }
  };
  $('backToImport').onclick = () => showImport();
}
function loadArtifact(artifact) {
  disconnectLive(false); state.data = null; state.processed = null; state.volume = null; state.artifact = artifact;
  state.modality = artifact.kind; updateControls(); switchPage('overview');
}
function handleFiles(files) { showImport(Array.from(files)); }

function showLive() {
  modal('Connect a timestamped stream', `<p>Use a local LSL, BrainFlow or vendor bridge. The stream declares its units, channel types and acquisition clock before sending samples.</p>
    <label class="modal-field">WebSocket address<input id="wsUrl" value="ws://127.0.0.1:8765" /></label><div class="notice">Header: <code>fs, channels, channel_types, channel_units, modality</code>. Sample messages: <code>samples, timestamps, sequence</code>. Per-sample timestamps are preserved. Gaps are reported and are not filled with zeros.</div>
    <button class="modal-btn" id="connectWs">Connect stream</button><button class="modal-btn secondary-btn" id="disconnectStream" ${state.live ? '' : 'disabled'}>Disconnect</button>
    <details class="metadata-fields"><summary>Web Serial · mapped CSV protocol</summary><p>Each device line must be <code>timestamp_seconds,value1,value2,…</code>. Enter the calibration already represented by those numbers; raw ADC counts require a device adapter.</p><div class="form-grid">
    <label class="modal-field">Baud rate<input id="serialBaud" type="number" value="115200" /></label><label class="modal-field">Nominal sample rate (Hz)<input id="serialFs" type="number" min="0.001" step="any" /></label>
    <label class="modal-field">Channel labels<input id="serialChannels" placeholder="Fz, Cz, O1" /></label><label class="modal-field">Units<input id="serialUnits" placeholder="µV" /></label>
    <label class="modal-field">Modality<input id="serialModality" placeholder="EEG" /></label></div><button class="modal-btn secondary-btn" id="serialBtn">Choose serial device</button></details>
    <p>Start <code>python bridge.py --demo</code> for synthetic signals. For real signals, use the bridge’s LSL or BrainFlow mode. Public HTTPS pages may require serving this interface locally to connect to device services.</p><div id="liveError" class="import-error"></div>`);
  $('connectWs').onclick = () => connectWS($('wsUrl').value);
  $('disconnectStream').onclick = () => { disconnectLive(true); closeModal(); };
  $('serialBtn').onclick = connectSerial;
}
function liveStatus(text, online = false) {
  const status = $('connectionStatus'); status.classList.toggle('online', online); status.replaceChildren();
  status.appendChild(document.createElement('i')); status.appendChild(document.createTextNode(text));
  $('stopLive').hidden = !online;
}
function disconnectLive(showToast = true) {
  state.live = false;
  if (state.ws) { const ws = state.ws; state.ws = null; ws.onclose = null; ws.close(); }
  if (state.serialReader) { state.serialReader.cancel().catch(() => {}); state.serialReader = null; }
  if (state.serial) { const port = state.serial; state.serial = null; port.close().catch(() => {}); }
  clearTimeout(state.liveTimer); state.liveTimer = null; liveStatus('Offline workspace');
  if (showToast) notify('Disconnected. The last loaded preview remains available.');
}
function beginLive() {
  disconnectLive(false); state.live = true; state.liveHeader = {}; state.liveRows = []; state.liveTimestamps = [];
  state.expectedSequence = null; state.totalSamples = 0; state.streamWarnings = []; state.liveStarted = false;
  state.liveSourceTimestamps = []; state.liveCorrections = []; state.liveEvents = []; state.markerRecords = []; state.importedFiles = [];
}
function connectWS(url) {
  try {
    const parsed = new URL(url);
    if (!['ws:', 'wss:'].includes(parsed.protocol) || !['localhost','127.0.0.1','[::1]'].includes(parsed.hostname) || parsed.username || parsed.password) throw new Error('Connect to a local WebSocket bridge.');
    beginLive(); const ws = new WebSocket(parsed.href); state.ws = ws;
    ws.onopen = () => { liveStatus('Connected · awaiting header', true); closeModal(); };
    ws.onmessage = event => {
      if (ws !== state.ws) return;
      try { ingestLive(JSON.parse(event.data)); }
      catch (error) { state.streamWarnings.push(error.message); disconnectLive(false); notify('Stream paused: ' + error.message); }
    };
    ws.onerror = () => { liveStatus('Connection failed'); notify('Cannot reach the local bridge. Check its address and browser local-network permissions.'); };
    ws.onclose = () => { if (state.ws === ws) { state.ws = null; state.live = false; liveStatus('Stream disconnected'); } };
  } catch (error) { if ($('liveError')) $('liveError').textContent = error.message; else notify(error.message); }
}
function noteLiveSequence(message, count) {
  if (message.sequence === undefined) return;
  if (!Number.isInteger(message.sequence) || message.sequence < 0) throw new Error('Stream sequence must be a nonnegative first-sample index.');
  if (state.expectedSequence !== null && message.sequence < state.expectedSequence) throw new Error('Duplicate or overlapping stream chunk.');
  if (state.expectedSequence !== null && message.sequence > state.expectedSequence) state.streamWarnings.push(`Sequence gap: expected sample ${state.expectedSequence}, received ${message.sequence}. Missing samples were not filled.`);
  state.expectedSequence = message.sequence + count;
}
function streamEvent(event, index) {
  if (!event || typeof event !== 'object') throw new Error(`Live event ${index + 1} is invalid.`);
  const time = IO.numeric(event.time, 'live event time'), duration = event.duration === undefined ? 0 : IO.numeric(event.duration, 'live event duration');
  if (duration < 0) throw new Error('Live event duration cannot be negative.');
  return { ...event, time, duration, label: String(event.label ?? 'event') };
}
function ingestMarkers(message) {
  const times = message.timestamps;
  if (!Array.isArray(times) || !Array.isArray(message.events) || times.length !== message.events.length || !times.length) throw new Error('Marker timestamps and events must have matching nonempty rows.');
  const events = message.events.map(streamEvent);
  for (let i = 0; i < times.length; i++) {
    const time = IO.numeric(times[i], 'marker timestamp');
    if (Math.abs(time - events[i].time) > 1e-9) throw new Error('Marker event time conflicts with its stream timestamp.');
    const previous = i ? times[i - 1] : state.markerRecords.at(-1)?.source_time;
    if (previous !== undefined && time < previous) throw new Error('Marker clock moved backward.');
  }
  const fields = message.marker_samples;
  if (fields !== undefined && (!Array.isArray(fields) || fields.length !== times.length || fields.some(row => !Array.isArray(row) || row.length !== state.liveHeader.channels?.length))) throw new Error('Raw marker field rows do not match the stream header.');
  const rawTimes = message.source_timestamps;
  if (rawTimes && (!Array.isArray(rawTimes) || rawTimes.length !== times.length)) throw new Error('Raw marker timestamp count is inconsistent.');
  noteLiveSequence(message, times.length);
  const correction = message.time_correction_seconds === undefined ? null : IO.numeric(message.time_correction_seconds, 'clock correction');
  for (let i = 0; i < events.length; i++) state.markerRecords.push({ event: events[i], source_time: times[i], raw_time: rawTimes ? IO.numeric(rawTimes[i], 'raw marker time') : null, fields: fields ? fields[i].slice() : null, correction });
  state.totalSamples += events.length;
  if (state.markerRecords.length > 5000) state.markerRecords.splice(0, state.markerRecords.length - 5000);
  const origin = state.markerRecords[0].source_time;
  state.data = null; state.processed = null; state.volume = null; state.modality = 'Events';
  state.artifact = { kind: 'events', events: state.markerRecords.map(row => ({ ...row.event, time: row.source_time - origin, fields: row.fields })),
    marker_fields: state.markerRecords.map(row => row.fields), source_timestamps: state.markerRecords.map(row => row.raw_time),
    corrected_timestamps: state.markerRecords.map(row => row.source_time), clock_correction_seconds: state.markerRecords.map(row => row.correction),
    meta: { reader:'Live marker bridge', format:'neuroscope.stream/1', source:state.liveHeader.source, stream_header:{...state.liveHeader},
      regular_sampling:false, time_origin:{clock:state.liveHeader.clock,first_retained_timestamp_seconds:origin},
      received_events:state.totalSamples,returned_events:state.markerRecords.length,is_preview:state.totalSamples>state.markerRecords.length,
      warnings:['Marker fields and their own clock are retained. No cross-stream alignment to another recording has been performed.',...state.streamWarnings] } };
  state.liveStarted = true; liveStatus('Live marker preview', true); updateControls(); updateStats(); render();
}
function ingestLive(message) {
  if (!message || typeof message !== 'object') throw new Error('Invalid stream message.');
  if (message.type === 'error') throw new Error(message.message || 'Acquisition bridge reported an error.');
  if (message.type === 'heartbeat') return;
  const nextHeader = IO.parseLiveHeader(message, state.liveHeader);
  if (state.totalSamples > 0) {
    for (const key of Object.keys(nextHeader)) if (JSON.stringify(nextHeader[key]) !== JSON.stringify(state.liveHeader[key])) throw new Error(`Live ${key} changed mid-recording. Reconnect to start a separately interpreted stream.`);
  }
  state.liveHeader = nextHeader;
  if (message.type === 'header') { liveStatus('Header received · awaiting samples', true); if (!message.samples && !message.sample) return; }
  if (message.type === 'markers') return ingestMarkers(message);
  const frame = IO.liveFrame(message, state.liveHeader); if (!frame) return;
  if (!frame.timestamps) throw new Error('Per-sample timestamps are required by this live protocol. No timestamps were fabricated.');
  const lastTimestamp = state.liveTimestamps.at(-1);
  if (lastTimestamp !== undefined && frame.timestamps[0] <= lastTimestamp) throw new Error('Stream clock moved backward or repeated a timestamp.');
  noteLiveSequence(message, frame.samples.length);
  if (lastTimestamp !== undefined && frame.fs && frame.timestamps[0] - lastTimestamp > 1.5 / frame.fs) state.streamWarnings.push('An acquisition clock gap was observed. Missing samples were not interpolated.');
  if (message.source_timestamps && (!Array.isArray(message.source_timestamps) || message.source_timestamps.length !== frame.samples.length)) throw new Error('Raw source timestamp count differs from the sample count.');
  const correction = message.time_correction_seconds === undefined ? null : IO.numeric(message.time_correction_seconds, 'clock correction');
  for (let i = 0; i < frame.samples.length; i++) {
    state.liveRows.push(frame.samples[i]); state.liveTimestamps.push(frame.timestamps[i]);
    state.liveSourceTimestamps.push(message.source_timestamps ? IO.numeric(message.source_timestamps[i], 'raw source timestamp') : null);
    state.liveCorrections.push(correction);
  }
  if (message.events) {
    if (!Array.isArray(message.events)) throw new Error('Live events must be an array.');
    state.liveEvents.push(...message.events.map(streamEvent));
  }
  state.totalSamples += frame.samples.length;
  const cutoff = state.liveTimestamps.at(-1) - 20, maxSamples = Math.max(2, Math.min(300000, Math.floor(1e6 / frame.channels.length)));
  let remove = Math.max(0, state.liveRows.length - maxSamples);
  while (remove < state.liveRows.length - 2 && state.liveTimestamps[remove] < cutoff) remove++;
  if (remove) for (const field of ['liveRows','liveTimestamps','liveSourceTimestamps','liveCorrections']) state[field].splice(0, remove);
  if (state.liveRows.length < 2) return;
  const times = state.liveTimestamps, origin = times[0], relative = times.map(t => t - origin), last = times.at(-1);
  state.liveEvents = state.liveEvents.filter(event => event.time + event.duration >= origin && event.time <= last);
  const jitter = frame.fs ? relative.slice(1).reduce((max,t,i) => Math.max(max,Math.abs((t-relative[i])*frame.fs-1)),0) : null;
  const regular = frame.fs !== null && state.liveHeader.irregular !== true && jitter <= .001 && !state.streamWarnings.some(warning => warning.startsWith('Sequence gap:'));
  const warnings = [...new Set(state.streamWarnings)];
  if (!regular) warnings.push('Sample times are irregular or discontinuous; no automatic resampling.');
  const allRawTimes = state.liveSourceTimestamps.every(Number.isFinite), allCorrections = state.liveCorrections.every(Number.isFinite);
  const data = { type:frame.modality,source:state.liveHeader.source || (state.serial?'Live serial':'Live WebSocket'),detail:'Timestamp-preserving rolling preview · up to 20 s',
    fs:frame.fs,channels:frame.channels,channel_types:frame.channel_types,channel_units:frame.channel_units,
    values:frame.channels.map((_,c)=>Float64Array.from(state.liveRows,row=>row[c])),units:new Set(frame.channel_units).size===1?frame.channel_units[0]:'per channel',
    timestamps:relative,source_timestamps:allRawTimes?state.liveSourceTimestamps.slice():null,
    events:state.liveEvents.map(event=>({...event,time:event.time-origin})),synthetic:frame.synthetic,streaming:true,
    meta:{format:'neuroscope.stream/1',reader:'Timestamped live bridge',reference:state.liveHeader.reference||'unspecified',stream_header:{...state.liveHeader},
      channel_types_verified:!frame.channel_types.some(type=>['unknown','misc','exg'].includes(type.toLowerCase())),regular_sampling:regular,
      original_clock:state.liveHeader.clock||'unspecified',time_origin:origin,timing:state.liveHeader.timing,
      source_timestamps_scope:allRawTimes?'One raw timestamp per retained sample':'Raw timestamps were not supplied for the entire retained buffer',
      applied_clock_correction_seconds:allCorrections?state.liveCorrections.slice():null,
      received_samples:state.totalSamples,retained_samples:state.liveRows.length,is_preview:state.totalSamples>state.liveRows.length,preview_max_seconds:20,preview_max_samples:maxSamples,
      sequence_start_of_latest_chunk:message.sequence??null,expected_next_sample_index:state.expectedSequence,
      timestamps_source:'per-sample acquisition timestamps',warnings} };
  if (!state.liveStarted) { setData(data,true); state.liveStarted=true; }
  else { state.data=IO.validateTimeseries(data); state.ref='original'; state.filter='none'; state.detrend=false; state.notch=false; }
  liveStatus(frame.synthetic?'Live synthetic demonstration':regular?'Live acquisition preview':'Live irregular stream',true);
  if (!state.liveTimer) state.liveTimer=setTimeout(()=>{
    state.liveTimer=null; $('refSelect').value='original'; $('filterSelect').value='none'; $('detrendCheck').checked=false; $('notchCheck').checked=false;
    state.eventLabel=state.data.events.some(event=>event.label===state.eventLabel)?state.eventLabel:state.data.events[0]?.label||null;
    applyProcessing(false); updateControls(); updateStats();
  },180);
}
async function connectSerial() {
  if (!('serial' in navigator)) return notify('Web Serial requires a compatible secure-context browser. Use the WebSocket bridge if unavailable.');
  try {
    const fs = Number($('serialFs').value), channels = $('serialChannels').value.split(',').map(x => x.trim()), units = $('serialUnits').value.trim(), modality = $('serialModality').value.trim(), baudRate = Number($('serialBaud').value);
    if (!(fs > 0) || !channels.length || channels.some(x => !x) || !units || !modality || !(baudRate > 0)) throw new Error('Declare the sample rate, channels, units, modality and baud rate first.');
    const port = await navigator.serial.requestPort(); await port.open({ baudRate }); beginLive(); state.serial = port;
    state.liveHeader = { fs, channels, units, channel_types: channels.map(() => modality.toLowerCase()), modality, timestamp_unit: 's', source: 'Mapped Web Serial', clock: 'Device-provided seconds', reference: 'unspecified' };
    liveStatus('Live serial · waiting for samples', true); closeModal();
    const reader = port.readable.getReader(); state.serialReader = reader; const decoder = new TextDecoder(); let buffer = '', sequence = 0;
    try {
      while (state.live) {
        const { value, done } = await reader.read(); if (done) break;
        buffer += decoder.decode(value, { stream: true });
        if (buffer.length > 65536) throw new Error('Serial line exceeds maximum length.');
        const lines = buffer.split('\n'); buffer = lines.pop();
        for (const line of lines) {
          const parts = line.replace(/\r$/, '').split(',');
          if (parts.length !== channels.length + 1) throw new Error('Serial line does not match timestamp + declared channel columns.');
          const timestamp = IO.numeric(parts[0], 'serial timestamp'), samples = [parts.slice(1).map((v, i) => IO.numeric(v, `serial channel ${channels[i]}`))];
          ingestLive({ type: 'samples', samples, timestamps: [timestamp], sequence: sequence++ });
        }
      }
    } finally { reader.releaseLock(); state.serialReader = null; }
  } catch (error) { disconnectLive(false); if ($('liveError')) $('liveError').textContent = error.message; else notify('Serial paused: ' + error.message); }
}

function canvasSize(){const c=$('chartCanvas'),r=c.getBoundingClientRect(),dpr=Math.min(2,devicePixelRatio||1),w=Math.max(360,r.width),h=Math.max(300,r.height);c.width=Math.round(w*dpr);c.height=Math.round(h*dpr);const ctx=c.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);return{c,ctx,w,h}}

function label(ctx,text,x,y,size=11,ink=color.muted,align='left'){ctx.fillStyle=ink;ctx.font=`${size}px 'DM Sans', sans-serif`;ctx.textAlign=align;ctx.fillText(String(text),x,y)}

function grid(ctx,w,h,x=56,y=35,r=w-22,b=h-35,nx=6,ny=5){ctx.lineWidth=1;ctx.strokeStyle=color.grid;ctx.beginPath();for(let i=0;i<=nx;i++){const xx=x+(r-x)*i/nx;ctx.moveTo(xx,y);ctx.lineTo(xx,b)}for(let i=0;i<=ny;i++){const yy=y+(b-y)*i/ny;ctx.moveTo(x,yy);ctx.lineTo(r,yy)}ctx.stroke();return{x,y,r,b}}

function mix(v,a,b){return Math.min(b,Math.max(a,v))}

function lerp(a,b,t){return a+(b-a)*t}

function rgba(c,a){if(!/^#/.test(c))return c;return`rgba(${parseInt(c.slice(1,3),16)},${parseInt(c.slice(3,5),16)},${parseInt(c.slice(5,7),16)},${a})`}

function prep(ctx,w,h){ctx.fillStyle=color.bg;ctx.fillRect(0,0,w,h);const grad=ctx.createLinearGradient(0,0,w,h);grad.addColorStop(0,'#10223833');grad.addColorStop(1,'#0c192600');ctx.fillStyle=grad;ctx.fillRect(0,0,w,h)}

function blank(msg){$('chartEmpty').hidden=false;$('chartEmpty').textContent=msg}

function heatColor(v){v=mix(v,-1,1);if(v<0){const t=-v;return`rgb(${Math.round(20+45*t)},${Math.round(52+48*t)},${Math.round(79+150*t)})`}return`rgb(${Math.round(27+210*v)},${Math.round(60+95*(1-v))},${Math.round(76+20*(1-v))})`}

function rounded(ctx,x,y,w,h,r,fill,stroke){ctx.beginPath();ctx.roundRect(x,y,w,h,r);if(fill)ctx.fill();if(stroke)ctx.stroke()}

function sampleForRange(arr,limit){if(arr.length<=limit)return arr;const out=[];const step=Math.ceil(arr.length/limit);for(let i=0;i<arr.length;i+=step)out.push(arr[i]);return out}

function sampleTime(index, p = state.processed) { return p.timestamps ? p.timestamps[index] : index / p.fs; }
function traceBounds(p) {
  const n = p.values[0].length, last = sampleTime(n - 1, p), begin = Math.min(state.offset || 0, last), end = state.window ? Math.min(last, begin + state.window) : last;
  let start = 0, finish = n;
  if (p.timestamps) {
    while (start < n - 1 && p.timestamps[start] < begin) start++;
    finish = start + 1; while (finish < n && p.timestamps[finish] <= end) finish++;
  } else {
    start = Math.max(0, Math.min(n - 2, Math.floor(begin * p.fs)));
    finish = state.window ? Math.min(n, Math.floor(end * p.fs) + 1) : n;
  }
  if (finish - start < 2) { start = Math.max(0, start - 1); finish = Math.min(n, start + 2); }
  const timeStart = sampleTime(start, p), timeEnd = sampleTime(finish - 1, p);
  return { start, count: finish - start, seconds: Math.max(Number.EPSILON, timeEnd - timeStart), timeStart, timeEnd };
}
function arrayBounds(p) { const bounds = traceBounds(p); return [bounds.start, bounds.start + bounds.count]; }
function render() {
  if (state.printing) return;
  const { ctx, w, h } = canvasSize(); prep(ctx, w, h); $('chartEmpty').hidden = true;
  const formatsPanel = $('formatsPanel'); formatsPanel.hidden = state.view !== 'formats';
  $('chartCanvas').hidden = state.view === 'formats';
  document.querySelector('.chart-watermark').hidden = state.view === 'formats';
  $('savePng').disabled = state.view === 'formats'; $('saveSvg').disabled = state.view === 'formats';
  try {
    if (state.view === 'formats') { formatsPanel.innerHTML = tableOfFormats() + '<button class="button-ghost" id="formatsCheck">Inspect installed readers</button>'; $('formatsCheck').onclick = showFormatInfo; return; }
    if (state.artifact) {
      blank(`Interpreted ${state.artifact.kind} artifact. Its named axes and metadata are available in the import report. A dedicated renderer is not implemented; it has not been forced into a signal chart.`); return;
    }
    if (state.view === 'mri') { if (state.volume) drawMRI(ctx, w, h, state.volume); else blank('Import an image volume through the scientific reader to preserve its affine, scaling and spatial units.'); return; }
    if (!state.processed) { blank('Choose a compatible time-series recording or explore the synthetic demonstration.'); return; }
    if (['spectral','erp','loom','topo'].includes(state.view) && !regularSignal()) { blank('This recording contains irregular or discontinuous sample times. These analyses need explicit, documented resampling or segmentation; raw timestamps remain available in Signal explorer.'); return; }
    switch (state.view) {
      case 'spectral': drawSpectral(ctx, w, h); break;
      case 'erp': drawERP(ctx, w, h); break;
      case 'topo': drawTopography(ctx, w, h); break;
      case 'connectivity': drawConnectivity(ctx, w, h); break;
      case 'loom': drawLoom(ctx, w, h); break;
      case 'processing': drawPipeline(ctx, w, h); break;
      default: drawTraces(ctx, w, h, state.view === 'overview');
    }
  } catch (error) { blank(error.message); }
  finally { updateContext(); }
}
function drawTraces(ctx, w, h, overview) {
  const p = state.processed, bounds = traceBounds(p), count = Math.min(overview ? 7 : 10, p.channels.length), first = Math.max(0, Math.min(p.channels.length - count, state.channel - Math.floor(count / 2)));
  const g = grid(ctx, w, h, Math.min(112, w * .22), 40, w - 22, h - 49, 8, count);
  for (let j = 0; j <= 8; j++) label(ctx, fmt(bounds.timeStart + j * bounds.seconds / 8, 4) + 's', lerp(g.x, g.r, j / 8), h - 28, 9, color.muted, 'center');
  for (let k = 0; k < count; k++) {
    const id = k + first, data = p.values[id], segment = data.subarray(bounds.start, bounds.start + bounds.count), range = sampleForRange(segment, 10000);
    let amplitude = 0; for (const value of range) amplitude = Math.max(amplitude, Math.abs(value));
    const visibleRange = amplitude, scale = amplitude > 0 ? amplitude * 1.15 : 1;
    const rowHeight = (g.b - g.y) / count, cy = g.y + (k + .5) * rowHeight;
    label(ctx, p.channels[id].slice(0, 15), g.x - 9, cy - 2, 10, id === state.channel ? color.mint : color.muted, 'right');
    label(ctx, '±' + fmt(visibleRange) + ' ' + p.channel_units[id], g.x - 9, cy + 11, 8, color.muted, 'right');
    ctx.strokeStyle = id === state.channel ? color.mint : '#70afd0'; ctx.lineWidth = id === state.channel ? 1.6 : 1.1; ctx.globalAlpha = id === state.channel ? 1 : .75;
    ctx.beginPath();
    const step = Math.max(1, Math.floor(bounds.count / Math.max(1, (g.r - g.x) * 2)));
    let started = false, previousTime = null;
    for (let i = bounds.start; i < bounds.start + bounds.count; i += step) {
      const time = sampleTime(i, p), x = g.x + (time - bounds.timeStart) / bounds.seconds * (g.r - g.x), y = cy - data[i] / scale * rowHeight * .4;
      const gap = previousTime !== null && p.timestamps && Number.isFinite(p.fs) && time - previousTime > step * 1.8 / p.fs;
      if (!started || gap) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      started = true; previousTime = time;
    }
    ctx.stroke(); ctx.globalAlpha = 1;
  }
  for (const event of state.data.events) {
    const rel = (event.time - bounds.timeStart) / bounds.seconds; if (rel < 0 || rel > 1) continue;
    const x = lerp(g.x, g.r, rel); ctx.strokeStyle = '#9f81ecaa'; ctx.setLineDash([4, 6]); ctx.beginPath(); ctx.moveTo(x, g.y); ctx.lineTo(x, g.b); ctx.stroke(); ctx.setLineDash([]);
    label(ctx, event.label.slice(0, 20), x + 3, g.y + 12, 9, color.purple);
  }
  label(ctx, 'Per-channel amplitude normalization · scroll to move through time', g.x, h - 9, 9, color.muted);
}
function selectedComparableChannels(max = 3) {
  const p = state.processed, unit = p.channel_units[state.channel];
  return [state.channel, ...p.channels.map((_, i) => i).filter(i => i !== state.channel && p.channel_units[i] === unit)].slice(0, max);
}
function drawSpectral(ctx, w, h) {
  const p = state.processed, ids = selectedComparableChannels(), bounds = arrayBounds(p), unit = p.channel_units[state.channel], maxHz = Math.min(60, p.fs / 2);
  const curves = ids.map(i => IO.welch(p.values[i].subarray(...bounds), p.fs, 2 ** Math.ceil(Math.log2(p.fs * 2))));
  const top = { x: 67, y: 45, r: w - 30, b: h * .45 }, bottom = { x: 67, y: h * .60, r: w - 30, b: h - 46 };
  let min = Infinity, max = -Infinity;
  curves.forEach(curve => curve.power.forEach((power, k) => {
    if (curve.frequencies[k] > 0 && curve.frequencies[k] <= maxHz && power > 0) { const db = 10 * Math.log10(power); min = Math.min(min, db); max = Math.max(max, db); }
  }));
  if (!Number.isFinite(min) || !Number.isFinite(max)) { blank('This window has zero spectral power.'); return; }
  min = Math.floor(min / 10) * 10; max = Math.ceil(max / 10) * 10; if (max <= min) max = min + 10;
  grid(ctx, w, h, top.x, top.y, top.r, top.b, 6, 4);
  for (let j = 0; j <= 4; j++) label(ctx, fmt(min + (max - min) * j / 4), top.x - 8, lerp(top.b, top.y, j / 4) + 3, 9, color.muted, 'right');
  const cols = [color.mint, color.purple, color.blue];
  curves.forEach((curve, k) => {
    ctx.strokeStyle = cols[k]; ctx.lineWidth = k ? 1.3 : 2; ctx.beginPath(); let started = false;
    curve.power.forEach((power, j) => {
      if (curve.frequencies[j] > maxHz) return;
      const x = lerp(top.x, top.r, curve.frequencies[j] / maxHz), db = power > 0 ? 10 * Math.log10(power) : min, y = lerp(top.b, top.y, mix((db - min) / (max - min), 0, 1));
      if (!started) ctx.moveTo(x, y); else ctx.lineTo(x, y); started = true;
    }); ctx.stroke(); label(ctx, p.channels[ids[k]], top.r - k * 78, top.y + 13, 10, cols[k], 'right');
  });
  for (let j = 0; j <= 6; j++) label(ctx, fmt(maxHz * j / 6) + 'Hz', lerp(top.x, top.r, j / 6), top.b + 15, 9, color.muted, 'center');
  label(ctx, `Welch PSD · dB re 1 ${unit}²/Hz`, top.x, top.y - 15, 10, color.mint);
  drawSpectrogram(ctx, p.values[state.channel].subarray(...bounds), p.fs, bottom, unit);
  label(ctx, `Hann-window spectrogram · ${p.channels[state.channel]}`, bottom.x, bottom.y - 17, 10, color.mint);
}
function drawSpectrogram(ctx, data, fs, g, unit) {
  if (data.length < 8) return;
  const N = 2 ** Math.floor(Math.log2(Math.min(data.length, Math.max(16, Math.min(512, fs))))), hop = Math.max(1, Math.ceil((data.length - N + 1) / 90));
  const tiles = [], maxHz = Math.min(60, fs / 2); let min = Infinity, max = -Infinity, bins = null;
  for (let start = 0; start + N <= data.length; start += hop) {
    const spectrum = IO.welch(data.subarray(start, start + N), fs, N, N);
    bins = Array.from(spectrum.frequencies).map((f, i) => [f, i]).filter(([f]) => f <= maxHz);
    const row = bins.map(([, i]) => spectrum.power[i] > 0 ? 10 * Math.log10(spectrum.power[i]) : null);
    row.forEach(v => { if (v !== null) { min = Math.min(min, v); max = Math.max(max, v); } }); tiles.push(row);
  }
  if (!tiles.length || !Number.isFinite(min)) return;
  const cw = (g.r - g.x) / tiles.length, rh = (g.b - g.y) / bins.length;
  for (let c = 0; c < tiles.length; c++) for (let r = 0; r < bins.length; r++) {
    ctx.fillStyle = tiles[c][r] === null ? '#0b1828' : heatColor(2 * (tiles[c][r] - min) / (max - min || 1) - 1);
    ctx.fillRect(g.x + c * cw, g.b - (r + 1) * rh, cw + .3, rh + .3);
  }
  const actualMax = bins.at(-1)[0];
  for (let i = 0; i <= 4; i++) label(ctx, fmt(actualMax * i / 4) + 'Hz', g.x - 8, lerp(g.b, g.y, i / 4) + 3, 9, color.muted, 'right');
  label(ctx, `${fmt(min)} to ${fmt(max)} dB re 1 ${unit}²/Hz · ${fmt(fs / N)} Hz/bin`, g.x, g.b + 19, 9, color.muted);
}
function drawERP(ctx, w, h) {
  const p = state.processed, events = state.data.events.filter(e => e.label === state.eventLabel), pre = Math.round(.2 * p.fs), post = Math.round(.65 * p.fs), N = pre + post + 1;
  if (pre < 1 || !events.length) { blank('Select one event class with valid timing to compute event-locked averages.'); return; }
  if (state.filter !== 'none' || state.notch) { blank('Causal preview filtering alters response latency. Return the filters to None before using the ERP preview.'); return; }
  const tracks = [];
  for (const id of selectedComparableChannels()) {
    const mean = new Float64Array(N); let complete = 0;
    for (const event of events) {
      const center = Math.round(event.time * p.fs), start = center - pre;
      if (start < 0 || start + N > p.values[id].length) continue;
      const values = p.values[id]; let baseline = 0; for (let j = 0; j < pre; j++) baseline += values[start + j]; baseline /= pre;
      for (let j = 0; j < N; j++) mean[j] += values[start + j] - baseline;
      complete++;
    }
    if (complete) { for (let j = 0; j < N; j++) mean[j] /= complete; tracks.push({ id, mean, count: complete }); }
  }
  if (!tracks.length) { blank('No complete epochs: each event needs 200 ms before and 650 ms after. Boundary events are excluded and the plotted trial count is explicit.'); return; }
  const g = grid(ctx, w, h, 76, 52, w - 30, h - 65, 8, 6); let magnitude = 0;
  for (const track of tracks) for (const v of track.mean) magnitude = Math.max(magnitude, Math.abs(v)); magnitude = magnitude ? magnitude * 1.15 : 1;
  const cols = [color.mint, color.purple, color.blue];
  tracks.forEach((track, k) => {
    ctx.beginPath(); ctx.strokeStyle = cols[k]; ctx.lineWidth = k ? 1.6 : 2.2;
    track.mean.forEach((v, i) => { const x = lerp(g.x, g.r, i / (N - 1)), y = (g.y + g.b) / 2 - v / magnitude * (g.b - g.y) * .48; if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y); }); ctx.stroke();
    label(ctx, `${p.channels[track.id]} · ${track.count} trials`, g.r - k * 115, g.y - 17, 10, cols[k], 'right');
  });
  for (let j = 0; j <= 6; j++) label(ctx, fmt(magnitude - 2 * magnitude * j / 6), g.x - 9, lerp(g.y, g.b, j / 6) + 3, 9, color.muted, 'right');
  const zero = lerp(g.x, g.r, pre / (N - 1)); ctx.strokeStyle = color.purple; ctx.setLineDash([5, 4]); ctx.beginPath(); ctx.moveTo(zero, g.y); ctx.lineTo(zero, g.b); ctx.stroke(); ctx.setLineDash([]);
  for (let j = 0; j <= 8; j++) label(ctx, Math.round((-pre + (N - 1) * j / 8) * 1000 / p.fs) + 'ms', lerp(g.x, g.r, j / 8), g.b + 17, 9, color.muted, 'center');
  label(ctx, `${p.channel_units[state.channel]} · ${state.eventLabel} · baseline −200 to 0 ms · descriptive mean`, g.x, h - 15, 10, color.muted);
}

function scalpCoordinates() {
  const d = state.data;
  if (!d) return [];
  if (d.synthetic) return d.channels.map((name, index) => positions[name] ? { index, name, xy: positions[name] } : null).filter(Boolean);
  if (d.meta.channel_types_verified === false || !Array.isArray(d.meta.coordinates)) return [];
  const entries = d.meta.coordinates.filter(point => point.frame === 'head' && point.unit === 'm' && Array.isArray(point.xyz) && point.xyz.length === 3 && point.xyz.every(Number.isFinite));
  const selected = entries.map(point => ({ ...point, index: d.channels.indexOf(point.name) })).filter(point => point.index >= 0 && d.channel_types[point.index].toLowerCase() === 'eeg');
  let radius = 0; for (const point of selected) radius = Math.max(radius, Math.hypot(point.xyz[0], point.xyz[1]));
  return radius > 0 ? selected.map(point => ({ index: point.index, name: point.name, xy: [point.xyz[0] / radius * .92, point.xyz[1] / radius * .92] })) : [];
}
function drawTopography(ctx, w, h) {
  const p = state.processed, points = scalpCoordinates();
  if (points.length < 5 || new Set(points.map(point => p.channel_units[point.index])).size !== 1) {
    blank('This scalp view needs at least five explicitly typed EEG electrodes with compatible voltage units and known head-frame coordinates. Labels alone are not treated as measured electrode positions. Import geometry through the scientific reader.'); return;
  }
  const bounds = traceBounds(p), start = bounds.start + Math.floor(bounds.count * .4), length = Math.min(Math.max(1, Math.round(.15 * p.fs)), p.values[0].length - start);
  const values = points.map(point => { let sum = 0; for (let i = start; i < start + length; i++) sum += p.values[point.index][i]; return sum / length; });
  const magnitude = values.reduce((max, v) => Math.max(max, Math.abs(v)), 0) || 1, unit = p.channel_units[points[0].index];
  const cx = w * .36, cy = h * .5, radius = Math.min(w * .25, h * .33), resolution = 86, cell = radius * 2 / resolution;
  for (let row = 0; row < resolution; row++) for (let col = 0; col < resolution; col++) {
    const x = -1 + (col + .5) * 2 / resolution, y = 1 - (row + .5) * 2 / resolution;
    if (x * x + y * y > 1) continue;
    let numerator = 0, denominator = 0;
    points.forEach((point, i) => { const weight = 1 / ((point.xy[0] - x) ** 2 + (point.xy[1] - y) ** 2 + .02); numerator += weight * values[i]; denominator += weight; });
    ctx.fillStyle = heatColor(numerator / denominator / magnitude); ctx.fillRect(cx - radius + col * cell, cy - radius + row * cell, cell + .5, cell + .5);
  }
  ctx.strokeStyle = '#9bafbd'; ctx.lineWidth = 1.8; ctx.beginPath(); ctx.arc(cx, cy, radius, 0, 2 * Math.PI); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(cx - radius * .14, cy - radius); ctx.lineTo(cx, cy - radius * 1.15); ctx.lineTo(cx + radius * .14, cy - radius); ctx.stroke();
  for (const point of points) {
    const x = cx + point.xy[0] * radius, y = cy - point.xy[1] * radius;
    ctx.fillStyle = color.text; ctx.beginPath(); ctx.arc(x, y, 2.7, 0, Math.PI * 2); ctx.fill();
    if (point.index === state.channel || ['Cz','Fp1','O1'].includes(point.name)) label(ctx, point.name, x + 5, y - 5, 9, color.text);
  }
  const rx = w * .77, top = Math.max(110, h * .32), bottom = Math.min(h - 125, h * .65);
  label(ctx, 'SENSOR VOLTAGE', rx, 72, 11, color.mint, 'center'); label(ctx, `${(length / p.fs * 1000).toFixed(0)} ms mean`, rx, 95, 11, color.muted, 'center');
  label(ctx, '+' + fmt(magnitude) + ' ' + unit, rx, top - 9, 12, color.red, 'center');
  const gradient = ctx.createLinearGradient(0, top, 0, bottom); gradient.addColorStop(0, heatColor(1)); gradient.addColorStop(.5, heatColor(0)); gradient.addColorStop(1, heatColor(-1));
  ctx.fillStyle = gradient; ctx.fillRect(rx - 10, top, 20, Math.max(30, bottom - top)); label(ctx, '−' + fmt(magnitude) + ' ' + unit, rx, bottom + 22, 12, color.blue, 'center');
  label(ctx, `${points.length} mapped EEG sensors`, rx, h - 73, 11, color.text, 'center');
  label(ctx, state.data.synthetic ? 'Illustrative scalp layout' : 'Source head coordinates · XY projection', w / 2, h - 35, 10, color.muted, 'center');
  label(ctx, 'Inverse-distance interpolation · schematic head outline · not source localization', w / 2, h - 15, 9, color.muted, 'center');
}
function drawConnectivity(ctx, w, h) {
  const p = state.processed, count = Math.min(18, p.channels.length), side = Math.min(w - 115, h - 110), cell = side / count, x = (w - side) / 2, y = 43, bounds = arrayBounds(p);
  const slices = p.values.slice(0, count).map(arr => arr.subarray(...bounds));
  for (let row = 0; row < count; row++) for (let col = 0; col < count; col++) {
    const r = IO.pearson(slices[row], slices[col]); ctx.fillStyle = r === null ? '#354255' : heatColor(r); ctx.fillRect(x + col * cell + .5, y + row * cell + .5, cell - 1, cell - 1);
  }
  for (let i = 0; i < count; i++) {
    label(ctx, p.channels[i].slice(0, 8), x - 8, y + (i + .65) * cell, Math.min(10, cell * .6), color.muted, 'right');
    ctx.save(); ctx.translate(x + i * cell + cell * .5, y + side + 11); ctx.rotate(-Math.PI / 3); label(ctx, p.channels[i].slice(0, 8), 0, 0, Math.min(10, cell * .6), color.muted); ctx.restore();
  }
  label(ctx, `Exact Pearson r · first ${count} channels · ${bounds[1] - bounds[0]} samples`, w / 2, 24, 10, color.mint, 'center');
  label(ctx, '−1 blue   0 dark   +1 warm   ·   constant channels grey / undefined', w / 2, h - 12, 9, color.muted, 'center');
}
function drawLoom(ctx, w, h) {
  const p = state.processed;
  if (!electrophysiologyTypes() || p.fs < 64) { blank('The current Evidence Loom uses electrophysiological frequency bands. It requires explicitly typed EEG/iEEG with at least 64 Hz sampling. It is not applied to fMRI, fNIRS or an unspecified physiological signal.'); return; }
  const nfft = Math.min(4096, 2 ** Math.ceil(Math.log2(p.fs * 2))), n = p.values[0].length;
  if (n < nfft) { blank(`This view needs at least ${(nfft / p.fs).toFixed(2)} seconds to estimate its low-frequency bands without zero-padding. Choose a longer recording window.`); return; }
  const bands = [['δ',1,4],['θ',4,8],['α',8,13],['β',13,30],['γ',30,55]].filter(([, lo, hi]) => hi <= p.fs / 2), ids = Array.from({ length: Math.min(9, p.channels.length) }, (_, i) => i);
  const columns = Math.max(1, Math.min(36, Math.floor(n / nfft))), totalRows = bands.length * ids.length, left = 66, top = 34, right = w - 25, bottom = h - 54, rh = (bottom - top) / totalRows, cw = (right - left) / columns;
  const starts = Array.from({ length: columns }, (_, c) => columns === 1 ? 0 : Math.round(c * (n - nfft) / (columns - 1)));
  const spectra = ids.map(id => starts.map(start => IO.welch(p.values[id].subarray(start, start + nfft), p.fs, nfft, nfft)));
  for (let band = 0; band < bands.length; band++) for (let channel = 0; channel < ids.length; channel++) {
    const [, lo, hi] = bands[band];
    const row = spectra[channel].map(spectrum => {
      let power = 0; for (let k = 0; k < spectrum.power.length; k++) if (spectrum.frequencies[k] >= lo && spectrum.frequencies[k] < hi) power += spectrum.power[k] * spectrum.resolution;
      return power > 0 ? Math.log10(power) : null;
    });
    const finite = row.filter(v => v !== null), mean = finite.length ? finite.reduce((s, v) => s + v, 0) / finite.length : 0, sd = finite.length ? Math.sqrt(finite.reduce((s, v) => s + (v - mean) ** 2, 0) / finite.length) : 0;
    const normalized = row.map(v => v === null ? null : sd ? mix((v - mean) / (2 * sd), -1, 1) : 0), rowId = band * ids.length + channel;
    for (let col = 0; col < columns; col++) {
      const value = normalized[col], x = left + col * cw, y = top + rowId * rh;
      ctx.fillStyle = value === null ? '#354255' : heatColor(value); ctx.fillRect(x + .5, y + .5, cw - 1, rh - 1);
      if (col > 0 && col < columns - 1 && value !== null && Math.abs(value) > .48 && Math.sign(value) === Math.sign(normalized[col - 1]) && Math.sign(value) === Math.sign(normalized[col + 1])) {
        ctx.fillStyle = '#e8ffefbb'; ctx.beginPath(); ctx.arc(x + cw / 2, y + rh / 2, Math.min(2.3, Math.max(1, rh * .2)), 0, Math.PI * 2); ctx.fill();
      }
    }
    label(ctx, p.channels[channel].slice(0, 7), left - 8, top + (rowId + .7) * rh, Math.min(9, Math.max(7, rh * .7)), color.muted, 'right');
    if (channel === 0) { label(ctx, bands[band][0], left - 53, top + (rowId + ids.length / 2) * rh, 14, color.mint); ctx.strokeStyle = '#40576c'; ctx.beginPath(); ctx.moveTo(left, top + rowId * rh); ctx.lineTo(right, top + rowId * rh); ctx.stroke(); }
  }
  for (let col = 0; col < columns; col++) if (columns <= 7 || col % Math.ceil(columns / 6) === 0 || col === columns - 1) label(ctx, fmt((starts[col] + nfft / 2) / p.fs, 3) + 's', left + (col + .5) * cw, bottom + 16, 9, color.muted, 'center');
  label(ctx, 'BAND × CHANNEL', left, 20, 9, color.mint); label(ctx, 'WINDOW CENTER TIME →', right, 20, 9, color.mint, 'right');
  label(ctx, `${fmt(nfft / p.fs)} s windows · color = within-row deviation · dot = local three-window persistence`, w / 2, h - 13, 9, color.muted, 'center');
}
function drawPipeline(ctx, w, h) {
  const p = state.processed, d = state.data, left = 55, right = w - 28, stageWidth = (right - left) / 4;
  const stages = [['01','ACQUIRE',d.meta.format || 'Input'],['02','REFERENCE',state.ref],['03','DETREND',state.detrend ? 'Enabled' : 'Bypassed'],['04','FILTER',state.filter === 'none' ? 'None' : state.filter + ' Hz']];
  stages.forEach((stage, i) => {
    const x = left + i * stageWidth, width = stageWidth - 12;
    ctx.fillStyle = i === 0 ? '#123540' : '#14263a'; ctx.strokeStyle = i === 0 ? '#509789' : '#36516a'; rounded(ctx, x, 35, width, 99, 10, true, true);
    label(ctx, stage[0], x + 11, 59, 10, color.mint); label(ctx, stage[1], x + 11, 83, 11, color.text); label(ctx, String(stage[2]).slice(0, Math.floor(width / 6)), x + 11, 108, 10, color.muted);
  });
  const bounds = traceBounds(p), g = grid(ctx, w, h, left, 185, right, h - 48, 8, 4), original = d.values[state.channel], processed = p.values[state.channel];
  let magnitude = 0; for (let i = bounds.start; i < bounds.start + bounds.count; i++) magnitude = Math.max(magnitude, Math.abs(original[i]), Math.abs(processed[i])); magnitude = magnitude ? magnitude * 1.1 : 1;
  for (const [array, col] of [[original, color.purple], [processed, color.mint]]) {
    ctx.beginPath(); ctx.strokeStyle = col; ctx.lineWidth = 1.6; const steps = Math.min(bounds.count, 2000);
    for (let j = 0; j < steps; j++) { const i = bounds.start + Math.floor(j * (bounds.count - 1) / (steps - 1)), x = lerp(g.x, g.r, (sampleTime(i, p) - bounds.timeStart) / bounds.seconds), y = (g.y + g.b) / 2 - array[i] / magnitude * (g.b - g.y) * .46; if (j) ctx.lineTo(x, y); else ctx.moveTo(x, y); } ctx.stroke();
  }
  label(ctx, `${p.channels[state.channel]} · ±${fmt(magnitude)} ${p.channel_units[state.channel]}`, left, 165, 11, color.text);
  label(ctx, 'Original (purple) and display derivative (mint) · shared amplitude scale', left, h - 17, 10, color.muted);
}
function drawMRI(ctx, w, h, volume) {
  const [nx, ny, nz, nt] = volume.dims, meta = volume.meta || {}, affine = volume.affine;
  const anatomy = meta.orientation_verified === true && meta.oblique !== true && JSON.stringify(volume.orientation) === '["R","A","S"]';
  const spacing = Array.isArray(affine) && affine.length === 4 ? [0,1,2].map(c => Math.hypot(affine[0][c], affine[1][c], affine[2][c])) : [1,1,1];
  const planes = [{ name: anatomy ? 'AXIAL' : 'K VOXEL PLANE', a:nx,b:ny,dx:spacing[0],dy:spacing[1] },{ name: anatomy ? 'CORONAL' : 'J VOXEL PLANE',a:nx,b:nz,dx:spacing[0],dy:spacing[2] },{ name: anatomy ? 'SAGITTAL' : 'I VOXEL PLANE',a:ny,b:nz,dx:spacing[1],dy:spacing[2] }];
  let min = Infinity, max = -Infinity, unknown = 0;
  const offset = volume.volume * nx * ny * nz;
  for (let i = offset; i < offset + nx * ny * nz; i++) { const v = volume.values[i]; if (Number.isFinite(v)) { min = Math.min(min, v); max = Math.max(max, v); } else unknown++; }
  if (!Number.isFinite(min)) { blank('This volume has no finite voxels.'); return; }
  const paneWidth = (w - 65) / 3, availableHeight = h - 150, middleX = Math.floor(nx / 2), middleY = Math.floor(ny / 2), z = volume.slice, t = volume.volume;
  planes.forEach((plane, j) => {
    const pixelScale = Math.min(paneWidth / (plane.a * plane.dx), availableHeight / (plane.b * plane.dy));
    const width = plane.a * plane.dx * pixelScale, height = plane.b * plane.dy * pixelScale, x = 18 + j * (paneWidth + 10) + (paneWidth - width) / 2, y = 64 + (availableHeight - height) / 2, dx = width / plane.a, dy = height / plane.b;
    for (let yy = 0; yy < plane.b; yy++) for (let xx = 0; xx < plane.a; xx++) {
      let vx,vy,vz;
      if (j === 0) { vx = xx; vy = plane.b - 1 - yy; vz = z; }
      else if (j === 1) { vx = xx; vy = middleY; vz = plane.b - 1 - yy; }
      else { vx = middleX; vy = xx; vz = plane.b - 1 - yy; }
      const value = volume.values[vx + vy * nx + vz * nx * ny + t * nx * ny * nz];
      if (!Number.isFinite(value)) ctx.fillStyle = '#733c62';
      else { const intensity = Math.round(mix((value - min) / (max - min || 1), 0, 1) * 235 + 10); ctx.fillStyle = `rgb(${intensity},${intensity},${intensity})`; }
      ctx.fillRect(x + xx * dx, y + yy * dy, dx + .4, dy + .4);
    }
    label(ctx, plane.name, 20 + j * (paneWidth + 10), 32, 10, color.mint);
    label(ctx, `${plane.a} × ${plane.b} · voxel aspect preserved`, 20 + j * (paneWidth + 10), 48, 8, color.muted);
    if (anatomy) { label(ctx, j === 2 ? 'P' : 'L', x - 4, y + height / 2, 9, color.muted, 'right'); label(ctx, j === 2 ? 'A' : 'R', x + width + 4, y + height / 2, 9, color.muted); }
  });
  label(ctx, `Scaled intensity ${fmt(min)} to ${fmt(max)}${unknown ? ' · non-finite voxels pink' : ''}`, w / 2, h - 52, 10, color.text, 'center');
  label(ctx, `K slice ${z + 1}/${nz} · loaded volume ${t + 1}/${nt} · scroll / arrow keys`, w / 2, h - 32, 10, color.muted, 'center');
  label(ctx, anatomy ? 'Header-defined RAS+ orientation · no activation or tissue inference' : 'Voxel planes · anatomical orientation unverified or oblique', w / 2, h - 12, 9, color.muted, 'center');
}
function updateContext() {
  const d = state.data, v = state.volume;
  let lines;
  if (d) lines = [['Reader', d.meta.reader || 'Browser'],['Units', d.units],['Reference', state.ref === 'original' ? referenceSummary(d.meta.reference) : state.ref],['Time basis', regularSignal() ? 'Regular / declared rate' : 'Actual irregular timestamps'],['Loaded window', `${d.values[0].length.toLocaleString()} samples · ${fmt(recordingDuration())} s`],['Preview processing',processingSummary()],['Source scope',d.meta.is_preview || d.meta.window?.is_preview ? 'Bounded preview · details in import report' : 'Loaded source window']];
  else if (v) lines = [['Reader',v.meta.reader || 'Scientific reader'],['Voxel shape',v.dims.join(' × ')],['Orientation',v.meta.orientation_verified ? (v.orientation || []).join(' / ') + (v.meta.oblique ? ' · oblique' : '') : 'Unverified anatomical axes'],['Spatial units',v.meta.spatial_unit || 'Unspecified']];
  else lines = [['Artifact',state.artifact?.kind || 'No input'],['Interpretation','See import report']];
  $('analysisContext').innerHTML = lines.map(([key,value]) => `<div class="context-line"><span>${escapeHtml(key)}</span><b>${escapeHtml(value)}</b></div>`).join('');
  const notes = { loom:'Within-row band power and neighboring-window persistence describe this recording only. They are not significance, replication evidence or a validated scientific conclusion.',
    mri:'Header scaling and coordinate orientation are preserved by the reader. A fourth dimension does not establish BOLD fMRI. Motion correction, registration and GLM are separate methods.',
    connectivity:'Pairwise correlation is descriptive. Common reference, volume conduction and artifact can create associations. Grey cells are undefined for constant channels.',
    topo: d?.synthetic ? 'This demo uses an illustrative sensor layout. Imported data require explicit scalp electrode types and known head-frame geometry.' : 'The map uses source head-frame coordinates projected onto XY. The outline and interpolation are schematic, not a source reconstruction.',
    erp:'Averages use one selected event class, complete epochs and a pre-event baseline. Trial count is explicit; uncertainty tests and artifact rejection are not provided.' };
  $('researchNotes').textContent = notes[state.view] || (d?.meta?.warnings?.[0] || v?.meta?.warnings?.[0] || 'Original data remain unchanged. Verify reader provenance, source units and acquisition metadata in the interpretation report.');
}
function init() {
  for (const button of document.querySelectorAll('[data-view]')) button.onclick = () => switchPage(button.dataset.view);
  $('importBtn').onclick = () => showImport(); $('uploadArea').onclick = () => showImport(); $('helpBtn').onclick = showHelp; $('methodBtn').onclick = showHelp;
  $('importReportBtn').onclick = showImportReport; $('closeModal').onclick = closeModal;
  $('modalLayer').onclick = event => { if (event.target === $('modalLayer')) closeModal(); };
  $('exportBtn').onclick = showExport; $('savePng').onclick = exportPNG; $('saveSvg').onclick = exportSVG;
  $('liveBtn').onclick = showLive; $('quickStream').onclick = showLive; $('stopLive').onclick = () => disconnectLive(true);
  const loadDemo = () => { state.importedFiles = []; setData(generateDemo()); notify('Synthetic demonstration loaded.'); };
  $('demoButton').onclick = loadDemo; $('loadDemoSide').onclick = loadDemo;
  for (const id of ['fileInput','folderInput']) $(id).onchange = event => { const files = Array.from(event.target.files); if (files.length) handleFiles(files); event.target.value = ''; };
  $('channelSelect').onchange = event => { state.channel = Number(event.target.value); render(); };
  $('windowSelect').onchange = event => { state.window = Number(event.target.value); state.offset = 0; render(); };
  $('eventSelect').onchange = event => { state.eventLabel = event.target.value; render(); };
  $('applyBtn').onclick = syncControls;
  $('chartCanvas').addEventListener('wheel', event => {
    if (state.view === 'mri' && state.volume) { event.preventDefault(); state.volume.slice = mix(state.volume.slice + (event.deltaY > 0 ? 1 : -1), 0, state.volume.dims[2] - 1); render(); }
    else if (state.processed && !['formats','topo','loom','connectivity'].includes(state.view)) { event.preventDefault(); state.offset = mix(state.offset + (event.deltaY > 0 ? 1 : -1) * Math.max(.1, state.window * .2), 0, Math.max(0, recordingDuration() - (state.window || recordingDuration()))); render(); }
  }, { passive:false });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') closeModal();
    if (event.key === 'Tab' && !$('modalLayer').classList.contains('hidden')) {
      const focusable = Array.from($('modalLayer').querySelectorAll('button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea,a[href],summary')).filter(element => element.offsetParent !== null);
      if (focusable.length && event.shiftKey && document.activeElement === focusable[0]) { event.preventDefault(); focusable.at(-1).focus(); }
      else if (focusable.length && !event.shiftKey && document.activeElement === focusable.at(-1)) { event.preventDefault(); focusable[0].focus(); }
    }
    if (['INPUT','TEXTAREA','SELECT'].includes(event.target.tagName)) return;
    if (state.view === 'mri' && state.volume && ['ArrowLeft','ArrowRight'].includes(event.key)) { event.preventDefault(); state.volume.volume = mix(state.volume.volume + (event.key === 'ArrowRight' ? 1 : -1), 0, state.volume.dims[3] - 1); render(); }
  });
  window.addEventListener('resize', () => requestAnimationFrame(render));
  window.addEventListener('beforeprint', () => { updateContext(); state.printing = true; });
  window.addEventListener('afterprint', () => { state.printing = false; render(); });
  document.addEventListener('dragover', event => event.preventDefault());
  document.addEventListener('drop', event => { if (event.target.closest('.modal')) return; event.preventDefault(); if (event.dataTransfer.files.length) handleFiles(event.dataTransfer.files); });
  setData(generateDemo()); switchPage('overview');
}
window.addEventListener('DOMContentLoaded', init);
