// ── STATE ──
let globalResult = null;
let lastFormData = null;      // cached form data for regulatory re-analysis
let currentPage = 'landing';
let chartsInitialized = false;
let pieChart, barChart, trendChart;
let analyzePromise = null;
let currentLang = 'en';        // 'en' | 'hi'
let frameworkCache = {};       // { 'FDA': result, 'CDSCO': result, ... }
let simScoreHistory = [];      // in-memory trend array for Risk Playground
let isAnalyzing = false;       // global loading state
const API = 'http://localhost:3000/api';

// ── SECURE HASH (SHA-256 via SubtleCrypto) ──
async function hashPassword(password) {
  const msgBuffer = new TextEncoder().encode(password);
  const hashBuffer = await crypto.subtle.digest('SHA-256', msgBuffer);
  return Array.from(new Uint8Array(hashBuffer)).map(b => b.toString(16).padStart(2,'0')).join('');
}


// ── NAVIGATION ──
function navigate(page) {
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.getElementById('page-' + page).classList.add('active');
  currentPage = page;
  if (page === 'loading') startLoading();
  if (page === 'dashboard') initDashboard();
  if (page === 'profile') renderProfilePage();
}
function switchPage(page) { navigate(page); closeSidebar(); }

// ── SIDEBAR ──
function openSidebar(id) {
  const sid = id || (currentPage === 'reports' ? 'sidebar-rep' : 'sidebar');
  document.getElementById(sid).classList.add('open');
  document.getElementById('sidebar-overlay').classList.add('visible');
}
function closeSidebar() {
  document.querySelectorAll('.sidebar').forEach(s => s.classList.remove('open'));
  document.getElementById('sidebar-overlay').classList.remove('visible');
}

// ── NOTIFICATION ──
function showNotif(msg) {
  const n = document.getElementById('notif');
  document.getElementById('notif-text').textContent = msg;
  n.classList.add('show');
  setTimeout(() => n.classList.remove('show'), 3500);
}

// ── SETUP ──
function goToForm() {
  const name = document.getElementById('company-name').value.trim() || 'My Company';
  ['sidebar-company-name','rep-company-name'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.textContent = name.substring(0,20);
  });
  ['company-avatar','rep-avatar','top-avatar','rep-top-avatar'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.textContent = name.substring(0,2).toUpperCase();
  });
  document.getElementById('report-company-name').textContent = name;

  const region = document.getElementById('company-region').value;
  const sidebar_region = document.getElementById('sidebar-region');
  if (sidebar_region) sidebar_region.textContent = region.replace(', India','') + ' · Pharma';

  document.getElementById('stp-1').classList.remove('active');
  document.getElementById('stp-1').classList.add('done');
  document.getElementById('stp-2').classList.add('active');
  navigate('form');
  updateFormProgress();
}

// ── MULTI-STEP FORM ──
function getSteps() { return document.querySelectorAll('.form-step'); }

function formNext() {
  const steps = getSteps();
  const currentIndex = [...steps].findIndex(s => s.classList.contains('active'));
  if (currentIndex === -1) return;
  steps[currentIndex].classList.remove('active');

  if (currentIndex === steps.length - 1) {
    const formData = collectFormData();
    console.log("Collected Form Data:", formData);
    lastFormData = formData;  // ✅ cache for regulatory switching
    saveProfileToHistory(formData); // save to localStorage history

    // Reset state for fresh analysis
    globalResult = null;
    if (pieChart) { pieChart.destroy(); pieChart = null; }
    if (barChart) { barChart.destroy(); barChart = null; }
    chartsInitialized = false;

    // Store the promise so startLoading() can await it
    analyzePromise = callAnalyzeAPI(formData).then(res => {
      console.log("API Response (Analyze):", res);
      if (res && !res.error) {
        globalResult = res;
        saveResultToHistory(res); 
      } else {
        globalResult = { error: true };
        showNotif('⚠️ Analysis failed. Please check the backend.');
      }
      return res;
    }).catch(err => {
      console.error("Critical Analysis Error:", err);
      globalResult = { error: true };
      return null;
    });
    navigate('loading');
    return;
  }

  steps[currentIndex + 1].classList.add('active');
  updateFormProgress();

  const backBtn = document.getElementById('form-back-btn');
  if (backBtn) backBtn.style.display = currentIndex + 1 > 0 ? 'inline-flex' : 'none';

  const nextBtn = document.getElementById('form-next-btn');
  if (nextBtn && currentIndex + 1 === steps.length - 1) {
    nextBtn.innerHTML = 'Run Analysis ▶';
  }

  if (currentIndex + 1 === steps.length - 1) updateReviewSummary();
}

function formPrev() {
  const steps = getSteps();
  const currentIndex = [...steps].findIndex(s => s.classList.contains('active'));
  if (currentIndex <= 0) return;
  steps[currentIndex].classList.remove('active');
  steps[currentIndex - 1].classList.add('active');
  updateFormProgress();
  const backBtn = document.getElementById('form-back-btn');
  if (backBtn) backBtn.style.display = currentIndex - 1 > 0 ? 'inline-flex' : 'none';
}

function updateFormProgress() {
  const steps = getSteps();
  const currentIndex = [...steps].findIndex(s => s.classList.contains('active'));
  const pct = Math.round(((currentIndex + 1) / steps.length) * 100);
  const progress = document.getElementById('form-progress');
  const pctText = document.getElementById('form-pct');
  const stepNum = document.getElementById('form-step-num');
  if (progress) progress.style.width = pct + '%';
  if (pctText) pctText.textContent = pct + '%';
  if (stepNum) stepNum.textContent = currentIndex + 1;
}

function updateReviewSummary() {
  const name = document.getElementById('company-name')?.value || '—';
  const industry = document.getElementById('company-industry')?.value || '—';
  const productName = document.getElementById('product-name')?.value || '—';
  const scope = document.getElementById('company-primary-compliance')?.value || '—';
  const el = document.getElementById('review-summary');
  if (el) {
    el.innerHTML = `<strong>${name}</strong> · ${industry}<br>
    Product: <strong>${productName}</strong><br>
    Regulatory Scope: <strong>${scope}</strong><br>
    The RAG pipeline will analyze all provided data against Indian pharma regulations.`;
  }
}

document.addEventListener("DOMContentLoaded", () => { updateFormProgress(); });

