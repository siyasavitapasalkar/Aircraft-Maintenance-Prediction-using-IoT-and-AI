
/**
 * Aircraft Maintenance Dashboard Telemetry & AI Handler
 * Manages real-time Chart.js graphs, telemetry polling, and AI Condition updates.
 */

document.addEventListener('DOMContentLoaded', () => {
  let isStreamActive = true;
  const MAX_CHART_POINTS = 30;

  // Chart instances
  let vibrationChart, tempChart, gyroChart, accelChart;

  // Common chart styling options
  const commonChartOptions = {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    plugins: {
      legend: {
        position: 'top',
        labels: { color: '#94a3b8', font: { size: 10, family: 'Inter' }, boxWidth: 12 }
      },
      tooltip: {
        mode: 'index',
        intersect: false,
        backgroundColor: 'rgba(15, 23, 42, 0.9)',
        titleColor: '#38bdf8',
        bodyColor: '#e2e8f0',
        borderColor: 'rgba(255, 255, 255, 0.1)',
        borderWidth: 1
      }
    },
    scales: {
      x: {
        ticks: { color: '#64748b', font: { size: 9 }, maxTicksLimit: 6 },
        grid: { color: 'rgba(255, 255, 255, 0.05)' }
      },
      y: {
        ticks: { color: '#64748b', font: { size: 9 } },
        grid: { color: 'rgba(255, 255, 255, 0.05)' }
      }
    }
  };

  // Initialize Charts
  function initCharts() {
    // 1. Vibration Chart
    const ctxVib = document.getElementById('vibrationChart').getContext('2d');
    vibrationChart = new Chart(ctxVib, {
      type: 'line',
      data: {
        labels: [],
        datasets: [
          {
            label: 'Dynamic Vib |a - 1g| (g)',
            data: [],
            borderColor: '#06b6d4',
            backgroundColor: 'rgba(6, 182, 212, 0.12)',
            fill: true,
            borderWidth: 2,
            tension: 0.3,
            pointRadius: 0
          },
          {
            label: 'Total Vector |a| (g)',
            data: [],
            borderColor: '#3b82f6',
            borderWidth: 1.5,
            borderDash: [4, 4],
            tension: 0.2,
            pointRadius: 0
          }
        ]
      },
      options: {
        ...commonChartOptions,
        scales: {
          ...commonChartOptions.scales,
          y: { ...commonChartOptions.scales.y, min: 0, suggestedMax: 1.5 }
        }
      }
    });

    // 2. Temperature Chart
    const ctxTemp = document.getElementById('tempChart').getContext('2d');
    tempChart = new Chart(ctxTemp, {
      type: 'line',
      data: {
        labels: [],
        datasets: [{
          label: 'Thermistor Temp (°C)',
          data: [],
          borderColor: '#ef4444',
          backgroundColor: 'rgba(239, 68, 68, 0.12)',
          fill: true,
          borderWidth: 2,
          tension: 0.3,
          pointRadius: 0
        }]
      },
      options: {
        ...commonChartOptions,
        scales: {
          ...commonChartOptions.scales,
          y: { ...commonChartOptions.scales.y, suggestedMin: 20, suggestedMax: 100 }
        }
      }
    });

    // 3. Gyroscope Chart
    const ctxGyro = document.getElementById('gyroChart').getContext('2d');
    gyroChart = new Chart(ctxGyro, {
      type: 'line',
      data: {
        labels: [],
        datasets: [
          { label: 'Gx Roll (°/s)', data: [], borderColor: '#f59e0b', borderWidth: 1.5, tension: 0.2, pointRadius: 0 },
          { label: 'Gy Pitch (°/s)', data: [], borderColor: '#10b981', borderWidth: 1.5, tension: 0.2, pointRadius: 0 },
          { label: 'Gz Yaw (°/s)', data: [], borderColor: '#8b5cf6', borderWidth: 1.5, tension: 0.2, pointRadius: 0 }
        ]
      },
      options: commonChartOptions
    });

    // 4. Accelerometer Chart
    const ctxAccel = document.getElementById('accelChart').getContext('2d');
    accelChart = new Chart(ctxAccel, {
      type: 'line',
      data: {
        labels: [],
        datasets: [
          { label: 'Ax (g)', data: [], borderColor: '#38bdf8', borderWidth: 1.5, tension: 0.2, pointRadius: 0 },
          { label: 'Ay (g)', data: [], borderColor: '#ec4899', borderWidth: 1.5, tension: 0.2, pointRadius: 0 },
          { label: 'Az (g)', data: [], borderColor: '#a855f7', borderWidth: 1.5, tension: 0.2, pointRadius: 0 }
        ]
      },
      options: commonChartOptions
    });
  }

  // Update live metrics on cards
  function updateTelemetryCards(telemetry, prediction) {
    if (!telemetry) return;

    // Vibration
    const vib = parseFloat(telemetry.vib || 0.0);
    const totG = parseFloat(telemetry.tot_g || 1.0);
    document.getElementById('valVib').textContent = vib.toFixed(3);
    document.getElementById('valTotG').textContent = `Total: ${totG.toFixed(3)}g`;

    // ISO 10816 vibration classification
    const isoCategoryEl = document.getElementById('vibIsoCategory');
    const isoFillEl = document.getElementById('vibIsoFill');
    let isoPercent = Math.min(100, Math.round((vib / 1.5) * 100));
    isoFillEl.style.width = `${Math.max(8, isoPercent)}%`;

    if (vib < 0.15) {
      isoCategoryEl.textContent = 'ISO: GOOD';
      isoCategoryEl.className = 'badge bg-success text-dark';
      isoFillEl.className = 'iso-bar-fill bg-success';
    } else if (vib < 0.45) {
      isoCategoryEl.textContent = 'ISO: SATISFACTORY';
      isoCategoryEl.className = 'badge bg-warning text-dark';
      isoFillEl.className = 'iso-bar-fill bg-warning';
    } else if (vib < 1.0) {
      isoCategoryEl.textContent = 'ISO: ALERT';
      isoCategoryEl.className = 'badge bg-danger text-light';
      isoFillEl.className = 'iso-bar-fill bg-danger';
    } else {
      isoCategoryEl.textContent = 'ISO: HAZARD';
      isoCategoryEl.className = 'badge bg-danger text-light animate-pulse';
      isoFillEl.className = 'iso-bar-fill bg-danger';
    }

    // Temperature
    const temp = parseFloat(telemetry.temp || 25.0);
    document.getElementById('valTemp').textContent = temp.toFixed(1);
    const tempBadge = document.getElementById('tempStatusBadge');
    const tempFill = document.getElementById('tempBarFill');
    let tempPercent = Math.min(100, Math.round((temp / 110) * 100));
    tempFill.style.width = `${Math.max(5, tempPercent)}%`;

    if (temp < 60) {
      tempBadge.textContent = 'NORMAL';
      tempBadge.className = 'badge bg-success text-dark';
      tempFill.className = 'iso-bar-fill bg-success';
    } else if (temp < 80) {
      tempBadge.textContent = 'ELEVATED';
      tempBadge.className = 'badge bg-warning text-dark';
      tempFill.className = 'iso-bar-fill bg-warning';
    } else {
      tempBadge.textContent = 'OVERHEAT';
      tempBadge.className = 'badge bg-danger text-light';
      tempFill.className = 'iso-bar-fill bg-danger';
    }

    // Fuel Tank Integrity Toggle (GPIO32; OFF = HIGH)
    const fuelFailed = (
      telemetry.fuel_tank_failure === 1 ||
      telemetry.fuel_tank_failure === '1' ||
      telemetry.fuel_tank_failure === true ||
      String(telemetry.fuel_status).toUpperCase() === 'FAILURE'
    );

    // Top Emergency Banner Toggle
    const fuelBanner = document.getElementById('fuelEmergencyBanner');
    if (fuelBanner) {
      if (fuelFailed) {
        fuelBanner.classList.remove('d-none');
      } else {
        fuelBanner.classList.add('d-none');
      }
    }

    // Fuel Telemetry Card Update
    const cardFuel = document.getElementById('cardFuel');
    const fuelBadge = document.getElementById('fuelStatusBadge');
    const valFuel = document.getElementById('valFuelStatus');
    const fuelFill = document.getElementById('fuelStatusFill');
    const fuelDetail = document.getElementById('valFuelDetail');
    if (cardFuel && fuelBadge && valFuel) {
      if (fuelFailed) {
        fuelBadge.textContent = 'CRITICAL FAILURE';
        fuelBadge.className = 'badge bg-danger text-light animate-pulse';
        valFuel.textContent = 'FAILURE';
        valFuel.className = 'fs-4 fw-bold text-danger animate-pulse';
        if (fuelFill) {
          fuelFill.className = 'iso-bar-fill bg-danger';
          fuelFill.style.width = '100%';
        }
        if (fuelDetail) {
          fuelDetail.innerHTML = '<span class="text-danger fw-bold"><i class="fa-solid fa-triangle-exclamation"></i> GPIO32 HIGH (switch OFF)</span>';
        }
        cardFuel.style.borderColor = 'rgba(239, 68, 68, 0.7)';
        cardFuel.style.boxShadow = '0 0 16px rgba(239, 68, 68, 0.4)';
      } else {
        fuelBadge.textContent = 'SECURE';
        fuelBadge.className = 'badge bg-success text-dark';
        valFuel.textContent = 'NORMAL';
        valFuel.className = 'fs-4 fw-bold text-success';
        if (fuelFill) {
          fuelFill.className = 'iso-bar-fill bg-success';
          fuelFill.style.width = '100%';
        }
        if (fuelDetail) {
          fuelDetail.innerHTML = '<span class="text-secondary small">Circuit: Normal (switch ON / LOW)</span>';
        }
        cardFuel.style.borderColor = '';
        cardFuel.style.boxShadow = '';
      }
    }

    // Temperature Diagnostic Readout
    const valAdcDiag = document.getElementById('valAdcDiag');
    if (valAdcDiag && telemetry.raw_adc !== undefined) {
      valAdcDiag.textContent = `ADC: ${telemetry.raw_adc} (${telemetry.v_mv || 0}mV)`;
    }
    const modalTempLive = document.getElementById('modalTempLive');
    if (modalTempLive) modalTempLive.textContent = `${temp.toFixed(1)} °C`;
    const modalAdcLive = document.getElementById('modalAdcLive');
    if (modalAdcLive && telemetry.raw_adc !== undefined) {
      modalAdcLive.textContent = `ADC: ${telemetry.raw_adc} (${telemetry.v_mv || 0} mV) | R: ${telemetry.r_ntc || 0}Ω`;
    }

    // Gyro
    const gx = parseFloat(telemetry.gx || 0.0);
    const gy = parseFloat(telemetry.gy || 0.0);
    const gz = parseFloat(telemetry.gz || 0.0);
    const gyroMag = Math.sqrt(gx*gx + gy*gy + gz*gz);
    document.getElementById('valGyroMag').textContent = gyroMag.toFixed(1);
    document.getElementById('valGx').textContent = gx.toFixed(1);
    document.getElementById('valGy').textContent = gy.toFixed(1);
    document.getElementById('valGz').textContent = gz.toFixed(1);

    // Accel
    const ax = parseFloat(telemetry.ax || 0.0);
    const ay = parseFloat(telemetry.ay || 0.0);
    const az = parseFloat(telemetry.az || 1.0);
    document.getElementById('valAz').textContent = az.toFixed(2);
    document.getElementById('valAx').textContent = `${ax.toFixed(2)}g`;
    document.getElementById('valAy').textContent = `${ay.toFixed(2)}g`;
    document.getElementById('valAzSub').textContent = `${az.toFixed(2)}g`;

    // AI Condition Card Update
    if (prediction) {
      const banner = document.getElementById('aiConditionCard');
      const title = document.getElementById('conditionTitle');
      const desc = document.getElementById('conditionDesc');
      const action = document.getElementById('conditionAction');
      const conf = document.getElementById('conditionConfidence');
      const badge = document.getElementById('conditionSeverityBadge');

      title.textContent = prediction.condition_name;
      desc.textContent = prediction.description;
      action.textContent = prediction.action;
      conf.textContent = `${prediction.confidence}%`;
      badge.textContent = prediction.severity;

      // Update banner background class
      banner.className = 'condition-banner glass-card';
      if (prediction.condition_id === 0) {
        banner.classList.add('state-normal');
        badge.className = 'condition-meta-pill bg-success text-dark';
      } else if (prediction.condition_id === 1) {
        banner.classList.add('state-flutter');
        badge.className = 'condition-meta-pill bg-warning text-dark';
      } else if (prediction.condition_id === 2) {
        banner.classList.add('state-bearing');
        badge.className = 'condition-meta-pill bg-warning text-dark';
      } else if (prediction.condition_id === 3) {
        banner.classList.add('state-overheat');
        badge.className = 'condition-meta-pill bg-danger text-light';
      } else {
        banner.classList.add('state-critical');
        badge.className = 'condition-meta-pill bg-danger text-light';
      }

      // Update Probabilities Bars
      const probContainer = document.getElementById('probBarsContainer');
      probContainer.innerHTML = '';
      if (prediction.probabilities) {
        for (const [clsName, pVal] of Object.entries(prediction.probabilities)) {
          const item = document.createElement('div');
          const shortName = clsName.split('/')[0].trim();
          item.innerHTML = `
            <div class="d-flex justify-content-between text-secondary" style="font-size:0.75rem;">
              <span>${shortName}</span>
              <span class="text-light">${pVal}%</span>
            </div>
            <div class="progress bg-dark" style="height: 5px;">
              <div class="progress-bar ${pVal > 50 ? 'bg-cyan' : 'bg-secondary'}" style="width: ${pVal}%;"></div>
            </div>
          `;
          probContainer.appendChild(item);
        }
      }
    }
  }

  // Push new data points to Chart.js charts
  function appendChartPoint(timestamp, telemetry) {
    if (!telemetry) return;

    const ts = timestamp || new Date().toLocaleTimeString();

    function pushData(chart, values) {
      chart.data.labels.push(ts);
      values.forEach((v, idx) => {
        chart.data.datasets[idx].data.push(v);
      });
      if (chart.data.labels.length > MAX_CHART_POINTS) {
        chart.data.labels.shift();
        chart.data.datasets.forEach(ds => ds.data.shift());
      }
      chart.update();
    }

    pushData(vibrationChart, [telemetry.vib, telemetry.tot_g]);
    pushData(tempChart, [telemetry.temp]);
    pushData(gyroChart, [telemetry.gx, telemetry.gy, telemetry.gz]);
    pushData(accelChart, [telemetry.ax, telemetry.ay, telemetry.az]);
  }

  // Main polling loop
  async function fetchLiveTelemetry() {
    if (!isStreamActive) return;

    try {
      const res = await fetch('/api/telemetry/live');
      const data = await res.json();

      updateTelemetryCards(data.telemetry, data.prediction);
      appendChartPoint(data.telemetry?.timestamp, data.telemetry);

      // Update scenario badge if in simulation
      if (data.is_simulation && data.simulation_scenario) {
        document.getElementById('currentScenarioBadge').textContent = data.simulation_scenario;
      } else if (data.connected) {
        document.getElementById('currentScenarioBadge').textContent = `LIVE (${data.port})`;
      }
    } catch (err) {
      console.warn("Telemetry fetch error:", err);
    }
  }

  // Load initial history to pre-fill charts
  async function loadInitialHistory() {
    try {
      const res = await fetch('/api/telemetry/history?limit=25');
      const data = await res.json();
      if (data.records && data.records.length > 0) {
        data.records.forEach(r => {
          appendChartPoint(r.timestamp, r.telemetry);
        });
        const latest = data.records[data.records.length - 1];
        updateTelemetryCards(latest.telemetry, latest.prediction);
      }
    } catch (err) {
      console.warn("Could not load history:", err);
    }
  }

  // Scenario Buttons Handler
  document.querySelectorAll('.scenario-btn').forEach(btn => {
    btn.addEventListener('click', async (e) => {
      e.preventDefault();
      const scenario = btn.getAttribute('data-scenario');
      const res = await fetch('/api/serial/simulate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scenario, enable: true })
      });
      const data = await res.json();
      document.getElementById('currentScenarioBadge').textContent = scenario;
      if (window.showToast) window.showToast("Simulation Changed", data.message);
    });
  });

  // Toggle Stream Button
  const toggleStreamBtn = document.getElementById('toggleStreamBtn');
  toggleStreamBtn?.addEventListener('click', () => {
    isStreamActive = !isStreamActive;
    if (isStreamActive) {
      toggleStreamBtn.innerHTML = '<i class="fa-solid fa-pause"></i>';
      toggleStreamBtn.classList.replace('btn-outline-success', 'btn-outline-secondary');
    } else {
      toggleStreamBtn.innerHTML = '<i class="fa-solid fa-play"></i>';
      toggleStreamBtn.classList.replace('btn-outline-secondary', 'btn-outline-success');
    }
  });

  // What-If Form Submission
  const whatIfForm = document.getElementById('whatIfForm');
  whatIfForm?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const payload = {
      ax: parseFloat(document.getElementById('simAx').value),
      ay: parseFloat(document.getElementById('simAy').value),
      az: parseFloat(document.getElementById('simAz').value),
      gx: parseFloat(document.getElementById('simGyro').value),
      gy: 0.0,
      gz: 0.0,
      temp: parseFloat(document.getElementById('simTemp').value),
      fuel_tank_failure: parseInt(document.getElementById('simFuelSwitch')?.value || 0)
    };

    const res = await fetch('/api/predict_custom', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    const resultBox = document.getElementById('whatIfResult');
    resultBox.classList.remove('d-none');
    const pred = data.prediction;

    resultBox.innerHTML = `
      <div class="d-flex justify-content-between align-items-center mb-1">
        <strong class="text-cyan fs-6">${pred.condition_name}</strong>
        <span class="badge" style="background:${pred.color}; color:#000;">${pred.severity} (${pred.confidence}%)</span>
      </div>
      <p class="mb-1 text-light">${pred.description}</p>
      <div class="text-secondary"><strong>Action:</strong> ${pred.action}</div>
    `;
  });

  // Thermistor Calibration & Mode Handlers
  document.getElementById('btnNtcModeVcc')?.addEventListener('click', async () => {
    const res = await fetch('/api/serial/command', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ command: 'MODE_VCC' })
    });
    const data = await res.json();
    if (window.showToast) window.showToast("NTC Mode", data.message, !data.success);
  });

  document.getElementById('btnNtcModeGnd')?.addEventListener('click', async () => {
    const res = await fetch('/api/serial/command', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ command: 'MODE_GND' })
    });
    const data = await res.json();
    if (window.showToast) window.showToast("NTC Mode", data.message, !data.success);
  });

  document.getElementById('selectSeriesResistor')?.addEventListener('change', async (e) => {
    const rVal = e.target.value;
    const res = await fetch('/api/serial/command', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ command: `R_FIXED:${rVal}` })
    });
    const data = await res.json();
    if (window.showToast) window.showToast("Series Resistor", data.message, !data.success);
  });

  document.getElementById('btnAutoCalTemp')?.addEventListener('click', async () => {
    const roomC = document.getElementById('calRoomTempInput')?.value || "26.0";
    const res = await fetch('/api/serial/command', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ command: `CAL_TEMP:${roomC}` })
    });
    const data = await res.json();
    if (window.showToast) window.showToast("Temperature Calibrated", data.message, !data.success);
  });

  // Start charts and polling
  initCharts();
  loadInitialHistory();
  setInterval(fetchLiveTelemetry, 350); // ~3 updates per second for smooth rendering
});
