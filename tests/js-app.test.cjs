// Application runtime smoke tests. Numeric correctness is covered separately in js-io.
// This lightweight DOM does not replace browser/UI inspection.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const IO = require('../io.js');
function fixture() {
  const elements = new Map();
  const classList = () => { const set = new Set(['hidden']); return { add(x){set.add(x)},remove(x){set.delete(x)},contains(x){return set.has(x)},toggle(x, force){if(force===undefined)force=!set.has(x);if(force)set.add(x);else set.delete(x)} }; };
  const context2d = new Proxy({}, { get(target,key) {
    if(key==='createLinearGradient')return ()=>({addColorStop(){}});
    if(key==='measureText')return value=>({width:String(value).length*6});
    return key in target ? target[key] : ()=>{};
  }, set(target,key,value){target[key]=value;return true;} });
  class Element {
    constructor(id='') {this.id=id;this.value='';this.children=[];this.options=[];this.dataset={};this.hidden=false;this.checked=false;this.classList=classList();this.parentElement={hidden:false};this.tagName='DIV';this.isConnected=true;this.offsetParent={};this._html='';this.textContent='';}
    get innerHTML(){return this._html} set innerHTML(x){this._html=x;this.children=[];this.options=[];}
    appendChild(node){this.children.push(node);this.options.push(node);return node}
    replaceChildren(...nodes){this.children=nodes}
    remove(){} focus(){document.activeElement=this} click(){} addEventListener(){} setAttribute(key,value){this[key]=value} querySelectorAll(){return[]} scrollIntoView(){}
    getBoundingClientRect(){return{width:900,height:450}}
    getContext(){return context2d} toDataURL(){return'data:image/png;base64,'} toBlob(fn){fn(new Blob(['fixture']))}
  }
  const nav = ['overview','signals','spectral','erp','topo','connectivity','loom','mri','processing','formats'].map(view=>{const e=new Element();e.dataset.view=view;return e});
  const document = {
    activeElement:null, body:new Element('body'),
    getElementById(id){if(!elements.has(id))elements.set(id,new Element(id));return elements.get(id)},
    createElement(){return new Element()}, createTextNode(text){return{textContent:text}},
    querySelectorAll(selector){return selector==='[data-view]'?nav:[]},
    querySelector(selector){return this.getElementById(selector)}, addEventListener(){}
  };
  const ctx = vm.createContext({ NSIO:IO, document, window:{addEventListener(){}}, navigator:{}, location:{hostname:'localhost',port:'8766',origin:'http://localhost:8766'},
    console, URL, Blob, TextDecoder, Uint8Array, Float64Array, Float32Array, setTimeout(){return 1},clearTimeout(){},requestAnimationFrame(fn){fn()},devicePixelRatio:1 });
  vm.runInContext(fs.readFileSync(require.resolve('../app.js'),'utf8'),ctx);
  return {ctx, document, run:code=>vm.runInContext(code,ctx)};
}
test('synthetic demonstration runs every implemented signal view without runtime errors',()=>{
  const {run,document} = fixture();run('init()');
  assert.equal(document.getElementById('metricChannels').textContent,32);
  for(const view of ['overview','signals','spectral','erp','topo','connectivity','loom','processing']){
    run(`switchPage('${view}')`);
    assert.equal(document.getElementById('chartEmpty').hidden,true,`${view}: ${document.getElementById('chartEmpty').textContent}`);
  }
});
test('real CSV units stay unchanged and unsupported geometry/unknown rates are gated',()=>{
  const {run,document}=fixture();run('init()');
  run(String.raw`setData(IO.parseDelimited('time_s,Cz\n0,0.00001\n.004,0.00002\n.008,0.00003',{modality:'EEG',units:'V'}));`);
  assert.equal(run('state.processed.values[0][0]'),1e-5);
  run(`switchPage('topo')`);assert.equal(document.getElementById('chartEmpty').hidden,false);assert.match(document.getElementById('chartEmpty').textContent,/head-frame/);
  run(String.raw`setData(IO.parseDelimited('time_s,Cz\n0,1\n.004,2\n.020,3',{modality:'EEG',units:'µV'}));switchPage('spectral')`);
  assert.equal(document.getElementById('chartEmpty').hidden,false);assert.match(document.getElementById('chartEmpty').textContent,/irregular/);
});
test('processing does not overwrite acquisition samples and Cz subtraction uses unmodified reference',()=>{
  const {run}=fixture();run('init()');
  run(`setData({type:'EEG',source:'calibrated fixture',fs:100,units:'V',channels:['Fz','Cz'],channel_types:['eeg','eeg'],values:[[1,2,3],[4,5,6]],meta:{channel_types_verified:true}});state.ref='cz';applyProcessing(false);`);
  assert.deepEqual(Array.from(run('state.processed.values[0]')),[-3,-3,-3]);
  assert.deepEqual(Array.from(run('state.processed.values[1]')),[0,0,0]);
  assert.deepEqual(Array.from(run('state.data.values[0]')),[1,2,3]);
});
test('mixed ECG and EEG cannot be accidentally common-average referenced',()=>{
  const {run}=fixture();run('init()');
  run(`setData({type:'mixed',source:'mixed fixture',fs:100,units:'V',channels:['Fz','ECG'],channel_types:['eeg','ecg'],values:[[1,2],[4,5]]});`);
  assert.equal(run('referenceEligible()'),false);
  assert.throws(()=>run(`state.ref='average';applyProcessing(false)`),/compatible|typed voltage/);
});
test('live demo identity and acquisition timestamps survive header + sample messages',()=>{
  const {run}=fixture();run('init();beginLive()');
  run(`ingestLive({type:'header',fs:250,channels:['Cz'],channel_units:['µV'],channel_types:['eeg'],modality:'EEG',synthetic:true,clock:'monotonic'});ingestLive({type:'samples',samples:[[2],[3],[4]],timestamps:[10,10.004,10.008],sequence:0});`);
  assert.equal(run('state.data.synthetic'),true);assert.equal(run('state.data.meta.time_origin'),10);assert.equal(run('state.data.meta.original_clock'),'monotonic');
  assert.deepEqual(Array.from(run('state.data.values[0]')),[2,3,4]);
  assert.throws(()=>run(`ingestLive({type:'samples',samples:[[2]],timestamps:[10.004],sequence:1})`),/backward|repeated/);
});