// ── COLLECT FORM DATA (RAG SCHEMA) ──
function collectFormData() {
  const name = document.getElementById("company-name")?.value?.trim() || "";
  const industry = document.getElementById("company-industry")?.value || "";
  const region = document.getElementById("company-region")?.value || "";
  const primaryCompliance = document.getElementById("company-primary-compliance")?.value || "All";
  const licenseNumber = document.getElementById("license-number")?.value?.trim() || "";
  const licenseIssueDate = document.getElementById("license-issue-date")?.value || "";
  const licenseExpiryDate = document.getElementById("license-expiry-date")?.value || "";
  const issuingAuthority = document.getElementById("issuing-authority")?.value?.trim() || "";

  const productName = document.getElementById("product-name")?.value?.trim() || "";
  const formulationType = document.getElementById("formulation-type")?.value || "";
  const dosageStrength = document.getElementById("dosage-strength")?.value?.trim() || "";
  const mrp = parseFloat(document.getElementById("mrp")?.value) || 0;
  const nppaCeiling = parseFloat(document.getElementById("nppa-ceiling")?.value) || 0;
  const batchStatus = document.getElementById("batch-status")?.value || "Released";
  const qcResult = document.getElementById("qc-result")?.value || "All Pass";
  const processSteps = [...document.querySelectorAll('.process-step:checked')].map(cb => cb.value);

  const vendorStatus = document.getElementById("vendor-status")?.value || "All Approved";
  const equipmentStatus = document.getElementById("equipment-status")?.value || "All Current";
  const capaStatus = document.getElementById("capa-status")?.value || "All Closed";
  const storageMonitoring = document.getElementById("storage-monitoring")?.value || "Digital with Alerts";
  const storageTempStatus = document.getElementById("storage-temp-status")?.value || "Within Range";

  const inspectionStatus = document.getElementById("inspection-status")?.value || "compliant";
  const inspectionDate = document.getElementById("inspection-date")?.value || "";
  const distributionStatus = document.getElementById("distribution-status")?.value || "Full";
  const documentControl = document.getElementById("document-control")?.value || "Full";
  const auditTrail = document.getElementById("audit-trail")?.value || "Full";

  return {
    company: {
      name,
      industry,
      region,
      primary_compliance: primaryCompliance,
      license_number: licenseNumber,
      license_issue_date: licenseIssueDate,
      license_expiry_date: licenseExpiryDate,
      issuing_authority: issuingAuthority,
    },
    compliance: {
      product_name: productName,
      formulation_type: formulationType,
      dosage_strength: dosageStrength,
      mrp,
      nppa_ceiling_price: nppaCeiling,
      batch_status: batchStatus,
      qc_result: qcResult,
      process_steps: processSteps,
      vendor_status: vendorStatus,
      equipment_status: equipmentStatus,
      capa_status: capaStatus,
      storage_monitoring: storageMonitoring,
      storage_temp_status: storageTempStatus,
      inspection_status: inspectionStatus,
      inspection_date: inspectionDate,
      distribution_status: distributionStatus,
      document_control: documentControl,
      audit_trail: auditTrail,
      // Legacy flags for pipeline compat
      hasValidLicense: !!licenseNumber && !!licenseExpiryDate && new Date(licenseExpiryDate) > new Date(),
      pricingAboveCeiling: mrp > 0 && nppaCeiling > 0 && mrp > nppaCeiling,
      hasOpenDeviations: capaStatus !== "All Closed",
      lastQualityAudit: equipmentStatus === "All Current" ? "Less than 6 months" : "Over 1 year",
      storageMonitoringType: storageMonitoring,
    }
  };
}

// ── LOADING ──
function startLoading() {
  const steps = ['ls-1','ls-2','ls-3','ls-4','ls-5'];
  let i = 0;
  let animationDone = false;

  function finishIfReady() {
    if (!animationDone) return;
    
    if (globalResult && globalResult.error) {
      showNotif('⚠️ Analysis failed. Returning to setup.');
      navigate('setup');
      return;
    }

    if (!globalResult) {
      // Still waiting for API
      return;
    }

    console.log("Animation and API ready. Updating UI...");
    updateDashboardUI();
    updateReportsPage();
    navigate('dashboard');
    showNotif('Analysis complete — real compliance data loaded!');
  }

  function advance() {
    if (i >= steps.length) {
      animationDone = true;
      finishIfReady();
      return;
    }
    if (i > 0) document.getElementById(steps[i-1]).classList.replace('active','done');
    if (i < steps.length) {
      document.getElementById(steps[i]).classList.add('active');
      i++;
      setTimeout(advance, 900 + Math.random() * 500);
    } else {
      animationDone = true;
      // If API already finished, go immediately; otherwise wait for it
      if (globalResult) {
        finishIfReady();
      } else if (analyzePromise) {
        analyzePromise.then(() => finishIfReady()).catch(() => {
          showNotif('⚠️ Analysis failed. Please try again.');
          navigate('form');
        });
      }
    }
  }
  advance();
}

// ── DASHBOARD ──
function initDashboard() {
  if (!chartsInitialized) {
    setTimeout(initCharts, 100);
    chartsInitialized = true;
  }
}

function updateDashboardUI() {
  if (!globalResult) return;
  console.log("Updating dashboard with RAG result:", globalResult);

  const score = globalResult.complianceScore ?? 0;
  const highCount = globalResult.highIssues ?? 0;
  const medCount = globalResult.mediumIssues ?? 0;
  const lowCount = globalResult.lowIssues ?? 0;

  animateCount('score-display', 0, score, 1200, '%');
  animateCount('high-count', 0, highCount, 800);
  animateCount('med-count', 0, medCount, 900);
  animateCount('low-count', 0, lowCount, 700);

  // Update per-body scores
  const bodyContainer = document.getElementById('body-scores-container');
  if (bodyContainer && globalResult.bodyScores) {
    let html = '';
    const colors = { CDSCO: '#10b981', GMP: '#f59e0b', NPPA: '#ef4444', SLA: '#3b82f6' };
    for (const [body, data] of Object.entries(globalResult.bodyScores)) {
      const s = data.score;
      const color = s >= 70 ? 'var(--risk-low)' : s >= 40 ? 'var(--risk-med)' : 'var(--risk-high)';
      const bg = s >= 70 ? 'linear-gradient(90deg,#10b981,#34d399)' : s >= 40 ? 'linear-gradient(90deg,#f59e0b,#eab308)' : 'linear-gradient(90deg,#ef4444,#f87171)';
      html += `<div style="margin-top:10px">
        <div style="display:flex;justify-content:space-between;font-size:12px;color:var(--text-muted);margin-bottom:6px">
          <span>${body}</span><span style="color:${color}">${s}%</span>
        </div>
        <div class="progress-bar-wrap"><div class="progress-bar-fill" style="width:${s}%;background:${bg}"></div></div>
      </div>`;
    }
    bodyContainer.innerHTML = html;
  }

  // Update charts with real data
  updateChartsWithRAGData(globalResult);

  // Render issues
  renderRAGIssues('all');

  // Fire async non-blocking enhancements
  setTimeout(fetchLLMEnhancement, 500);
  setTimeout(initPlayground, 600);
  setTimeout(loadFrameworkComparison, 800);
  renderCEWS();
}

