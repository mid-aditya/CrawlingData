"""
youtube_crawler.py

Crawls public YouTube channel videos using yt-dlp.

yt-dlp is actively maintained and requires no login for public channel/video
metadata (views, likes, comments, upload dates, thumbnails, tags). This module
shows how easy it is to add a *new platform* to the system:

  1. Write a crawler that yields one dict per content item (any layout you like),
  2. Let normalize.normalize_record() map it into the shared CMS-ready schema.

Reports progress through an optional callback (total = max_videos) and saves
results as CSV into `output_dir`.
"""

import os
import re
from datetime import datetime

import pandas as pd

_HANDLE_RE = re.compile(r'^@[\w.\-]+$')


def _channel_url(target):
    """Normalize a user-supplied channel reference into a videos-tab URL."""
    target = (target or '').strip()
    if not target:
        raise ValueError('YouTube channel handle/URL is required.')
    if 'youtube.com' in target or 'youtu.be' in target:
        # Accept full channel URLs (with or without /videos tab).
        base = target.rstrip('/')
        if base.endswith('/videos'):
            return base
        if '@' in base:
            return f'{base}/videos'
        return base
    # Strip a stray trailing /videos so '@name/videos' doesn't double up.
    if target.endswith('/videos'):
        target = target[:-len('/videos')]
    if _HANDLE_RE.match(target):
        return f'https://www.youtube.com/{target}/videos'
    # Fallback: treat bare text as a channel handle.
    return f'https://www.youtube.com/@{target}/videos'


def _csv_safe(value):
    """Guard against CSV formula injection (Excel treats leading =, +, -, @
    as formulas). Prefix such cells with an apostrophe."""
    if isinstance(value, str) and value and value[0] in '=+-@':
        return "'" + value
    return value


def _format_upload_date(value):
    """yt-dlp upload_date is YYYYMMDD; normalize to ISO date (or None)."""
    if not value:
        return None
    try:
        return datetime.strptime(str(value), '%Y%m%d').strftime('%Y-%m-%d')
    except ValueError:
        return None


def _apply_cookies(ydl_opts):
    """
    Attach YouTube cookies from environment config so age/geo-restricted or
    private content can be accessed. Two mutually supported sources:

      - YT_COOKIES_FILE=path            Netscape cookies.txt exported from a
                                        browser (see README for the workflow).
      - YT_COOKIES_FROM_BROWSER=chrome  Read cookies straight from an installed
                                        browser profile (chrome/edge/firefox/
                                        brave/opera/vivaldi, optional ':Profile').

    YT_COOKIES_FILE wins when both are set. A missing file produces a clear
    warning instead of failing silently (the crawl continues anonymously).
    """
    cookies_file = (os.environ.get('YT_COOKIES_FILE') or '').strip()
    if cookies_file:
        if not os.path.isfile(cookies_file):
            print(f'WARNING: YT_COOKIES_FILE is set but file not found: '
                  f'{cookies_file}. Falling back to other cookie sources.')
        else:
            ydl_opts['cookiefile'] = cookies_file
            print(f'Using YouTube cookies from file: {cookies_file}')
            return

    browser = (os.environ.get('YT_COOKIES_FROM_BROWSER') or '').strip()
    if browser:
        # yt-dlp expects a tuple, e.g. ('chrome',) or ('chrome', 'Default').
        parts = browser.split(':')
        name = parts[0].strip().lower()
        if not name:
            print(f'WARNING: YT_COOKIES_FROM_BROWSER is set but has no browser '
                  f'name ({browser!r}). Continuing without cookies.')
            return
        # Support BROWSER[:PROFILE[:KEYRING[:CONTAINER]]] for yt-dlp.
        rest = [p.strip() for p in parts[1:]]
        ydl_opts['cookiesfrombrowser'] = (name, *rest)
        print(f'Using YouTube cookies from browser: {browser} '
              f'(close the browser first for best results)')


def crawl_youtube(target_channel, max_videos=10, progress_callback=None, output_dir='data'):
    """
    Crawl up to `max_videos` recent videos from a YouTube channel.

    Args:
        target_channel: Channel handle ('@name'), full URL, or bare name.
        max_videos:     Maximum number of videos to collect (default 10).
        progress_callback: Optional callable(scraped_count, total, message).
        output_dir:     Directory where the resulting CSV is written.

    Returns:
        Path to the saved CSV file, or None if no data was collected.

    Raises:
        ValueError: Channel not found / private / unreachable, or no videos.
    """
    print(f"Starting crawl for YouTube channel: {target_channel}")
    os.makedirs(output_dir, exist_ok=True)

    try:
        import yt_dlp
    except ImportError as exc:
        raise RuntimeError(
            'The "yt-dlp" package is not installed. Run: pip install -r requirements.txt'
        ) from exc

    url = _channel_url(target_channel)
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'extract_flat': False,          # full metadata per video (likes/comments/date)
        'playlist_items': f'1-{max_videos}',
        'ignoreerrors': True,           # skip individual broken videos, keep going
        'noplaylist': False,
    }
    _apply_cookies(ydl_opts)

    posts_data = []
    channel_name = target_channel
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if not info or not info.get('entries'):
                raise ValueError(
                    f'Could not find any videos for YouTube channel "{target_channel}". '
                    'Check the handle/URL and that the channel is public.'
                )
            channel_name = info.get('channel') or info.get('uploader') or target_channel
            for entry in info['entries']:
                if not entry or not entry.get('id'):
                    continue
                title = entry.get('title') or '(untitled)'
                video_url = entry.get('webpage_url') or f'https://www.youtube.com/watch?v={entry["id"]}'
                posts_data.append({
                    'source': 'youtube',
                    'id': entry.get('id'),
                    'username': _csv_safe(channel_name),
                    'date': _format_upload_date(entry.get('upload_date')),
                    'likes': entry.get('like_count') or 0,
                    'comments_count': entry.get('comment_count') or 0,
                    'views': entry.get('view_count') or 0,
                    'caption': _csv_safe(title),
                    'description': _csv_safe(entry.get('description') or ''),
                    'url': video_url,
                    'image': entry.get('thumbnail') or '',
                    'duration_sec': entry.get('duration'),
                    'is_video': True,
                })
                if progress_callback:
                    progress_callback(len(posts_data), max_videos,
                                      f'Scraped video {len(posts_data)}/{max_videos}')
    except yt_dlp.utils.DownloadError as exc:
        raise ValueError(
            f'Could not reach YouTube channel "{target_channel}" '
            f'(private, removed, or network error): {exc}'
        ) from exc

    if not posts_data:
        print('No data collected.')
        return None

    df = pd.DataFrame(posts_data)
    safe_name = re.sub(r'[^\w\-]', '_', channel_name)[:40] or 'channel'
    filename = os.path.join(
        output_dir,
        f'youtube_{safe_name}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv',
    )
    df.to_csv(filename, index=False, encoding='utf-8')
    print(f"Data saved to {filename}")
    return filename


if __name__ == '__main__':
    target = input('Enter YouTube channel handle (@name) or URL: ')
    try:
        max_videos = int(input('Max videos to crawl [10]: ') or 10)
    except ValueError:
        max_videos = 10
    crawl_youtube(target, max_videos=max_videos)