test('bridge sequence numbers count sample rows and preserve gaps without filling samples',()=>{
  const {run}=fixture();run('init();beginLive()');
  run(`ingestLive({type:'header',schema:'neuroscope.stream/1',fs:100,channels:['Cz'],units:'V',channel_types:['eeg'],modality:'EEG',clock:'device'});ingestLive({type:'samples',samples:[[1],[2],[3]],timestamps:[10,10.01,10.02],sequence:0});ingestLive({type:'samples',samples:[[4],[5]],timestamps:[10.03,10.04],sequence:3});`);
  assert.equal(run('state.expectedSequence'),5);assert.equal(run('state.streamWarnings.length'),0);
  run(`ingestLive({type:'samples',samples:[[8],[9]],timestamps:[10.07,10.08],sequence:7});`);
  assert.equal(run('state.data.values[0].length'),7);assert.equal(run('state.expectedSequence'),9);
  assert.match(run('state.data.meta.warnings.join(" ")'),/expected sample 5, received 7/);assert.equal(run('regularSignal()'),false);
  assert.throws(()=>run(`ingestLive({type:'samples',samples:[[9],[10]],timestamps:[10.09,10.10],sequence:8})`),/overlapping/);
});
test('irregular numeric live data keep null rate and all retained source clocks and inline events',()=>{
  const {run,document}=fixture();run('init();beginLive()');
  run(`ingestLive({type:'header',schema:'neuroscope.stream/1',fs:null,channels:['gaze'],units:'px',channel_types:['eyegaze'],modality:'eye_tracking',clock:'lsl-local',source_id:'eye-1',irregular:true});ingestLive({type:'samples',samples:[[1],[2]],timestamps:[100,100.01],source_timestamps:[99,99.01],time_correction_seconds:1,sequence:0,events:[{time:100.01,label:'target'}]});ingestLive({type:'samples',samples:[[3],[4]],timestamps:[100.04,100.05],source_timestamps:[99.04,99.05],time_correction_seconds:1,sequence:2});`);
  assert.equal(run('state.data.fs'),null);assert.equal(run('state.data.meta.regular_sampling'),false);
  assert.deepEqual(Array.from(run('state.data.source_timestamps')),[99,99.01,99.04,99.05]);
  assert.deepEqual(Array.from(run('state.data.meta.applied_clock_correction_seconds')),[1,1,1,1]);
  assert.equal(run('state.data.events[0].label'),'target');assert.ok(Math.abs(run('state.data.events[0].time')-.01)<1e-9);
  assert.equal(run('state.data.meta.stream_header.source_id'),'eye-1');
  run(`applyProcessing(false);switchPage('signals')`);assert.equal(document.getElementById('chartEmpty').hidden,true);
  run(`switchPage('spectral')`);assert.equal(document.getElementById('chartEmpty').hidden,false);
});
test('live source and clock identity cannot change after even one accepted row',()=>{
  const {run}=fixture();run('init();beginLive()');
  run(`ingestLive({type:'header',fs:100,channels:['Cz'],units:'V',modality:'EEG',clock:'device',source_id:'one'});ingestLive({samples:[[1]],timestamps:[10],sequence:0});`);
  for(const [key,value] of [['clock','other'],['source_id','two'],['board_id',2],['irregular',true]]) assert.throws(()=>run(`ingestLive({type:'header',${key}:${JSON.stringify(value)}})`),/changed mid-recording/);
});
test('marker report preserves raw string fields and its separate clock',()=>{
  const {run}=fixture();run('init();beginLive()');
  run(`ingestLive({type:'header',schema:'neuroscope.stream/1',fs:null,channels:['text','class'],units:'unknown',channel_types:['marker','marker'],modality:'Events',marker_stream:true,clock:'lsl-local',source_id:'markers'});ingestLive({type:'markers',timestamps:[500,501],source_timestamps:[499,500],time_correction_seconds:1,sequence:0,marker_samples:[['hello | world','rare'],['你好','common']],events:[{time:500,label:'hello | world | rare'},{time:501,label:'你好 | common'}]});`);
  assert.equal(run('state.data'),null);assert.equal(run('state.artifact.kind'),'events');
  assert.deepEqual(JSON.parse(run('JSON.stringify(state.artifact.marker_fields)')),[['hello | world','rare'],['你好','common']]);
  assert.deepEqual(Array.from(run('state.artifact.source_timestamps')),[499,500]);assert.equal(run('state.artifact.events[1].time'),1);
  assert.equal(run('sessionJSON().artifact.meta.stream_header.source_id'),'markers');
});
test('all typed backend models retain their axes in report view instead of becoming continuous EEG',()=>{
  const {run}=fixture();run('init()');
  for(const kind of ['surface','grayordinates','events','tractogram','epochs','evoked','spikes','multidimensional']){
    run(`acceptReaderResult({kind:'${kind}',payload:{named_axes:['trial','channel','time']}})`);
    assert.equal(run('state.artifact.kind'),kind);assert.equal(run('state.data'),null);
    assert.deepEqual(Array.from(run('sessionJSON().artifact.payload.named_axes')),['trial','channel','time']);
  }
  assert.throws(()=>run(`acceptReaderResult({kind:'unknown'})`),/unrecognized/);
});
test('derivative session export roundtrip keeps actual reference and values without claiming to include source arrays',()=>{
  const {run,document}=fixture();run('init()');
  run(`setData({type:'EEG',source:'calibrated fixture',fs:100,units:'V',channels:['Fz','Cz'],channel_types:['eeg','eeg'],values:[[1,2,3],[4,5,6]],meta:{channel_types_verified:true,reference:{kind:'acquisition',name:'FCz'}}});state.ref='cz';applyProcessing(false);`);
  const exported=JSON.parse(run('JSON.stringify(sessionJSON())'));
  assert.deepEqual(exported.data.values,[[-3,-3,-3],[0,0,0]]);assert.equal(exported.data.meta.reference.name,'Cz');assert.equal(exported.data.meta.acquisition_reference.name,'FCz');
  assert.equal(exported.processing.source_values_included,false);assert.equal(exported.processing.original_preserved_in_workspace,true);
  assert.match(document.getElementById('analysisContext').innerHTML,/Cz reference/);
  const imported=IO.parseJSON(JSON.stringify(exported));assert.deepEqual(Array.from(imported.values[0]),[-3,-3,-3]);assert.equal(imported.meta.reference.name,'Cz');
  assert.equal(run('state.data.values[0][0]'),1);
});
test('volume contract preserves signed intensities and explicit masks but rejects coerced numeric values',()=>{
  const {run}=fixture();run('init()');
  run(`acceptReaderResult({kind:'volume',volume:{dims:[2,2,1],values:[-3,0,4,null],orientation:null,meta:{orientation_verified:false,modality:'MRI'}}});`);
  assert.equal(run('state.volume.values[0]'),-3);assert.equal(run('Number.isNaN(state.volume.values[3])'),true);
  assert.throws(()=>run(`setVolume({dims:[1,1,2],values:[false,1]})`),/finite numbers/);
  assert.throws(()=>run(`setVolume({dims:[1,1,1,1,2],values:[1]})`),/shape/);
});
