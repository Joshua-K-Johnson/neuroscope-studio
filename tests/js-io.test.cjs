const { test } = require('node:test');
const assert = require('node:assert/strict');
const IO = require('../io.js');
const meta = { modality: 'EEG', units: 'µV' };

test('quoted table labels and explicit time units preserve physical samples', () => {
  const d = IO.parseDelimited('time_ms,"Fz, frontal",Cz\r\n0,12.25,-3\r\n4,-2,4\r\n8,3,6\r\n', meta);
  assert.deepEqual(d.channels, ['Fz, frontal', 'Cz']);
  assert.equal(d.fs, 250); assert.equal(d.units, 'µV');
  assert.deepEqual(Array.from(d.values[0]), [12.25, -2, 3]);
  assert.deepEqual(d.timestamps, [0, .004, .008]);
});
test('seconds and milliseconds agree, but unknown time-unit labels are not guessed', () => {
  const d = IO.parseDelimited('time_s,Cz\n5,1\n5.01,2\n5.02,3', meta);
  assert.ok(Math.abs(d.fs - 100) < 1e-9); assert.equal(d.meta.time_origin, 5);
  assert.throws(() => IO.parseDelimited('time,Cz\n0,1\n1,2', meta), /time units/i);
  assert.throws(() => IO.parseDelimited('time_ms,Cz\n0,1\n4,2', { ...meta, time_unit:'s' }), /conflict/);
});
test('rate, units, modality and channel layout cannot be fabricated', () => {
  assert.throws(() => IO.parseDelimited('Cz\n1\n2', meta), /sampling rate/i);
  assert.throws(() => IO.parseDelimited('time_s,Cz\n0,1\n1,2', { modality:'EEG' }), /channel_units/);
  assert.throws(() => IO.parseDelimited('time_s,Cz\n0,1\n1,2', { units:'V' }), /modality/);
  assert.throws(() => IO.parseJSON('{"fs":250,"units":"V","type":"EEG","channels":["Cz"],"values":[[1,2,3]]}'), /layout/);
  assert.throws(() => IO.parseDelimited('1,2\n3,4', { ...meta, fs:100 }), /headerless/);
});
test('missing/malformed data are rejected without dropping rows or coercing null to zero', () => {
  assert.throws(() => IO.parseDelimited('time_s,Cz\n0,1\n1,\n2,3', meta), /Missing/);
  assert.throws(() => IO.parseDelimited('time_s,Cz\n0,1\n1,2,4', meta), /fields/);
  assert.throws(() => IO.parseDelimited('time_s,Cz\n0,1\n1,NaN', meta), /Non-finite/);
  assert.throws(() => IO.parseDelimited('time_s,Cz\n0,1\n0,2', meta), /increasing/);
  assert.throws(() => IO.parseRecords('a,b\n"unclosed,2', ','), /Unclosed/);
  assert.throws(() => IO.parseJSON('{"fs":10,"units":"V","type":"EEG","channels":["Cz"],"samples":[[1],[null]]}'), /non-numeric/);
});
test('irregular sampling stays irregular with original times and no invented rate', () => {
  const d = IO.parseDelimited('time_s,Cz\n10,1\n10.01,2\n10.04,3', meta);
  assert.equal(d.meta.regular_sampling, false); assert.equal(d.fs, null);
  assert.ok(Math.abs(d.timestamps[2] - .04) < 1e-10); assert.equal(d.meta.time_origin, 10);
  assert.ok(d.meta.warnings.some(x => /no implicit resampling/.test(x)));
});
test('declared sampling rate cannot contradict timestamps', () => {
  assert.throws(() => IO.parseDelimited('time_s,Cz\n0,1\n.004,2\n.008,3', { ...meta, fs: 100 }), /conflicts/);
});
test('JSON does not infer array orientation or discard channel tails', () => {
  const d = IO.parseJSON(JSON.stringify({ fs: 250, units:'V', modality:'EEG', channels:['Fz','Cz'], orientation:'channels_first', values:[[1,2,3],[4,5,6]] }));
  assert.deepEqual(Array.from(d.values[1]), [4,5,6]);
  assert.throws(() => IO.validateTimeseries({ fs:250, units:'V', type:'EEG', channels:['Fz','Cz'], values:[[1,2],[4,5,6]] }), /lengths differ/);
  assert.throws(() => IO.parseJSON(JSON.stringify({ fs:250, units:'V', modality:'EEG', channels:['Cz'], samples:[[1],[2]] }), { fs:500 }), /conflicts/);
});
test('mixed channel units and types are preserved individually', () => {
  const d = IO.parseJSON(JSON.stringify({ fs:100, modality:'mixed', channels:['EEG','PPG'], channel_units:['V','a.u.'], channel_types:['eeg','ppg'], samples:[[1e-6,350],[2e-6,400]] }));
  assert.equal(d.units,'per channel'); assert.deepEqual(d.channel_units,['V','a.u.']);
  assert.deepEqual(d.channel_types,['eeg','ppg']); assert.equal(d.values[0][1],2e-6);
});
test('Welch PSD integrates a sinusoid to its known mean-square voltage', () => {
  const fs = 256, a = Float64Array.from({length:4096},(_,i)=>2*Math.sin(2*Math.PI*16*i/fs));
  const spectrum = IO.welch(a, fs, 256);
  const integral = spectrum.power.reduce((sum,v)=>sum+v,0)*spectrum.resolution;
  assert.ok(Math.abs(integral-2)<.001, `Expected 2 V², got ${integral}`);
  const peak = Array.from(spectrum.power).indexOf(Math.max(...spectrum.power)); assert.equal(spectrum.frequencies[peak],16);
});
test('PSD DC and Nyquist endpoints are not erroneously doubled', () => {
  const dc = IO.welch(new Float64Array(256).fill(7),256,256); assert.equal(dc.power.reduce((a,b)=>a+b,0),0);
  const signal = Float64Array.from({length:2048},(_,i)=>i%2?1:-1), nyq = IO.welch(signal,256,256);
  assert.ok(Math.abs(nyq.power.reduce((s,v)=>s+v,0)*nyq.resolution-1)<.001);
});
test('correlation uses full sample moments and handles zero variance honestly', () => {
  assert.equal(IO.pearson([1,2,3],[2,4,6]),1); assert.equal(IO.pearson([1,2,3],[6,4,2]),-1);
  assert.equal(IO.pearson([1,1,1],[2,3,4]),null);
});
test('live header is retained, timestamps are distinct from arrival time, invalid values rejected', () => {
  const header = IO.parseLiveHeader({ type:'header', fs:250, channels:['Cz'], channel_units:['µV'], channel_types:['eeg'], modality:'EEG', synthetic:true, clock:'monotonic' });
  const frame = IO.liveFrame({ type:'samples', samples:[[1],[2]], timestamps:[350,350.004], timestamp:999 }, header);
  assert.deepEqual(frame.timestamps,[350,350.004]); assert.equal(frame.synthetic,true); assert.equal(header.clock,'monotonic');
  assert.throws(()=>IO.liveFrame({samples:[[1],[NaN]],timestamps:[0,.004]},header),/Non-finite/);
  assert.throws(()=>IO.liveFrame({samples:[[1],[2]],timestamps:[0]},header),/count/);
  assert.throws(()=>IO.liveFrame({samples:[[1,2]],timestamps:[0]},header),/width/);
});

