"""
Sygma Data Crawler — Flask application.

Features:
- Background crawl jobs (thread-based, in-memory registry) so requests never
  block while a crawl is running. Poll /api/jobs/<id> for live progress.
- Security: CSV filenames are validated against path traversal, debug mode is
  opt-in via env vars, and crawler packages are imported lazily.
- CMS-ready output: /api/content (aggregated feed) and /api/content/<file>
  return a normalized, platform-agnostic content schema.
"""

import glob
import os
import re
import threading
import uuid
from datetime import datetime, timezone

import pandas as pd
from flask import Flask, jsonify, render_template, request, send_file

import normalize

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, 'data')
os.makedirs(DATA_DIR, exist_ok=True)


def _load_dotenv():
    """Minimal .env loader (no third-party dependency).

    Reads KEY=VALUE lines from a .env file next to this script into the
    process environment, without overriding variables already set.
    """
    path = os.path.join(BASE_DIR, '.env')
    if not os.path.isfile(path):
        return
    try:
        with open(path, encoding='utf-8-sig') as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                key, _, value = line.partition('=')
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
    except OSError:
        pass


_load_dotenv()



def _migrate_legacy_csvs():
    """Move previously root-level crawl CSVs into the data directory (once)."""
    for path in glob.glob(os.path.join(BASE_DIR, '*.csv')):
        dest = os.path.join(DATA_DIR, os.path.basename(path))
        if not os.path.exists(dest):
            try:
                os.replace(path, dest)
            except OSError:
                pass


_migrate_legacy_csvs()

app = Flask(__name__)
app.config['JSON_SORT_KEYS'] = False
app.config['MAX_CONTENT_LENGTH'] = 1 * 1024 * 1024  # 1 MB request body cap

# ---------------------------------------------------------------------------
# Security helpers
# ---------------------------------------------------------------------------

SAFE_CSV_RE = re.compile(r'^[\w][\w.\- ]*\.csv$')  # unicode word chars + space/dot/dash; no slashes/quotes
PLATFORMS = {'instagram', 'facebook', 'youtube'}
MAX_TARGET_LEN = 200


def _resolve_csv(name):
    """
    Resolve a user-supplied filename to a safe path inside DATA_DIR.

    Returns None for anything that is not a plain CSV filename living directly
    in the data directory (blocks '..', absolute paths, subdirectories, and
    URL-encoded traversal attempts).
    """
    name = os.path.basename(name or '')
    if not SAFE_CSV_RE.match(name):
        return None
    path = os.path.join(DATA_DIR, name)
    if os.path.commonpath([os.path.abspath(path), os.path.abspath(DATA_DIR)]) != os.path.abspath(DATA_DIR):
        return None
    if not os.path.isfile(path):
        return None
    return path


def _pyval(value):
    """Convert a possibly-numpy scalar to a plain JSON-serializable Python value."""
    if value is None:
        return None
    item = getattr(value, 'item', None)
    if callable(item):
        try:
            return item()
        except Exception:
            return str(value)
    return value


def _df_records(df):
    """pandas DataFrame -> list of plain dicts (NaN -> None, numpy -> python)."""
    df = df.where(pd.notnull(df), None)
    out = []
    for _, row in df.iterrows():
        out.append({str(col): _pyval(val) for col, val in row.items()})
    return out


def _content_items(path, limit=None):
    """Normalized content items read from one CSV path."""
    try:
        df = pd.read_csv(path)
    except Exception:
        return []
    source_file = os.path.basename(path)
    items = []
    for record in _df_records(df):
        items.append(normalize.normalize_record(record, source_file=source_file))
        if limit and len(items) >= limit:
            break
    return items


# ---------------------------------------------------------------------------
# Background job system
# ---------------------------------------------------------------------------

JOBS = {}
JOBS_LOCK = threading.Lock()
CRAWL_SEMAPHORE = threading.Semaphore(2)  # max concurrent crawls (rate-limit friendly)

_JOB_FIELDS = (
    'id', 'platform', 'target', 'status', 'params', 'scraped', 'total',
    'message', 'filename', 'error', 'created_at', 'started_at', 'finished_at',
)


