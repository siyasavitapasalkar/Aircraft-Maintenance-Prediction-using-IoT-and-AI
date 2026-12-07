"""
AIRcraft Maintenance Prediction using IoT and AI
Flask Web Application Backend
Connects ESP32 Serial Telemetry, Machine Learning Condition Prediction, and YOLO Defect Inspection.
"""

import os
import io
import csv
import time
from datetime import datetime
from flask import Flask, render_template, request, jsonify, send_file, url_for
from werkzeug.utils import secure_filename

from serial_reader import TelemetryManager
from yolo_detector import AircraftYOLODetector
from condition_predictor import AircraftConditionPredictor

app = Flask(__name__)
app.config['SECRET_KEY'] = 'aircraft-maint-ai-secret-2026'
app.config['UPLOAD_FOLDER'] = os.path.join(app.static_folder or 'static', 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024  # 32MB max upload size
ALLOWED_IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'bmp', 'tiff'}

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs("models", exist_ok=True)

# Initialize Core Services
telemetry_manager = TelemetryManager(buffer_size=500)
yolo_detector = AircraftYOLODetector(model_dir="models", model_filename="best.pt")
condition_predictor = AircraftConditionPredictor(model_dir="models")

def allowed_file(filename, allowed_extensions):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in allowed_extensions

# ============================================================================
# Page Routes
# ============================================================================
@app.route('/')
def dashboard():
    """Main Real-Time Aircraft Telemetry & Condition Monitoring Dashboard"""
    state = telemetry_manager.get_latest_state()
    yolo_status = yolo_detector.get_status()
    return render_template('dashboard.html', state=state, yolo_status=yolo_status, active_page='dashboard')

@app.route('/visual_inspection')
def visual_inspection():
    """Dedicated YOLO Aircraft Surface Defect & Damage Inspection Page"""
    yolo_status = yolo_detector.get_status()
    return render_template('yolo_inspection.html', yolo_status=yolo_status, active_page='inspection')

@app.route('/logs')
def logs():
    """Historical Maintenance Telemetry and Prediction Log Archive"""
    return render_template('logs.html', active_page='logs')

@app.route('/hardware')
def hardware():
    """ESP32 + MPU6050 + Thermistor Circuit & Setup Documentation"""
    return render_template('hardware_setup.html', active_page='hardware')

# ============================================================================
# Telemetry & Serial REST APIs
# ============================================================================
@app.route('/api/telemetry/live', methods=['GET'])
def get_live_telemetry():
    """Returns the latest telemetry packet with AI maintenance condition"""
    state = telemetry_manager.get_latest_state()
    return jsonify(state)

@app.route('/api/telemetry/history', methods=['GET'])
def get_telemetry_history():
    """Returns recent telemetry buffer for Chart.js streaming"""
    limit = request.args.get('limit', default=50, type=int)
    history = telemetry_manager.get_history(limit=limit)
    return jsonify({"count": len(history), "records": history})

@app.route('/api/serial/ports', methods=['GET'])
def get_serial_ports():
    """Lists all available USB/COM ports on the system"""
    ports = TelemetryManager.list_available_ports()
    current_state = telemetry_manager.get_latest_state()
    return jsonify({
        "available_ports": ports,
        "current_port": current_state["port"],
        "connected": current_state["connected"],
        "is_simulation": current_state["is_simulation"]
    })

@app.route('/api/serial/connect', methods=['POST'])
def connect_serial():
    """Connect to a selected serial port"""
    data = request.get_json() or {}
    port = data.get('port')
    baud = int(data.get('baud', 115200))

    if not port:
        return jsonify({"success": False, "message": "No COM port specified"}), 400

    success, message = telemetry_manager.connect_serial(port, baud=baud)
    return jsonify({"success": success, "message": message})

@app.route('/api/serial/disconnect', methods=['POST'])
def disconnect_serial():
    """Disconnects active serial port and falls back to simulation"""
    success, message = telemetry_manager.disconnect_serial()
    return jsonify({"success": success, "message": message})

@app.route('/api/serial/simulate', methods=['POST'])
def set_simulation():
    """Sets the simulation scenario for testing without hardware"""
    data = request.get_json() or {}
    scenario = data.get('scenario', 'NORMAL')
    enable = data.get('enable', True)

    if enable:
        telemetry_manager.start_simulation()
    success, message = telemetry_manager.set_simulation_scenario(scenario)
    return jsonify({"success": success, "message": message, "scenario": scenario})

@app.route('/api/serial/command', methods=['POST'])
def send_serial_cmd():
    """Sends calibration or ping command to ESP32"""
    data = request.get_json() or {}
    cmd = data.get('command', 'CALIBRATE')
    success, message = telemetry_manager.send_command(cmd)
    return jsonify({"success": success, "message": message})

@app.route('/api/predict_custom', methods=['POST'])
def predict_custom():
    """Allows running the condition predictor on custom values for testing"""
    data = request.get_json() or {}
    result = condition_predictor.predict(data)
    return jsonify({"success": True, "prediction": result})