test('explicit table column selection does not interpret categorical fields as samples',()=>{
  const d=IO.parseDelimited('time_s,Cz,condition\n0,1,rare\n.01,2,common'.replaceAll('\\n','\n'),{...meta,signal_columns:['Cz']});
  assert.deepEqual(d.channels,['Cz']);assert.deepEqual(Array.from(d.values[0]),[1,2]);
  assert.throws(()=>IO.parseDelimited('time_s,Cz\n0,1\n.01,2'.replaceAll('\\n','\n'),{...meta,signal_columns:['time_s']}),/excluding/);
});
test('source-declared irregular null rate stays null even in a locally uniform preview',()=>{
  const d=IO.validateTimeseries({type:'eye_tracking',fs:null,channels:['gaze'],units:'px',values:[[1,2,3]],timestamps:[0,.01,.02],meta:{regular_sampling:false}});
  assert.equal(d.fs,null);assert.equal(d.meta.regular_sampling,false);
  const roundtrip=IO.parseJSON(JSON.stringify({...d,values:[[1,2,3]],time_unit:'s'}));assert.equal(roundtrip.fs,null);
});
test('declared sample-first JSON is transposed once and invalid live orientation is rejected',()=>{
  const d=IO.parseJSON(JSON.stringify({orientation:'samples_first',channels:['Fz','Cz'],fs:100,units:'V',type:'EEG',values:[[1,4],[2,5],[3,6]]}));
  assert.deepEqual(Array.from(d.values[0]),[1,2,3]);assert.deepEqual(Array.from(d.values[1]),[4,5,6]);assert.equal(d.orientation,'channels_first');
  assert.throws(()=>IO.parseLiveHeader({orientation:'channels_first'}),/samples_first/);
  assert.throws(()=>IO.parseLiveHeader({schema:'neuroscope.stream/2'}),/Unsupported/);
});
