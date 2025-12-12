// --- CONFIGURATION ---
const API_BASE = '/api';
const POLLING_INTERVAL = 3000; // 3 seconds for task status check

// --- GLOBAL STATE ---
let taskPollingId = null;

// --- UTILITY FUNCTIONS ---

/**
 * Helper to display temporary messages in the UI.
 * @param {string} selector - The element selector (e.g., '#config-message').
 * @param {string} message - The message content.
 * @param {string} type - 'success', 'error', or 'info'.
 */
function showMessage(selector, message, type = 'info') {
    const el = document.querySelector(selector);
    if (el) {
        el.textContent = message;
        el.className = `info-message ${type}`;
        el.style.display = 'block';
        setTimeout(() => {
            el.style.display = 'none';
        }, 5000);
    }
}

/**
 * Opens the generic task status modal and starts polling.
 * @param {string} taskId - The UUID of the task to poll.
 * @param {string} taskType - The type of task (for display).
 */
function openTaskModal(taskId, taskType) {
    const modal = document.getElementById('task-modal');
    if (!modal) return;

    // Reset previous state
    document.getElementById('task-status-value').textContent = 'PENDING';
    document.getElementById('task-type-value').textContent = taskType;
    document.getElementById('task-modal-message').textContent = 'Your request has been queued and is awaiting processing by the AI Worker.';
    
    modal.style.display = 'block';
    
    // Start polling
    if (taskPollingId) clearInterval(taskPollingId);
    taskPollingId = setInterval(() => checkTaskStatus(taskId, taskType), POLLING_INTERVAL);
}

/**
 * Polls the server for the current status of an asynchronous task.
 * @param {string} taskId - The UUID of the task.
 * @param {string} taskType - The type of task.
 */
async function checkTaskStatus(taskId, taskType) {
    try {
        const response = await fetch(`${API_BASE}/task/status/${taskId}`);
        const data = await response.json();

        const statusValueEl = document.getElementById('task-status-value');
        const messageEl = document.getElementById('task-modal-message');

        statusValueEl.textContent = data.status;
        
        // Update styling based on status
        statusValueEl.className = `status-${data.status.toLowerCase()}`;
        
        if (data.status === 'COMPLETED') {
            clearInterval(taskPollingId);
            messageEl.textContent = `${taskType} completed successfully! ${data.message || ''}`;
            
            // Optionally reload data relevant to the task
            if (taskType === 'ai_optimize_pricing') loadAdminConfigData();
            if (taskType === 'ai_analyze_skill') fetchRiskWatchlist();

        } else if (data.status === 'FAILED') {
            clearInterval(taskPollingId);
            messageEl.textContent = `Task FAILED: ${data.message || 'Check system logs for details.'}`;
        }
        
    } catch (error) {
        console.error("Error polling task status:", error);
        clearInterval(taskPollingId);
        document.getElementById('task-status-value').textContent = 'ERROR';
    }
}


// --- DASHBOARD (index.html) LOGIC ---

/**
 * Fetches and displays the main KPI data.
 */
async function loadKpiData() {
    try {
        const response = await fetch(`${API_BASE}/data/kpis`);
        const data = await response.json();

        document.querySelector('[data-kpi="avg-risk"]').textContent = data.avg_injury_risk.toFixed(3);
        document.querySelector('[data-kpi="utilization"]').textContent = `${(data.pitch_utilization * 100).toFixed(1)}%`;
        
        // Color-code risk KPI
        const riskCard = document.getElementById('kpi-risk');
        riskCard.className = 'kpi-card'; // Reset classes
        if (data.avg_injury_risk > 0.6) riskCard.classList.add('kpi-alert');
        else if (data.avg_injury_risk > 0.4) riskCard.classList.add('kpi-warning');

    } catch (error) {
        console.error('Failed to load KPIs:', error);
    }
}

/**
 * Fetches and populates the high-risk athlete watchlist.
 */
