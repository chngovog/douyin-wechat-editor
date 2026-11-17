"""Synthetic colored title strips test compositing only, never ImageGen authenticity."""
import copy
import unittest

import test_current_policies as current
import test_pipeline as legacy
from integrity import check_title_art
from policies import SOURCE_GIF_POLICY, TITLE_ART_POLICY


class ProvidedTitleArtTests(unittest.TestCase):
    def setUp(self):
        self.fixture = current.CurrentPolicyTests(methodName='runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.rows = self.fixture.fill()
        self.root, self.path, self.job = self.fixture.root, self.fixture.path, self.fixture.job
        self.art_path = self.root / 'assets/synthetic-title.png'
        legacy.Image.new('RGBA', (320, 60), (233, 44, 77, 255)).save(self.art_path)
        self.art = dict(path='assets/synthetic-title.png', exact_text='合成测试标题',
            prompt='SYNTHETIC TEST RECORD, not generated artwork', mode='built-in')
        self.rows[0].update(public_text='合成区域说明', basis='frame', evidence_ref='synthetic test only')
        self.spec = dict(title=self.art['exact_text'], claim='synthetic layout test only',
            output='assets/collages/with-art.png', frames=self.rows[:2], imagegen_title_art=self.art)

    @unittest.skipUnless(legacy.FONT, 'set ARTICLE_FONT for Chinese collage test')
    def test_provided_art_is_composited_outside_original_frames_and_bound_to_hash(self):
        source_hashes = [legacy.sha256(self.root / row['path']) for row in self.rows[:2]]
        output, manifest_path = legacy.build(self.path, self.spec, legacy.FONT)
        manifest = legacy.read_json(manifest_path)
        self.assertEqual(manifest['title_rendering'], 'provided-imagegen-art')
        record = manifest['imagegen_title_art']
        self.assertEqual(record['sha256'], legacy.sha256(self.art_path))
        self.assertEqual(record['placement'], 'top outside source frames')
        self.assertEqual(check_title_art(manifest, self.root), [])
        with legacy.Image.open(output) as image, legacy.Image.open(self.art_path) as art:
            self.assertEqual(image.crop(record['output_rect']).tobytes(), art.convert('RGB').tobytes())
        self.assertEqual(source_hashes, [legacy.sha256(self.root / row['path']) for row in self.rows[:2]])
        self.assertTrue(any(edit.get('operation') == 'place-provided-title-art' for edit in manifest['edits']))

    @unittest.skipUnless(legacy.FONT, 'set ARTICLE_FONT for Chinese collage test')
    def test_art_is_checked_under_mixed_policy_too(self):
        self.job['account'] = self.job['identity']['account'] = 'entertainment'
        self.job['visual_policy'] = SOURCE_GIF_POLICY
        legacy.write_json(self.path, self.job)
        _, manifest_path = legacy.build(self.path, self.spec, legacy.FONT)
        manifest = legacy.read_json(manifest_path)
        self.assertEqual(manifest['public_annotations']['items'][0]['text'], '合成区域说明')
        self.assertEqual(check_title_art(manifest, self.root), [])

    @unittest.skipUnless(legacy.FONT, 'set ARTICLE_FONT for Chinese collage test')
    def test_declared_text_mismatch_is_rejected_before_output(self):
        spec = copy.deepcopy(self.spec)
        spec['imagegen_title_art']['exact_text'] = '另一标题'
        with self.assertRaisesRegex(ValueError, 'exact title text'):
            legacy.build(self.path, spec, legacy.FONT)
        self.assertFalse((self.root / spec['output']).exists())

    @unittest.skipUnless(legacy.FONT, 'set ARTICLE_FONT for Chinese collage test')
    def test_missing_art_preserves_historical_local_font_label(self):
        spec = copy.deepcopy(self.spec)
        spec.pop('imagegen_title_art')
        _, manifest_path = legacy.build(self.path, spec, legacy.FONT)
        manifest = legacy.read_json(manifest_path)
        self.assertEqual(manifest['title_rendering'], 'local-font')
        self.assertNotIn('imagegen_title_art', manifest)

    @unittest.skipUnless(legacy.FONT, 'set ARTICLE_FONT for Chinese collage test')
    def test_new_policy_rejects_missing_title_art_before_creating_output(self):
        self.job['visual_plan']['title_art_policy'] = TITLE_ART_POLICY
        legacy.write_json(self.path, self.job)
        spec = copy.deepcopy(self.spec)
        spec.pop('imagegen_title_art')
        with self.assertRaisesRegex(ValueError, 'title.*art|ImageGen'):
            legacy.build(self.path, spec, legacy.FONT)
        self.assertFalse((self.root / spec['output']).exists())

    @unittest.skipUnless(legacy.FONT, 'set ARTICLE_FONT for Chinese collage test')
    def test_actual_art_content_mutation_invalidates_fingerprint_and_content_check(self):
        _, manifest_path = legacy.build(self.path, self.spec, legacy.FONT)
        manifest = legacy.read_json(manifest_path)
        self.job['blocks'][1].update(src=self.spec['output'],
            collage_manifest=manifest_path.relative_to(self.root).as_posix())
        self.job['collage_manifests'][0] = manifest_path.relative_to(self.root).as_posix()
        self.assertEqual(legacy.content_checks(self.job, self.root), [])
        before = legacy.fingerprint(self.job, self.root)
        legacy.Image.new('RGBA', (320, 60), 'blue').save(self.art_path)
        self.assertNotEqual(legacy.fingerprint(self.job, self.root), before)
        self.assertTrue(any('artwork mode/hash mismatch' in e for e in legacy.content_checks(self.job, self.root)))
        self.assertTrue(check_title_art(manifest, self.root))


if __name__ == '__main__':
    unittest.main()
