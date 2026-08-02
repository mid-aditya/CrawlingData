// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function escapeHtml(value) {
    return String(value == null ? '' : value)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function isHttpUrl(value) {
    return typeof value === 'string' && /^https?:\/\//i.test(value);
}

let currentFile = null;
let viewMode = 'raw';

// ---------------------------------------------------------------------------
// Navigation
// ---------------------------------------------------------------------------

function showSection(sectionId) {
    document.querySelectorAll('.section').forEach(s => s.classList.remove('active'));
    document.getElementById(sectionId).classList.add('active');

    document.querySelectorAll('.nav-item').forEach(b => b.classList.remove('active'));
    event.currentTarget.classList.add('active');

    if (sectionId === 'dashboard') loadJobs();
    if (sectionId === 'data') loadFileList();
}

// ---------------------------------------------------------------------------
// Crawl control (background jobs)
// ---------------------------------------------------------------------------

async function startCrawl(platform) {
    const targetIds = { instagram: 'ig-target', facebook: 'fb-target', youtube: 'yt-target' };
    const target = document.getElementById(targetIds[platform]).value.trim();

    if (!target) {
        alert('Please enter a target username, page, or channel.');
        return;
    }

    const payload = { platform, target };
    if (platform === 'instagram') {
        const maxPosts = parseInt(document.getElementById('ig-max-posts').value, 10);
        if (!isNaN(maxPosts) && maxPosts > 0) payload.max_posts = Math.min(maxPosts, 500);
    } else if (platform === 'youtube') {
        const maxVideos = parseInt(document.getElementById('yt-max-videos').value, 10);
        if (!isNaN(maxVideos) && maxVideos > 0) payload.max_videos = Math.min(maxVideos, 50);
    } else {
        const pages = parseInt(document.getElementById('fb-pages').value, 10);
        if (!isNaN(pages) && pages > 0) payload.pages = Math.min(pages, 20);
    }

    showStatus('running', `Queuing crawl for ${platform} target "${target}"...`, 0);

    try {
        const response = await fetch('/api/crawl', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const data = await response.json();

        if (response.status !== 202 || !data.job) {
            showStatus('error', data.message || data.error || 'Failed to start crawl');
            return;
        }
        loadJobs();
        pollJob(data.job.id);
    } catch (error) {
        showStatus('error', `System error: ${error}`);
    }
}

async function pollJob(jobId) {
    try {
        const response = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`);
        const job = await response.json();

        if (response.status !== 200 || !job.id) {
            showStatus('error', job.error || 'Job not found');
            return;
        }
        renderJobStatus(job);

        if (job.status === 'queued' || job.status === 'running') {
            setTimeout(() => pollJob(jobId), 1500);
        } else {
            loadJobs();
        }
    } catch (error) {
        showStatus('error', `System error: ${error}`);
    }
}

function renderJobStatus(job) {
    const scraped = job.scraped || 0;

    if (job.status === 'queued') {
        showStatus('running', `Queued — waiting to start (${job.platform}: ${job.target})`, 0);
    } else if (job.status === 'running') {
        if (job.total) {
            const pct = Math.min(100, Math.round((scraped / job.total) * 100));
            showStatus('running', `Crawling ${job.target} — ${scraped}/${job.total} items (${pct}%)`, pct);
        } else {
            showStatus('running', `Crawling ${job.target} — ${scraped} items collected so far...`, null);
        }
    } else if (job.status === 'completed') {
        showStatus('success', `Success! ${scraped} items saved to ${job.filename}`, 100);
        setTimeout(() => hideStatus(), 8000);
    } else {
        showStatus('error', `Error: ${job.error || 'Crawl failed'}`);
    }
}

function showStatus(type, message, progress) {
    const area = document.getElementById('status-area');
    const text = document.getElementById('status-text');
    const fill = document.getElementById('progress-fill');

    area.classList.remove('hidden', 'status-success', 'status-error', 'indeterminate');
    if (type === 'success') area.classList.add('status-success');
    if (type === 'error') area.classList.add('status-error');

    text.textContent = message;

    if (progress == null) {
        fill.classList.add('indeterminate');
        fill.style.width = '30%';
    } else {
        fill.classList.remove('indeterminate');
        fill.style.width = `${Math.max(0, Math.min(100, progress))}%`;
    }
}

function hideStatus() {
    document.getElementById('status-area').classList.add('hidden');
}

async function loadJobs() {
    const list = document.getElementById('job-list');
    try {
        const response = await fetch('/api/jobs');
        const jobs = await response.json();

        if (!jobs.length) {
            list.innerHTML = '<li class="job-item empty">No crawl jobs yet. Start one above.</li>';
            return;
        }
        list.innerHTML = '';
        jobs.forEach(job => {
            const detail = job.filename || job.message || job.error || `${job.scraped} items`;
            const li = document.createElement('li');
            li.className = 'job-item';
            li.innerHTML =
                `<span class="job-badge ${escapeHtml(job.status)}">${escapeHtml(job.status)}</span>` +
                `<span class="job-meta"><strong>${escapeHtml(job.platform)}</strong>` +
                `<span class="job-target">${escapeHtml(job.target)}</span></span>` +
                `<span class="job-detail">${escapeHtml(detail)}</span>`;
            list.appendChild(li);
        });
    } catch (error) {
        list.innerHTML = '<li class="job-item empty">Error loading jobs</li>';
    }
}

// ---------------------------------------------------------------------------
// Data Explorer
// ---------------------------------------------------------------------------

async function loadFileList() {
    const list = document.getElementById('file-list');
    list.innerHTML = '<li class="empty">Loading...</li>';

    try {
        const response = await fetch('/api/files');
        const files = await response.json();

        if (!files.length) {
            list.innerHTML = '<li class="empty">No CSV files yet. Run a crawl first.</li>';
            return;
        }
        list.innerHTML = '';
        files.forEach(file => {
            const li = document.createElement('li');
            li.innerHTML =
                `<span class="file-platform ${escapeHtml(file.platform)}">${escapeHtml(file.platform)}</span>` +
                `<span class="file-name">${escapeHtml(file.name)}</span>`;
            li.onclick = () => loadFile(file.name, li);
            list.appendChild(li);
        });
    } catch (error) {
        list.innerHTML = '<li class="empty">Error loading files</li>';
    }
}

function setViewMode(mode) {
    viewMode = mode;
    document.querySelectorAll('.view-toggle .btn').forEach(b => {
        b.classList.toggle('active', b.dataset.mode === mode);
    });
    if (currentFile) loadFile(currentFile, null);
}

async function loadFile(filename, element) {
    currentFile = filename;

    if (element) {
        document.querySelectorAll('#file-list li').forEach(li => li.classList.remove('active'));
        element.classList.add('active');
    }

    document.getElementById('current-file-name').textContent = filename;

    const downloadBtn = document.getElementById('download-btn');
    downloadBtn.classList.remove('hidden');
    downloadBtn.href = `/api/download/${encodeURIComponent(filename)}`;

    setTableLoading();

    try {
        const endpoint = viewMode === 'content' ? 'content' : 'data';
        const response = await fetch(`/api/${endpoint}/${encodeURIComponent(filename)}`);
        const data = await response.json();

        if (data.error) {
            setTableMessage(`Error: ${escapeHtml(data.error)}`);
            return;
        }
        renderTable(data, viewMode === 'content');
    } catch (error) {
        setTableMessage('Error loading data');
    }
}

const CONTENT_COLUMNS = [
    'platform', 'author', 'published_at', 'text', 'likes', 'comments',
    'shares', 'views', 'engagement', 'hashtags', 'is_video', 'permalink'
];

function renderTable(data, normalized) {
    const items = normalized ? (data.items || []) : data.rows;
    const columns = normalized ? CONTENT_COLUMNS : data.columns;

    if (!columns || !items.length) {
        setTableMessage('No rows to display.');
        return;
    }

    const thead = document.querySelector('#data-table thead');
    const tbody = document.querySelector('#data-table tbody');

    thead.innerHTML = '<tr>' + columns.map(c => `<th>${escapeHtml(c)}</th>`).join('') + '</tr>';

    const rows = items.map(item => {
        const cells = columns.map(col => {
            let value = item[col];
            if (Array.isArray(value)) value = value.join(', ');
            if (value == null || value === '') return '<td></td>';
            if (isHttpUrl(value)) {
                return `<td><a class="cell-link" href="${escapeHtml(value)}" target="_blank" rel="noopener noreferrer">Link</a></td>`;
            }
            return `<td class="col-text">${escapeHtml(value)}</td>`;
        });
        return `<tr>${cells.join('')}</tr>`;
    });

    tbody.innerHTML = rows.join('');
}

function setTableLoading() {
    document.querySelector('#data-table thead').innerHTML = '<tr><th>Loading...</th></tr>';
    document.querySelector('#data-table tbody').innerHTML = '';
}

function setTableMessage(message) {
    document.querySelector('#data-table thead').innerHTML = `<tr><th>${message}</th></tr>`;
    document.querySelector('#data-table tbody').innerHTML = '';
}

// Initial load
loadJobs();
