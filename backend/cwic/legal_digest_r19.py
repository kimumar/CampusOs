"""Exact legal content fingerprint, independent of serialization formatting."""
import hashlib,json

def document_digest(key,version,title,body):
    if not all(isinstance(x,str) for x in (key,title,body)) or type(version) is not int or version<1:raise ValueError('Invalid legal document identity')
    return hashlib.sha256(json.dumps([key,version,title,body],ensure_ascii=False,separators=(',',':')).encode('utf-8')).hexdigest()
