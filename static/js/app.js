function showSection(sectionId) {
    document.querySelectorAll('.section').forEach(s => s.classList.remove('active'));
    document.getElementById(sectionId).classList.add('active');
    
    document.querySelectorAll('.nav-item').forEach(b => b.classList.remove('active'));
    event.currentTarget.classList.add('active');

    if(sectionId === 'data') {
        loadFileList();
    }
}

async function startCrawl(platform) {
    const targetId = platform === 'instagram' ? 'ig-target' : 'fb-target';
    const target = document.getElementById(targetId).value;

    if(!target) {
        alert('Please enter a target username or page.');
        return;
    }

    const statusArea = document.getElementById('status-area');
    const statusText = document.getElementById('status-text');
    statusArea.classList.remove('hidden');
    statusText.textContent = `Crawling ${platform} target "${target}"... This may take a moment.`;

    try {
        const response = await fetch('/api/crawl', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ platform, target })
        });
        
        const data = await response.json();
        
        if(data.status === 'success') {
            statusText.textContent = `Success! Data saved to ${data.file}`;
            setTimeout(() => statusArea.classList.add('hidden'), 5000);
        } else {
            statusText.textContent = `Error: ${data.message}`;
        }
    } catch (error) {
        statusText.textContent = `System Error: ${error}`;
    }
}

async function loadFileList() {
    const list = document.getElementById('file-list');
    list.innerHTML = '<li>Loading...</li>';
    
    try {
        const response = await fetch('/api/files');
        const files = await response.json();
        
        list.innerHTML = '';
        files.forEach(file => {
            const li = document.createElement('li');
            li.textContent = file;
            li.onclick = () => loadFile(file, li);
            list.appendChild(li);
        });
    } catch (error) {
        list.innerHTML = '<li>Error loading files</li>';
    }
}

async function loadFile(filename, element) {
    // Highlight active
    document.querySelectorAll('#file-list li').forEach(li => li.classList.remove('active'));
    element.classList.add('active');
    
    document.getElementById('current-file-name').textContent = filename;
    const tableHead = document.querySelector('#data-table thead');
    const tableBody = document.querySelector('#data-table tbody');
    
    tableHead.innerHTML = '<tr><th>Loading...</th></tr>';
    tableBody.innerHTML = '';

    try {
        const response = await fetch(`/api/data/${filename}`);
        const data = await response.json();
        
        if(data.error) {
            tableHead.innerHTML = `<tr><th>Error: ${data.error}</th></tr>`;
            return;
        }

        // Render Header
        let headerHTML = '<tr>';
        data.columns.forEach(col => {
            headerHTML += `<th>${col}</th>`;
        });
        headerHTML += '</tr>';
        tableHead.innerHTML = headerHTML;

        // Render Body
        let bodyHTML = '';
        data.rows.forEach(row => {
            bodyHTML += '<tr>';
            data.columns.forEach(col => {
                let cellData = row[col];
                if(cellData && String(cellData).startsWith('http')) {
                    cellData = `<a href="${cellData}" target="_blank" style="color: var(--accent-primary)">Link</a>`;
                }
                bodyHTML += `<td>${cellData !== null ? cellData : ''}</td>`;
            });
            bodyHTML += '</tr>';
        });
        tableBody.innerHTML = bodyHTML;

    } catch (error) {
        tableHead.innerHTML = `<tr><th>Error loading data</th></tr>`;
    }
}
