const API_BASE = (window.location.origin === 'null' ? '' : window.location.origin) + '/api';
console.log("SkyTracker Frontend Initializing. API_BASE:", API_BASE);

// Map & UI State
let leafletMap = null;
let cellMarkers = {}; 
let cachedImsis = [];

// State
let pollingInterval = null;
let lastBurstId = 0;

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    console.log("DOM Content Loaded. Initializing SkyTracker logic...");
    
    setupEventListeners();
    
    // Start Heartbeat polling every 5 seconds for live observation streaming
    fetchHeartbeat(); // Initial fetch
    pollingInterval = setInterval(() => {
        fetchHeartbeat();
    }, 5000);
});

function setupEventListeners() {
    const btnStartImsi = document.getElementById('btn-start-imsi');
    const btnStartNode = document.getElementById('btn-start-node');
    const btnStop = document.getElementById('btn-stop');
    const btnUpdate = document.getElementById('btn-update');
    const btnMap = document.getElementById('btn-map');
    const btnCloseMap = document.getElementById('btn-close-map');
    const mapModal = document.getElementById('map-modal');

    if (btnStartImsi) {
        btnStartImsi.addEventListener('click', async () => {
            console.log("Button clicked: Catch IMSIs");
            btnStartImsi.disabled = true;
            try {
                const res = await fetch(`${API_BASE}/start/imsi`, { method: 'POST' });
                const data = await res.json();
                if(res.ok) {
                    showToast(data.message || "IMSI Catcher mode active", "success");
                    fetchHeartbeat();
                } else {
                    showToast(`Error: ${data.detail || "Failed to start IMSI mode"}`, "error");
                    console.error("IMSI start failed:", data);
                }
            } catch (err) {
                showToast("Connection error: Is the server running?", "error");
                console.error("Fetch error:", err);
            } finally {
                btnStartImsi.disabled = false;
            }
        });
    }

    if (btnStartNode) {
        btnStartNode.addEventListener('click', async () => {
            console.log("Button clicked: GSM Node");
            btnStartNode.disabled = true;
            try {
                const res = await fetch(`${API_BASE}/start/node`, { method: 'POST' });
                const data = await res.json();
                if(res.ok) {
                    showToast(data.message || "GSM Node mode active", "success");
                    fetchHeartbeat();
                } else {
                    showToast(`Error: ${data.detail || "Failed to start Node mode"}`, "error");
                    console.error("Node start failed:", data);
                }
            } catch (err) {
                showToast("Connection error: Is the server running?", "error");
                console.error("Fetch error:", err);
            } finally {
                btnStartNode.disabled = false;
            }
        });
    }

    if (btnStop) {
        btnStop.addEventListener('click', async () => {
            btnStop.disabled = true;
            try {
                const res = await fetch(`${API_BASE}/stop`, { method: 'POST' });
                if(res.ok) {
                    showToast("Tracking process stopped", "success");
                    fetchHeartbeat();
                } else {
                    showToast("Failed to stop tracking", "error");
                }
            } catch (err) {
                showToast("Connection error", "error");
            } finally {
                btnStop.disabled = false;
            }
        });
    }

    if (btnUpdate) {
        btnUpdate.addEventListener('click', async () => {
            btnUpdate.disabled = true;
            try {
                const res = await fetch(`${API_BASE}/update-codes`, { method: 'POST' });
                if(res.ok) {
                    showToast("Update task triggered", "success");
                } else {
                    showToast("Failed to trigger update", "error");
                }
            } catch (err) {
                showToast("Connection error", "error");
            } finally {
                setTimeout(() => { btnUpdate.disabled = false; }, 3000);
            }
        });
    }

    if (btnMap && mapModal) {
        btnMap.addEventListener('click', () => {
            mapModal.classList.remove('hidden');
            // Lazy-initialize map on modal open (BUG-003)
            if (!leafletMap) {
                initMap();
            }
            if (leafletMap) {
                leafletMap.invalidateSize();
            }
            // If cached observations empty, fetch immediately
            if (!cachedImsis || cachedImsis.length === 0) {
                fetchHeartbeat();
            }
            setTimeout(() => {
                if (leafletMap) {
                    leafletMap.invalidateSize();
                }
                if (cachedImsis && cachedImsis.length > 0) {
                    updateMap(cachedImsis);
                }
            }, 100);
            setTimeout(() => {
                if (leafletMap) {
                    leafletMap.invalidateSize();
                }
            }, 300);
        });
    }

    if (btnCloseMap && mapModal) {
        btnCloseMap.addEventListener('click', () => {
            mapModal.classList.add('hidden');
        });
    }

    // Modal dismiss on backdrop click and Escape key
    if (mapModal) {
        mapModal.addEventListener('click', (e) => {
            if (e.target === mapModal) {
                mapModal.classList.add('hidden');
            }
        });
    }
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && mapModal && !mapModal.classList.contains('hidden')) {
            mapModal.classList.add('hidden');
        }
    });

    // Dynamic resize handler to prevent gray tiles and layout glitches
    window.addEventListener('resize', () => {
        if (leafletMap && mapModal && !mapModal.classList.contains('hidden')) {
            leafletMap.invalidateSize();
        }
    });
}