def _now():
    return datetime.now(timezone.utc).isoformat()


def _job_snapshot(job):
    return {k: job.get(k) for k in _JOB_FIELDS}


def _update_progress(job_id, scraped, total=None, message=None):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return
        job['scraped'] = scraped
        if total is not None:
            job['total'] = total
        if message:
            job['message'] = message


def _run_job(job_id, platform, target, params):
    with CRAWL_SEMAPHORE:
        with JOBS_LOCK:
            job = JOBS[job_id]
            job['status'] = 'running'
            job['started_at'] = _now()
        try:
            # Lazy imports: the API stays up even if a crawler dependency is
            # missing; the job simply fails with a clear message.
            if platform == 'instagram':
                from instagram_crawler import crawl_instagram
                filename = crawl_instagram(
                    target,
                    max_posts=params.get('max_posts', 50),
                    progress_callback=lambda cur, total=None, msg=None:
                        _update_progress(job_id, cur, total, msg),
                    output_dir=DATA_DIR,
                )
            elif platform == 'youtube':
                from youtube_crawler import crawl_youtube
                filename = crawl_youtube(
                    target,
                    max_videos=params.get('max_videos', 10),
                    progress_callback=lambda cur, total=None, msg=None:
                        _update_progress(job_id, cur, total, msg),
                    output_dir=DATA_DIR,
                )
            else:
                from facebook_crawler import crawl_facebook
                filename = crawl_facebook(
                    target,
                    pages=params.get('pages', 2),
                    progress_callback=lambda cur, total=None, msg=None:
                        _update_progress(job_id, cur, total, msg),
                    output_dir=DATA_DIR,
                )

            with JOBS_LOCK:
                job = JOBS[job_id]
                if filename:
                    job['status'] = 'completed'
                    job['filename'] = os.path.basename(filename)
                    job['message'] = f"Data saved to {job['filename']}"
                else:
                    job['status'] = 'failed'
                    job['error'] = ('No data collected. The profile/page may be '
                                    'private, blocked, or invalid.')
        except Exception as exc:
            with JOBS_LOCK:
                job = JOBS[job_id]
                job['status'] = 'failed'
                job['error'] = str(exc)
        finally:
            with JOBS_LOCK:
                job = JOBS.get(job_id)
                if job:
                    job['finished_at'] = _now()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route('/')
def home():
    return render_template('index.html')


@app.route('/api/crawl', methods=['POST'])
def run_crawl():
    payload = request.get_json(silent=True) or {}
    platform = str(payload.get('platform') or '').lower()
    target = str(payload.get('target') or '').strip()

    if platform not in PLATFORMS:
        return jsonify({'status': 'error', 'message': 'Invalid platform'}), 400
    if not target or len(target) > MAX_TARGET_LEN:
        return jsonify({'status': 'error',
                        'message': 'Target profile/page is required '
                                   f'(max {MAX_TARGET_LEN} chars)'}), 400

    params = {}
    if platform == 'instagram':
        try:
            params['max_posts'] = max(1, min(500, int(payload.get('max_posts', 50))))
        except (TypeError, ValueError):
            params['max_posts'] = 50
    elif platform == 'youtube':
        try:
            params['max_videos'] = max(1, min(50, int(payload.get('max_videos', 10))))
        except (TypeError, ValueError):
            params['max_videos'] = 10
    else:
        try:
            params['pages'] = max(1, min(20, int(payload.get('pages', 2))))
        except (TypeError, ValueError):
            params['pages'] = 2

    job_id = uuid.uuid4().hex[:12]
    job = {
        'id': job_id, 'platform': platform, 'target': target,
        'status': 'queued', 'params': params,
        'scraped': 0, 'total': None, 'message': 'Queued',
        'filename': None, 'error': None,
        'created_at': _now(), 'started_at': None, 'finished_at': None,
    }
    with JOBS_LOCK:
        JOBS[job_id] = job
        # Cap the registry so a long-running server doesn't leak memory.
        if len(JOBS) > 200:
            oldest = sorted(JOBS, key=lambda j: JOBS[j].get('created_at') or '')[:-200]
            for old_id in oldest:
                del JOBS[old_id]
        snapshot = _job_snapshot(job)

    threading.Thread(target=_run_job, args=(job_id, platform, target, params), daemon=True).start()
    return jsonify({'status': 'queued', 'job': snapshot}), 202