async function fetchRiskWatchlist() {
    try {
        const response = await fetch(`${API_BASE}/data/risk_watchlist`);
        const data = await response.json();
        const tbody = document.querySelector('#risk-watchlist tbody');
        tbody.innerHTML = ''; // Clear existing rows

        data.forEach(athlete => {
            const row = tbody.insertRow();
            row.insertCell().textContent = athlete.full_name;
            row.insertCell().textContent = athlete.injury_risk_score.toFixed(3);
            row.insertCell().textContent = athlete.primary_flaw || 'N/A';
            
            // Action button (e.g., View Profile)
            const actionCell = row.insertCell();
            const btn = document.createElement('button');
            btn.textContent = 'Review';
            btn.className = 'action-btn';
            btn.onclick = () => alert(`Viewing profile for ${athlete.full_name}`);
            actionCell.appendChild(btn);
        });
    } catch (error) {
        console.error('Failed to load watchlist:', error);
        document.querySelector('#risk-watchlist tbody').innerHTML = '<tr><td colspan="4">Failed to load watchlist data.</td></tr>';
    }
}

/**
 * Handles the submission of the Biometric Skill Analysis form.
 */
async function handleSkillAnalysisSubmit(event) {
    event.preventDefault();
    const athleteId = document.getElementById('athlete-select-skill').value;
    const videoUrl = document.getElementById('video-url').value;

    try {
        const response = await fetch(`${API_BASE}/ai/analyze_skill`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ athlete_id: athleteId, video_url: videoUrl })
        });
        const data = await response.json();

        if (response.ok && data.task_id) {
            openTaskModal(data.task_id, 'Biometric Skill Analysis');
        } else {
            showMessage('#skill-analysis-result', data.message || 'Failed to queue analysis task.', 'error');
        }
    } catch (error) {
        showMessage('#skill-analysis-result', 'Connection error when submitting task.', 'error');
    }
}

/**
 * Handles the submission of the Knowledge Retrieval form.
 */
async function handleKnowledgeLookupSubmit(event) {
    event.preventDefault();
    const query = document.getElementById('knowledge-query').value;
    const resultDiv = document.getElementById('knowledge-result');

    try {
        resultDiv.textContent = 'Searching knowledge base...';
        const response = await fetch(`${API_BASE}/ai/knowledge_lookup`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ query: query })
        });
        const data = await response.json();

        if (response.ok && data.snippet) {
            resultDiv.innerHTML = `
                <p><strong>Best Match Found:</strong> (Score: ${data.score})</p>
                <blockquote class="knowledge-snippet">${data.snippet}</blockquote>
                <p class="small-text">Recommendation based on context vector similarity.</p>
            `;
        } else {
            resultDiv.textContent = data.message || 'No relevant knowledge found for that query.';
        }
    } catch (error) {
        resultDiv.textContent = 'Connection error during knowledge search.';
    }
}


// --- ADMIN (admin.html) LOGIC ---

/**
 * Fetches and populates the pricing and AI configuration form.
 */
async function loadAdminConfigData() {
    try {
        const response = await fetch(`${API_BASE}/admin/config`);
        const data = await response.json();

        // Populate form fields
        document.getElementById('rate-pitch').value = data.resource_base_rate_cricket_pitch_per_hour;
        document.getElementById('rate-coach-tier1').value = data.private_session_coach_tier_1_rate;
        document.getElementById('ai-sensitivity').value = data.ai_pricing_sensitivity_factor;
        document.getElementById('churn-threshold').value = data.churn_risk_threshold_score;
        document.getElementById('ai-enabled').value = data.dynamic_pricing_enabled ? 'true' : 'false';

        // Load logs (simulated: just displaying the message received from API)
        document.getElementById('system-logs').textContent = `
[2025-12-12 09:00:01] INFO: Worker Cycle started.
[2025-12-12 09:00:05] INFO: Task 4d8b... COMPLETED: Pricing optimization complete.
[2025-12-12 09:00:10] ERROR: DB Connection lost. Attempting reconnect...
[2025-12-12 09:00:15] INFO: Task 9c2f... COMPLETED: Injury risk calculation finished.
`;

        // Load Status KPIs (Simulated for worker status)
        document.getElementById('pending-task-count').textContent = data.pending_tasks_count;
        document.getElementById('worker-cli-state').textContent = 'Running';
        document.getElementById('worker-cli-state').className = 'status-value status-ok';
        document.getElementById('worker-last-check').textContent = new Date().toLocaleTimeString();


    } catch (error) {
        console.error('Failed to load admin config:', error);
        showMessage('#config-message', 'Failed to connect to load configuration data.', 'error');
    }
}

/**
 * Handles the submission of the Pricing/AI Configuration form.
 */
