"""Conservative Android Keystore attestation verifier; no client trust claims.
Strict subset of Google's DER schema, deliberately rejects unknown path semantics.
Requires pinned Google attestation roots and a fresh server revocation list.
"""
from datetime import datetime,timezone
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import hashes
from cryptography.exceptions import InvalidSignature
from .trust_primitives052 import parse_public
from .signing import unb64
OID=x509.ObjectIdentifier('1.3.6.1.4.1.11129.2.1.17')

# DER-only reader: class, constructed bit, tag number, exact contents.
def tlv(data,offset=0):
    if not isinstance(data,bytes) or offset>=len(data):raise ValueError('Missing DER item')
    first=data[offset];offset+=1;tag=first&31
    if tag==31:
        tag=0;count=0
        while True:
            if offset>=len(data) or count>=4:raise ValueError('Invalid DER tag')
            value=data[offset];offset+=1;count+=1
            if count==1 and value&127==0:raise ValueError('Noncanonical DER tag')
            tag=(tag<<7)|(value&127)
            if not value&128:break
        if tag<31:raise ValueError('Noncanonical DER tag')
    if offset>=len(data):raise ValueError('Missing DER length')
    length=data[offset];offset+=1
    if length&128:
        n=length&127
        if not 1<=n<=3 or offset+n>len(data) or not data[offset]:raise ValueError('Invalid DER length')
        length=int.from_bytes(data[offset:offset+n],'big');offset+=n
        if length<128:raise ValueError('Noncanonical DER length')
    if length>len(data)-offset:raise ValueError('Truncated DER')
    return (first>>6,bool(first&32),tag,data[offset:offset+length]),offset+length

def items(data):
    result=[];i=0
    while i<len(data):
        if len(result)>=128:raise ValueError('Excessive DER items')
        item,i=tlv(data,i);result.append(item)
    return result

def val(item,tag,constructed=False):
    if item[:3]!=(0,constructed,tag):raise ValueError('Unexpected ASN.1 type')
    return item[3]

def single(data):
    item,end=tlv(data)
    if end!=len(data):raise ValueError('Trailing DER')
    return item

def integer(item,tag=2):
    raw=val(item,tag)
    if not 1<=len(raw)<=8 or raw[0]&128 or (len(raw)>1 and raw[0]==0 and not raw[1]&128):raise ValueError('Invalid ASN.1 integer')
    return int.from_bytes(raw,'big')

def auth_list(item):
    result={}
    for x in items(val(item,16,True)):
        if x[0]!=2 or not x[1] or x[2] in result:raise ValueError('Invalid authorization list')
        result[x[2]]=single(x[3])
    return result

def enrollment_challenge(encoded):
    """Extract the untrusted challenge for lookup; full chain verification still required."""
    if not isinstance(encoded,list) or not 2<=len(encoded)<=8 or not isinstance(encoded[0],str) or len(encoded[0])>20000:raise ValueError('Invalid attestation chain')
    leaf=x509.load_der_x509_certificate(unb64(encoded[0]));raw=leaf.extensions.get_extension_for_oid(OID).value.value
    parts=items(val(single(raw),16,True))
    if len(parts)!=8:raise ValueError('Invalid key description')
    nonce=val(parts[4],4)
    if len(nonce)!=32:raise ValueError('Invalid original challenge')
    return nonce