// ── RISK RADAR (CEWS) ──
function renderCEWS() {
  const container = document.getElementById('risk-radar-content');
  if (!container || !lastFormData) return;
  
  const alerts = [];
  const today = new Date();
  
  // 1. License Expiry Check
  if (lastFormData.company?.license_expiry_date) {
    const expiryDate = new Date(lastFormData.company.license_expiry_date);
    const diffDays = Math.ceil((expiryDate - today) / (1000 * 60 * 60 * 24));
    if (diffDays < 0) {
      alerts.push({ text: 'Manufacturing License EXPIRED!', level: 'high' });
    } else if (diffDays <= 30) {
      alerts.push({ text: `License expires in ${diffDays} days`, level: 'high' });
    } else if (diffDays <= 90) {
      alerts.push({ text: `License expires in ${diffDays} days`, level: 'medium' });
    }
  }

  // 2. Equipment Calibration Check
  const equip = lastFormData.compliance?.equipment_status || '';
  if (equip.toLowerCase().includes('overdue')) {
    alerts.push({ text: 'Equipment calibration overdue', level: 'medium' });
  }

  // 3. Vendor Status Check
  const vendor = lastFormData.compliance?.vendor_status || '';
  if (vendor.toLowerCase().includes('missing') || vendor.toLowerCase().includes('unapproved')) {
    alerts.push({ text: 'Unapproved vendors detected', level: 'high' });
  }

  if (alerts.length === 0) {
    container.innerHTML = '<div style="color:var(--risk-low);font-size:13px;padding:8px 0;">✅ All systems operational. No immediate predicted risks.</div>';
    return;
  }

  container.innerHTML = alerts.map(a => `
    <div style="display:flex;align-items:center;gap:10px;background:var(--bg-600);padding:10px 12px;border-radius:var(--radius-md);border-left:3px solid ${a.level === 'high' ? 'var(--risk-high)' : 'var(--risk-med)'}">
      <span style="font-size:16px">${a.level === 'high' ? '🚨' : '⚠️'}</span>
      <span style="font-size:13px;color:var(--text-secondary)">${a.text}</span>
    </div>
  `).join('');
}

function updateChartsWithRAGData(result) {
  if (!pieChart || !barChart) return;

  // Pie: compliance per body
  if (result.bodyScores) {
    const bodies = Object.keys(result.bodyScores);
    const scores = bodies.map(b => result.bodyScores[b].score);
    const colors = ['#10b981','#f59e0b','#ef4444','#3b82f6'];
    pieChart.data.labels = bodies;
    pieChart.data.datasets[0].data = scores;
    pieChart.data.datasets[0].backgroundColor = colors.slice(0, bodies.length);
    pieChart.data.datasets[0].borderColor = colors.slice(0, bodies.length);
    pieChart.update();
  }

  // Bar: risk by domain from issues
  if (result.issues && result.issues.length > 0) {
    const domainMap = {};
    result.issues.forEach(issue => {
      const domain = issue.domain || 'General';
      if (!domainMap[domain]) domainMap[domain] = { high: 0, medium: 0, low: 0 };
      domainMap[domain][issue.level] = (domainMap[domain][issue.level] || 0) + 1;
    });
    const domains = Object.keys(domainMap).slice(0, 6);
    barChart.data.labels = domains;
    barChart.data.datasets[0].data = domains.map(d => domainMap[d].high || 0);
    barChart.data.datasets[1].data = domains.map(d => domainMap[d].medium || 0);
    barChart.data.datasets[2].data = domains.map(d => domainMap[d].low || 0);
    barChart.update();
  }
}

function renderRAGIssues(filter) {
  const container = document.getElementById('report-items');
  if (!container) return;

  let issues = (globalResult?.issues || []);
  if (filter !== 'all') issues = issues.filter(i => i.level === filter);

  if (issues.length === 0) {
    container.innerHTML = `<div style="padding:32px;text-align:center;color:var(--text-muted);font-size:14px">
      ${globalResult ? 'No issues at this severity level 🎉' : 'Run an analysis to see compliance issues here'}
    </div>`;
    return;
  }

  container.innerHTML = issues.map(issue => `
    <div class="report-item ${issue.level}" onclick="this.querySelector('.report-item-expand').style.display=this.querySelector('.report-item-expand').style.display==='none'?'block':'none'">
      <div class="report-item-header">
        <div class="report-item-title">${issue.title}</div>
        <span class="badge badge-${issue.level}">${issue.level === 'high' ? 'Critical' : issue.level === 'medium' ? 'Partial' : 'Low'}</span>
      </div>
      <div class="report-item-label">${issue.regulatory_body || ''} · ${issue.domain || ''} · Risk Score: ${Math.round(issue.risk_score || 0)}</div>
      <div class="report-item-body">${issue.reason || ''}</div>
      <div class="report-item-expand" style="display:none">
        ${issue.missing_attributes?.length ? `<div class="report-item-label" style="margin-top:10px">Missing Attributes</div>
        <div class="report-item-body">${issue.missing_attributes.join(', ')}</div>` : ''}
        ${issue.evidence?.length ? `<div class="report-item-label" style="margin-top:10px">Evidence Found</div>
        <div class="report-item-body">${issue.evidence.join(', ')}</div>` : ''}
        <div class="report-item-fix">💡 ${issue.fix || 'Review and remediate this requirement.'}</div>
        <div style="font-size:12px;color:var(--text-muted);margin-top:8px">
          Owner: ${issue.owner || '—'} · Timeline: ${issue.timeline || '—'}
          ${issue.source_document ? ` · Source: ${issue.source_document}${issue.source_page ? ' p.' + issue.source_page : ''}` : ''}
        </div>
      </div>
    </div>
  `).join('');
}