function mergeObservations(existingList, incomingList) {
    if (!incomingList || incomingList.length === 0) return existingList || [];
    if (!existingList || existingList.length === 0) return incomingList.slice();

    const seenKeys = new Set();
    const result = [];

    function getRecordKey(r) {
        if (r.id !== undefined && r.id !== null) {
            return `id:${r.id}`;
        }
        return `${r.stamp}|${r.imsi || ''}|${r.tmsi1 || ''}|${r.tmsi2 || ''}|${r.cell || ''}|${r.lac || ''}|${r.mcc || ''}|${r.mnc || ''}`;
    }

    // Add incoming items (latest from backend)
    incomingList.forEach(item => {
        const key = getRecordKey(item);
        if (!seenKeys.has(key)) {
            seenKeys.add(key);
            result.push(item);
        }
    });

    // Retain previously cached items (accumulation)
    existingList.forEach(item => {
        const key = getRecordKey(item);
        if (!seenKeys.has(key)) {
            seenKeys.add(key);
            result.push(item);
        }
    });

    // Sort newest observations first (stamp DESC)
    result.sort((a, b) => {
        const sA = (a.stamp || '').replace(' ', 'T');
        const sB = (b.stamp || '').replace(' ', 'T');
        const tA = new Date(sA).getTime() || 0;
        const tB = new Date(sB).getTime() || 0;
        if (tA !== tB) return tB - tA;
        if (a.id && b.id) return b.id - a.id;
        return 0;
    });

    return result;
}

async function fetchHeartbeat() {
    const url = `${API_BASE}/refresh`;
    try {
        const response = await fetch(url);
        if (response.ok) {
            const data = await response.json();
            
            // 1. Update Status
            if (data.status) {
                updateStatusUI(data.status);
                setApiConnected(true);
            }
            
            // 2. Update Observations Table & Map with accumulated records
            if (data.imsis) {
                cachedImsis = mergeObservations(cachedImsis, data.imsis);
                renderTable(cachedImsis, data.metrics);
                updateMap(cachedImsis);
            } else if (data.metrics) {
                updateMetricsUI(data.metrics, cachedImsis);
            }
            
            // 3. Update RF Bursts
            if (data.bursts) {
                renderBursts(data.bursts);
            }
            
        } else {
            setApiConnected(false);
        }
    } catch (error) {
        console.warn("Heartbeat failed:", error);
        setApiConnected(false);
    }
}

function setApiConnected(isConnected) {
    const indicator = document.getElementById('api-status');
    if (!indicator) return;

    if (isConnected) {
        indicator.textContent = "Connected";
        indicator.className = "status-indicator connected";
    } else {
        indicator.textContent = "Disconnected";
        indicator.className = "status-indicator disconnected";
        updateStatusUnknown();
    }
}

function updateStatusUI(statusMap) {
    for (const [process, state] of Object.entries(statusMap)) {
        const el = document.getElementById(`status-${process}`);
        if (el) {
            el.textContent = state;
            el.className = `badge badge-${state}`;
        }
    }
}

function updateStatusUnknown() {
    const badges = document.querySelectorAll('.status-list .badge');
    badges.forEach(badge => {
        badge.textContent = "Unknown";
        badge.className = "badge badge-unknown";
    });
}

async function fetchData() {
    try {
        const response = await fetch(`${API_BASE}/data/imsis?limit=500`);
        if (response.ok) {
            const data = await response.json();
            if (data.imsis) {
                cachedImsis = mergeObservations(cachedImsis, data.imsis);
                renderTable(cachedImsis, data.metrics);
                updateMap(cachedImsis);
            }
        }
    } catch (error) {
        console.error("Error fetching data:", error);
    }
}

