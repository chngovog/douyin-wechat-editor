"""Versioned editorial defaults; local estimates, never platform guarantees."""
from __future__ import annotations

from html.parser import HTMLParser
import re

WORD_POLICY = 'wechat-visible-text-400-500-2026-10-13'
VISUAL_POLICY = 'two-annotated-collages-2026-10-11'
BASKETBALL_GIF_POLICY = 'basketball-gif-and-collage-2026-11-15'
SOURCE_GIF_POLICY = 'source-gif-and-collage-2026-11-16'
GIF_POLICIES = {BASKETBALL_GIF_POLICY, SOURCE_GIF_POLICY}
VISUAL_POLICIES = (VISUAL_POLICY, BASKETBALL_GIF_POLICY, SOURCE_GIF_POLICY)
FRAME_POLICY = 'compact-2-4-2026-10-12'
TITLE_ART_POLICY = 'imagegen-title-art-2026-10-22'
DELIVERY_POLICY = 'article-and-two-covers-2026-10-12'
EDITORIAL_POLICY = 'substantive-value-and-voice-2026-10-12'


def visual_policy_for_account(account, requested=None, scheduled_slot=None):
    if scheduled_slot not in (None, '09', '09:00', '14', '14:00', '21', '21:00'):
        raise ValueError('scheduled slot must be 09:00, 14:00 or 21:00')
    dream_morning = account == 'dream' and scheduled_slot in ('09', '09:00')
    policy = requested if requested is not None else (
        SOURCE_GIF_POLICY if dream_morning or account in {'digital', 'entertainment'} else VISUAL_POLICY)
    if policy not in VISUAL_POLICIES:
        raise ValueError(f'unsupported visual policy: {policy}')
    if policy == BASKETBALL_GIF_POLICY and account != 'basketball':
        raise ValueError('legacy basketball GIF policy is limited to basketball')
    if policy == SOURCE_GIF_POLICY and not dream_morning and account not in {'basketball', 'digital', 'entertainment'}:
        raise ValueError('source GIF policy is limited to morning Dream, basketball, digital and entertainment')
    if dream_morning and policy != SOURCE_GIF_POLICY:
        raise ValueError('a Dream article assigned to 09:00 requires a source GIF and a collage')
    return policy


class VisibleText(HTMLParser):
    """Extract our renderer's main content, not tags, alt, metadata or scripts."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.parts = {k: [] for k in ('title', 'body', 'captions', 'byline', 'sources')}

    def handle_starttag(self, tag, attrs):
        if tag not in {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}:
            self.stack.append((tag, dict(attrs)))

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        tags = {t for t, _ in self.stack}
        if 'main' not in tags or tags.intersection({'script', 'style', 'template'}):
            return
        classes = {c for _, a in self.stack for c in a.get('class', '').split()}
        kind = ('title' if 'h1' in tags else 'sources' if 'sources' in classes
                else 'byline' if 'byline' in classes else 'captions' if 'figcaption' in tags else 'body')
        self.parts[kind].append(data)


def extract_text(html):
    parser = VisibleText()
    parser.feed(html)
    return {k: re.sub(r'\s+', '', ''.join(v)) for k, v in parser.parts.items()}


def count_report(actual, expected):
    parts = extract_text(actual)
    counts = {k: len(v) for k, v in parts.items()}
    body = sum(v for k, v in counts.items() if k != 'title')
    return {
        'policy': WORD_POLICY, 'scope': 'local visible-character estimate; not verified in WeChat',
        'body_visible_chars': body, 'copy_all_visible_chars': body + counts['title'],
        'breakdown': counts, 'cjk_reference_only': len(re.findall(r'[\u4e00-\u9fff]', ''.join(parts.values()))),
        'text_matches_job': parts == extract_text(expected), 'wechat_editor_count': None,
    }


def count_errors(report):
    errors = []
    if not 400 <= report['body_visible_chars'] <= 500:
        errors.append(f"complete body must be 400-500 visible characters: {report['body_visible_chars']}")
    if report['copy_all_visible_chars'] > 500:
        errors.append(f"including H1 exceeds 500: {report['copy_all_visible_chars']}")
    if not report['text_matches_job']:
        errors.append('HTML text differs from current job; render again')
    return errors