function filterIssues(filter, tabEl) {
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  tabEl.classList.add('active');
  renderRAGIssues(filter);
}

// ── CHARTS ──
function initCharts() {
  Chart.defaults.color = '#8b9cc0';
  Chart.defaults.font = { family: "'DM Sans', sans-serif", size: 12 };

  const pieCtx = document.getElementById('pie-chart');
  if (pieCtx) {
    pieChart = new Chart(pieCtx, {
      type: 'doughnut',
      data: {
        labels: ['CDSCO', 'GMP', 'NPPA', 'SLA'],
        datasets: [{
          data: [25, 25, 25, 25],
          backgroundColor: ['#10b981','#f59e0b','#ef4444','#3b82f6'],
          borderColor: ['#10b981','#f59e0b','#ef4444','#3b82f6'],
          borderWidth: 2, hoverOffset: 8,
        }]
      },
      options: {
        responsive: true, maintainAspectRatio: false, cutout: '65%',
        plugins: {
          legend: { position: 'bottom', labels: { padding: 16, usePointStyle: true, pointStyle: 'circle', boxWidth: 8 } },
          tooltip: { backgroundColor: '#1a2234', padding: 10, borderColor: 'rgba(255,255,255,0.1)', borderWidth: 1 }
        },
        animation: { animateRotate: true, duration: 1000, easing: 'easeInOutQuart' }
      }
    });
  }

  const barCtx = document.getElementById('bar-chart');
  if (barCtx) {
    barChart = new Chart(barCtx, {
      type: 'bar',
      data: {
        labels: ['licensing','quality','equipment','deviation','pricing','storage'],
        datasets: [
          { label: 'Critical', data: [0,0,0,0,0,0], backgroundColor: 'rgba(239,68,68,0.7)', borderRadius: 4 },
          { label: 'Partial', data: [0,0,0,0,0,0], backgroundColor: 'rgba(245,158,11,0.7)', borderRadius: 4 },
          { label: 'Low', data: [0,0,0,0,0,0], backgroundColor: 'rgba(16,185,129,0.7)', borderRadius: 4 },
        ]
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        scales: {
          x: { stacked: true, grid: { color: 'rgba(255,255,255,0.04)' }, ticks: { maxRotation: 0 } },
          y: { stacked: true, grid: { color: 'rgba(255,255,255,0.04)' }, ticks: { stepSize: 1 } }
        },
        plugins: {
          legend: { display: true, position: 'bottom', labels: { padding: 16, usePointStyle: true, pointStyle: 'circle', boxWidth: 8 } },
          tooltip: { backgroundColor: '#1a2234', padding: 10, borderColor: 'rgba(255,255,255,0.1)', borderWidth: 1 }
        },
        animation: { duration: 900, easing: 'easeInOutQuart' }
      }
    });
  }

  // If result already available (e.g. navigating back), populate
  if (globalResult) updateChartsWithRAGData(globalResult);
}

// ── REPORTS PAGE ──
function updateReportsPage() {
  if (!globalResult) return;

  const score = globalResult.complianceScore ?? 0;
  const high = globalResult.highIssues ?? 0;
  const med = globalResult.mediumIssues ?? 0;
  const low = globalResult.lowIssues ?? 0;
  const band = globalResult.overallRiskBand ?? 'Medium';
  const name = document.getElementById('company-name')?.value || 'Company';

  const scoreEl = document.getElementById('report-score-big');
  if (scoreEl) scoreEl.textContent = score;

  const metaEl = document.getElementById('report-meta');
  if (metaEl) metaEl.textContent = `Generated: ${new Date().toLocaleDateString('en-IN', {day:'2-digit',month:'long',year:'numeric'})} · CDSCO / GMP / NPPA / SLA · India`;

  const badgesEl = document.getElementById('report-badges');
  if (badgesEl) {
    badgesEl.innerHTML = `
      <div style="background:rgba(255,255,255,0.15);border-radius:40px;padding:4px 14px;font-size:12px;color:#fff">${high} Critical</div>
      <div style="background:rgba(255,255,255,0.15);border-radius:40px;padding:4px 14px;font-size:12px;color:#fff">${med} Partial</div>
      <div style="background:rgba(255,255,255,0.15);border-radius:40px;padding:4px 14px;font-size:12px;color:#fff">${low} Low</div>
      <div style="background:rgba(255,255,255,0.2);border-radius:40px;padding:4px 14px;font-size:12px;color:#fff">Risk Band: ${band}</div>
    `;
  }

  const summaryEl = document.getElementById('exec-summary');
  if (summaryEl) {
    const total = globalResult.totalRequirements ?? 0;
    const compliant = globalResult.statusCounts?.compliant ?? 0;
    summaryEl.innerHTML = `<strong>${name}</strong> has achieved a compliance score of <strong>${score}%</strong> across CDSCO, GMP, NPPA and SLA frameworks, assessed against <strong>${total} regulatory requirements</strong>. 
    ${compliant} requirements are fully compliant. ${high} show non-compliance and require immediate remediation. ${med} are partially compliant.
    The overall risk band is <strong>${band}</strong>.`;
  }

  // Render fix items from recommendations
  const fixContainer = document.getElementById('report-fix-items');
  if (fixContainer && globalResult.issues?.length) {
    const criticalIssues = globalResult.issues.filter(i => i.level === 'high').slice(0, 5);
    fixContainer.innerHTML = criticalIssues.length ? criticalIssues.map((issue, idx) => `
      <div class="report-fix-item">
        <div class="fix-num">${idx + 1}</div>
        <div class="fix-content">
          <div class="fix-title">${issue.title}</div>
          <div class="fix-desc">${issue.reason}</div>
          <div class="fix-desc" style="margin-top:6px">💡 ${issue.fix}</div>
          <div><span class="fix-effort">⚡ Owner: ${issue.owner} · ${issue.timeline}</span> <span class="badge badge-high" style="margin-left:8px">Critical</span></div>
        </div>
      </div>
    `).join('') : '<div style="color:var(--text-muted);font-size:14px">No critical issues found — great work! 🎉</div>';
  }

  // Body score grid
  const bodyGrid = document.getElementById('body-score-grid');
  if (bodyGrid && globalResult.bodyScores) {
    const colorMap = { CDSCO: 'var(--risk-low)', GMP: 'var(--risk-med)', NPPA: 'var(--risk-high)', SLA: '#3b82f6' };
    bodyGrid.innerHTML = Object.entries(globalResult.bodyScores).map(([body, data]) => {
      const s = data.score;
      const color = s >= 70 ? 'var(--risk-low)' : s >= 40 ? 'var(--risk-med)' : 'var(--risk-high)';
      const bgColor = s >= 70 ? 'linear-gradient(90deg,#10b981,#34d399)' : s >= 40 ? 'linear-gradient(90deg,#f59e0b,#eab308)' : 'linear-gradient(90deg,#ef4444,#f87171)';
      return `<div style="background:var(--bg-600);border-radius:var(--radius-md);padding:16px;text-align:center">
        <div style="font-family:'Syne',sans-serif;font-size:28px;font-weight:800;color:${color}">${s}%</div>
        <div style="font-size:13px;color:var(--text-muted);margin-top:4px">${body}</div>
        <div class="progress-bar-wrap" style="margin-top:8px"><div class="progress-bar-fill" style="width:${s}%;background:${bgColor}"></div></div>
        <div style="font-size:11px;color:var(--text-muted);margin-top:6px">${data.compliant}✓ ${data.partial}~ ${data.non_compliant}✗</div>
      </div>`;
    }).join('');
  }
}