function updateMetricsUI(metrics, fallbackImsis = []) {
    const metricTotal = document.getElementById('metric-total');
    const metricUnique = document.getElementById('metric-unique');
    const metricTmsis = document.getElementById('metric-tmsis');

    if (metrics && typeof metrics.total_observations === 'number') {
        if (metricTotal) metricTotal.textContent = metrics.total_observations.toLocaleString();
        if (metricUnique) metricUnique.textContent = metrics.unique_imsis.toLocaleString();
        if (metricTmsis) metricTmsis.textContent = (metrics.unique_tmsis || 0).toLocaleString();
    } else {
        // Fallback to client-side calculation only if server metrics unavailable
        const uniqueImsis = new Set();
        const uniqueTmsis = new Set();
        fallbackImsis.forEach(row => {
            if (row.imsi) uniqueImsis.add(row.imsi);
            if (row.tmsi1) uniqueTmsis.add(row.tmsi1);
        });
        if (metricTotal) metricTotal.textContent = fallbackImsis.length.toLocaleString();
        if (metricUnique) metricUnique.textContent = uniqueImsis.size.toLocaleString();
        if (metricTmsis) metricTmsis.textContent = uniqueTmsis.size.toLocaleString();
    }
}

function renderTable(imsis, metrics = null) {
    const tableBody = document.getElementById('imsi-table-body');
    if (!tableBody) return;

    // Update aggregate metrics with database true totals (BUG-011)
    updateMetricsUI(metrics, imsis || []);

    const rowCountEl = document.getElementById('table-row-count');
    if (rowCountEl) {
        rowCountEl.textContent = `${imsis ? imsis.length.toLocaleString() : 0} observations displayed`;
    }

    tableBody.innerHTML = '';
    
    if (!imsis || imsis.length === 0) {
        tableBody.innerHTML = `
            <tr class="empty-row">
                <td colspan="12">No recent observation data captured yet.</td>
            </tr>
        `;
        return;
    }

    imsis.forEach(row => {
        const tr = document.createElement('tr');
        
        // BUG-004: Synchronize data contract supporting imsioperator/imsibrand and operator/description aliases
        const opName = (row.imsioperator || row.operator || '').trim() || '-';
        const brand = (row.imsibrand || row.description || '').trim() || '-';
        const subscriberId = row.imsi ? escapeHTML(row.imsi) : (row.tmsi1 ? `<span class="tmsi-tag">TMSI: ${escapeHTML(row.tmsi1)}</span>` : '-');
        const imsiCol = row.imsi ? escapeHTML(row.imsi) : '-';
        const tmsi1Col = row.tmsi1 ? `<span class="tmsi-tag">${escapeHTML(row.tmsi1)}</span>` : '-';
        const tmsi2Col = row.tmsi2 ? `<span class="tmsi-tag">${escapeHTML(row.tmsi2)}</span>` : '-';
        const mccCol = (row.mcc !== null && row.mcc !== undefined && row.mcc !== '') ? escapeHTML(row.mcc) : '-';
        const mncCol = (row.mnc !== null && row.mnc !== undefined && row.mnc !== '') ? escapeHTML(row.mnc) : '-';
        const lacCol = (row.lac !== null && row.lac !== undefined && row.lac !== '') ? escapeHTML(row.lac) : '-';
        const cellCol = (row.cell !== null && row.cell !== undefined && row.cell !== '') ? escapeHTML(row.cell) : '-';
        const countryCol = (row.imsicountry && String(row.imsicountry).trim()) ? escapeHTML(row.imsicountry) : '-';

        tr.innerHTML = `
            <td>${formatDate(row.stamp)}</td>
            <td class="imsi-focus">${subscriberId}</td>
            <td>${imsiCol}</td>
            <td>${tmsi1Col}</td>
            <td>${tmsi2Col}</td>
            <td>${mccCol}</td>
            <td>${mncCol}</td>
            <td>${lacCol}</td>
            <td>${cellCol}</td>
            <td>${escapeHTML(opName)}</td>
            <td>${escapeHTML(brand)}</td>
            <td>${countryCol}</td>
        `;
        tableBody.appendChild(tr);
    });
}

function formatDate(isoString) {
    if (!isoString) return '-';
    // parse ISO string with T separator or fallback to raw string
    try {
        const normalized = String(isoString).replace(' ', 'T');
        const d = new Date(normalized);
        if (isNaN(d.getTime())) return escapeHTML(isoString);
        return d.toLocaleTimeString() + " " + d.toLocaleDateString();
    } catch {
        return escapeHTML(isoString);
    }
}

async function fetchBursts() {
    try {
        const response = await fetch(`${API_BASE}/data/bursts?limit=5`);
        if (response.ok) {
            const data = await response.json();
            renderBursts(data.bursts);
        }
    } catch (error) {
        console.error("Error fetching bursts:", error);
    }
}