@app.route('/api/jobs')
def list_jobs():
    with JOBS_LOCK:
        jobs = sorted(JOBS.values(), key=lambda j: j.get('created_at') or '', reverse=True)
        snapshots = [_job_snapshot(j) for j in jobs[:50]]
    return jsonify(snapshots)


@app.route('/api/jobs/<job_id>')
def get_job(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return jsonify({'error': 'Job not found'}), 404
        return jsonify(_job_snapshot(job))


@app.route('/api/files')
def list_files():
    files = []
    for path in glob.glob(os.path.join(DATA_DIR, '*.csv')):
        name = os.path.basename(path)
        try:
            size = os.path.getsize(path)
            modified = datetime.fromtimestamp(os.path.getmtime(path), tz=timezone.utc).isoformat()
        except OSError:
            continue
        if name.startswith('instagram_'):
            platform = 'instagram'
        elif name.startswith('facebook_'):
            platform = 'facebook'
        elif name.startswith('youtube_'):
            platform = 'youtube'
        else:
            platform = 'other'
        files.append({'name': name, 'size': size, 'modified': modified, 'platform': platform})
    files.sort(key=lambda f: f['modified'] or '', reverse=True)
    return jsonify(files)


@app.route('/api/data/<filename>')
def get_data(filename):
    """Raw CSV data (columns + rows) for one file."""
    path = _resolve_csv(filename)
    if not path:
        return jsonify({'error': 'File not found'}), 404
    try:
        df = pd.read_csv(path)
        return jsonify({
            'name': os.path.basename(path),
            'columns': [str(c) for c in df.columns],
            'rows': _df_records(df),
        })
    except Exception as exc:
        return jsonify({'error': f'Failed to read CSV: {exc}'}), 400


@app.route('/api/content/<filename>')
def get_content(filename):
    """Normalized, CMS-ready content items for one file."""
    path = _resolve_csv(filename)
    if not path:
        return jsonify({'error': 'File not found'}), 404
    limit = request.args.get('limit', type=int)
    items = _content_items(path, limit=limit)
    return jsonify({'name': os.path.basename(path), 'count': len(items), 'items': items})


@app.route('/api/content')
def content_feed():
    """Aggregated normalized feed across all crawled files.

    Query params:
        limit: max items (default 100, max 500).
        sort:  'date' (default) or 'engagement' for trending-style ranking.
    """
    limit = max(1, min(request.args.get('limit', 100, type=int) or 100, 500))
    sort_by = request.args.get('sort', 'date')
    paths = sorted(
        glob.glob(os.path.join(DATA_DIR, '*.csv')),
        key=os.path.getmtime, reverse=True,
    )[:20]
    items = []
    for path in paths:
        items.extend(_content_items(path))
    if sort_by == 'engagement':
        items.sort(key=lambda i: i.get('engagement') or 0, reverse=True)
    else:
        items.sort(key=lambda i: i.get('published_at') or '', reverse=True)
    return jsonify({'count': len(items), 'items': items[:limit]})


@app.route('/api/download/<filename>')
def download_file(filename):
    path = _resolve_csv(filename)
    if not path:
        return jsonify({'error': 'File not found'}), 404
    return send_file(
        path,
        as_attachment=True,
        download_name=os.path.basename(path),
        mimetype='text/csv',
    )


@app.errorhandler(404)
def not_found(_err):
    return jsonify({'error': 'Not found'}), 404


@app.errorhandler(500)
def server_error(_err):
    return jsonify({'error': 'Internal server error'}), 500


if __name__ == '__main__':
    debug = os.environ.get('FLASK_DEBUG', '').lower() in ('1', 'true', 'yes')
    host = os.environ.get('HOST', '127.0.0.1')
    port = int(os.environ.get('PORT', '5000'))
    app.run(host=host, port=port, debug=debug, threaded=True)
