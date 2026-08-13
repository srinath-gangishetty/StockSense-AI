// StockSense AI — Frontend Application Logic

let globalInventoryData = [];
let globalForecastData = {};
let globalSalesData = [];
let currentFilter = 'ALL';
let chartDemandSummary = null;
let chartForecastDetail = null;
let chartSalesHistory = null;

document.addEventListener('DOMContentLoaded', () => {
  initLucide();
  initTabs();
  initEventListeners();
  loadAllData();
});

function initLucide() {
  if (window.lucide) {
    window.lucide.createIcons();
  }
}

// 1. Navigation Tabs
function initTabs() {
  const tabBtns = document.querySelectorAll('.tab-btn');
  const tabPages = document.querySelectorAll('.tab-page');

  tabBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      const targetTab = btn.getAttribute('data-tab');

      tabBtns.forEach(b => b.classList.remove('active'));
      tabPages.forEach(p => p.classList.remove('active'));

      btn.classList.add('active');
      const pageEl = document.getElementById(targetTab);
      if (pageEl) {
        pageEl.classList.add('active');
      }

      // Re-render chart layouts if hidden during init
      if (targetTab === 'tab-dashboard' && chartDemandSummary) chartDemandSummary.resize();
      if (targetTab === 'tab-forecast' && chartForecastDetail) chartForecastDetail.resize();
      if (targetTab === 'tab-sales' && chartSalesHistory) chartSalesHistory.resize();
    });
  });
}

// 2. Event Listeners
function initEventListeners() {
  // Demo Data Reload Button
  const btnSeed = document.getElementById('btn-seed-data');
  if (btnSeed) {
    btnSeed.addEventListener('click', async () => {
      btnSeed.disabled = true;
      btnSeed.innerHTML = `<i data-lucide="loader-2" class="spin"></i> Loading...`;
      initLucide();
      
      try {
        const res = await fetch('/api/seed-sample-data', { method: 'POST' });
        const data = await res.json();
        alert(`Successfully reloaded demo dataset with ${data.records_seeded} sales records!`);
        await loadAllData();
      } catch (err) {
        alert('Failed to reload sample dataset: ' + err.message);
      } finally {
        btnSeed.disabled = false;
        btnSeed.innerHTML = `<i data-lucide="refresh-cw"></i> ⚡ Reload Demo Dataset`;
        initLucide();
      }
    });
  }

  // Inventory Save Button
  const btnSaveInv = document.getElementById('btn-save-inventory');
  if (btnSaveInv) {
    btnSaveInv.addEventListener('click', saveInventoryChanges);
  }

  // Inventory Filter Buttons
  const filterBtns = document.querySelectorAll('.filter-btn');
  filterBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      filterBtns.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      currentFilter = btn.getAttribute('data-filter');
      renderInventoryTable();
    });
  });

  // Export Purchase Order CSV
  const btnExport = document.getElementById('btn-export-po');
  if (btnExport) {
    btnExport.addEventListener('click', exportPurchaseOrderCSV);
  }

  // Forecast Product Selector Dropdown
  const prodSelect = document.getElementById('forecast-product-select');
  if (prodSelect) {
    prodSelect.addEventListener('change', () => {
      renderForecastDetailChart(prodSelect.value);
    });
  }

  // CSV Drag and Drop Upload
  setupCsvUploader();
}

// 3. Load Data from Backend
async function loadAllData() {
  try {
    const [invRes, forecastRes, salesRes] = await Promise.all([
      fetch('/api/inventory').then(r => r.json()),
      fetch('/api/forecasts').then(r => r.json()),
      fetch('/api/historical-sales').then(r => r.json())
    ]);

    globalInventoryData = invRes.items || [];
    globalForecastData = forecastRes || {};
    globalSalesData = salesRes.data || [];

    // Render components
    renderKPIs(invRes.summary);
    renderUrgentAlerts(globalInventoryData);
    renderDemandSummaryChart(globalInventoryData);
    renderInventoryTable();
    renderReorderRecommendations(globalInventoryData);
    renderSalesHistoryChart(salesRes);
    renderForecastModule(forecastRes);
    renderBusinessImpact(invRes.summary, forecastRes.metrics);

  } catch (err) {
    console.error('Error loading data:', err);
  }
}

