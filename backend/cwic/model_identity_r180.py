"""Pinned Qwen3.5-4B Q4_K_M identity and staging verifier.

This module identifies the one centrally hosted production candidate. It does
not download weights, launch a daemon, enable inference, or authorize release.
The publisher's short tag digest is corroborating metadata only: staging still
requires the exact full manifest SHA-256 independently reviewed by the owner,
then hashes every referenced blob against that manifest.
"""
from pathlib import Path
import re
from .local_model_identity_r127 import digest, read_json, file_digest

MODEL = 'qwen3.5:4b-q4_K_M'
MODEL_FAMILY = 'Qwen3.5-4B'
QUANTIZATION = 'Q4_K_M'
SOURCE = 'https://ollama.com/library/qwen3.5:4b-q4_K_M'
MANIFEST = 'manifests/registry.ollama.ai/library/qwen3.5/4b-q4_K_M'
LICENSE = 'Apache-2.0'
# Current Ollama tag listing identifies qwen3.5:4b-q4_K_M by this prefix.
# Never treat this prefix as a substitute for the exact 64-hex manifest digest.
PUBLISHED_MANIFEST_PREFIX = 'd8b0f5e9760c'

# Model-specific layer bounds for the 4B Q4_K_M bundle. The exact full manifest
# and every referenced blob digest/size are still independently verified.
LAYERS = {
    'application/vnd.ollama.image.model': (None, 2_600_000_000, 3_200_000_000),
    'application/vnd.ollama.image.projector': (None, 300_000_000, 400_000_000),
    'application/vnd.ollama.image.license': (None, 1, 65_536),
    'application/vnd.ollama.image.params': (None, 1, 65_536),
    'application/vnd.ollama.image.template': (None, 1, 65_536),
}
TOTAL_CAP = 3_800_000_000
MIN_RUNTIME_VERSION = '0.40.15'
_VERSION = re.compile(r'(\d+)\.(\d+)\.(\d+)(?:[-+][A-Za-z0-9.-]+)?\Z')


def validate_runtime_version(value):
    """Require the existing Ollama runtime line with Qwen3.5 support."""
    match = _VERSION.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise ValueError('Exact Ollama runtime version required')
    actual = tuple(int(part) for part in match.groups())
    minimum = tuple(int(part) for part in MIN_RUNTIME_VERSION.split('.'))
    if actual < minimum:
        raise ValueError('Ollama runtime is older than the Qwen3.5-compatible minimum')
    return value


def inspect_manifest(raw, actual, expected):
    actual, expected = digest(actual), digest(expected)
    if actual != expected or not actual.startswith(PUBLISHED_MANIFEST_PREFIX):
        raise ValueError('Reviewed exact Qwen3.5-4B publisher manifest required')
    if type(raw) is not dict or raw.get('schemaVersion') != 2:
        raise ValueError('Invalid Ollama manifest')
    layers = raw.get('layers')
    config = raw.get('config')
    if type(layers) is not list or len(layers) != len(LAYERS) or type(config) is not dict:
        raise ValueError('Unexpected Qwen3.5-4B layer inventory')
    refs = []
    seen = set()
    total = 0
    for ref in [config, *layers]:
        if type(ref) is not dict:
            raise ValueError('Invalid layer reference')
        kind = ref.get('mediaType')
        sha = digest(ref.get('digest'))
        size = ref.get('size')
        if ref is config:
            if kind != 'application/vnd.docker.container.image.v1+json':
                raise ValueError('Unexpected model configuration media type')
            lo, hi = 1, 65_536
        else:
            if type(kind) is not str or kind not in LAYERS or kind in seen:
                raise ValueError('Unexpected or duplicate Qwen3.5-4B layer')
            _prefix, lo, hi = LAYERS[kind]
            seen.add(kind)
        if type(size) is not int or not lo <= size <= hi:
            raise ValueError('Qwen3.5-4B artifact layer size outside model-specific bounds')
        total += size
        refs.append((kind, sha, size))
    if seen != set(LAYERS) or total > TOTAL_CAP:
        raise ValueError('Unexpected Qwen3.5-4B inventory or aggregate size')
    return refs


def checked_bundle(root, expected_manifest):
    root = Path(root)
    if not root.is_absolute() or not root.is_dir() or any(p.is_symlink() or (p.exists() and getattr(p.lstat(),'st_file_attributes',0)&0x400) for p in (root, *root.parents)):
        raise ValueError('Protected absolute model storage required')

    def inside(relative):
        path = root / relative
        if not path.resolve().is_relative_to(root.resolve()) or any(x.is_symlink() or (x.exists() and getattr(x.lstat(),'st_file_attributes',0)&0x400) for x in (path, *path.parents)) or not path.is_file():
            raise ValueError('Unsafe model bundle path')
        return path

    manifest, actual = read_json(inside(MANIFEST), 65_536)
    refs = inspect_manifest(manifest, actual, expected_manifest)
    for kind, sha, size in refs:
        path = inside('blobs/sha256-' + sha)
        if path.stat().st_size != size or file_digest(path) != sha:
            raise ValueError('Model blob digest or size mismatch')
        if kind in ('application/vnd.ollama.image.model', 'application/vnd.ollama.image.projector'):
            with path.open('rb') as stream:
                if stream.read(4) != b'GGUF':
                    raise ValueError('Invalid GGUF model component')
        if kind == 'application/vnd.ollama.image.license':
            license_text = path.read_bytes()
            if b'Apache License' not in license_text or b'Version 2.0' not in license_text:
                raise ValueError('Qwen3.5-4B license text mismatch')
    return {
        'schema': 1,
        'model': MODEL,
        'model_family': MODEL_FAMILY,
        'quantization': QUANTIZATION,
        'source': SOURCE,
        'license': LICENSE,
        'manifest_sha256': actual,
        'blobs': [{'media_type': kind, 'sha256': sha, 'size': size} for kind, sha, size in refs],
        'total_bytes': sum(size for _, _, size in refs),
        'activation': False,
    }
