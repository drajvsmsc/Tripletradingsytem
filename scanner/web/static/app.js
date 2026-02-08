const runButton = document.getElementById('run');
const statusEl = document.getElementById('status');
const outputsEl = document.getElementById('outputs');
const longTable = document.getElementById('long-table');
const shortTable = document.getElementById('short-table');

function renderTable(container, rows) {
  if (!rows || rows.length === 0) {
    container.innerHTML = '<div class="empty">No results.</div>';
    return;
  }
  const columns = Object.keys(rows[0]);
  const head = columns.map((c) => `<th>${c}</th>`).join('');
  const body = rows
    .map(
      (row) =>
        `<tr>${columns
          .map((c) => `<td>${row[c] ?? ''}</td>`)
          .join('')}</tr>`
    )
    .join('');
  container.innerHTML = `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
}

runButton.addEventListener('click', async () => {
  statusEl.textContent = 'Running scan...';
  longTable.innerHTML = '';
  shortTable.innerHTML = '';
  outputsEl.textContent = '';

  const payload = {
    universe: document.getElementById('universe').value || null,
    asof: document.getElementById('asof').value || null,
    mode: document.getElementById('mode').value || null,
  };

  try {
    const response = await fetch('/api/scan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    const data = await response.json();
    renderTable(longTable, data.long || []);
    renderTable(shortTable, data.short || []);
    outputsEl.textContent = JSON.stringify(data.outputs || {}, null, 2);
    statusEl.textContent = 'Scan complete.';
  } catch (err) {
    statusEl.textContent = `Scan failed: ${err.message}`;
  }
});