// ── RAG CHATBOT ──
async function sendMessage() {
  const input = document.getElementById('chat-input');
  const chatBox = document.getElementById('chat-box');
  const msg = input.value.trim();
  if (!msg) return;

  chatBox.innerHTML += `<div class="chat-message user">${msg}</div>`;
  input.value = '';
  chatBox.scrollTop = chatBox.scrollHeight;

  // Typing indicator
  const typingId = 'typing-' + Date.now();
  chatBox.innerHTML += `<div class="chat-message bot" id="${typingId}">⏳ Thinking...</div>`;
  chatBox.scrollTop = chatBox.scrollHeight;

  const chatPayload = {
    question: msg,
    use_llm: !!globalResult,
    context: globalResult || null,
    language: currentLang
  };
  console.log("API Request (Chat):", chatPayload);
  try {
    const response = await fetch(`${API}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(chatPayload)
    });
    const data = await response.json();
    console.log("API Response (Chat):", data);
    const typingEl = document.getElementById(typingId);
    if (typingEl) typingEl.innerHTML = formatChatResponse(data.answer || "No response.");
  } catch (e) {
    console.error("API Error (Chat):", e);
    const typingEl = document.getElementById(typingId);
    if (typingEl) typingEl.innerHTML = "⚠️ Could not reach the compliance backend. Make sure the Node.js and RAG API servers are running.";
  }
  chatBox.scrollTop = chatBox.scrollHeight;
}

function formatChatResponse(text) {
  return text
    .replace(/\n/g, '<br>')
    .replace(/- /g, '• ')
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
}

// ── API CALLS ──
async function callAnalyzeAPI(formData) {
  console.log("API Request (Analyze):", formData);
  try {
    const response = await fetch(`${API}/analyze`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(formData)
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    return data;
  } catch (error) {
    console.error("API Error (Analyze):", error);
    showNotif('⚠️ Connection error: Make sure Node backend is running on :3000');
    return { error: true, message: error.message };
  }
}

// ── AI SUMMARY MODAL ──
async function showSummaryModal() {
  const modal = document.getElementById('summary-modal');
  const content = document.getElementById('summary-content');
  modal.style.display = 'flex';
  
  if (!globalResult) {
    content.innerHTML = 'No data available. Please run an analysis first.';
    return;
  }
  
  content.innerHTML = '<div style="text-align:center;padding:20px;">⏳ Generating AI Summary...</div>';
  
  try {
    const payload = {
      question: "Generate a final executive summary including: 1. Company Details, 2. Compliance Inputs, 3. Risk Score, 4. High/Medium/Low Issues, 5. Key Violations, 6. Regulatory Laws Applied, 7. Final Summary.",
      use_llm: true,
      context: globalResult
    };
    const response = await fetch(`${API}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const data = await response.json();
    content.innerHTML = formatChatResponse(data.answer || "Could not generate summary.");
  } catch (e) {
    content.innerHTML = "⚠️ Failed to generate summary.";
  }
}

// ── MULTI-REGULATORY SWITCHING ──
async function switchRegulatoryBody(body) {
  if (isAnalyzing) {
    showNotif('⏳ Please wait for the current analysis to finish.');
    return;
  }
  if (!lastFormData) {
    showNotif('⚠️ Run an analysis first before switching frameworks.');
    document.getElementById('reg-switcher').value = 'All';
    return;
  }

  isAnalyzing = true;
  showNotif(`Switching to ${body === 'All' ? 'All Frameworks' : body}...`);

  // Clone lastFormData — do NOT mutate it
  const formData = JSON.parse(JSON.stringify(lastFormData));
  formData.regulatory = body;

  document.getElementById('score-display').textContent = '…';

  try {
    const res = await callAnalyzeAPI(formData);
    if (res && !res.error) {
      globalResult = res;
      updateDashboardUI();
      updateReportsPage();
      showNotif(`✅ Switched to ${body === 'All' ? 'All Frameworks' : body}`);
    } else {
      showNotif('⚠️ Failed to load framework data.');
    }
  } catch(e) {
    console.error("Regulatory Switch Error:", e);
    showNotif('⚠️ Failed to switch regulatory body.');
  } finally {
    isAnalyzing = false;
  }
}

// ── COUNT ANIMATION ──
function animateCount(id, from, to, duration, suffix) {
  const el = document.getElementById(id);
  if (!el) return;
  suffix = suffix || '';
  const start = performance.now();
  function update(t) {
    const progress = Math.min((t - start) / duration, 1);
    const ease = 1 - Math.pow(1 - progress, 3);
    el.textContent = Math.round(from + (to - from) * ease) + suffix;
    if (progress < 1) requestAnimationFrame(update);
  }
  requestAnimationFrame(update);
}

// ── RESPONSIVE ──
function adjustGrid() {
  const grid = document.querySelector('.dashboard-grid-main');
  if (!grid) return;
  if (window.innerWidth < 700) grid.style.gridTemplateColumns = '1fr 1fr';
  else if (window.innerWidth < 900) grid.style.gridTemplateColumns = '1fr 1fr';
  else grid.style.gridTemplateColumns = '1fr 1fr 1fr 1fr';
}
window.addEventListener('resize', adjustGrid);
adjustGrid();

document.addEventListener('keydown', e => { if (e.key === 'Escape') { closeSidebar(); closeAuthModal(); } });

// ── LOCAL STORAGE HISTORY ──
function saveProfileToHistory(formData) {
  try {
    const session = JSON.parse(localStorage.getItem('nomora_session') || '{}');
    const key = 'nomora_history_' + (session.username || 'guest');
    const history = JSON.parse(localStorage.getItem(key) || '[]');
    history.unshift({ formData, date: new Date().toISOString() });
    localStorage.setItem(key, JSON.stringify(history.slice(0, 5)));
  } catch(e) {}
}
function saveResultToHistory(result) {
  try {
    const session = JSON.parse(localStorage.getItem('nomora_session') || '{}');
    const key = 'nomora_history_' + (session.username || 'guest');
    const history = JSON.parse(localStorage.getItem(key) || '[]');
    if (history.length > 0) { history[0].result = result; }
    localStorage.setItem(key, JSON.stringify(history.slice(0, 5)));
  } catch(e) {}
}
function getHistory() {
  try {
    const session = JSON.parse(localStorage.getItem('nomora_session') || '{}');
    const key = 'nomora_history_' + (session.username || 'guest');
    return JSON.parse(localStorage.getItem(key) || '[]');
  } catch(e) { return []; }
}

// ── AUTH SYSTEM ──
function openAuthModal(tab) {
  document.getElementById('auth-modal').style.display = 'flex';
  switchAuthTab(tab || 'login');
  checkSession();
}
function closeAuthModal() {
  const m = document.getElementById('auth-modal');
  if (m) m.style.display = 'none';
}
function switchAuthTab(tab) {
  document.getElementById('auth-login-panel').style.display = tab === 'login' ? 'block' : 'none';
  document.getElementById('auth-signup-panel').style.display = tab === 'signup' ? 'block' : 'none';
  document.querySelectorAll('.auth-tab').forEach(t => t.classList.remove('active'));
  document.getElementById('auth-tab-' + tab).classList.add('active');
}
async function doSignup() {
  const u = document.getElementById('signup-username').value.trim();
  const p = document.getElementById('signup-password').value;
  const c = document.getElementById('signup-company').value.trim();
  const err = document.getElementById('signup-error');
  if (!u || !p) { err.textContent = 'Username and password are required.'; return; }
  const users = JSON.parse(localStorage.getItem('nomora_users') || '{}');
  if (users[u]) { err.textContent = 'Username already exists.'; return; }
  const hashed = await hashPassword(p);
  users[u] = { password: hashed, company: c, created: new Date().toISOString() };
  localStorage.setItem('nomora_users', JSON.stringify(users));
  err.textContent = '';
  document.getElementById('signup-success').textContent = '✅ Account created! Please log in.';
  switchAuthTab('login');
}
async function doLogin() {
  const u = document.getElementById('login-username').value.trim();
  const p = document.getElementById('login-password').value;
  const err = document.getElementById('login-error');
  if (!u || !p) { err.textContent = 'Please enter credentials.'; return; }
  const users = JSON.parse(localStorage.getItem('nomora_users') || '{}');
  if (!users[u]) { err.textContent = 'Invalid credentials.'; return; }
  const hashed = await hashPassword(p);
  if (users[u].password !== hashed) { err.textContent = 'Invalid credentials.'; return; }
  const token = btoa(u + ':' + Date.now());
  const session = { username: u, company: users[u].company, loginAt: new Date().toISOString(), token };
  localStorage.setItem('nomora_session', JSON.stringify(session));
  err.textContent = '';
  closeAuthModal();
  applySession(session);
  showNotif(`Welcome back, ${u}! 🎉`);
}
function doLogout() {
  localStorage.removeItem('nomora_session');
  document.getElementById('auth-nav-btn').textContent = 'Login';
  document.getElementById('auth-nav-btn').onclick = () => openAuthModal('login');
}
function checkSession() {
  const session = JSON.parse(localStorage.getItem('nomora_session') || 'null');
  if (session) applySession(session);
}
function applySession(session) {
  const btn = document.getElementById('auth-nav-btn');
  if (btn) {
    btn.textContent = session.username;
    btn.onclick = doLogout;
  }
  if (session.company) {
    const el = document.getElementById('company-name');
    if (el && !el.value) el.value = session.company;
  }
}

// ── PROFILE PAGE ──
function renderProfilePage() {
  const history = getHistory();
  const session = JSON.parse(localStorage.getItem('nomora_session') || '{}');

  // Company details
  const fd = lastFormData;
  const compHtml = fd ? `
    <div class="review-item"><span>Company</span><span class="review-item-val">${fd.company?.name || '—'}</span></div>
    <div class="review-item"><span>Industry</span><span class="review-item-val">${fd.company?.industry || '—'}</span></div>
    <div class="review-item"><span>Region</span><span class="review-item-val">${fd.company?.region || '—'}</span></div>
    <div class="review-item"><span>License</span><span class="review-item-val">${fd.company?.license_number || '—'}</span></div>
    <div class="review-item"><span>License Expiry</span><span class="review-item-val">${fd.company?.license_expiry_date || '—'}</span></div>
    <div class="review-item"><span>Product</span><span class="review-item-val">${fd.compliance?.product_name || '—'}</span></div>
  ` : '<p style="color:var(--text-muted)">No analysis run yet.</p>';

  // Current result
  const gr = globalResult;
  const resultHtml = gr ? `
    <div class="review-item"><span>Compliance Score</span><span class="review-item-val" style="color:var(--risk-low);font-weight:700">${gr.complianceScore ?? '—'}%</span></div>
    <div class="review-item"><span>Critical Issues</span><span class="review-item-val" style="color:var(--risk-high)">${gr.highIssues ?? '—'}</span></div>
    <div class="review-item"><span>Partial Issues</span><span class="review-item-val" style="color:var(--risk-med)">${gr.mediumIssues ?? '—'}</span></div>
    <div class="review-item"><span>Risk Band</span><span class="review-item-val">${gr.overallRiskBand ?? '—'}</span></div>
  ` : '<p style="color:var(--text-muted)">No results yet.</p>';

  // History
  const histHtml = history.length ? history.map((h, i) => `
    <div class="review-item">
      <span>${new Date(h.date).toLocaleDateString('en-IN', {day:'2-digit',month:'short',year:'numeric'})}</span>
      <span class="review-item-val">${h.result ? h.result.complianceScore + '% · ' + h.result.overallRiskBand : 'No result'} &nbsp;
        <span style="color:var(--text-muted);font-size:11px">${h.formData?.company?.name || ''}</span>
      </span>
    </div>`).join('') : '<p style="color:var(--text-muted)">No history yet.</p>';

  const el = document.getElementById('profile-content');
  if (!el) return;
  el.innerHTML = `
    <div class="card" style="margin-bottom:16px">
      <div class="report-section-title">👤 Account</div>
      <div class="review-item"><span>Username</span><span class="review-item-val">${session.username || 'Guest'}</span></div>
      <div class="review-item"><span>Logged in</span><span class="review-item-val">${session.loginAt ? new Date(session.loginAt).toLocaleString('en-IN') : '—'}</span></div>
    </div>
    <div class="card" style="margin-bottom:16px">
      <div class="report-section-title">🏭 Company Details</div>
      ${compHtml}
    </div>
    <div class="card" style="margin-bottom:16px">
      <div class="report-section-title">📊 Current Analysis</div>
      ${resultHtml}
    </div>
    <div class="card">
      <div class="report-section-title">🕓 Analysis History</div>
      ${histHtml}
    </div>
  `;
}

// ── PREFILL FORM FROM LAST DATA ──
function prefillForm() {
  if (!lastFormData) { showNotif('No saved data to pre-fill.'); return; }
  const fd = lastFormData;
  const set = (id, val) => { const el = document.getElementById(id); if (el && val !== undefined) el.value = val; };
  set('company-name', fd.company?.name);
  set('company-industry', fd.company?.industry);
  set('company-region', fd.company?.region);
  set('company-primary-compliance', fd.company?.primary_compliance);
  set('license-number', fd.company?.license_number);
  set('license-issue-date', fd.company?.license_issue_date);
  set('license-expiry-date', fd.company?.license_expiry_date);
  set('issuing-authority', fd.company?.issuing_authority);
  set('product-name', fd.compliance?.product_name);
  set('formulation-type', fd.compliance?.formulation_type);
  set('dosage-strength', fd.compliance?.dosage_strength);
  set('mrp', fd.compliance?.mrp);
  set('nppa-ceiling', fd.compliance?.nppa_ceiling_price);
  set('batch-status', fd.compliance?.batch_status);
  set('qc-result', fd.compliance?.qc_result);
  set('vendor-status', fd.compliance?.vendor_status);
  set('equipment-status', fd.compliance?.equipment_status);
  set('capa-status', fd.compliance?.capa_status);
  set('storage-monitoring', fd.compliance?.storage_monitoring);
  set('storage-temp-status', fd.compliance?.storage_temp_status);
  set('inspection-status', fd.compliance?.inspection_status);
  set('inspection-date', fd.compliance?.inspection_date);
  set('distribution-status', fd.compliance?.distribution_status);
  set('document-control', fd.compliance?.document_control);
  set('audit-trail', fd.compliance?.audit_trail);
  // Reset to first step
  document.querySelectorAll('.form-step').forEach((s, i) => { s.classList.toggle('active', i === 0); });
  updateFormProgress();
  navigate('form');
  closeSidebar();
  showNotif('Form pre-filled with last submitted data.');
}

// ── LANGUAGE TOGGLE ──
function toggleLanguage() {
  currentLang = currentLang === 'en' ? 'hi' : 'en';
  const btn = document.getElementById('lang-btn');
  if (btn) btn.textContent = currentLang === 'hi' ? '🌐 English' : '🌐 हिंदी';
  showNotif(currentLang === 'hi' ? 'भाषा: हिंदी (Hindi Active)' : 'Language: English');
  
  // Refresh insights if visible
  if (globalResult && currentPage === 'dashboard') {
    fetchLLMEnhancement();
  }
}

// ── LLM INSIGHTS CARD (language-aware) ──
async function fetchLLMEnhancement() {
  if (!globalResult) return;
  const card = document.getElementById('ai-insights-content');
  if (!card) return;
  card.innerHTML = '<span style="color:var(--text-muted)">⏳ Generating Smart Insights...</span>';
  try {
    const payload = {
      question: `You are a pharma compliance expert. Analyze the following compliance result and provide:
1. A 2-sentence risk summary
2. Top 3 most critical violations with severity tags [HIGH/MEDIUM/LOW]
3. Key regulatory references (regulation name + clause)
4. 3 actionable recommendations with timelines`,
      use_llm: true, context: globalResult, language: currentLang
    };
    const res = await fetch(`${API}/chat`, { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const data = await res.json();
    card.innerHTML = formatChatResponse(data.answer || 'No insights generated.');
  } catch(e) {
    card.innerHTML = '<span style="color:var(--text-muted)">Smart Insights unavailable — RAG API may not be running.</span>';
  }
}

// ── WHY THIS SCORE? ──
function toggleWhyScore() {
  const panel = document.getElementById('why-score-panel');
  if (!panel) return;
  const isOpen = panel.style.display !== 'none';
  if (isOpen) { panel.style.display = 'none'; return; }
  if (!globalResult) { panel.innerHTML = '<p style="color:var(--text-muted);font-size:13px">Run an analysis first.</p>'; panel.style.display='block'; return; }
  const issues = globalResult.issues || [];
  const drivers = globalResult.topRiskDrivers || issues.slice(0,3).map(i=>i.title);
  const bodyScores = globalResult.bodyScores || {};
  let html = `<div style="font-size:13px;color:var(--text-secondary);line-height:1.7">`;
  html += `<strong style="color:var(--text-primary)">📊 Score Breakdown</strong><br>`;
  for (const [body, data] of Object.entries(bodyScores)) {
    const s = data.score;
    const color = s >= 70 ? 'var(--risk-low)' : s >= 40 ? 'var(--risk-med)' : 'var(--risk-high)';
    html += `<span style="color:${color}">${body}: ${s}%</span> &nbsp;`;
  }
  html += `<br><br><strong style="color:var(--text-primary)">🚨 Key Risk Drivers</strong><br>`;
  issues.filter(i=>i.level==='high').slice(0,5).forEach(i => {
    html += `• <span style="color:var(--risk-high)">[${(i.regulatory_body||'').toUpperCase()}]</span> ${i.title} — Risk Score: ${Math.round(i.risk_score||0)}<br>`;
  });
  html += `<br><strong style="color:var(--text-primary)">📋 Compliance Rule Mapping</strong><br>`;
  issues.slice(0,4).forEach(i => {
    html += `• ${i.domain||'General'} → ${i.source_document||'—'}${i.source_page?' p.'+i.source_page:''}<br>`;
  });
  html += `</div>`;
  panel.innerHTML = html;
  panel.style.display = 'block';
}

// ── FIX MY COMPLIANCE (Action Plan Modal) ──
async function generateActionPlan() {
  const modal = document.getElementById('action-plan-modal');
  const content = document.getElementById('action-plan-content');
  if (!modal) return;
  modal.style.display = 'flex';
  if (!globalResult) { content.innerHTML = 'Run an analysis first.'; return; }
  content.innerHTML = '<div style="text-align:center;padding:20px">⏳ Generating your action plan...</div>';
  try {
    const payload = {
      question: `You are a pharma compliance consultant. Based on the compliance analysis, generate a structured action plan:

## ⚡ Immediate Fixes (This Week)
List 3-5 urgent actions with owner and deadline.

## 📅 Medium-Term Improvements (30-90 Days)
List 3-5 improvements.

## ✅ Compliance Checklist
List 8-10 checkbox items for the QA team.`,
      use_llm: true, context: globalResult, language: currentLang
    };
    const res = await fetch(`${API}/chat`, { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const data = await res.json();
    content.innerHTML = formatChatResponse(data.answer || 'Could not generate plan.');
  } catch(e) { content.innerHTML = '⚠️ Failed to generate action plan.'; }
}

// ── COMPARE FRAMEWORKS ──
async function loadFrameworkComparison() {
  const card = document.getElementById('compare-card-body');
  if (!card || !lastFormData) return;
  const bodies = ['CDSCO','FDA','WHO','EU GMP'];
  card.innerHTML = bodies.map(b => `<div class="compare-item"><span class="compare-label">${b}</span><span class="compare-score" id="cmp-${b.replace(' ','-')}">...</span></div>`).join('');
  for (const body of bodies) {
    if (frameworkCache[body]) { renderCompareScore(body, frameworkCache[body]); continue; }
    const fd = JSON.parse(JSON.stringify(lastFormData));
    fd.regulatory = body;
    callAnalyzeAPI(fd).then(res => {
      if (res) { frameworkCache[body] = res; renderCompareScore(body, res); }
    });
  }
}
function renderCompareScore(body, result) {
  const el = document.getElementById('cmp-' + body.replace(' ','-'));
  if (!el) return;
  const s = result.complianceScore ?? '?';
  const color = s >= 70 ? 'var(--risk-low)' : s >= 40 ? 'var(--risk-med)' : 'var(--risk-high)';
  el.textContent = s + '%';
  el.style.color = color;
}

// ── SMART CHAT QUICK ACTIONS ──
function quickChat(msg) {
  const input = document.getElementById('chat-input');
  if (input) { input.value = msg; sendMessage(); }
}

// ── RISK PLAYGROUND SIMULATOR ──
let simIssueOverrides = {};   // { requirementId: 'fixed' | 'active' }

function initPlayground() {
  const container = document.getElementById('playground-issues');
  if (!container || !globalResult) { container && (container.innerHTML='<p style="color:var(--text-muted);font-size:13px">Run an analysis to use the playground.</p>'); return; }
  const issues = globalResult.issues || [];
  simIssueOverrides = {};
  container.innerHTML = issues.slice(0,8).map(iss => `
    <div class="playground-item" id="play-${iss.requirement_id||iss.title.replace(/\s/g,'_')}">
      <label class="checkbox-item" style="cursor:pointer;">
        <input type="checkbox" onchange="simToggleIssue('${iss.requirement_id||iss.title.replace(/\s/g,'_')}', this.checked)">
        <span>[${(iss.level||'?').toUpperCase()}] ${iss.title}</span>
      </label>
    </div>`).join('');
  simRecalc();
}
function simToggleIssue(id, fixed) {
  simIssueOverrides[id] = fixed ? 'fixed' : 'active';
  simRecalc();
}
function simRecalc() {
  if (!globalResult) return;
  const baseScore = globalResult.complianceScore || 0;
  const issues = globalResult.issues || [];
  let bonus = 0;
  issues.forEach(iss => {
    const key = iss.requirement_id || iss.title.replace(/\s/g,'_');
    if (simIssueOverrides[key] === 'fixed') {
      bonus += iss.level === 'high' ? 8 : iss.level === 'medium' ? 4 : 2;
    }
  });
  const simScore = Math.min(100, baseScore + bonus);
  const el = document.getElementById('sim-score-display');
  if (el) {
    const color = simScore >= 70 ? 'var(--risk-low)' : simScore >= 40 ? 'var(--risk-med)' : 'var(--risk-high)';
    el.textContent = simScore + '%';
    el.style.color = color;
  }
  simScoreHistory.push(simScore);
  if (simScoreHistory.length > 10) simScoreHistory.shift();
  updateTrendChart();
}
function updateTrendChart() {
  const ctx = document.getElementById('trend-chart');
  if (!ctx) return;
  if (trendChart) {
    trendChart.data.labels = simScoreHistory.map((_,i) => 'Sim '+(i+1));
    trendChart.data.datasets[0].data = simScoreHistory;
    trendChart.update();
    return;
  }
  trendChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: simScoreHistory.map((_,i) => 'Sim '+(i+1)),
      datasets: [{ label: 'Sim Score', data: simScoreHistory,
        borderColor: '#3b82f6', backgroundColor: 'rgba(59,130,246,0.1)',
        fill: true, tension: 0.4, pointRadius: 4, pointBackgroundColor: '#3b82f6'
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      scales: { y: { min:0, max:100, grid:{color:'rgba(255,255,255,0.04)'} }, x:{grid:{color:'rgba(255,255,255,0.04)'}} },
      plugins: { legend:{display:false}, tooltip:{backgroundColor:'#1a2234'} },
      animation:{duration:400}
    }
  });
}

// Run on DOMContentLoaded
document.addEventListener('DOMContentLoaded', () => {
  updateFormProgress();
  checkSession();
});