function renderBursts(bursts) {
    const feed = document.getElementById('activity-feed');
    if (!feed) return;

    if (!bursts || bursts.length === 0) {
        feed.innerHTML = '<p class="empty-msg">No recent RF activity detected.</p>';
        return;
    }

    feed.innerHTML = '';
    bursts.forEach(burst => {
        const item = document.createElement('div');
        const isNew = burst.id > lastBurstId && lastBurstId !== 0;
        item.className = `activity-item ${isNew ? 'new' : ''}`;
        
        const burstTime = burst.timestamp ? new Date(burst.timestamp).toLocaleTimeString() : 'Unknown';
        
        item.innerHTML = `
            <div class="activity-time">${burstTime}</div>
            <div class="activity-info">Signal Burst @ ${burst.frequency} MHz</div>
            <div class="activity-rssi">${burst.rssi} dBm</div>
        `;
        feed.appendChild(item);
    });

    if (bursts.length > 0) {
        lastBurstId = Math.max(...bursts.map(b => b.id));
    }
}

function escapeHTML(str) {
    if (str === null || str === undefined) return '';
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
}

function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    
    container.appendChild(toast);
    
    // Remove after 3 seconds
    setTimeout(() => {
        toast.classList.add('fade-out');
        toast.addEventListener('animationend', () => {
            toast.remove();
        });
    }, 3000);
}

// ----------------------------------------------------
// MAP UI LOGIC
// ----------------------------------------------------

function initMap() {
    if (typeof L === 'undefined') {
        console.warn("Leaflet library not loaded yet.");
        return;
    }
    const mapContainer = document.getElementById('map-container');
    if (!mapContainer) return;

    if (leafletMap) {
        leafletMap.invalidateSize();
        return;
    }

    // Safety guard to avoid Leaflet container already initialized error
    if (mapContainer._leaflet_id) {
        mapContainer._leaflet_id = null;
    }

    // Configure local marker assets so Leaflet never requests external CDNs (BUG-010)
    try {
        delete L.Icon.Default.prototype._getIconUrl;
        L.Icon.Default.mergeOptions({
            iconRetinaUrl: '/vendor/leaflet/images/marker-icon-2x.png',
            iconUrl: '/vendor/leaflet/images/marker-icon.png',
            shadowUrl: '/vendor/leaflet/images/marker-shadow.png',
        });
    } catch (e) {
        console.warn("Error setting local Leaflet icon options:", e);
    }

    // Initialize Leaflet map with zoom controls
    leafletMap = L.map('map-container', {
        zoomControl: true,
        maxZoom: 19
    }).setView([31.6862, 76.5213], 13);

    // Key-free OpenStreetMap tile layer (compatible with dark CSS filter)
    const tileLayer = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors',
        maxZoom: 19
    });

    // Graceful offline degradation: show clear offline notice if base tiles cannot be reached
    let tileErrorCount = 0;
    tileLayer.on('tileerror', () => {
        tileErrorCount++;
        if (tileErrorCount >= 2) {
            const banner = document.getElementById('map-offline-banner');
            if (banner) banner.style.display = 'block';
        }
    });

    tileLayer.addTo(leafletMap);
}

function extractValidCoordinates(row) {
    if (!row) return null;
    const latVal = row.lat !== undefined ? row.lat : (row.latitude !== undefined ? row.latitude : null);
    const lonVal = row.lon !== undefined ? row.lon : (row.lng !== undefined ? row.lng : (row.longitude !== undefined ? row.longitude : null));

    if (latVal !== null && lonVal !== null && latVal !== '' && lonVal !== '') {
        const lat = parseFloat(latVal);
        const lon = parseFloat(lonVal);
        if (!isNaN(lat) && !isNaN(lon) && lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180) {
            return [lat, lon];
        }
    }
    return null;
}

function getObservationCoordinates(row) {
    if (!row) return null;
    // 1. Valid geocoded coordinates (GPS / OpenCelliD)
    const validCoords = extractValidCoordinates(row);
    if (validCoords) {
        return { coords: validCoords, isEstimated: false };
    }

    // 2. Deterministic Cell ID hash-approximation baseline (Hamirpur base) (Requirement 9)
    const cidBase = parseInt(row.cell) || 0;
    if (cidBase > 0) {
        const latOffset = (cidBase % 100) * 0.001;
        const lonOffset = ((cidBase / 100) % 100) * -0.001;
        return {
            coords: [31.6862 + latOffset, 76.5213 + lonOffset],
            isEstimated: true
        };
    }
    return null;
}