# ============================================================================
# YOLO Visual Inspection APIs
# ============================================================================
@app.route('/api/yolo/status', methods=['GET'])
def get_yolo_status():
    """Returns custom YOLO weights loading status"""
    status = yolo_detector.get_status()
    return jsonify(status)

@app.route('/api/inspect_aircraft', methods=['POST'])
def inspect_aircraft():
    """
    Receives uploaded aircraft photo, runs YOLO defect detection
    (using models/best.pt if present, or demo mode), and returns annotated image
    """
    if 'image' not in request.files:
        return jsonify({"success": False, "error": "No image file provided in request."}), 400

    file = request.files['image']
    if file.filename == '':
        return jsonify({"success": False, "error": "No file selected."}), 400

    if not allowed_file(file.filename, ALLOWED_IMAGE_EXTENSIONS):
        return jsonify({"success": False, "error": "Invalid file type. Allowed: jpg, jpeg, png, webp, bmp"}), 400

    conf_thresh = float(request.form.get('confidence', 0.25))

    timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    orig_ext = file.filename.rsplit('.', 1)[1].lower()
    safe_base = secure_filename(file.filename.rsplit('.', 1)[0])
    
    input_filename = f"upload_{timestamp_str}_{safe_base}.{orig_ext}"
    output_filename = f"annotated_{timestamp_str}_{safe_base}.{orig_ext}"

    input_path = os.path.join(app.config['UPLOAD_FOLDER'], input_filename)
    output_path = os.path.join(app.config['UPLOAD_FOLDER'], output_filename)

    file.save(input_path)

    try:
        detection_result = yolo_detector.detect(input_path, output_path, conf_thresh=conf_thresh)

        annotated_url = url_for('static', filename=f"uploads/{output_filename}")
        original_url = url_for('static', filename=f"uploads/{input_filename}")

        return jsonify({
            "success": True,
            "original_image_url": original_url,
            "annotated_image_url": annotated_url,
            "results": detection_result
        })
    except Exception as e:
        return jsonify({"success": False, "error": f"Error running defect detection: {str(e)}"}), 500

@app.route('/api/yolo/upload_weights', methods=['POST'])
def upload_yolo_weights():
    """Allows uploading custom best.pt directly from web interface"""
    if 'weights' not in request.files:
        return jsonify({"success": False, "error": "No weights file attached."}), 400

    file = request.files['weights']
    if not (file.filename.endswith('.pt') or file.filename == 'best.pt'):
        return jsonify({"success": False, "error": "Invalid weights file. Must be a PyTorch .pt file (best.pt)."}), 400

    target_path = os.path.join("models", "best.pt")
    file.save(target_path)

    # Force detector reload
    reloaded = yolo_detector.reload_model()
    return jsonify({
        "success": reloaded,
        "message": "Custom YOLO weights 'best.pt' successfully uploaded and activated!" if reloaded else "Weights uploaded, but failed to load. Ensure valid Ultralytics format.",
        "status": yolo_detector.get_status()
    })

# ============================================================================
# CSV Log Export API
# ============================================================================
@app.route('/api/logs/download_csv', methods=['GET'])
def download_csv():
    """Exports buffered maintenance telemetry records as CSV"""
    history = telemetry_manager.get_history(limit=500)

    si = io.StringIO()
    writer = csv.writer(si)
    writer.writerow([
        "Timestamp", "Condition", "Severity", "Confidence(%)", "Fuel_Status",
        "Dynamic_Vibration(g)", "Total_Accel(g)", "Temp(C)",
        "Accel_X(g)", "Accel_Y(g)", "Accel_Z(g)",
        "Gyro_X(dps)", "Gyro_Y(dps)", "Gyro_Z(dps)",
        "Recommended_Action"
    ])

    for entry in history:
        t = entry.get("telemetry", {})
        p = entry.get("prediction", {})
        writer.writerow([
            entry.get("timestamp", ""),
            p.get("condition_name", "Unknown"),
            p.get("severity", "LOW"),
            p.get("confidence", 0.0),
            t.get("fuel_status", "NORMAL"),
            t.get("vib", 0.0),
            t.get("tot_g", 1.0),
            t.get("temp", 25.0),
            t.get("ax", 0.0),
            t.get("ay", 0.0),
            t.get("az", 1.0),
            t.get("gx", 0.0),
            t.get("gy", 0.0),
            t.get("gz", 0.0),
            p.get("action", "")
        ])

    output = io.BytesIO()
    output.write(si.getvalue().encode('utf-8'))
    output.seek(0)

    filename = f"aircraft_maintenance_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return send_file(output, mimetype="text/csv", as_attachment=True, download_name=filename)

# ============================================================================
# Main Entry Point
# ============================================================================
if __name__ == '__main__':
    print("=" * 65)
    print("  AIRcraft Maintenance Prediction System (IoT + AI)")
    print("  Flask Server starting at http://127.0.0.1:5000")
    print("=" * 65)
    app.run(host='0.0.0.0', port=5000, debug=False)