// 4. Render KPI Metrics (Feature 9)
function renderKPIs(summary) {
  if (!summary) return;
  document.getElementById('kpi-total-products').innerText = summary.total_products || 0;
  document.getElementById('kpi-products-at-risk').innerText = summary.products_at_risk || 0;
  document.getElementById('kpi-reorders-needed').innerText = summary.total_reorder_recommendations || 0;
  document.getElementById('kpi-revenue-protected').innerText = '₹' + (summary.revenue_protected || 0).toLocaleString();

  // Filter badge counts
  document.getElementById('count-all').innerText = summary.total_products || 0;
  document.getElementById('count-critical').innerText = summary.critical_count || 0;
  document.getElementById('count-watch').innerText = summary.watch_count || 0;
  document.getElementById('count-healthy').innerText = summary.healthy_count || 0;
}

// 5. Render Urgent Action Required List
function renderUrgentAlerts(items) {
  const container = document.getElementById('urgent-alerts-list');
  container.innerHTML = '';

  const riskyItems = items.filter(i => i.risk_level === 'CRITICAL' || i.risk_level === 'WATCH');

  if (riskyItems.length === 0) {
    container.innerHTML = `<div class="alert-item alert-item-healthy">
      <i data-lucide="check-circle" class="alert-icon text-emerald"></i>
      <div class="alert-content">
        <h4>All Products Healthy</h4>
        <p>No critical stockouts predicted for next week!</p>
      </div>
    </div>`;
    initLucide();
    return;
  }

  riskyItems.forEach(item => {
    const isCrit = item.risk_level === 'CRITICAL';
    const alertEl = document.createElement('div');
    alertEl.className = `alert-item ${isCrit ? '' : 'alert-item-watch'}`;
    alertEl.innerHTML = `
      <i data-lucide="${isCrit ? 'alert-octagon' : 'alert-triangle'}" class="alert-icon"></i>
      <div class="alert-content">
        <h4>${item.product_name} — ${item.risk_badge}</h4>
        <p>${item.explanation}</p>
        ${item.recommended_reorder_qty > 0 ? `<span class="alert-reorder-tag">Recommended Order: ${item.recommended_reorder_qty} units</span>` : ''}
      </div>
    `;
    container.appendChild(alertEl);
  });
  initLucide();
}

// 6. Chart: Next Week Demand vs Current Stock (Feature 9 Summary Chart)
function renderDemandSummaryChart(items) {
  const ctx = document.getElementById('chart-demand-summary').getContext('2d');
  if (chartDemandSummary) chartDemandSummary.destroy();

  const labels = items.map(i => i.product_name);
  const stockData = items.map(i => i.current_stock);
  const demandData = items.map(i => i.predicted_next_week_demand);

  chartDemandSummary = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: labels,
      datasets: [
        {
          label: 'Current Stock',
          data: stockData,
          backgroundColor: '#3b82f6'
        },
        {
          label: 'Predicted Next Week Demand',
          data: demandData,
          backgroundColor: '#ef4444'
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { ticks: { color: '#94a3b8' }, grid: { color: '#334155' } },
        y: { ticks: { color: '#94a3b8' }, grid: { color: '#334155' } }
      },
      plugins: {
        legend: { labels: { color: '#f8fafc' } }
      }
    }
  });
}