def description(raw,*,challenge,package,signing_digests):
    parts=items(val(single(raw),16,True))
    if len(parts)!=8:raise ValueError('Invalid key description')
    level=integer(parts[1],10);key_level=integer(parts[3],10)
    if level not in (1,2) or key_level not in (1,2) or val(parts[4],4)!=challenge:raise ValueError('Untrusted key security or challenge')
    sw,hw=auth_list(parts[6]),auth_list(parts[7])
    if integer(hw[702])!=0 or integer(hw[2])!=3 or integer(hw[10])!=1:raise ValueError('Key is not generated hardware P-256')
    if 2 not in [integer(x) for x in items(val(hw[1],17,True))] or 4 not in [integer(x) for x in items(val(hw[5],17,True))]:raise ValueError('Missing signing authorization')
    boot=items(val(hw[704],16,True))
    if len(boot) not in (3,4) or val(boot[1],1)!=b'\xff' or integer(boot[2],10)!=0:raise ValueError('Unverified boot or unlocked bootloader')
    # AttestationApplicationId is typically in softwareEnforced, signed by the chain.
    if 709 in sw and 709 in hw:raise ValueError('Ambiguous application identity')
    app=items(val(single(val(sw.get(709,hw.get(709)),4)),16,True))
    if len(app)!=2:raise ValueError('Invalid attested app identity')
    packages=[]
    for p in items(val(app[0],17,True)):
        entry=items(val(p,16,True))
        if len(entry)!=2:raise ValueError('Invalid app package')
        packages.append(val(entry[0],4).decode('utf-8'));integer(entry[1])
    digests={val(x,4).hex() for x in items(val(app[1],17,True))}
    if packages!=[package] or not digests or not digests<=signing_digests:raise ValueError('Unapproved app identity')
    return 'strongbox' if level==key_level==2 else 'tee'

def verify_chain(encoded,*,roots,revoked,public,challenge,package,signing_digests,now=None):
    now=now or datetime.now(timezone.utc)
    if not isinstance(encoded,list) or not 2<=len(encoded)<=8 or not roots or not isinstance(revoked,dict):raise ValueError('Invalid certificate chain')
    chain=[]
    for item in encoded:
        if not isinstance(item,str) or len(item)>20000:raise ValueError('Invalid certificate size')
        chain.append(x509.load_der_x509_certificate(unb64(item)))
    if len({cert.fingerprint(hashes.SHA256()) for cert in chain})!=len(chain):raise ValueError('Repeated certificate')
    anchor=None
    for root in roots:
        if chain[-1]==root:anchor=root;break
        try:chain[-1].verify_directly_issued_by(root);anchor=root;chain.append(root);break
        except (ValueError,TypeError,InvalidSignature):continue
    if anchor is None:raise ValueError('Untrusted attestation root')
    serials=[]
    for i,cert in enumerate(chain):
        serial=format(cert.serial_number,'x');serials.append(serial)
        if serial in revoked:raise ValueError('Revoked or suspended certificate')
        if not cert.not_valid_before_utc<=now<=cert.not_valid_after_utc:raise ValueError('Certificate outside validity period')
        for ext in cert.extensions:
            if ext.critical and not isinstance(ext.value,(x509.BasicConstraints,x509.KeyUsage)):raise ValueError('Unsupported critical certificate constraint')
        if i<len(chain)-1:cert.verify_directly_issued_by(chain[i+1])
        if i:
            bc=cert.extensions.get_extension_for_class(x509.BasicConstraints).value
            if not bc.ca or (bc.path_length is not None and bc.path_length<i-1):raise ValueError('Invalid CA constraint')
            try:
                if not cert.extensions.get_extension_for_class(x509.KeyUsage).value.key_cert_sign:raise ValueError('Invalid CA key usage')
            except x509.ExtensionNotFound:pass
            try:cert.extensions.get_extension_for_oid(OID);raise ValueError('Attestation extension in issuer, not leaf')
            except x509.ExtensionNotFound:pass
    leaf=chain[0];actual=leaf.public_key();expected,_=parse_public(public)
    if not isinstance(actual,ec.EllipticCurvePublicKey) or not isinstance(expected,ec.EllipticCurvePublicKey) or actual.public_numbers()!=expected.public_numbers():raise ValueError('Attested key differs from device signing key')
    try:
        if leaf.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:raise ValueError('Leaf cannot be CA')
    except x509.ExtensionNotFound:pass
    level=description(leaf.extensions.get_extension_for_oid(OID).value.value,challenge=challenge,package=package,signing_digests=signing_digests)
    return {'level':level,'serials':serials,'expires_at':min(cert.not_valid_after_utc for cert in chain)}
