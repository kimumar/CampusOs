"""Ephemeral, bounded image input. No file writes, OCR claim or inference authority."""
import base64
import binascii
import hashlib
import io
from .generation_safety_r128 import screen

MAX_INPUT=256*1024
MAX_IMAGE=32*1024
MAX_BODY=360*1024
MAX_PIXELS=2_000_000
MAX_SIDE=2048
TARGET_SIDE=512
MODES={'explain_image','reconstruct_image'}


def decode_image(value,cap):
    if type(value) is not str or not 1<=len(value)<=4*((cap+2)//3) or not value.isascii():raise ValueError('Invalid encoded image')
    try:raw=base64.b64decode(value,validate=True)
    except (ValueError,binascii.Error):raise ValueError('Invalid encoded image') from None
    if not raw or len(raw)>cap or base64.b64encode(raw).decode()!=value:raise ValueError('Noncanonical or oversized image')
    return raw


def sanitize(value):
    from PIL import Image,ImageOps,UnidentifiedImageError
    raw=decode_image(value,MAX_INPUT)
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        pos=8;count=0
        while pos<len(raw):
            if pos+12>len(raw):raise ValueError("Invalid PNG chunk")
            length=int.from_bytes(raw[pos:pos+4],"big");kind=raw[pos+4:pos+8];count+=1
            if count>256 or length>len(raw)-pos-12 or kind in (b"zTXt",b"iTXt",b"iCCP",b"acTL"):raise ValueError("Unsupported PNG metadata or animation")
            pos+=12+length
            if kind==b"IEND":
                if length or pos!=len(raw):raise ValueError("Invalid PNG ending")
                break
        else:raise ValueError("Missing PNG ending")
    try:
        with Image.open(io.BytesIO(raw),formats=['JPEG','PNG']) as im:
            if im.format not in ('JPEG','PNG') or getattr(im,'n_frames',1)!=1 or min(im.size)<16 or max(im.size)>MAX_SIDE or im.width*im.height>MAX_PIXELS:raise ValueError('Image dimensions or format unsupported')
            im.verify()
        with Image.open(io.BytesIO(raw),formats=['JPEG','PNG']) as im:
            im.load()
            im=ImageOps.exif_transpose(im)
            im.thumbnail((TARGET_SIDE,TARGET_SIDE),Image.Resampling.LANCZOS)
            # Composite alpha onto white. Construct a new image to discard
            # EXIF, ICC profiles, comments, original names and arbitrary metadata.
            rgba=im.convert('RGBA');clean=Image.new('RGB',rgba.size,'white');clean.paste(rgba,mask=rgba.getchannel('A'))
            for quality in (85,70,50,35):
                out=io.BytesIO();clean.save(out,format='JPEG',quality=quality,optimize=True)
                result=out.getvalue()
                if len(result)<=MAX_IMAGE:return result
        raise ValueError('Image is too complex for bounded inference; crop it or use OCR')
    except (OSError,UnidentifiedImageError,Image.DecompressionBombError,SyntaxError,MemoryError) as exc:raise ValueError('Invalid or unsupported image') from exc


def request(data,*,plus):
    if plus is not True:raise PermissionError('Current Plus required for image interpretation')
    if type(data) is not dict or set(data)!={'image','question','mode','consent'} or data['consent'] is not True or type(data['mode']) is not str or data['mode'] not in MODES or type(data['question']) is not str or not 1<=len(data['question'].strip())<=300:raise ValueError('Explicit consent and bounded image question required')
    q=data['question'].strip();screen(q)
    return q,data['mode'],sanitize(data['image'])


def bound_transport(payload,expected_digest):
    images=payload.get('images')
    if type(images) is not list or len(images)!=1:raise ValueError('Exactly one admitted image required')
    raw=decode_image(images[0],MAX_IMAGE)
    if not raw.startswith(b'\xff\xd8') or not raw.endswith(b'\xff\xd9') or hashlib.sha256(raw).hexdigest()!=expected_digest:raise ValueError('Image differs from authorized normalized input')

# M39A: local/normalized image quality and strictly bounded clarification.
# These are rejection heuristics, not a claim to recognize handwriting.
IMAGE_CLARIFICATIONS = {
    'low_quality': 'The image is too small, blank or low contrast to interpret reliably. Use clearer lighting and a closer, sharp image of the relevant part.',
    'unclear_handwriting': 'Some handwriting is unclear. Type the uncertain words or provide a closer crop of those lines.',
    'ambiguous_symbols': 'Some symbols or equations cannot be distinguished reliably. Type the exact symbols, signs, subscripts or equation.',
    'missing_dimensions': 'Required dimensions, units or scale are missing or unreadable. Supply the exact labels and units rather than estimating them from the image.',
    'cropped_content': 'The relevant question, graph or diagram appears incomplete. Include the full relevant labels, axes, question and assumptions.',
    'missing_context': 'Please name the course title or exact topic and provide any missing facts. A relevant school PDF, notes or clearer image is optional.',
}

def quality_clarification(image):
    from PIL import Image, ImageStat
    # Only called with admitted, sanitized bounded JPEGs.
    with Image.open(io.BytesIO(image), formats=['JPEG']) as im:
        if min(im.size)<48 or max(im.size)<96:return 'low_quality'
        gray=im.convert('L')
        stat=ImageStat.Stat(gray)
        if stat.stddev[0]<3.0 or stat.extrema[0][1]-stat.extrema[0][0]<12:return 'low_quality'
    return None


def clarification(reason):
    if type(reason) is not str or reason not in IMAGE_CLARIFICATIONS:raise ValueError('Invalid image clarification')
    return {'answer':IMAGE_CLARIFICATIONS[reason], 'practice_question':'', 'context_clarification':True, 'image_clarification':reason}


def validated_interpretation(raw, question):
    from .tutor_rules_r181 import validated_response, _unique
    import json
    if type(raw) is not dict or raw.get('done') is not True or raw.get('done_reason')!='stop' or type(raw.get('response')) is not str or len(raw['response'])>12000:
        raise ValueError('Incomplete image interpretation')
    data=json.loads(raw['response'],object_pairs_hook=_unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Invalid JSON constant')))
    if type(data) is dict and 'clarification' in data:
        if set(data)!={'clarification'}:raise ValueError('Clarification cannot contain an assumed answer')
        return clarification(data['clarification'])
    # Existing theory and computation validation; image transcription itself
    # is not verified and the model must never be an authority for measurements.
    return validated_response(raw,'explain',plus=True,question=question)

IMAGE_NOTICE = 'Educational interpretation only. Verify the transcription, labels and units against the original. A numerical check does not verify image reading or formula applicability.'

def vision_draft(raw,mode,question):
    from .tutor_rules_r181 import validated_response
    if mode not in MODES:raise ValueError('Invalid image mode')
    result=validated_interpretation(raw,question) if mode=='explain_image' else validated_response(raw,'visual',plus=True)
    return {**result,'verified':False,'generated':True,'source_kind':'student_image_unverified','generation_tier':'plus','notice':IMAGE_NOTICE}
