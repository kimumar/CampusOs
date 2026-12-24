"""Bounded response body reader for optional discovery only. No stale fallback."""
from time import monotonic


def bounded_read(response,cap,check,*,deadline_seconds=25,clock=monotonic):
    if type(cap) is not int or not 1<=cap<=6_000_000:raise ValueError('Invalid response cap')
    # Content-Length is advisory: always enforce the streamed byte count too.
    getheader=getattr(response,'getheader',None)
    headers=getattr(response,'headers',None)
    length=getheader('Content-Length') if callable(getheader) else (headers.get('Content-Length') if headers is not None else None)
    if length is not None:
        value=str(length).strip()
        if not value.isascii() or not value.isdecimal() or len(value)>12 or int(value)>cap:
            raise ValueError('Invalid or oversized Content-Length')
    end=clock()+deadline_seconds
    body=bytearray();last_check=clock();check()
    reserve=getattr(check,'reserve_response',None)
    # Reserve the full possible body plus the overflow detection byte, not an
    # untrusted Content-Length. An interrupted read keeps its reservation.
    if callable(reserve):reserve(cap+1)
    read=getattr(response,'read1',None) or response.read
    while True:
        now=clock()
        if now>=end:raise TimeoutError('Response deadline exceeded')
        if now-last_check>=1:check();last_check=now
        chunk=read(min(65536,cap+1-len(body)))
        if clock()>=end:raise TimeoutError('Response deadline exceeded')
        if not isinstance(chunk,bytes):raise ValueError('Invalid response bytes')
        if not chunk:break
        body.extend(chunk)
        if len(body)>cap:raise ValueError('Response exceeds safety size limit')
    check()
    return bytes(body)


def bounded_model_body(response, cap, *, deadline_seconds=25, clock=monotonic, check=lambda:None):
    """Bound actual streamed HTTP bodies without accepting partial or oversized JSON.
    A single blocking socket operation is still bounded by its transport timeout.
    """
    if callable(getattr(response,'read1',None)):
        try:return bounded_read(response,cap,check,deadline_seconds=deadline_seconds,clock=clock)
        except ValueError as exc:raise ValueError('Response too large or invalid') from exc
    # Compatibility with nonstreaming transport adapters/test doubles.
    check();start=clock();data=response.read(cap+1)
    if clock()-start>=deadline_seconds:raise TimeoutError('Model body deadline exceeded')
    if not isinstance(data,bytes) or len(data)>cap:raise ValueError('Response too large or invalid')
    check();return data


MODEL_STREAM_WIRE_CAP = 262144
MODEL_STREAM_FRAME_CAP = 65536
MODEL_STREAM_PART_CAP = 8192
MODEL_STREAM_FRAME_COUNT = 512


def bounded_model_stream(response, model, cap, check, *, deadline_seconds=25, clock=monotonic, allow_incomplete_terminal=False):
    """Collect Ollama NDJSON privately; never publish a partial model draft.

    The one existing admission lease remains held by the caller. An authority
    change, deadline, invalid record or incomplete stop closes the response at
    the caller's transport boundary. No retry or second inference is implicit.
    """
    import json
    if type(cap) is not int or not 1 <= cap <= 32768:
        raise ValueError('Invalid model stream cap')
    pending=bytearray(); parts=[]; output_bytes=0; frames=0; terminal=None
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('Duplicate model frame field')
            result[key]=value
        return result
    def accept(line):
        nonlocal frames,output_bytes,terminal
        if terminal is not None or not line or len(line)>MODEL_STREAM_FRAME_CAP:
            raise ValueError('Invalid model stream framing')
        frames+=1
        if frames>MODEL_STREAM_FRAME_COUNT:raise ValueError('Too many model frames')
        frame=json.loads(line.decode('utf-8'),object_pairs_hook=unique)
        if type(frame) is not dict or frame.get('model')!=model or type(frame.get('done')) is not bool or type(frame.get('response')) is not str or 'error' in frame or frame.get('thinking','')!='':
            raise ValueError('Invalid model stream record')
        if not frame['done'] and len(line)>MODEL_STREAM_PART_CAP:raise ValueError('Oversized model fragment')
        part=frame['response'];output_bytes+=len(part.encode('utf-8'))
        if output_bytes>cap:raise ValueError('Oversized model stream output')
        parts.append(part)
        if frame['done']:
            reason=frame.get('done_reason')
            if reason!='stop' and not (allow_incomplete_terminal and reason=='length'):raise ValueError('Incomplete model stream')
            terminal={'model':model,'done':True,'done_reason':reason}
            # Keep only bounded numeric runtime counters; never retain the
            # legacy token context array or any model reasoning metadata.
            for key in ('prompt_eval_count','eval_count','prompt_eval_duration','eval_duration','load_duration','total_duration'):
                if key in frame:
                    value=frame[key]
                    ceiling=4096 if key.endswith('_count') else 120_000_000_000
                    if type(value) is not int or not 0<=value<=ceiling:raise ValueError('Invalid model stream counter')
                    terminal[key]=value
        elif frame.get('done_reason') not in (None,''):
            raise ValueError('Invalid model stream termination')
    # Use the same bounded read semantics but process chunks incrementally so
    # cancellation and malformed output are observed before the complete body.
    header=getattr(response,'getheader',None)
    length=header('Content-Length') if callable(header) else None
    if length is not None and (not str(length).isascii() or not str(length).isdecimal() or len(str(length))>12 or int(length)>MODEL_STREAM_WIRE_CAP):
        raise ValueError('Invalid model stream length')
    end=clock()+deadline_seconds; total=0; last_check=clock();check()
    read=getattr(response,'read1',None) or response.read
    while True:
        now=clock()
        if now>=end:raise TimeoutError('Model stream deadline exceeded')
        if now-last_check>=1:check();last_check=now
        chunk=read(min(4096,MODEL_STREAM_WIRE_CAP+1-total))
        if clock()>=end:raise TimeoutError('Model stream deadline exceeded')
        if not isinstance(chunk,bytes):raise ValueError('Invalid model stream bytes')
        if not chunk:break
        total+=len(chunk)
        if total>MODEL_STREAM_WIRE_CAP:raise ValueError('Oversized model stream')
        pending.extend(chunk)
        while (i:=pending.find(b'\n'))>=0:
            accept(bytes(pending[:i]));del pending[:i+1]
        if len(pending)>MODEL_STREAM_FRAME_CAP:raise ValueError('Oversized model frame')
    if pending or terminal is None:raise ValueError('Incomplete model stream framing')
    # Real transport callers first persist the exact terminal receipt, then
    # recheck authorization before handing any answer to validation. This
    # allows a late cancellation to discard content without stranding a lease.
    if not allow_incomplete_terminal:check()
    return {**terminal,'response':''.join(parts)}
