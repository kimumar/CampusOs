"""Bounded local private creatives. No arbitrary remote fetching or public paths."""
import io, os, shutil, subprocess, tempfile, warnings, json
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4
from PIL import Image, ImageOps

IMAGE_LIMIT=4*1024*1024
VIDEO_LIMIT=8*1024*1024
STORE_LIMIT=128*1024*1024
MAX_DURATION=30
MAX_PIXELS=12_000_000

def normalize_image(raw):
    if not raw or len(raw)>IMAGE_LIMIT:raise ValueError('Image size limit exceeded')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as image:
                if image.format not in ('JPEG','PNG','WEBP') or image.width*image.height>MAX_PIXELS or getattr(image,'n_frames',1)!=1:raise ValueError('Unsupported image')
                image.load();im=ImageOps.exif_transpose(image).convert('RGB');im.thumbnail((1280,1280))
                out=io.BytesIO();im.save(out,'JPEG',quality=82,optimize=True)
                result=out.getvalue()
                if len(result)>IMAGE_LIMIT:raise ValueError('Normalized image too large')
                return result
    except (OSError,Image.DecompressionBombWarning,Image.DecompressionBombError) as exc:raise ValueError('Invalid image') from exc

def normalize_video(raw):
    if not raw or len(raw)>VIDEO_LIMIT or raw[4:8]!=b'ftyp':raise ValueError('Bounded MP4 video required')
    probe=shutil.which('ffprobe');encoder=shutil.which('ffmpeg')
    if not probe or not encoder:raise ValueError('Local video validation unavailable; use image or text')
    try:
        with tempfile.TemporaryDirectory() as directory:
            src=Path(directory)/'input.mp4';dst=Path(directory)/'output.mp4';src.write_bytes(raw)
            common=['-v','error','-protocol_whitelist','file,pipe','-f','mov','-enable_drefs','0']
            info=json.loads(subprocess.run([probe,*common,'-show_format','-show_streams','-of','json',str(src)],capture_output=True,check=True,timeout=8).stdout)
            duration=float(info['format']['duration']);streams=info['streams'];video=[s for s in streams if s.get('codec_type')=='video']
            if not 0<duration<=MAX_DURATION or len(video)!=1 or len(streams)>2 or any(s.get('codec_type') not in ('audio','video') for s in streams) or not 0<int(video[0]['width'])*int(video[0]['height'])<=MAX_PIXELS:raise ValueError('Video duration or dimensions invalid')
            subprocess.run([encoder,'-nostdin','-xerror',*common,'-threads','1','-i',str(src),'-map','0:v:0','-an','-map_metadata','-1','-map_chapters','-1','-vf','scale=640:640:force_original_aspect_ratio=decrease:force_divisible_by=2,fps=24','-c:v','libx264','-threads','1','-preset','fast','-pix_fmt','yuv420p','-movflags','+faststart','-fs',str(VIDEO_LIMIT),str(dst)],capture_output=True,check=True,timeout=45)
            result=dst.read_bytes()
            out=json.loads(subprocess.run([probe,*common,'-show_format','-of','json',str(dst)],capture_output=True,check=True,timeout=8).stdout)
            if not result or len(result)>VIDEO_LIMIT or abs(float(out['format']['duration'])-duration)>0.25:raise ValueError('Incomplete video')
            return result
    except (OSError,subprocess.SubprocessError,KeyError,TypeError,ValueError) as exc:raise ValueError('Invalid or unsupported video') from exc

def root():
    from django.conf import settings
    configured=getattr(settings,'CW_AD_PRIVATE_ROOT',None)
    if not configured:raise ValueError('Private creative storage not configured')
    p=Path(configured).resolve();public=Path(settings.MEDIA_ROOT).resolve() if getattr(settings,'MEDIA_ROOT',None) else None
    if public and (p==public or public in p.parents):raise ValueError('Creative store must not be publicly served')
    p.mkdir(parents=True,exist_ok=True,mode=0o700);return p

@contextmanager
def processing_slot():
    """One normalization at a time per shared private host volume; released on process exit."""
    path=root()/'.normalization-lock'
    with path.open('a+b') as f:
        if os.name=='nt':
            import msvcrt
            if not f.seek(0,2):f.write(b'0');f.flush()
            f.seek(0)
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as exc:raise ValueError('Creative processing busy; retry later') from exc
            try:yield
            finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            try:fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError as exc:raise ValueError('Creative processing busy; retry later') from exc
            try:yield
            finally:fcntl.flock(f.fileno(),fcntl.LOCK_UN)

def normalize_upload(upload,field):
    limit=VIDEO_LIMIT if field=='video' else IMAGE_LIMIT
    if upload.size>limit:raise ValueError('Upload too large')
    raw=upload.read(limit+1)
    return normalize_video(raw) if field=='video' else normalize_image(raw)

def store_normalized(data,field):
    p=root();used=sum(f.stat().st_size for f in p.iterdir() if f.is_file())
    if used+len(data)>STORE_LIMIT:raise ValueError('Creative storage capacity reached; contact owner')
    name=uuid4().hex+('.mp4' if field=='video' else '.jpg')
    fd=os.open(p/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data)
    except Exception:
        (p/name).unlink(missing_ok=True);raise
    import hashlib
    return {'name':name,'size':len(data),'sha256':hashlib.sha256(data).hexdigest()}

def checked_file(ref):
    import hashlib,re
    name=ref['name']
    if not re.fullmatch(r'[a-f0-9]{32}\.(jpg|mp4)',name):raise ValueError('Invalid creative')
    p=root()/name
    if not p.is_file() or p.is_symlink() or p.stat().st_size!=ref['size'] or p.stat().st_size>VIDEO_LIMIT or hashlib.sha256(p.read_bytes()).hexdigest()!=ref['sha256']:raise ValueError('Private creative integrity failed')
    return p
