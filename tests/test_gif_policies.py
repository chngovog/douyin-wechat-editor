"""Portable routing/integrity tests with synthetic media and synthetic review records.

Technical GIF validation is mocked here because the existing editorial fixture has
no playable source. test_basketball_gif separately exercises the real encoder.
"""
import argparse
import base64
import contextlib
import copy
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_current_policies as current
import test_pipeline as legacy
from integrity import check_embedded_visuals
from policies import (BASKETBALL_GIF_POLICY, SOURCE_GIF_POLICY, TITLE_ART_POLICY,
                      VISUAL_POLICY)


class GifPolicyRoutingTests(unittest.TestCase):
    def test_dream_slot_defaults_and_rejected_overrides(self):
        with tempfile.TemporaryDirectory(prefix='dream-slots-') as temp:
            for slot in ('09', '09:00', '14', '14:00', '21', '21:00'):
                with self.subTest(slot=slot):
                    slug = 'dream-' + slot.replace(':', '-')
                    command = ['init', '--project-root', temp, '--slug', slug, '--account', 'dream',
                               '--scheduled-slot', slot]
                    expected = SOURCE_GIF_POLICY if slot.startswith('09') else VISUAL_POLICY
                    disallowed = VISUAL_POLICY if expected == SOURCE_GIF_POLICY else SOURCE_GIF_POLICY
                    rejected = legacy.pipeline.build_parser().parse_args(command + ['--visual-policy', disallowed])
                    with self.assertRaises(ValueError):
                        rejected.func(rejected)
                    self.assertFalse((Path(temp) / slug).exists())
                    args = legacy.pipeline.build_parser().parse_args(command)
                    with contextlib.redirect_stdout(io.StringIO()):
                        args.func(args)
                    job = legacy.read_json(Path(temp) / slug / 'article-job.json')
                    self.assertEqual(job['scheduled_slot'], slot[:2])
                    self.assertEqual(job['visual_policy'], expected)
                    self.assertEqual('gif_manifests' in job, expected == SOURCE_GIF_POLICY)

    def test_real_cli_defaults_keep_account_routing_and_title_art_gate(self):
        with tempfile.TemporaryDirectory(prefix='portable-policy-') as temp:
            for account in ('dream', 'basketball', 'digital', 'entertainment'):
                with self.subTest(account=account):
                    result = subprocess.run([sys.executable, '-X', 'utf8', str(legacy.SCRIPTS / 'article_pipeline.py'),
                        'init', '--project-root', temp, '--slug', account, '--account', account],
                        capture_output=True, text=True, encoding='utf-8', timeout=20)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    job = legacy.read_json(Path(temp) / account / 'article-job.json')
                    expected = SOURCE_GIF_POLICY if account in ('digital', 'entertainment') else VISUAL_POLICY
                    self.assertEqual(job['visual_policy'], expected)
                    self.assertEqual(job['visual_plan']['title_art_policy'], TITLE_ART_POLICY)
                    self.assertIsNone(job['preview'])
                    if expected == SOURCE_GIF_POLICY:
                        self.assertEqual(job['gif_manifests'], [])
                        self.assertEqual(job['visual_plan']['gif_review'], {})

    def test_explicit_policies_accept_only_their_account_scope_before_creating_task(self):
        with tempfile.TemporaryDirectory(prefix='portable-policy-') as temp:
            for policy in (VISUAL_POLICY, BASKETBALL_GIF_POLICY, SOURCE_GIF_POLICY):
                for account in ('dream', 'basketball', 'digital', 'entertainment'):
                    with self.subTest(policy=policy, account=account):
                        slug = f'{account}-{policy}'
                        args = legacy.pipeline.build_parser().parse_args(['init', '--project-root', temp,
                            '--slug', slug, '--account', account, '--visual-policy', policy])
                        accepted = (policy == VISUAL_POLICY or
                            policy == BASKETBALL_GIF_POLICY and account == 'basketball' or
                            policy == SOURCE_GIF_POLICY and account != 'dream')
                        if accepted:
                            with contextlib.redirect_stdout(io.StringIO()):
                                args.func(args)
                            job = legacy.read_json(Path(temp) / slug / 'article-job.json')
                            self.assertEqual(job['visual_policy'], policy)
                        else:
                            with self.assertRaises(ValueError):
                                args.func(args)
                            self.assertFalse((Path(temp) / slug).exists())


class GifIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.fixture = current.CurrentPolicyTests(methodName='runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.fixture.fill()
        self.root, self.path, self.job = self.fixture.root, self.fixture.path, self.fixture.job
        self.job['account'] = self.job['identity']['account'] = 'entertainment'
        self.job['visual_policy'] = SOURCE_GIF_POLICY
        self.job['source'].update(video_id='synthetic-video-id', page_url='https://example.invalid/synthetic')
        self.gif = self.root / 'assets/action.gif'
        frames = [legacy.Image.new('RGB', (32, 24), color) for color in ('red', 'blue', 'green')]
        frames[0].save(self.gif, save_all=True, append_images=frames[1:], duration=100, loop=0)
        self.manifest_name = 'assets/action.gif.json'
        self.manifest = self.root / self.manifest_name
        legacy.write_json(self.manifest, dict(kind='source-video-gif', output='assets/action.gif',
            output_sha256=legacy.sha256(self.gif), source=copy.deepcopy(self.job['source']),
            fixture_note='Synthetic fixture: technical validation mocked in this test only'))
        self.job['blocks'][1] = dict(type='figure', visual='source-video-gif', src='assets/action.gif',
            gif_manifest=self.manifest_name, claim='synthetic continuous action', caption='合成动作说明')
        self.job['collage_manifests'] = self.job['collage_manifests'][1:]
        self.job['gif_manifests'] = [self.manifest_name]
        self.review_keys = ('continuous_action_checked', 'source_context_checked', 'mobile_375_checked',
                            'playback_checked', 'silent_understandable_checked')
        self.job['visual_plan'].update(gif_selection_reason='Synthetic unit test action only',
            gif_review={**{key: True for key in self.review_keys}, 'output_sha256': legacy.sha256(self.gif)})
        patcher = mock.patch('basketball_gif.validate', return_value=[])
        self.validate_gif = patcher.start()
        self.addCleanup(patcher.stop)

    def errors(self, job=None):
        return legacy.content_checks(job or self.job, self.root)

    def render(self):
        legacy.write_json(self.path, self.job)
        with contextlib.redirect_stdout(io.StringIO()):
            legacy.pipeline.cmd_render(argparse.Namespace(job=str(self.path)))
        self.job = legacy.read_json(self.path)
        self.fixture.job = self.job
        self.fixture.reviewed_fixture()

    def test_valid_mixed_policy_calls_validator_with_exact_bound_source(self):
        self.assertEqual(self.errors(), [])
        self.validate_gif.assert_called_once_with(self.manifest, self.root, self.job['source'])
        self.render()
        self.assertEqual(legacy.final_checks(self.job, self.root), [])
        self.assertEqual(check_embedded_visuals(self.job, self.root), [])
        with legacy.Image.open(self.gif) as image:
            self.assertGreater(image.n_frames, 1)

    def test_source_validation_failure_is_not_swallowed(self):
        self.validate_gif.return_value = ['expected source video hash differs']
        self.assertIn('GIF: expected source video hash differs', self.errors())
        legacy.write_json(self.path, self.job)
        with self.assertRaises(legacy.pipeline.ArticleError):
            legacy.pipeline.cmd_render(argparse.Namespace(job=str(self.path)))
        self.assertFalse((self.root / self.job['output']).exists())

    def test_account_scope_is_enforced_for_existing_jobs(self):
        for account, policy, accepted in [('basketball', BASKETBALL_GIF_POLICY, True),
                ('basketball', SOURCE_GIF_POLICY, True), ('dream', SOURCE_GIF_POLICY, False),
                ('entertainment', BASKETBALL_GIF_POLICY, False), ('digital', BASKETBALL_GIF_POLICY, False)]:
            with self.subTest(account=account, policy=policy):
                job = copy.deepcopy(self.job)
                job['account'] = job['identity']['account'] = account
                job['visual_policy'] = policy
                if accepted:
                    self.assertEqual(self.errors(job), [])
                else:
                    self.assertTrue(any('limited to' in error for error in self.errors(job)))

    def test_dream_gif_requires_original_morning_slot_on_readback(self):
        self.job['account'] = self.job['identity']['account'] = 'dream'
        self.job['scheduled_slot'] = '09'
        self.assertEqual(self.errors(), [])
        self.render()
        self.assertEqual(legacy.final_checks(self.job, self.root), [])
        self.assertEqual(check_embedded_visuals(self.job, self.root), [])
        self.job['scheduled_slot'] = '14:00'
        self.assertTrue(any('limited to' in error for error in self.errors()))
        self.job['scheduled_slot'] = '09'
        self.job['visual_policy'] = VISUAL_POLICY
        self.assertTrue(any('requires a source GIF' in error for error in self.errors()))
        del self.job['visual_policy']
        self.assertTrue(any('missing its visual policy' in error for error in self.errors()))

    def test_digital_keeps_its_decision_and_official_source_gates(self):
        self.job['account'] = self.job['identity']['account'] = 'digital'
        self.assertTrue(any('digital_decision' in error for error in self.errors()))
        self.job['digital_decision'] = {key: 'synthetic test only' for key in (
            'conditional_decision', 'target_users', 'non_target_users', 'checked_at',
            'basis', 'title_answer', 'coverage_note')}
        self.job['digital_decision'].update(coverage_complete=True,
            subjects=[dict(name=f'test{i}', basis='test', evidence='test') for i in range(2)],
            dimensions=[dict(name=f'test{i}', finding='test', evidence='test') for i in range(3)])
        self.assertTrue(any('official-primary' in error for error in self.errors()))
        self.job.setdefault('sources', []).append(dict(name='合成来源',
            url='https://example.invalid/primary', **{'class': 'official-primary'}))
        self.assertEqual(self.errors(), [])

    def test_registration_shape_and_selection_reason_cannot_be_omitted(self):
        for names in ([], [self.manifest_name, self.manifest_name], ['assets/other.json']):
            with self.subTest(manifests=names):
                job = copy.deepcopy(self.job)
                job['gif_manifests'] = names
                self.assertTrue(any('registered GIF' in error for error in self.errors(job)))
        job = copy.deepcopy(self.job)
        job['visual_plan']['gif_selection_reason'] = ''
        self.assertTrue(any('selection reason' in error for error in self.errors(job)))
        job = copy.deepcopy(self.job)
        job['blocks'][-1] = copy.deepcopy(job['blocks'][1])
        self.assertTrue(any('exactly one source GIF' in error for error in self.errors(job)))
        job = copy.deepcopy(self.job)
        job['visual_policy'] = VISUAL_POLICY
        self.assertTrue(any('source GIF requires' in error for error in self.errors(job)))

    def test_every_review_flag_and_current_hash_are_required(self):
        for key in self.review_keys:
            with self.subTest(review=key):
                job = copy.deepcopy(self.job)
                job['visual_plan']['gif_review'][key] = False
                self.assertTrue(any(key in error for error in self.errors(job)))
        self.job['visual_plan']['gif_review']['output_sha256'] = '0' * 64
        self.assertTrue(any('visual review hash' in error for error in self.errors()))

    def test_two_visuals_need_separating_text_and_distinct_claims_in_either_order(self):
        for reverse in (False, True):
            job = copy.deepcopy(self.job)
            if reverse:
                job['blocks'][1], job['blocks'][3] = job['blocks'][3], job['blocks'][1]
            self.assertEqual(self.errors(job), [])
            no_text = copy.deepcopy(job)
            no_text['blocks'].pop(2)
            self.assertTrue(any('paragraph between' in error for error in self.errors(no_text)))
            gif = next(block for block in job['blocks'] if block.get('visual') == 'source-video-gif')
            gif['claim'] = legacy.read_json(self.root / job['collage_manifests'][0])['claim']
            self.assertTrue(any('distinct evidence claim' in error for error in self.errors(job)))

    def test_changed_manifest_and_gif_bytes_invalidate_render_fingerprint(self):
        self.render()
        old_manifest = self.manifest.read_bytes()
        record = legacy.read_json(self.manifest)
        record['fixture_note'] = 'changed after render'
        legacy.write_json(self.manifest, record)
        self.assertTrue(any('inputs changed' in error for error in legacy.final_checks(self.job, self.root)))
        self.manifest.write_bytes(old_manifest)
        self.assertEqual(legacy.final_checks(self.job, self.root), [])
        with self.gif.open('ab') as handle:
            handle.write(b'test mutation')
        self.assertTrue(any('inputs changed' in error for error in legacy.final_checks(self.job, self.root)))

    def test_html_rejects_first_frame_substitute_even_when_html_hash_is_refreshed(self):
        self.render()
        output = self.root / self.job['output']
        html = output.read_text(encoding='utf-8-sig')
        original = 'data:image/gif;base64,' + base64.b64encode(self.gif.read_bytes()).decode('ascii')
        still = io.BytesIO()
        with legacy.Image.open(self.gif) as image:
            image.convert('RGB').save(still, format='PNG')
        for mime in ('image/png', 'image/gif'):
            with self.subTest(mime=mime):
                replacement = f'data:{mime};base64,' + base64.b64encode(still.getvalue()).decode('ascii')
                self.assertIn(original, html)
                output.write_text(html.replace(original, replacement), encoding='utf-8')
                self.job['build']['html_sha256'] = legacy.sha256(output)
                errors = check_embedded_visuals(self.job, self.root)
                self.assertTrue(any('encoding/type mismatch' in e or 'bytes differ' in e for e in errors))
                self.assertTrue(any('HTML' in e for e in legacy.final_checks(self.job, self.root)))

    def test_html_rejects_changed_manifest_attribute(self):
        self.render()
        output = self.root / self.job['output']
        html = output.read_text(encoding='utf-8-sig')
        output.write_text(html.replace('data-gif-manifest="assets/action.gif.json"',
            'data-gif-manifest="assets/other.gif.json"'), encoding='utf-8')
        self.assertTrue(any('manifest differs' in e for e in check_embedded_visuals(self.job, self.root)))

    def test_new_title_art_gate_rejects_missing_art_but_unmarked_history_is_compatible(self):
        self.assertEqual(self.errors(), [])
        self.job['visual_plan']['title_art_policy'] = TITLE_ART_POLICY
        self.assertTrue(any('provided ImageGen artwork' in error for error in self.errors()))


if __name__ == '__main__':
    unittest.main()