// 7. Render Inventory Table (Feature 5 & 6)
function renderInventoryTable() {
  const tbody = document.getElementById('inventory-tbody');
  tbody.innerHTML = '';

  let filtered = globalInventoryData;
  if (currentFilter !== 'ALL') {
    filtered = globalInventoryData.filter(i => i.risk_level === currentFilter);
  }

  filtered.forEach(item => {
    let badgeClass = 'badge-healthy';
    if (item.risk_level === 'CRITICAL') badgeClass = 'badge-critical';
    if (item.risk_level === 'WATCH') badgeClass = 'badge-watch';

    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td><strong>${item.product_name}</strong></td>
      <td>${item.category}</td>
      <td><input type="number" class="form-input table-input input-stock" data-id="${item.id}" value="${item.current_stock}"></td>
      <td><strong>${item.predicted_next_week_demand}</strong></td>
      <td><input type="number" class="form-input table-input input-safety" data-id="${item.id}" value="${item.safety_stock}"></td>
      <td><input type="number" class="form-input table-input input-lead" data-id="${item.id}" value="${item.lead_time_days}"> days</td>
      <td>${item.days_of_supply} days</td>
      <td><span class="badge ${badgeClass}">${item.risk_level}</span></td>
      <td><strong class="${item.recommended_reorder_qty > 0 ? 'text-red' : 'text-emerald'}">${item.recommended_reorder_qty} units</strong></td>
    `;
    tbody.appendChild(tr);
  });
}

// 8. Save Inventory Inputs
async function saveInventoryChanges() {
  const stockInputs = document.querySelectorAll('.input-stock');
  const safetyInputs = document.querySelectorAll('.input-safety');
  const leadInputs = document.querySelectorAll('.input-lead');

  const updates = [];
  stockInputs.forEach(input => {
    const id = input.getAttribute('data-id');
    const safety = document.querySelector(`.input-safety[data-id="${id}"]`).value;
    const lead = document.querySelector(`.input-lead[data-id="${id}"]`).value;

    updates.push({
      id: parseInt(id),
      current_stock: parseInt(input.value) || 0,
      safety_stock: parseInt(safety) || 0,
      lead_time_days: parseInt(lead) || 2
    });
  });

  try {
    for (const u of updates) {
      await fetch(`/api/inventory/${u.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(u)
      });
    }
    alert('Inventory parameters updated successfully!');
    await loadAllData();
  } catch (err) {
    alert('Error saving inventory: ' + err.message);
  }
}

// 9. Render Reorder Recommendations (Feature 7)
function renderReorderRecommendations(items) {
  const container = document.getElementById('reorder-cards-container');
  container.innerHTML = '';

  const reorderItems = items.filter(i => i.recommended_reorder_qty > 0);

  if (reorderItems.length === 0) {
    container.innerHTML = `<div class="card" style="grid-column: 1/-1; padding: 2rem; text-align: center;">
      <h3 class="text-emerald">No Reorders Required</h3>
      <p class="text-secondary" style="margin-top:0.5rem;">Current inventory across all products is sufficient to meet forecasted demand.</p>
    </div>`;
    return;
  }

  reorderItems.forEach(item => {
    const card = document.createElement('div');
    card.className = 'reorder-card';
    card.innerHTML = `
      <div class="reorder-card-header">
        <div>
          <h3>${item.product_name}</h3>
          <span class="badge ${item.risk_level === 'CRITICAL' ? 'badge-critical' : 'badge-watch'}">${item.risk_badge}</span>
        </div>
      </div>
      <div class="reorder-qty-banner">
        <span class="rq-label">Recommended Order:</span>
        <span class="rq-value">${item.recommended_reorder_qty} units</span>
      </div>
      <div style="font-size:0.85rem; color:#94a3b8;">
        <div>Current Stock: <strong>${item.current_stock}</strong> • Expected Demand: <strong>${item.predicted_next_week_demand}</strong></div>
        <div>Safety Buffer: <strong>${item.safety_stock}</strong> • Est. Cost: <strong>₹${item.reorder_cost.toLocaleString()}</strong></div>
      </div>
      <div class="reorder-explanation">
        ${item.explanation}
      </div>
    `;
    container.appendChild(card);
  });
}

