"""R193 M28A model identity, artifact and legacy-path regression tests.
Synthetic artifacts only; never downloads weights, starts Ollama or activates AI.
"""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cwic import model_identity_r180 as identity
from cwic.academic_generation_r90 import LocalModelConnection
from cwic.inference_gateway_r136 import AdmissionDenied
from cwic.model_policy_r99 import verify_installed


class SelectedModel(unittest.TestCase):
    def test_exact_selected_central_model(self):
        self.assertEqual(identity.MODEL, 'qwen3.5:4b-q4_K_M')
        self.assertEqual(identity.MODEL_FAMILY, 'Qwen3.5-4B')
        self.assertEqual(identity.QUANTIZATION, 'Q4_K_M')
        self.assertEqual(identity.LICENSE, 'Apache-2.0')
        self.assertEqual(identity.PUBLISHED_MANIFEST_PREFIX, 'd8b0f5e9760c')
        self.assertEqual(identity.MIN_RUNTIME_VERSION, '0.40.15')
        from managed_ollama_r131 import VERSION
        self.assertEqual(identity.validate_runtime_version(VERSION), VERSION)

    def test_old_models_rejected_before_transport(self):
        import http.client
        from unittest.mock import patch as mock_patch
        conn = LocalModelConnection('127.0.0.1', 11434, timeout=1)
        with mock_patch.object(http.client.HTTPConnection, 'request') as transport:
            for model in ('qwen3.5:2b-q4_K_M', 'qwen2.5:0.5b', 'local:small'):
                body = json.dumps({'model': model, 'prompt': 'test', 'stream': False})
                with self.subTest(model=model), self.assertRaises(AdmissionDenied):
                    conn.request('POST', '/api/generate', body=body)
            transport.assert_not_called()
        conn.close()

    def test_exact_inventory_and_runtime_required(self):
        current_digest = identity.PUBLISHED_MANIFEST_PREFIX + 'a' * (64-len(identity.PUBLISHED_MANIFEST_PREFIX))
        class Connection:
            version = '0.40.21'
            rows = [{'name': identity.MODEL, 'digest': current_digest}]
            def __init__(self, host, port, timeout):
                if (host, port) != ('127.0.0.1', 11434): raise AssertionError('non-loopback')
            def request(self, method, path): self.path = path
            def getresponse(self): return self
            status = 200
            def read(self, n):
                return json.dumps({'models': self.rows} if self.path == '/api/tags' else {'version': self.version}).encode()
            def close(self): pass
        policy = {'model': identity.MODEL, 'digest': current_digest, 'runtime_version': '0.40.21'}
        verify_installed(policy, connection=Connection)
        for rows in ([], [{'name': 'qwen3.5:2b-q4_K_M', 'digest': current_digest}],
                     [{'name': identity.MODEL, 'digest': current_digest}, {'name': 'other', 'digest': 'f'*64}]
                     ):
            Connection.rows = rows
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                verify_installed(policy, connection=Connection)
        Connection.rows = [{'name': identity.MODEL, 'digest': current_digest}]
        Connection.version = '0.40.14'
        with self.assertRaises(ValueError): verify_installed(policy, connection=Connection)

    def test_bundle_hashes_all_4b_layers_without_large_fixture_files(self):
        payloads = {
            'application/vnd.ollama.image.model': b'GGUF-model-fixture',
            'application/vnd.ollama.image.projector': b'GGUF-projector-fixture',
            'application/vnd.ollama.image.license': b'Apache License Version 2.0',
            'application/vnd.ollama.image.params': b'{}',
            'application/vnd.ollama.image.template': b'{{ .Prompt }}',
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / Path(identity.MANIFEST).parent).mkdir(parents=True)
            (root / 'blobs').mkdir()
            def blob(data):
                sha = hashlib.sha256(data).hexdigest()
                (root / 'blobs' / ('sha256-' + sha)).write_bytes(data)
                return {'digest': 'sha256:' + sha, 'size': len(data)}
            config = {**blob(b'{}'), 'mediaType': 'application/vnd.docker.container.image.v1+json'}
            layers = []
            for kind, data in payloads.items(): layers.append({**blob(data), 'mediaType': kind})
            manifest = {'schemaVersion': 2, 'config': config, 'layers': layers}
            manifest_path = root / identity.MANIFEST
            manifest_path.write_text(json.dumps(manifest, separators=(',', ':')))
            manifest_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
            small_bounds = {kind: (None, 1, 1024) for kind in identity.LAYERS}
            with patch.object(identity, 'PUBLISHED_MANIFEST_PREFIX', manifest_sha[:12]), \
                 patch.object(identity, 'LAYERS', small_bounds), \
                 patch.object(identity, 'TOTAL_CAP', 10_000):
                result = identity.checked_bundle(root, manifest_sha)
                self.assertEqual(result['model'], identity.MODEL)
                self.assertEqual(result['quantization'], 'Q4_K_M')
                self.assertFalse(result['activation'])
                target = root / 'blobs' / ('sha256-' + hashlib.sha256(payloads['application/vnd.ollama.image.model']).hexdigest())
                target.write_bytes(b'GGUF-tampered')
                with self.assertRaises(ValueError): identity.checked_bundle(root, manifest_sha)

    def test_no_model_weights_or_download_path_in_student_clients(self):
        import re
        root = Path(__file__).resolve().parents[1]
        forbidden = re.compile(r'qwen3\.5|ollama|\.gguf|\.safetensors|model[_-]?(?:weights|download)|download[_-]?model|modelDownload|downloadModel', re.I)
        for folder in ('mobile', 'web'):
            base = root / folder
            if not base.exists(): continue
            weights = [p for p in base.rglob('*') if p.is_file() and p.suffix.lower() in {'.gguf', '.safetensors', '.pt', '.bin'} and p.stat().st_size > 10_000_000]
            self.assertEqual(weights, [], f'Central model weights must not be bundled in {folder}: {weights}')
            for path in (p for p in base.rglob('*') if p.is_file() and p.suffix.lower() in {'.dart', '.js', '.ts', '.json', '.yaml', '.yml', '.xml', '.gradle', '.plist', '.html'}):
                content = path.read_text(encoding='utf-8', errors='ignore')
                self.assertIsNone(forbidden.search(content), f'Student model download/runner reference in {path.relative_to(root)}')


if __name__ == '__main__': unittest.main()
