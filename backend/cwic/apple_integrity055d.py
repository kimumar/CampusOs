"""Conservative App Attest verifier for Apple's production authenticator format.
Requires pinned Apple App Attestation roots, not the operating system trust store.
Receipt fraud metrics remain outside this candidate.
"""
import hashlib,base64,io,os
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.exceptions import InvalidSignature
from datetime import datetime,timezone

def sha(data):return hashlib.sha256(data).digest()
def decode_object(raw):
    import cbor2
    if not isinstance(raw,bytes) or not 1<=len(raw)<=65536:raise ValueError('Invalid object size')
    stream=io.BytesIO(raw);data=cbor2.CBORDecoder(stream).decode()
    if stream.read(1) or not isinstance(data,dict):raise ValueError('Invalid CBOR object')
    return data

def extensions(stream):
    import cbor2
    values=cbor2.CBORDecoder(stream).decode()
    if stream.read(1) or not isinstance(values,dict):raise ValueError('Invalid extensions')
    category=values.get('apple_validation_category_01',values.get('validationCategory'))
    version=values.get('apple_bundle_version_01',values.get('bundleVersion'))
    categories={int(x) for x in os.environ.get('CW_APP_ATTEST_CATEGORIES','4').split(',')}
    versions=set(filter(None,os.environ.get('CW_APP_ATTEST_VERSIONS','').split(',')))
    if type(category) is not int or category not in categories or not isinstance(version,str) or version not in versions:raise ValueError('Unapproved app version or launch category')

def validate_attestation(obj,*,key_id,client_hash,app_id,roots,now=None):
    now=now or datetime.now(timezone.utc)
    if not app_id or not roots or len(client_hash)!=32 or obj.get('fmt')!='apple-appattest':raise ValueError('Unconfigured or invalid attestation')
    statement=obj.get('attStmt');auth=obj.get('authData')
    if not isinstance(statement,dict) or not isinstance(auth,bytes) or len(auth)<88 or len(auth)>4096:raise ValueError('Invalid attestation')
    chain=statement.get('x5c')
    if not isinstance(chain,list) or len(chain)!=2 or any(not isinstance(c,bytes) or len(c)>8192 for c in chain):raise ValueError('Unexpected certificate path')
    leaf,intermediate=(x509.load_der_x509_certificate(c) for c in chain)
    root=None
    for candidate in roots:
        try:intermediate.verify_directly_issued_by(candidate);root=candidate;break
        except (ValueError,TypeError,InvalidSignature):continue
    if root is None:raise ValueError('Untrusted certificate issuer')
    leaf.verify_directly_issued_by(intermediate)
    for cert in (leaf,intermediate,root):
        if not cert.not_valid_before_utc<=now<=cert.not_valid_after_utc:raise ValueError('Certificate expired')
        # Reject critical extensions other than understood basic certificate constraints.
        for ext in cert.extensions:
            if ext.critical and not isinstance(ext.value,(x509.BasicConstraints,x509.KeyUsage)):raise ValueError('Unsupported critical extension')
    for depth,cert in enumerate((intermediate,root)):
        constraints=cert.extensions.get_extension_for_class(x509.BasicConstraints).value
        if not constraints.ca or (constraints.path_length is not None and constraints.path_length<depth):raise ValueError('Invalid CA path constraints')
        try:
            if not cert.extensions.get_extension_for_class(x509.KeyUsage).value.key_cert_sign:raise ValueError('Issuer cannot sign certificates')
        except x509.ExtensionNotFound:pass
    try:
        if leaf.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:raise ValueError('Leaf is CA')
    except x509.ExtensionNotFound:pass
    nonce=leaf.extensions.get_extension_for_oid(x509.ObjectIdentifier('1.2.840.113635.100.8.2')).value.value
    # Apple extension: DER SEQUENCE { [1] EXPLICIT OCTET STRING (32 bytes) }.
    if nonce!=b'\x30\x24\xa1\x22\x04\x20'+sha(auth+client_hash):raise ValueError('Attestation nonce mismatch')
    public=leaf.public_key()
    if not isinstance(public,ec.EllipticCurvePublicKey) or not isinstance(public.curve,ec.SECP256R1):raise ValueError('Invalid attested key')
    raw=public.public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
    expected=base64.b64decode(key_id,validate=True)
    if len(expected)!=32 or sha(raw)!=expected or auth[:32]!=sha(app_id.encode()) or auth[33:37]!=b'\0'*4 or auth[37:53]!=b'appattest'+b'\0'*7 or int.from_bytes(auth[53:55],'big')!=32 or auth[55:87]!=expected or not auth[32]&0x40:raise ValueError('Attested identity mismatch')
    import cbor2
    stream=io.BytesIO(auth[87:]);cose=cbor2.CBORDecoder(stream).decode()
    if not isinstance(cose,dict) or cose.get(1)!=2 or cose.get(3)!=-7 or cose.get(-1)!=1 or cose.get(-2)!=raw[1:33] or cose.get(-3)!=raw[33:]:raise ValueError('Credential key mismatch')
    if auth[32]&0x80:extensions(stream)
    elif stream.read(1) or os.environ.get('CW_APP_ATTEST_REQUIRE_EXTENSIONS','1')=='1':raise ValueError('Missing required extensions')
    return public.public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode('ascii')

def validate_assertion(obj,*,public_key,client_hash,app_id,last_counter):
    auth=obj.get('authenticatorData');sig=obj.get('signature')
    if not isinstance(auth,bytes) or not 37<=len(auth)<=4096 or not isinstance(sig,bytes) or len(sig)>100 or len(client_hash)!=32 or not app_id or auth[:32]!=sha(app_id.encode()):raise ValueError('Invalid assertion')
    if auth[32]&0x40:raise ValueError('Unexpected attested credential in assertion')
    if auth[32]&0x80:extensions(io.BytesIO(auth[37:]))
    elif len(auth)!=37 or os.environ.get('CW_APP_ATTEST_REQUIRE_EXTENSIONS','1')=='1':raise ValueError('Missing required extensions')
    counter=int.from_bytes(auth[33:37],'big')
    if counter<=last_counter:raise ValueError('Replayed assertion')
    key=serialization.load_pem_public_key(public_key.encode('ascii'))
    if not isinstance(key,ec.EllipticCurvePublicKey) or not isinstance(key.curve,ec.SECP256R1):raise ValueError('Invalid stored public key')
    # ECDSA-SHA256 hashes the concatenation once (Apple nonce).
    key.verify(sig,auth+client_hash,ec.ECDSA(hashes.SHA256()))
    return counter
