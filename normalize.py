"""
normalize.py

Shared module that converts raw crawler records (Instagram / Facebook / any
future platform) into a single, platform-agnostic *content* schema.

The normalized output is designed to be consumed directly by a web CMS as
"trending content" items, no matter which platform the data came from.
"""

import re
from datetime import datetime

HASHTAG_RE = re.compile(r'#(\w+)')

# Recognized date formats when records arrive as strings (e.g. from CSV).
_DATE_FORMATS = (
    '%Y-%m-%d %H:%M:%S',
    '%Y-%m-%d %H:%M:%S%z',
    '%Y-%m-%dT%H:%M:%S%z',
    '%Y-%m-%dT%H:%M:%S',
    '%Y-%m-%d',
)


def _safe_int(value, default=0):
    """Best-effort int conversion; returns `default` when not convertible."""
    try:
        if value is None or value == '':
            return default
        if isinstance(value, float) and value != value:  # NaN guard
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def _to_iso(value):
    """Normalize a date value to an ISO-8601 string, or None."""
    if value is None or value == '':
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    text = str(value).strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).isoformat()
        except ValueError:
            continue
    return text


def extract_hashtags(text):
    """Extract unique hashtags (without the '#') from a text body."""
    if not text:
        return []
    return list(dict.fromkeys(m.group(1) for m in HASHTAG_RE.finditer(str(text))))


def normalize_record(record, source_file=None):
    """
    Convert one raw crawler record (dict) into a normalized content item.

    The raw record may come from any platform crawler. Field lookup is done
    with .get() fallbacks so both current and legacy CSV layouts work.
    """
    record = record or {}
    platform = str(record.get('source') or 'unknown').lower()
    text = record.get('text') or record.get('caption') or ''
    likes = _safe_int(record.get('likes'))
    comments = _safe_int(record.get('comments') or record.get('comments_count'))
    shares = _safe_int(record.get('shares'))
    views = _safe_int(record.get('views'))

    permalink = (record.get('url') or record.get('post_url')
                 or record.get('link') or '')
    media_url = record.get('image') or record.get('video_url') or ''

    return {
        'platform': platform,
        'content_id': str(record.get('id') or record.get('post_id') or ''),
        'author': (record.get('username') or record.get('owner_username')
                   or record.get('page') or ''),
        'text': str(text),
        'published_at': _to_iso(record.get('date')),
        'likes': likes,
        'comments': comments,
        'shares': shares,
        'views': views,
        'engagement': likes + comments + shares,
        'hashtags': extract_hashtags(text),
        'media_url': str(media_url),
        'permalink': str(permalink),
        'is_video': bool(record.get('is_video')),
        'source_file': source_file,
    }
