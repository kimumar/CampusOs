"""Strict bounded generation JSON; used only for the opt-in AI endpoint."""
import json
MAX_REQUEST=20_000

def decode_request(stream,cap=MAX_REQUEST):
    raw=bytearray()
    while len(raw)<=cap:
        piece=stream.read(min(4096,cap+1-len(raw)))
        if not isinstance(piece,bytes):raise ValueError('Expected binary JSON body')
        if not piece:break
        raw.extend(piece)
        if len(raw)>cap:raise ValueError('Generation request too large')
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('Duplicate generation request field')
            result[key]=value
        return result
    def invalid_constant(_):raise ValueError('Invalid JSON constant')
    try:
        result=json.loads(raw.decode('utf-8'),object_pairs_hook=unique,parse_constant=invalid_constant)
    except (UnicodeError,RecursionError) as exc:raise ValueError('Invalid generation JSON') from exc
    if not isinstance(result,dict):raise ValueError('Expected generation JSON object')
    return result