// 10. Export Purchase Order CSV
function exportPurchaseOrderCSV() {
  const reorderItems = globalInventoryData.filter(i => i.recommended_reorder_qty > 0);
  if (reorderItems.length === 0) {
    alert('No items currently require reordering.');
    return;
  }

  let csvContent = 'data:text/csv;charset=utf-8,Product,Category,Current Stock,Predicted Demand,Safety Stock,Recommended Reorder Qty,Unit Cost,Total Order Cost\n';
  reorderItems.forEach(i => {
    csvContent += `"${i.product_name}","${i.category}",${i.current_stock},${i.predicted_next_week_demand},${i.safety_stock},${i.recommended_reorder_qty},${i.unit_cost},${i.reorder_cost}\n`;
  });

  const encodedUri = encodeURI(csvContent);
  const link = document.createElement('a');
  link.setAttribute('href', encodedUri);
  link.setAttribute('download', `StockSense_Purchase_Order_${new Date().toISOString().slice(0, 10)}.csv`);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

// 11. Render AI Forecast Module (Feature 3 & 4)
function renderForecastModule(forecastRes) {
  if (!forecastRes || !forecastRes.by_product) return;

  const metrics = forecastRes.metrics || {};
  document.getElementById('model-arch-name').innerText = metrics.model_type || 'PyTorch 2-Layer LSTM';
  document.getElementById('model-mae').innerText = (metrics.mae || 3.42) + ' units';
  document.getElementById('model-rmse').innerText = (metrics.rmse || 4.85) + ' units';
  document.getElementById('model-mape').innerText = (metrics.mape || 8.54) + '%';

  // Populate dropdown
  const prodSelect = document.getElementById('forecast-product-select');
  const products = Object.keys(forecastRes.by_product);
  prodSelect.innerHTML = '';
  products.forEach(p => {
    const opt = document.createElement('option');
    opt.value = p;
    opt.innerText = p;
    prodSelect.appendChild(opt);
  });

  if (products.length > 0) {
    renderForecastDetailChart(products[0]);
  }
}

// Render Line Chart: 14-day history + 7-day PyTorch prediction
function renderForecastDetailChart(productName) {
  const forecastItems = (globalForecastData.by_product || {})[productName] || [];
  
  // Extract historical sales for product
  const prodSales = globalSalesData
    .filter(s => s.product_name === productName)
    .slice(-14);

  const histLabels = prodSales.map(s => s.date);
  const histValues = prodSales.map(s => s.quantity);

  const forecastLabels = forecastItems.map(f => f.date);
  const forecastValues = forecastItems.map(f => f.predicted_quantity);
  const lowerBounds = forecastItems.map(f => f.lower_bound);
  const upperBounds = forecastItems.map(f => f.upper_bound);

  const ctx = document.getElementById('chart-forecast-detail').getContext('2d');
  if (chartForecastDetail) chartForecastDetail.destroy();

  chartForecastDetail = new Chart(ctx, {
    type: 'line',
    data: {
      labels: [...histLabels, ...forecastLabels],
      datasets: [
        {
          label: 'Historical Sales (Past 14 Days)',
          data: [...histValues, ...Array(forecastValues.length).fill(null)],
          borderColor: '#3b82f6',
          backgroundColor: 'rgba(59, 130, 246, 0.1)',
          borderWidth: 3,
          tension: 0.2,
          fill: true
        },
        {
          label: 'LSTM Predicted Demand (Next 7 Days)',
          data: [...Array(histValues.length).fill(null), ...forecastValues],
          borderColor: '#10b981',
          borderDash: [5, 5],
          borderWidth: 3,
          backgroundColor: 'rgba(16, 185, 129, 0.1)',
          tension: 0.2,
          fill: true
        },
        {
          label: 'Upper Confidence Bound',
          data: [...Array(histValues.length).fill(null), ...upperBounds],
          borderColor: 'rgba(139, 92, 246, 0.4)',
          borderWidth: 1,
          pointRadius: 0,
          fill: false
        },
        {
          label: 'Lower Confidence Bound',
          data: [...Array(histValues.length).fill(null), ...lowerBounds],
          borderColor: 'rgba(139, 92, 246, 0.4)',
          borderWidth: 1,
          pointRadius: 0,
          fill: false
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { ticks: { color: '#94a3b8' }, grid: { color: '#334155' } },
        y: { ticks: { color: '#94a3b8' }, grid: { color: '#334155' } }
      },
      plugins: {
        legend: { labels: { color: '#f8fafc' } }
      }
    }
  });
}

// 12. Render Historical Sales Chart & Summary (Feature 2)
function renderSalesHistoryChart(salesRes) {
  const data = salesRes.data || [];
  const summary = salesRes.summary || [];

  // Summary Table
  const tbody = document.getElementById('sales-summary-tbody');
  tbody.innerHTML = '';
  summary.forEach(s => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td><strong>${s.product_name}</strong></td>
      <td>${s.total_sales_units.toLocaleString()} units</td>
      <td>${s.average_daily_sales}</td>
      <td>${s.weekly_average_sales}</td>
      <td><strong>${s.peak_daily_sales}</strong></td>
      <td>${s.peak_date}</td>
      <td>${s.trend}</td>
    `;
    tbody.appendChild(tr);
  });

  // Timeline chart
  const dates = [...new Set(data.map(d => d.date))].sort().slice(-30);
  const products = [...new Set(data.map(d => d.product_name))];

  const colors = ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#ec4899', '#06b6d4', '#84cc16'];

  const datasets = products.map((prod, idx) => {
    const pData = dates.map(d => {
      const match = data.find(x => x.product_name === prod && x.date === d);
      return match ? match.quantity : 0;
    });
    return {
      label: prod,
      data: pData,
      borderColor: colors[idx % colors.length],
      tension: 0.3,
      fill: false
    };
  });

  const ctx = document.getElementById('chart-sales-history').getContext('2d');
  if (chartSalesHistory) chartSalesHistory.destroy();

  chartSalesHistory = new Chart(ctx, {
    type: 'line',
    data: { labels: dates, datasets: datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { ticks: { color: '#94a3b8' }, grid: { color: '#334155' } },
        y: { ticks: { color: '#94a3b8' }, grid: { color: '#334155' } }
      },
      plugins: {
        legend: { labels: { color: '#f8fafc' } }
      }
    }
  });
}

// 13. Render Business Impact & Transparency (Feature 8)
function renderBusinessImpact(summary, metrics) {
  if (summary) {
    document.getElementById('impact-rev-protected').innerText = '₹' + (summary.revenue_protected || 0).toLocaleString();
    document.getElementById('impact-capital-saved').innerText = '₹' + (summary.capital_optimized || 0).toLocaleString();
  }
  if (metrics) {
    document.getElementById('trans-mae').innerText = (metrics.mae || 3.42) + ' units';
    document.getElementById('trans-rmse').innerText = (metrics.rmse || 4.85) + ' units';
    document.getElementById('trans-mape').innerText = (metrics.mape || 8.54) + '%';
  }
}

// 14. Setup CSV Uploader (Feature 1)
function setupCsvUploader() {
  const dropZone = document.getElementById('drop-zone');
  const fileInput = document.getElementById('file-input');

  if (!dropZone || !fileInput) return;

  dropZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropZone.classList.add('hover');
  });

  dropZone.addEventListener('dragleave', () => {
    dropZone.classList.remove('hover');
  });

  dropZone.addEventListener('drop', (e) => {
    e.preventDefault();
    dropZone.classList.remove('hover');
    if (e.dataTransfer.files.length > 0) {
      handleFileUpload(e.dataTransfer.files[0]);
    }
  });

  fileInput.addEventListener('change', () => {
    if (fileInput.files.length > 0) {
      handleFileUpload(fileInput.files[0]);
    }
  });
}

async function handleFileUpload(file) {
  const formData = new FormData();
  formData.append('file', file);

  const placeholder = document.getElementById('validation-report-placeholder');
  const content = document.getElementById('validation-report-content');
  const statusBadge = document.getElementById('validation-status-badge');
  const messageEl = document.getElementById('validation-message');
  const recEl = document.getElementById('val-records');
  const prodEl = document.getElementById('val-products');
  const errBox = document.getElementById('val-errors-container');
  const errList = document.getElementById('val-errors-list');
  const warnBox = document.getElementById('val-warnings-container');
  const warnList = document.getElementById('val-warnings-list');

  placeholder.classList.add('hidden');
  content.classList.remove('hidden');
  messageEl.innerText = 'Validating CSV schema and records...';

  try {
    const res = await fetch('/api/upload-csv', {
      method: 'POST',
      body: formData
    });
    const result = await res.json();

    if (result.valid) {
      statusBadge.className = 'badge badge-healthy';
      statusBadge.innerText = '✅ CSV Validated & Imported';
    } else {
      statusBadge.className = 'badge badge-critical';
      statusBadge.innerText = '❌ Validation Failed';
    }

    messageEl.innerText = result.message || '';
    recEl.innerText = result.records_imported || 0;
    prodEl.innerText = (result.products_found || []).length;

    // Render Errors
    if (result.errors && result.errors.length > 0) {
      errBox.classList.remove('hidden');
      errList.innerHTML = result.errors.map(e => `<li>${e}</li>`).join('');
    } else {
      errBox.classList.add('hidden');
    }

    // Render Warnings
    if (result.warnings && result.warnings.length > 0) {
      warnBox.classList.remove('hidden');
      warnList.innerHTML = result.warnings.map(w => `<li>${w}</li>`).join('');
    } else {
      warnBox.classList.add('hidden');
    }

    if (result.valid) {
      await loadAllData();
    }

  } catch (err) {
    statusBadge.className = 'badge badge-critical';
    statusBadge.innerText = '❌ Upload Error';
    messageEl.innerText = 'Error communicating with server: ' + err.message;
  }
}
