"""Real local-media tests; generated fixtures are not editorial or WeChat QA."""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from PIL import Image, ImageSequence
import test_pipeline as legacy
import basketball_gif as gif


SCRIPTS = legacy.SCRIPTS
FFMPEG = os.environ.get('FFMPEG', 'ffmpeg')
FFPROBE = os.environ.get('FFPROBE', 'ffprobe')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@unittest.skipUnless(os.environ.get('RUN_FFMPEG_TEST') == '1' and
                     shutil.which(FFMPEG) and shutil.which(FFPROBE),
                     'set RUN_FFMPEG_TEST=1 with local FFMPEG/FFPROBE available')
class BasketballGifTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source_temp = tempfile.TemporaryDirectory(prefix='gif-source-fixture-')
        cls.addClassCleanup(cls.source_temp.cleanup)
        cls.source_fixture = Path(cls.source_temp.name) / 'fixture.mp4'
        result = subprocess.run(
            [FFMPEG, '-hide_banner', '-loglevel', 'error', '-nostdin',
             '-f', 'lavfi', '-i', 'testsrc2=size=160x90:rate=12:duration=8',
             '-an', '-c:v', 'mpeg4', '-q:v', '3', str(cls.source_fixture)],
            capture_output=True, text=True, encoding='utf-8', timeout=30)
        if result.returncode:
            raise RuntimeError(f'Cannot create synthetic video fixture: {result.stderr}')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='篮球 gif-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.video = self.root / 'source.mp4'
        shutil.copyfile(self.source_fixture, self.video)
        self.asset = self.root / 'assets/action.gif'
        self.manifest_path = self.root / 'assets/action.gif.json'
        self.expected_source = {
            'path': 'source.mp4', 'sha256': digest(self.video),
            'video_id': 'fixture-001',
            'page_url': 'https://example.invalid/video/fixture-001',
        }

    def create(self, **changes):
        args = {
            'video_id': self.expected_source['video_id'],
            'source_url': self.expected_source['page_url'],
            'start_seconds': 1, 'end_seconds': 3, 'fps': 12, 'width': 160,
        }
        args.update(changes)
        return gif.create_gif(self.root, 'source.mp4', 'assets/action.gif',
                              'assets/action.gif.json', **args)

    def read_manifest(self):
        return json.loads(self.manifest_path.read_text(encoding='utf-8-sig'))

    def write_manifest(self, value):
        self.manifest_path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')

    def errors(self):
        return gif.validate(self.manifest_path, self.root,
                            expected_source=self.expected_source)

    def refresh_actual_image_fields(self):
        """Ensure substitution fails beyond merely stale hashes or metadata."""
        value = self.read_manifest()
        with Image.open(self.asset) as picture:
            durations, frames = [], []
            for frame in ImageSequence.Iterator(picture):
                frame.load()
                durations.append(int(frame.info.get('duration', 0)))
                frames.append(frame.convert('RGB').tobytes())
            value['actual'].update(
                width=picture.width, height=picture.height,
                bytes=self.asset.stat().st_size, frame_count=len(frames),
                unique_frame_count=len(set(frames)), duration_ms=sum(durations),
                frame_durations_ms=durations,
                fps=len(frames) * 1000 / sum(durations),
                loop=picture.info.get('loop'))
        value['output_sha256'] = digest(self.asset)
        self.write_manifest(value)

    def test_real_export_and_source_binding(self):
        self.create()
        value = self.read_manifest()
        self.assertEqual(self.errors(), [])
        self.assertEqual(value['source']['sha256'], digest(self.video))
        self.assertEqual(value['source']['video_id'], 'fixture-001')
        self.assertEqual(value['clip']['start_seconds'], 1)
        self.assertEqual(value['clip']['end_seconds'], 3)
        self.assertEqual(value['encoding']['speed_relative_to_source'], 1)
        with Image.open(self.asset) as picture:
            self.assertTrue(picture.is_animated)
            self.assertEqual(picture.n_frames, value['actual']['frame_count'])
            self.assertGreater(value['actual']['unique_frame_count'], 1)
            self.assertEqual(picture.info['loop'], 0)
        self.assertAlmostEqual(value['actual']['duration_ms'], 2000, delta=150)

    def test_article_source_identity_and_changed_local_source_are_rejected(self):
        self.create()
        for key, replacement in (
            ('page_url', 'https://example.invalid/video/another-source'),
            ('video_id', 'another-source'), ('sha256', '0' * 64),
            ('path', 'other.mp4'),
        ):
            with self.subTest(key=key):
                expected = {**self.expected_source, key: replacement}
                self.assertTrue(gif.validate(self.manifest_path, self.root, expected_source=expected))
        with self.video.open('ab') as handle:
            handle.write(b'changed source fixture')
        self.assertTrue(self.errors())

    def test_article_source_binding_cannot_be_bypassed_by_empty_fields(self):
        self.create()
        self.assertEqual(gif.validate(self.manifest_path, self.root), [])
        alias = dict(self.expected_source)
        alias['url'] = alias.pop('page_url')
        self.assertEqual(gif.validate(self.manifest_path, self.root, expected_source=alias), [])
        conflicting = {**self.expected_source, 'url': 'https://example.invalid/video/conflict'}
        self.assertTrue(gif.validate(self.manifest_path, self.root, expected_source=conflicting))
        incomplete = [{}]
        for key in ('path', 'sha256', 'page_url'):
            missing = dict(self.expected_source)
            missing.pop(key)
            incomplete.append(missing)
            incomplete.append({**self.expected_source, key: ''})
        for expected in incomplete:
            with self.subTest(expected=expected):
                self.assertTrue(gif.validate(self.manifest_path, self.root,
                                             expected_source=expected))

    def test_palette_controls_export_and_recorded_encoding_integrity(self):
        self.create(colors=128, dither='bayer', bayer_scale=3)
        value = self.read_manifest()
        self.assertEqual(self.errors(), [])
        self.assertEqual(value['encoding']['max_colors'], 128)
        self.assertEqual(value['encoding']['dither'], 'bayer')
        self.assertEqual(value['encoding']['bayer_scale'], 3)
        self.assertGreater(value['actual']['used_color_count'], 1)
        self.assertLessEqual(value['actual']['used_color_count'], 128)
        for key, replacement in (('max_colors', 64), ('dither', 'sierra2_4a'),
                                 ('bayer_scale', 4)):
            with self.subTest(changed_parameter=key):
                changed = copy.deepcopy(value)
                changed['encoding'][key] = replacement
                self.write_manifest(changed)
                self.assertTrue(self.errors())

    def test_changed_output_and_stale_actual_metadata_are_rejected(self):
        self.create()
        original = self.read_manifest()
        for key, replacement in (
            ('frame_count', original['actual']['frame_count'] + 1),
            ('duration_ms', original['actual']['duration_ms'] + 1000),
            ('width', original['actual']['width'] + 1),
            ('loop', 1),
        ):
            with self.subTest(key=key):
                value = copy.deepcopy(original)
                value['actual'][key] = replacement
                self.write_manifest(value)
                self.assertTrue(self.errors())
        self.write_manifest(original)
        with self.asset.open('ab') as handle:
            handle.write(b'changed output fixture')
        self.assertTrue(self.errors())

    def test_truncated_animation_is_rejected_even_with_updated_hash(self):
        self.create()
        data = self.asset.read_bytes()
        self.asset.write_bytes(data[:len(data) // 2])
        value = self.read_manifest()
        value['output_sha256'] = digest(self.asset)
        value['actual']['bytes'] = self.asset.stat().st_size
        self.write_manifest(value)
        self.assertTrue(self.errors())

    def test_invalid_interval_and_unjustified_extension_cannot_create_output(self):
        for changes in (
            {'start_seconds': -1, 'end_seconds': 2},
            {'start_seconds': 2, 'end_seconds': 2},
            {'start_seconds': 0, 'end_seconds': 1},
            {'start_seconds': 6, 'end_seconds': 9},
            {'start_seconds': 0, 'end_seconds': 7},
            {'start_seconds': 0, 'end_seconds': 11, 'extension_reason': 'test only'},
        ):
            with self.subTest(changes=changes):
                with self.assertRaises(gif.GifError):
                    self.create(**changes)
                self.assertFalse(self.asset.exists())
                self.assertFalse(self.manifest_path.exists())

    def test_justified_complete_action_extension_preserves_interval(self):
        self.create(start_seconds=0, end_seconds=7,
                    extension_reason='Synthetic fixture: retain the complete seven-second action.')
        value = self.read_manifest()
        self.assertEqual(self.errors(), [])
        self.assertEqual(value['clip']['end_seconds'], 7)
        self.assertTrue(value['clip']['extension_reason'])
        self.assertAlmostEqual(value['actual']['duration_ms'], 7000, delta=150)

    def test_still_image_and_repeated_animation_frames_cannot_claim_motion(self):
        self.create()
        Image.new('RGB', (160, 90), 'red').save(self.asset, format='GIF', duration=2000, loop=0)
        self.refresh_actual_image_fields()
        self.assertTrue(self.errors())

        # Two explicit identical GIF image records, rather than a writer that
        # silently coalesces identical frames. Each is shown for one second.
        header = b'GIF89a\x01\x00\x01\x00\x80\x00\x00\xff\x00\x00\xff\x00\x00'
        loop = b'!\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00'
        control = b'!\xf9\x04\x08\x64\x00\x00\x00'
        image = b',\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02\x44\x01\x00'
        self.asset.write_bytes(header + loop + (control + image) * 2 + b';')
        with Image.open(self.asset) as picture:
            self.assertEqual(picture.n_frames, 2)
        self.refresh_actual_image_fields()
        errors = self.errors()
        self.assertTrue(any(word in ' '.join(errors).lower()
                            for word in ('unique', 'distinct', 'different', 'identical',
                                         'motion', 'static', 'no real animation')), errors)

    def test_local_size_budget_and_no_overwrite(self):
        self.create()
        before = (digest(self.asset), digest(self.manifest_path))
        with self.assertRaises(gif.GifError):
            self.create()
        self.assertEqual((digest(self.asset), digest(self.manifest_path)), before)
        with self.asset.open('ab') as handle:
            handle.write(b'\0' * (3 * 1024 * 1024))
        value = self.read_manifest()
        value['output_sha256'] = digest(self.asset)
        value['actual']['bytes'] = self.asset.stat().st_size
        self.write_manifest(value)
        self.assertTrue(self.errors())


if __name__ == '__main__':
    unittest.main()