async function handlePricingConfigSubmit(event) {
    event.preventDefault();
    const form = event.target;
    const formData = new FormData(form);
    const data = {};
    formData.forEach((value, key) => {
        // Convert numbers and boolean strings
        if (!isNaN(value) && value !== "") {
            data[key] = parseFloat(value);
        } else if (value === 'true') {
            data[key] = true;
        } else if (value === 'false') {
            data[key] = false;
        } else {
            data[key] = value;
        }
    });

    try {
        const response = await fetch(`${API_BASE}/admin/config`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(data)
        });
        const result = await response.json();

        if (response.ok) {
            showMessage('#config-message', 'Configuration saved successfully!', 'success');
        } else {
            showMessage('#config-message', result.message || 'Failed to save configuration.', 'error');
        }
    } catch (error) {
        showMessage('#config-message', 'Connection error when saving configuration.', 'error');
    }
}


// --- INITIALIZATION ---

document.addEventListener('DOMContentLoaded', () => {
    // Determine which page is loaded
    const isDashboard = document.getElementById('data-hub');
    const isAdmin = document.getElementById('system-status');

    if (isDashboard) {
        // Initialize Dashboard functionality
        loadKpiData();
        fetchRiskWatchlist();
        
        // Populate athlete select list (Simulated: in a real app, this is an API call)
        const athleteSelect = document.getElementById('athlete-select-skill');
        if (athleteSelect) {
            athleteSelect.innerHTML += `
                <option value="1">Alice Johnson (Cricket)</option>
                <option value="2">Bob Smith (Hockey)</option>
            `;
        }

        // Event Listeners for Dashboard Tabs
        document.querySelectorAll('.tab-btn').forEach(button => {
            button.addEventListener('click', () => {
                document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
                document.querySelectorAll('.tab-content').forEach(content => content.classList.remove('active'));
                
                button.classList.add('active');
                document.getElementById(button.dataset.tab).classList.add('active');
            });
        });
        
        // Event Listeners for Forms
        const skillForm = document.getElementById('skill-analysis-form');
        if (skillForm) skillForm.addEventListener('submit', handleSkillAnalysisSubmit);
        
        const knowledgeForm = document.getElementById('knowledge-lookup-form');
        if (knowledgeForm) knowledgeForm.addEventListener('submit', handleKnowledgeLookupSubmit);
        
        // Modal closing
        const modal = document.getElementById('task-modal');
        if (modal) {
            document.querySelector('.close-btn').onclick = () => {
                modal.style.display = 'none';
                if (taskPollingId) clearInterval(taskPollingId);
            };
            window.onclick = (event) => {
                if (event.target == modal) {
                    modal.style.display = 'none';
                    if (taskPollingId) clearInterval(taskPollingId);
                }
            };
        }


    } else if (isAdmin) {
        // Initialize Admin functionality
        loadAdminConfigData();

        // Event Listener for Pricing Config Form
        const pricingForm = document.getElementById('pricing-config-form');
        if (pricingForm) pricingForm.addEventListener('submit', handlePricingConfigSubmit);
        
        // Event Listeners for Admin Tabs (Same logic as dashboard)
        document.querySelectorAll('.tab-navigation .tab-btn').forEach(button => {
            button.addEventListener('click', () => {
                document.querySelectorAll('.tab-navigation .tab-btn').forEach(btn => btn.classList.remove('active'));
                document.querySelectorAll('.tab-content').forEach(content => content.classList.remove('active'));
                
                button.classList.add('active');
                document.getElementById(button.dataset.tab).classList.add('active');
            });
        });

        // Load User Management table (Simulated)
        const userTableBody = document.querySelector('#user-list-table tbody');
        if (userTableBody) {
            userTableBody.innerHTML = `
                <tr><td>1</td><td>Admin Account</td><td>admin</td><td>Admin</td><td class="status-ok">Active</td><td><button class="action-btn">Edit</button></td></tr>
                <tr><td>2</td><td>Coach Alice</td><td>alice</td><td>Coach</td><td class="status-ok">Active</td><td><button class="action-btn">Edit</button></td></tr>
                <tr><td>3</td><td>Grounds Staff</td><td>bob</td><td>Grounds</td><td class="status-warning">Inactive</td><td><button class="action-btn">Edit</button></td></tr>
            `;
        }
    }
});