function updateMap(imsis) {
    if (!leafletMap) return;

    const locationNotice = document.getElementById('map-location-notice');
    if (!imsis || imsis.length === 0) {
        if (locationNotice) {
            locationNotice.style.display = 'block';
            locationNotice.textContent = 'ℹ️ Location Unavailable: No RF observations available.';
        }
        return;
    }

    // Group observations by coordinates
    const locationGroups = {};
    let validCoordinateCount = 0;
    let hasEstimated = false;
    let hasReal = false;

    imsis.forEach(row => {
        const locInfo = getObservationCoordinates(row);
        if (!locInfo) return;

        validCoordinateCount++;
        if (locInfo.isEstimated) hasEstimated = true;
        else hasReal = true;

        const coords = locInfo.coords;
        const locKey = `${coords[0].toFixed(5)},${coords[1].toFixed(5)}`;
        if (!locationGroups[locKey]) {
            locationGroups[locKey] = {
                coords: coords,
                isEstimated: locInfo.isEstimated,
                cell: row.cell !== null && row.cell !== undefined ? row.cell : '-',
                lac: row.lac !== null && row.lac !== undefined ? row.lac : '-',
                mcc: row.mcc !== null && row.mcc !== undefined ? row.mcc : '-',
                mnc: row.mnc !== null && row.mnc !== undefined ? row.mnc : '-',
                operator: row.imsioperator || row.operator || 'Unknown Network',
                brand: row.imsibrand || row.description || '-',
                subscribers: new Set(),
                observationCount: 0
            };
        }
        locationGroups[locKey].observationCount++;
        const ident = row.imsi ? `IMSI: ${row.imsi}` : (row.tmsi1 ? `TMSI: ${row.tmsi1}` : null);
        if (ident) {
            locationGroups[locKey].subscribers.add(ident);
        }
    });

    if (validCoordinateCount === 0) {
        if (locationNotice) {
            locationNotice.style.display = 'block';
            locationNotice.textContent = 'ℹ️ Location Unavailable: No cell observations or coordinates available to plot.';
        }
        return;
    }

    if (locationNotice) {
        if (hasReal && !hasEstimated) {
            locationNotice.style.display = 'none';
        } else if (hasEstimated) {
            locationNotice.style.display = 'block';
            locationNotice.textContent = 'ℹ️ RF Observation Nodes plotted via Cell ID hash-approximation (Hamirpur baseline) pending field GPS integration.';
        } else {
            locationNotice.style.display = 'none';
        }
    }

    // Render / update markers for location groups
    const bounds = [];
    Object.keys(locationGroups).forEach(locKey => {
        const group = locationGroups[locKey];
        bounds.push(group.coords);

        const subListHTML = group.subscribers.size > 0 
            ? Array.from(group.subscribers).map(s => `<li>${escapeHTML(s)}</li>`).join('')
            : '<li>No subscriber IDs attached</li>';

        const statusLabel = group.isEstimated 
            ? '<span style="font-size: 0.75rem; color: #888;">Status: Hash-Approximated RF Node</span>'
            : '<span style="font-size: 0.75rem; color: #2ecc71;">Status: Geocoded RF Node</span>';

        const popupContent = `
            <div class="popup-tower-title">RF Observation Node: ${escapeHTML(group.operator)}</div>
            <div style="margin-bottom: 8px;">
                <strong>Cell ID:</strong> ${escapeHTML(group.cell)} <br/>
                <strong>LAC:</strong> ${escapeHTML(group.lac)} <br/>
                <strong>MCC / MNC:</strong> ${escapeHTML(group.mcc)} / ${escapeHTML(group.mnc)} <br/>
                <strong>Brand:</strong> ${escapeHTML(group.brand)} <br/>
                <strong>Total Observations:</strong> ${group.observationCount} <br/>
                ${statusLabel}
            </div>
            <div style="font-size: 0.85rem; font-weight: bold; margin-bottom: 4px;">Observed Identifiers:</div>
            <ul class="popup-tower-list">
                ${subListHTML}
            </ul>
        `;

        if (!cellMarkers[locKey]) {
            const marker = L.marker(group.coords).addTo(leafletMap);
            marker.bindPopup(popupContent);
            cellMarkers[locKey] = { marker, data: group };
        } else {
            cellMarkers[locKey].marker.setPopupContent(popupContent);
        }
    });

    if (bounds.length > 0) {
        if (bounds.length === 1) {
            leafletMap.setView(bounds[0], 14);
        } else {
            leafletMap.fitBounds(bounds, { padding: [30, 30] });
        }
    }
}
