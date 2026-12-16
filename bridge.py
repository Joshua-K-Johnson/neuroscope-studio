#!/usr/bin/env python3
"""Local live preview. Run --demo, --list-lsl, --lsl --name NAME, or --brainflow --board-id ID.
Install live extras: pip install -e '.[live]'. Keep a vendor/XDF recording as source of truth.
"""
import argparse
import asyncio
import json
import math
import random
import time
import websockets


def arguments(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    m = p.add_mutually_exclusive_group(required=True)
    for mode in ('demo', 'lsl', 'list-lsl', 'brainflow'):
        m.add_argument('--' + mode, action='store_true')
    p.add_argument('--name')
    p.add_argument('--source-id')
    p.add_argument('--port', type=int, default=8765)
    p.add_argument('--fs', type=float, default=250, help='Synthetic source rate only')
    p.add_argument('--board-id', type=int)
    p.add_argument('--preset', type=int, default=0)
    p.add_argument('--units', help='Confirmed BrainFlow voltage unit; no hardware default')
    p.add_argument('--channel-types', help='Comma-separated actual sensor types for BrainFlow source rows')
    p.add_argument('--serial-port', default='')
    p.add_argument('--ip-address', default='')
    p.add_argument('--ip-port', type=int, default=0)
    p.add_argument('--mac-address', default='')
    p.add_argument('--allow-origin', action='append', default=[])
    a = p.parse_args(argv)
    if a.brainflow and a.board_id is None:
        p.error('--brainflow requires --board-id (-1 is the synthetic board)')
    if not 0 < a.fs <= 100000 or not 1 <= a.port <= 65535:
        p.error('Invalid sample rate or port')
    return a


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def header(labels, fs, units, kinds, source, clock, synthetic=False, **extra):
    if not labels or not len(labels) == len(units) == len(kinds):
        raise ValueError('Inconsistent channel metadata')
    if len(set(labels)) != len(labels) or any(not isinstance(v,str) or not v.strip() for v in labels+units+kinds):
        raise ValueError('Channel labels must be unique; labels, units and types must be nonempty strings')
    if fs is not None and (not math.isfinite(fs) or fs <= 0):
        raise ValueError('Sampling rate must be positive or null for irregular events')
    return dict(type='header', schema='neuroscope.stream/1', channels=labels, fs=fs,
                channel_units=units, channel_types=kinds,
                units=units[0] if len(set(units)) == 1 else 'mixed',
                modality=kinds[0].upper() if len(set(kinds)) == 1 else 'mixed',
                source=source, clock=clock, synthetic=synthetic,
                orientation='samples_first', reference='unknown', **extra)


async def synthetic(ws, fs):
    labels = ['Fp1', 'Fp2', 'F3', 'F4', 'C3', 'Cz', 'C4', 'Pz', 'O1', 'O2']
    await ws.send(encode(header(labels, fs, ['µV']*len(labels), ['eeg']*len(labels),
                               'Synthetic demonstration', 'source_monotonic_seconds', True)))
    count, step, start, rng = 0, max(1, round(fs*.08)), time.monotonic(), random.Random(103)
    while True:
        times = [(count+i)/fs for i in range(step)]
        rows = [[14*math.sin(2*math.pi*(8.2+.1*c)*t+c/5)
                 + 5*math.sin(2*math.pi*20*t)+rng.gauss(0,2) for c in range(len(labels))]
                for t in times]
        await ws.send(encode(dict(type='samples', samples=rows,
            timestamps=[start+t for t in times], sequence=count, synthetic=True)))
        count += step
        await asyncio.sleep(max(0, start+count/fs-time.monotonic()))


def lsl_metadata(info):
    labels, units, kinds = [], [], []
    item = info.desc().child('channels').child('channel')
    for i in range(info.channel_count()):
        labels.append(item.child_value('label') or f'CH{i+1}')
        units.append(item.child_value('unit') or 'unknown')
        kinds.append((item.child_value('type') or info.type() or 'misc').lower())
        item = item.next_sibling()
    return labels, units, kinds


async def list_lsl():
    from pylsl import resolve_streams
    streams = await asyncio.to_thread(resolve_streams, 2.)
    print(encode({'streams': [dict(name=s.name(), source_id=s.source_id(), stream_type=s.type(),
        channel_count=s.channel_count(), nominal_srate=s.nominal_srate()) for s in streams]}))


async def from_lsl(ws, args):
    from pylsl import StreamInlet, resolve_streams, cf_string
    streams = await asyncio.to_thread(resolve_streams, 3.)
    if args.name:
        streams = [s for s in streams if s.name() == args.name]
    if args.source_id:
        streams = [s for s in streams if s.source_id() == args.source_id]
    if len(streams) != 1:
        raise ValueError(f'Found {len(streams)} matching streams. Run --list-lsl then use an exact --name/--source-id.')
    inlet = StreamInlet(streams[0], max_buflen=30, processing_flags=0)
    try:
        info = await asyncio.to_thread(inlet.info)
        labels, units, kinds = lsl_metadata(info)
        fs = float(info.nominal_srate())
        is_marker = info.channel_format() == cf_string or info.type().lower() in ('marker', 'markers', 'events')
        await ws.send(encode(header(labels, fs if fs > 0 else None, units, kinds, info.name(),
            'lsl_receiver_local_clock_seconds', source_id=info.source_id(), irregular=fs <= 0,
            marker_stream=is_marker, timing={'correction':'raw timestamps + inlet offset',
            'dejittered':False, 'cross_device_validation':'required'})))
        sequence, offset = 0, await asyncio.to_thread(inlet.time_correction, 5.)
        next_correction = time.monotonic()+5
        while True:
            rows, stamps = await asyncio.to_thread(inlet.pull_chunk, timeout=.25, max_samples=256)
            if time.monotonic() >= next_correction:
                offset = await asyncio.to_thread(inlet.time_correction, 2.)
                next_correction = time.monotonic()+5
            if not rows:
                await asyncio.sleep(.01)
                continue
            if len(rows) != len(stamps) or any(len(row) != len(labels) for row in rows):
                raise ValueError('LSL sample rows or timestamps do not match header dimensions')
            corrected = [float(t)+float(offset) for t in stamps]
            msg = dict(type='markers' if is_marker else 'samples', timestamps=corrected,
                       source_timestamps=[float(t) for t in stamps], time_correction_seconds=float(offset),
                       sequence=sequence)
            if is_marker:
                # Display labels are convenient, but delimiters can occur in
                # the source text; preserve field boundaries independently.
                msg['marker_samples'] = rows
                msg['events'] = [dict(time=t, label=' | '.join(map(str,row))) for t,row in zip(corrected,rows)]
            else:
                msg['samples'] = [[float(v) for v in row] for row in rows]
            sequence += len(rows)
            await ws.send(encode(msg))
    finally:
        inlet.close_stream()


async def from_brainflow(ws, args):
    from brainflow.board_shim import BoardShim, BrainFlowInputParams
    params = BrainFlowInputParams()
    for key in ('serial_port','ip_address','ip_port','mac_address'):
        setattr(params, key, getattr(args,key))
    board = BoardShim(args.board_id, params)
    desc = BoardShim.get_board_descr(args.board_id, args.preset)
    row_kinds = {}
    for kind in ('eeg','ecg','emg','eog'):
        for row in desc.get(kind+'_channels', []):
            row_kinds.setdefault(row, []).append(kind)
    indices = list(row_kinds)
    kinds = [('eeg' if args.board_id == -1 else
              ('exg' if len(set(row_kinds[row])) > 1 else row_kinds[row][0])) for row in indices]
    labels = [f'{kind.upper()}{i+1}' for i,kind in enumerate(kinds)]
    if args.channel_types:
        declared = [s.strip().lower() for s in args.channel_types.split(',')]
        if len(declared) != len(indices) or any(not t for t in declared):
            raise ValueError('--channel-types must identify every selected source row')
        kinds = declared
    units = ['µV' if args.board_id == -1 else (args.units or 'unknown')]*len(indices)
    if not indices:
        raise ValueError('Preset has no electrophysiology channels. Auxiliary sensor presets need a unit-aware adapter.')
    eeg_names = desc.get('eeg_names','').split(',')
    if len(eeg_names) == len(indices) and all(t == 'eeg' for t in kinds):
        labels = eeg_names
    fs, stamp_row, mark_row = float(desc['sampling_rate']), int(desc['timestamp_channel']), desc.get('marker_channel')
    await asyncio.to_thread(board.prepare_session)
    try:
        await asyncio.to_thread(board.start_stream, 450000)
        await ws.send(encode(header(labels, fs, units, kinds,
            f'BrainFlow board {args.board_id}', 'brainflow_unix_seconds', args.board_id == -1,
            board_id=args.board_id, preset=args.preset, source_rows=indices,
            channel_type_candidates=[row_kinds[row] for row in indices],
            unit_source='synthetic board' if args.board_id == -1 else ('user mapping' if args.units else 'unknown'),
            excluded_auxiliary_fields=[k for k in desc if k.endswith('_channels')
                and k not in ('eeg_channels','ecg_channels','emg_channels','eog_channels')],
            timing={'cross_device_synchronization':'not established', 'timestamp_origin':'device_or_host_board_dependent'})))
        count = 0
        while True:
            data = await asyncio.to_thread(board.get_board_data, None, args.preset)
            if data.shape[1]:
                stamps = data[stamp_row].tolist()
                events = [] if mark_row is None else [dict(time=stamps[i],label=str(v))
                    for i,v in enumerate(data[int(mark_row)]) if v != 0]
                await ws.send(encode(dict(type='samples', samples=data[indices].T.tolist(), timestamps=stamps,
                    sequence=count, events=events, synthetic=args.board_id == -1)))
                count += data.shape[1]
            await asyncio.sleep(.08)
    finally:
        if board.is_prepared():
            try:
                board.stop_stream()
            finally:
                board.release_session()


async def main(argv=None):
    a = arguments(argv)
    if a.list_lsl:
        await list_lsl()
        return
    origins = [None, 'http://localhost:8766', 'http://127.0.0.1:8766',
               'https://joshua-k-johnson.github.io', *a.allow_origin]
    async def handle(ws):
        try:
            if a.demo:
                await synthetic(ws,a.fs)
            elif a.lsl:
                await from_lsl(ws,a)
            else:
                await from_brainflow(ws,a)
        except websockets.ConnectionClosed:
            pass
        except Exception as exc:
            try:
                await ws.send(encode(dict(type='error',message=str(exc))))
            finally:
                await ws.close(code=1011,reason='Acquisition failed')
    async with websockets.serve(handle,'127.0.0.1',a.port,origins=origins,max_size=2**22):
        print(f'Live preview at ws://127.0.0.1:{a.port}; localhost acquisition only',flush=True)
        await asyncio.Future()

if __name__ == '__main__':
    asyncio.run(main())
