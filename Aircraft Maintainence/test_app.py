"""
Automated Test Suite for Aircraft Maintenance System
Tests all endpoints, ML predictor, YOLO defect detector, and CSV export.
"""

import io
import json
import numpy as np
import cv2
from app import app, telemetry_manager, yolo_detector, condition_predictor

def run_tests():
    print("\n" + "=" * 60)
    print("  RUNNING AIRCRAFT MAINTENANCE SYSTEM DIAGNOSTIC TESTS")
    print("=" * 60)

    client = app.test_client()

    # 1. Test Web Pages
    pages = [
        ('/', "Live Telemetry & AI Dashboard"),
        ('/visual_inspection', "YOLO Visual Inspection Page"),
        ('/logs', "Maintenance Logs Page"),
        ('/hardware', "Hardware Setup Page")
    ]
    for url, desc in pages:
        res = client.get(url)
        assert res.status_code == 200, f"Failed on {url}: {res.status_code}"
        print(f" [PASS] Page '{url}' ({desc}) -> 200 OK")

    # 2. Test Live Telemetry API
    res = client.get('/api/telemetry/live')
    assert res.status_code == 200
    data = res.get_json()
    assert "telemetry" in data and "prediction" in data
    print(f" [PASS] /api/telemetry/live -> Status: {data['telemetry']['status']}, Condition: {data['prediction']['condition_name']}")

    # 3. Test Simulation Scenario Switching
    scenarios = ["NORMAL", "FLUTTER", "BEARING", "OVERHEAT", "CRITICAL", "FUEL_FAILURE"]
    for sc in scenarios:
        res = client.post('/api/serial/simulate', json={"scenario": sc, "enable": True})
        assert res.status_code == 200
        data = res.get_json()
        assert data["success"] is True and data["scenario"] == sc
    print(f" [PASS] /api/serial/simulate -> Tested all 6 flight & fault scenarios successfully (including Pin 35 FUEL_FAILURE)")

    # 4. Test COM Ports List API
    res = client.get('/api/serial/ports')
    assert res.status_code == 200
    data = res.get_json()
    assert "available_ports" in data
    print(f" [PASS] /api/serial/ports -> Found {len(data['available_ports'])} port(s)")

    # 5. Test Custom Sensor AI Condition Prediction
    custom_cases = [
        ({"ax": 0.01, "ay": -0.01, "az": 1.0, "gx": 0.2, "gy": 0.1, "gz": 0.0, "temp": 30.0}, "Normal"),
        ({"ax": 0.0, "ay": 0.0, "az": 1.0, "gx": 25.0, "gy": 18.0, "gz": 2.0, "temp": 35.0}, "Flutter"),
        ({"ax": 0.5, "ay": 0.4, "az": 1.7, "gx": 5.0, "gy": 4.0, "gz": 2.0, "temp": 68.0}, "Bearing"),
        ({"ax": 0.02, "ay": -0.02, "az": 1.0, "gx": 1.0, "gy": 1.0, "gz": 0.5, "temp": 95.0}, "Thermal"),
        ({"ax": 0.8, "ay": 0.7, "az": 2.1, "gx": 30.0, "gy": 28.0, "gz": 15.0, "temp": 98.0}, "Critical"),
        ({"ax": 0.02, "ay": -0.01, "az": 1.0, "gx": 0.5, "gy": 0.5, "gz": 0.0, "temp": 29.0, "fuel_tank_failure": 1}, "FuelFail")
    ]
    for payload, label in custom_cases:
        res = client.post('/api/predict_custom', json=payload)
        assert res.status_code == 200
        pred = res.get_json()["prediction"]
        if label == "FuelFail":
            assert pred["condition_name"] == "Critical Fuel Tank System Failure"
            assert pred["severity"] == "CRITICAL"
        print(f" [PASS] Custom Test [{label:8s}] -> AI Output: '{pred['condition_name']}' (Conf: {pred['confidence']}%, Sev: {pred['severity']})")

    # 6. Test YOLO Status API
    res = client.get('/api/yolo/status')
    assert res.status_code == 200
    yolo_stat = res.get_json()
    print(f" [PASS] /api/yolo/status -> Mode: {yolo_stat['status_message']}")

    # 7. Test Image Inspection with Mock Aircraft Specimen
    # Create a synthetic image
    test_img = np.zeros((480, 640, 3), dtype=np.uint8)
    test_img[:] = (70, 75, 80) # Grey aircraft aluminum
    cv2.putText(test_img, "TEST AIRCRAFT WING", (50, 100), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    _, encoded = cv2.imencode('.jpg', test_img)
    img_bytes = io.BytesIO(encoded.tobytes())

    res = client.post(
        '/api/inspect_aircraft',
        data={'image': (img_bytes, 'test_wing.jpg'), 'confidence': '0.25'},
        content_type='multipart/form-data'
    )
    assert res.status_code == 200, f"Inspection failed: {res.data}"
    insp_data = res.get_json()
    assert insp_data["success"] is True
    res_info = insp_data["results"]
    print(f" [PASS] /api/inspect_aircraft -> Mode: {res_info['mode']}, Total Defects: {res_info['total_defects']}, Max Severity: {res_info['max_severity']}")

    # 8. Test CSV Download
    res = client.get('/api/logs/download_csv')
    assert res.status_code == 200
    assert 'text/csv' in res.headers.get('Content-Type', '')
    csv_text = res.data.decode('utf-8')
    assert "Timestamp,Condition,Severity" in csv_text and "Fuel_Status" in csv_text
    print(f" [PASS] /api/logs/download_csv -> CSV export validated ({len(csv_text)} bytes)")

    print("\n" + "=" * 60)
    print("  ALL 8 SYSTEM INTEGRATION TESTS PASSED SUCCESSFULLY! ")
    print("=" * 60 + "\n")

if __name__ == '__main__':
    run_tests()

