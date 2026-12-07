
/**
 * YOLO Aircraft Visual Defect Inspection Handler
 * Handles file dropzone, confidence controls, API submission, and defect rendering.
 */

document.addEventListener('DOMContentLoaded', () => {
  let selectedFile = null;
  let originalImageUrl = null;
  let annotatedImageUrl = null;

  const dropzone = document.getElementById('dropzone');
  const imageInput = document.getElementById('imageInput');
  const browseBtn = document.getElementById('browseBtn');
  const fileInfoBox = document.getElementById('fileInfoBox');
  const selectedFileName = document.getElementById('selectedFileName');
  const selectedFileSize = document.getElementById('selectedFileSize');
  const clearFileBtn = document.getElementById('clearFileBtn');
  const analyzeBtn = document.getElementById('analyzeBtn');

  const confSlider = document.getElementById('confSlider');
  const confValue = document.getElementById('confValue');

  const previewWrapper = document.getElementById('previewWrapper');
  const emptyPlaceholder = document.getElementById('emptyPlaceholder');
  const inspectionImage = document.getElementById('inspectionImage');
  const loadingOverlay = document.getElementById('loadingOverlay');

  const resultsSummaryBox = document.getElementById('resultsSummaryBox');
  const metricTotalDefects = document.getElementById('metricTotalDefects');
  const metricMaxSeverity = document.getElementById('metricMaxSeverity');
  const metricInferenceTime = document.getElementById('metricInferenceTime');

  const defectTableWrapper = document.getElementById('defectTableWrapper');
  const defectTableBody = document.getElementById('defectTableBody');

  const viewToggleGroup = document.getElementById('viewToggleGroup');
  const btnShowAnnotated = document.getElementById('btnShowAnnotated');
  const btnShowOriginal = document.getElementById('btnShowOriginal');

  // Check YOLO Model Status
  async function checkYoloStatus() {
    try {
      const res = await fetch('/api/yolo/status');
      const data = await res.json();
      const statusCard = document.getElementById('yoloStatusCard');
      const iconBox = document.getElementById('statusIconBox');
      const title = document.getElementById('yoloStatusTitle');
      const pill = document.getElementById('yoloStatusPill');
      const desc = document.getElementById('yoloStatusDesc');

      if (data.is_custom_model_loaded) {
        iconBox.innerHTML = '<i class="fa-solid fa-circle-check text-success"></i>';
        title.innerHTML = `Custom Detection Model Active: <code>best.pt</code> (${data.file_size_mb} MB)`;
        pill.textContent = 'Custom Model Active';
        pill.className = 'badge bg-success text-dark';
        desc.innerHTML = `Loaded weights from <code>models/best.pt</code>. Using Ultralytics 8.3.65 inference engine. Classes: ${Object.values(data.class_names).join(', ') || 'Custom Fault Classes'}.`;
      } else {
        iconBox.innerHTML = '<i class="fa-solid fa-triangle-exclamation text-warning"></i>';
        title.textContent = 'Model Status: Demonstration / Standby Mode';
        pill.textContent = 'best.pt Pending';
        pill.className = 'badge bg-warning text-dark';
        desc.innerHTML = `Custom weights <code>models/best.pt</code> not yet found in the <code>models/</code> directory. Running in demonstration mode so you can test photo inspection. Copy your trained <code>best.pt</code> file into <code>models/</code> to engage live inference automatically.`;
      }
    } catch (err) {
      console.warn("Could not check YOLO status:", err);
    }
  }

  // Refresh status button
  document.getElementById('refreshYoloStatusBtn')?.addEventListener('click', () => {
    checkYoloStatus();
    if (window.showToast) window.showToast("Model Check", "Rescanned models/ folder for best.pt.");
  });

  // Slider handler
  confSlider?.addEventListener('input', (e) => {
    confValue.textContent = `${e.target.value}%`;
  });

  // Drag & drop handlers
  browseBtn?.addEventListener('click', () => imageInput.click());
  dropzone?.addEventListener('click', (e) => {
    if (e.target !== browseBtn) imageInput.click();
  });

  ['dragenter', 'dragover'].forEach(name => {
    dropzone?.addEventListener(name, (e) => {
      e.preventDefault();
      dropzone.classList.add('dragover');
    });
  });

  ['dragleave', 'drop'].forEach(name => {
    dropzone?.addEventListener(name, (e) => {
      e.preventDefault();
      dropzone.classList.remove('dragover');
    });
  });

  dropzone?.addEventListener('drop', (e) => {
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleFileSelected(e.dataTransfer.files[0]);
    }
  });

  imageInput?.addEventListener('change', (e) => {
    if (e.target.files && e.target.files[0]) {
      handleFileSelected(e.target.files[0]);
    }
  });

  function handleFileSelected(file) {
    if (!file.type.startsWith('image/')) {
      if (window.showToast) window.showToast("Invalid File", "Please select a valid image file.", true);
      return;
    }

    selectedFile = file;
    selectedFileName.textContent = file.name;
    selectedFileSize.textContent = `(${(file.size / (1024 * 1024)).toFixed(2)} MB)`;
    fileInfoBox.classList.remove('d-none');
    analyzeBtn.disabled = false;

    // Show preview
    const reader = new FileReader();
    reader.onload = (e) => {
      inspectionImage.src = e.target.result;
      inspectionImage.classList.remove('d-none');
      emptyPlaceholder.classList.add('d-none');
      viewToggleGroup.style.display = 'none';
      resultsSummaryBox.style.display = 'none';
      defectTableWrapper.style.display = 'none';
    };
    reader.readAsDataURL(file);
  }

  clearFileBtn?.addEventListener('click', () => {
    selectedFile = null;
    imageInput.value = '';
    fileInfoBox.classList.add('d-none');
    analyzeBtn.disabled = true;
    inspectionImage.classList.add('d-none');
    emptyPlaceholder.classList.remove('d-none');
    viewToggleGroup.style.display = 'none';
    resultsSummaryBox.style.display = 'none';
    defectTableWrapper.style.display = 'none';
  });

  // Analyze Button Click
  analyzeBtn?.addEventListener('click', async () => {
    if (!selectedFile) return;

    loadingOverlay.classList.remove('d-none');
    analyzeBtn.disabled = true;

    const formData = new FormData();
    formData.append('image', selectedFile);
    formData.append('confidence', (parseFloat(confSlider.value) / 100).toFixed(2));

    try {
      const res = await fetch('/api/inspect_aircraft', {
        method: 'POST',
        body: formData
      });
      const data = await res.json();

      if (!data.success) {
        if (window.showToast) window.showToast("Inspection Error", data.error || "Analysis failed", true);
        return;
      }

      originalImageUrl = data.original_image_url;
      annotatedImageUrl = data.annotated_image_url;

      // Update inspection view to annotated
      inspectionImage.src = annotatedImageUrl;
      viewToggleGroup.style.display = 'inline-flex';
      btnShowAnnotated.classList.add('active');
      btnShowOriginal.classList.remove('active');

      // Populate summary metrics
      const results = data.results;
      metricTotalDefects.textContent = results.total_defects;
      metricInferenceTime.textContent = `${results.inference_time_ms} ms`;

      metricMaxSeverity.textContent = results.max_severity;
      if (results.max_severity === 'CRITICAL' || results.max_severity === 'HIGH') {
        metricMaxSeverity.className = 'badge bg-danger text-light';
      } else if (results.max_severity === 'ELEVATED' || results.max_severity === 'MODERATE') {
        metricMaxSeverity.className = 'badge bg-warning text-dark';
      } else {
        metricMaxSeverity.className = 'badge bg-success text-dark';
      }
      resultsSummaryBox.style.display = 'flex';

      // Populate defect table
      defectTableBody.innerHTML = '';
      if (results.detections && results.detections.length > 0) {
        results.detections.forEach(d => {
          const row = document.createElement('tr');
          let sevClass = 'bg-secondary';
          if (d.severity === 'HIGH' || d.severity === 'CRITICAL') sevClass = 'bg-danger text-light';
          else if (d.severity === 'MODERATE' || d.severity === 'ELEVATED') sevClass = 'bg-warning text-dark';
          else sevClass = 'bg-info text-dark';

          row.innerHTML = `
            <td class="badge-mono text-secondary">#${d.id}</td>
            <td class="fw-bold text-light">${d.class_name}</td>
            <td><span class="badge bg-dark border border-secondary text-cyan">${d.confidence}%</span></td>
            <td><span class="badge ${sevClass}">${d.severity}</span></td>
            <td class="small text-secondary">${d.action}</td>
          `;
          defectTableBody.appendChild(row);
        });
      } else {
        const row = document.createElement('tr');
        row.innerHTML = `
          <td colspan="5" class="text-center text-success py-3">
            <i class="fa-solid fa-circle-check me-2"></i> No structural faults or surface damage detected within confidence threshold.
          </td>
        `;
        defectTableBody.appendChild(row);
      }
      defectTableWrapper.style.display = 'block';

      if (window.showToast) {
        const title = results.mode === 'CUSTOM_YOLO_BEST_PT' ? "Custom Defect Analysis Complete" : "Demo Inspection Complete";
        window.showToast(title, `Detected ${results.total_defects} defect(s) in ${results.inference_time_ms}ms.`);
      }
    } catch (err) {
      console.error("Analysis request failed:", err);
      if (window.showToast) window.showToast("Analysis Error", "Failed to communicate with server.", true);
    } finally {
      loadingOverlay.classList.add('d-none');
      analyzeBtn.disabled = false;
    }
  });

  // Toggle Annotated vs Original
  btnShowAnnotated?.addEventListener('click', () => {
    if (annotatedImageUrl) {
      inspectionImage.src = annotatedImageUrl;
      btnShowAnnotated.classList.add('active');
      btnShowOriginal.classList.remove('active');
    }
  });

  btnShowOriginal?.addEventListener('click', () => {
    if (originalImageUrl) {
      inspectionImage.src = originalImageUrl;
      btnShowOriginal.classList.add('active');
      btnShowAnnotated.classList.remove('active');
    }
  });

  // Demo Sample Images Generator (Generates synthetic test aircraft pictures on the fly)
  document.querySelectorAll('.demo-sample-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const type = btn.getAttribute('data-sample');
      const canvas = document.createElement('canvas');
      canvas.width = 900;
      canvas.height = 600;
      const ctx = canvas.getContext('2d');

      // Create realistic aerospace metallic surface background
      const grad = ctx.createLinearGradient(0, 0, 900, 600);
      grad.addColorStop(0, '#334155');
      grad.addColorStop(0.5, '#475569');
      grad.addColorStop(1, '#1e293b');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, 900, 600);

      // Draw panel lines and rivets
      ctx.strokeStyle = '#64748b';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(100, 150);
      ctx.lineTo(850, 150);
      ctx.moveTo(250, 50);
      ctx.lineTo(250, 550);
      ctx.moveTo(600, 50);
      ctx.lineTo(600, 550);
      ctx.stroke();

      // Draw rivet rows
      ctx.fillStyle = '#94a3b8';
      for (let x = 120; x <= 820; x += 35) {
        ctx.beginPath();
        ctx.arc(x, 140, 3, 0, Math.PI * 2);
        ctx.fill();
        ctx.beginPath();
        ctx.arc(x, 160, 3, 0, Math.PI * 2);
        ctx.fill();
      }

      // Title tag on simulated sample
      ctx.fillStyle = '#06b6d4';
      ctx.font = 'bold 20px Inter, sans-serif';
      const labelText = type === 'wing' ? 'AIRCRAFT WING SKIN & RIVET ROW TEST SPECIMEN' : 'ENGINE NACELLE / COWL TEST SPECIMEN';
      ctx.fillText(labelText, 40, 60);

      canvas.toBlob((blob) => {
        const file = new File([blob], `aircraft_${type}_sample.jpg`, { type: 'image/jpeg' });
        handleFileSelected(file);
      }, 'image/jpeg', 0.95);
    });
  });

  // Upload Custom best.pt Modal Form
  document.getElementById('submitWeightsBtn')?.addEventListener('click', async () => {
    const weightsInput = document.getElementById('weightsFileInput');
    if (!weightsInput.files || !weightsInput.files[0]) {
      if (window.showToast) window.showToast("Weights File", "Please select a .pt file first.", true);
      return;
    }

    const file = weightsInput.files[0];
    const formData = new FormData();
    formData.append('weights', file);

    const submitBtn = document.getElementById('submitWeightsBtn');
    submitBtn.disabled = true;
    submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> Uploading...';

    try {
      const res = await fetch('/api/yolo/upload_weights', {
        method: 'POST',
        body: formData
      });
      const data = await res.json();
      if (window.showToast) window.showToast("Model Upload", data.message, !data.success);
      checkYoloStatus();

      // Close modal
      const modal = bootstrap.Modal.getInstance(document.getElementById('uploadWeightsModal'));
      modal?.hide();
    } catch (err) {
      if (window.showToast) window.showToast("Upload Error", "Failed to upload model weights", true);
    } finally {
      submitBtn.disabled = false;
      submitBtn.innerHTML = '<i class="fa-solid fa-upload me-1"></i> Upload & Activate';
    }
  });

  // Initial check
  checkYoloStatus();
});
