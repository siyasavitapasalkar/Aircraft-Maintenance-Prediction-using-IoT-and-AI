# AIRcraft Maintenance Prediction using IoT and AI (AE532)

An end-to-end aerospace predictive maintenance system combining IoT telemetry from aircraft-mounted sensors (**ESP32 + MPU-6050 + NTC Thermistor**), an **AI Condition Classifier** (Scikit-Learn Random Forest based on ISO 10816 vibration standards), and a **Computer Vision Aircraft Defect Inspector** powered by **Ultralytics YOLO 8.3.65**.

---

## 🛩️ System Architecture

```text
  ┌─────────────────────────────────────────────────────────────┐
  │                 AIRCRAFT SENSOR TELEMETRY                   │
  │                                                             │
  │  [MPU-6050 6-DOF IMU]          [10K NTC Thermistor]         │
  │  (Acc: X,Y,Z | Gyro: X,Y,Z)    (Skin / Bay Temp)            │
  │           │ I2C (21, 22)                  │ ADC (GPIO 34)   │
  │           └──────────────┬────────────────┘                 │
  │                          ▼                                  │
  │                  [ESP32 NodeMCU]                            │
  │                          │                                  │
  │                          │ 115200 Baud Serial UART (USB)    │
  │                          ▼                                  │
  │               JSON Stream Line-by-Line                      │
  └──────────────────────────┬──────────────────────────────────┘
                             │
                             ▼
  ┌─────────────────────────────────────────────────────────────┐
  │             PYTHON FLASK WEB APPLICATION & AI               │
  │                                                             │
  │  ┌───────────────────────┐     ┌─────────────────────────┐  │
  │  │  Serial Worker Thread │     │  Virtual Flight Sim     │  │
  │  │  (Auto-port scan & rx)│     │  (5 Fault Scenarios)    │  │
  │  └───────────┬───────────┘     └────────────┬────────────┘  │
  │              └──────────────┬───────────────┘               │
  │                             ▼                               │
  │       [AI Condition Predictor (Random Forest 99.9%)]        │
  │       Features: ax, ay, az, gx, gy, gz, vib, tot_g, temp    │
  │                             │                               │
  │  ┌──────────────────────────┴────────────────────────────┐  │
  │  ▼                                                       ▼  │
  │  Web Dashboard (Chart.js)         YOLO Defect Inspector  │  │
  │  - 3-Axis Accel & Gyro            - Ultralytics 8.3.65   │  │
  │  - ISO Vibration Severity         - models/best.pt       │  │
  │  - Nacelle Temperature            - Standby / Demo Mode  │  │
  │  - Real-time Maintenance Alert    - Crack, Dent, Rivet   │  │
  └─────────────────────────────────────────────────────────────┘
```

---

## 📁 Directory Structure

```text
AE532_AirCraftMaintainence/
│
├── esp32_firmware/
│   ├── esp32_firmware.ino            # Complete ESP32 Arduino C++ firmware
│   └── README.md                     # Wiring pinouts and calibration instructions
│
├── models/
│   ├── aircraft_condition_model.pkl  # Trained Random Forest classifier
│   ├── scaler.pkl                    # StandardScaler model
│   ├── model_metadata.json           # Classes, accuracy (99.92%), feature list
│   ├── README_BEST_PT.txt            # Guide for placing custom best.pt weights
│   └── aircraft_telemetry_training_sample.csv # Synthetic training dataset
│
├── static/
│   ├── css/
│   │   └── style.css                 # Aerospace dark glassmorphism theme
│   ├── js/
│   │   ├── dashboard.js              # Real-time Chart.js telemetry charts & polling
│   │   └── yolo_inspection.js        # Drag & drop upload, defect bounding boxes
│   └── uploads/                      # Uploaded and annotated defect images
│
├── templates/
│   ├── base.html                     # Navigation layout, COM modal, toasts
│   ├── dashboard.html                # Real-time IoT sensor telemetry & AI condition
│   ├── yolo_inspection.html          # Visual aircraft defect detection (YOLO)
│   ├── logs.html                     # Telemetry history records & CSV export
│   └── hardware_setup.html           # Circuit schematics and pinout reference
│
├── app.py                            # Flask server, serial reader, REST APIs
├── serial_reader.py                  # PySerial manager + virtual flight simulator
├── condition_predictor.py            # Real-time Random Forest inference module
├── yolo_detector.py                  # Ultralytics YOLO inference & demo fallback
├── train_condition_model.py          # Model trainer & dataset generator
├── test_app.py                       # Automated test suite (8 integration tests)
├── requirements.txt                  # Python dependencies
└── README.md                         # Comprehensive documentation
```

---

## 🔌 Hardware Connections & Wiring Guide

### 1. MPU-6050 (6-DOF IMU) to ESP32
| MPU-6050 Pin | ESP32 Pin | Function |
|:---|:---|:---|
| **VCC** | **3.3V** (or 5V if module has onboard 3.3V regulator) | Power supply |
| **GND** | **GND** | Ground |
| **SCL** | **GPIO 22** | I2C Clock |
| **SDA** | **GPIO 21** | I2C Data |
| **AD0** | **GND** | Sets I2C Address to `0x68` |

### 2. 10K NTC Thermistor (Temperature) to ESP32
Connect in a voltage divider circuit with a 10KΩ fixed resistor:
```text
       3.3V Power Rail
             │
             ▼
      [ 10K NTC Thermistor ]
             │
             ├───► ESP32 GPIO 34 (Analog In / ADC1_CH6)
             │
      [ 10K Fixed Resistor ]
             │
             ▼
            GND
```
> **Why GPIO 34?** GPIO 34 is on **ADC1** (an input-only analog pin). ADC1 never suffers from conflicts with the Wi-Fi/Bluetooth subsystem, ensuring clean analog measurements.

---

## ⚡ Flashing ESP32 Firmware

1. Install the **Arduino IDE**.
2. Go to **File -> Preferences**, and add the ESP32 board URL:
   ```text
   https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json
   ```
3. Open `esp32_firmware/esp32_firmware.ino`.
4. Select board: **ESP32 Dev Module** and choose your COM port.
5. Set upload speed to `921600` or `115200`.
6. Click **Upload**.
7. Open Serial Monitor at **115200 baud** to verify JSON telemetry output:
   ```json
   {"ax":0.018,"ay":-0.024,"az":0.998,"gx":0.12,"gy":-0.25,"gz":0.04,"vib":0.015,"tot_g":1.001,"temp":28.4,"status":"OK"}
   ```

---

## 🧠 AI Condition Prediction Model

The system trains a **Random Forest Classifier** (`models/aircraft_condition_model.pkl`) using aeronautical vibration severity standards (**ISO 10816**) and temperature thresholds:

| Condition Class | Dynamic Vibration ($|a - 1g|$) | Gyro Oscillation | Temperature | Maintenance Action |
|:---|:---|:---|:---|:---|
| **0. Normal Flight / Optimal** | $< 0.15g$ | $< 5^\circ/s$ | $20 - 50^\circ\text{C}$ | Routine pre-flight check. Cleared for flight. |
| **1. Aerodynamic Surface Flutter** | $0.15 - 0.45g$ | $12 - 40^\circ/s$ | $20 - 55^\circ\text{C}$ | Inspect aileron/elevator hinges, trim tab linkages. |
| **2. Engine Bearing / Gearbox Wear** | $0.45 - 1.20g$ | $5 - 15^\circ/s$ | $58 - 80^\circ\text{C}$ | Schedule borescope inspection; check lube system. |
| **3. Thermal Stress / Overheating** | Normal | Normal | $> 82^\circ\text{C}$ | Inspect cooling ducts, heat shields, oil cooler. |
| **4. Critical Multi-Fault Hazard** | $> 1.25g$ | $> 25^\circ/s$ | $> 85^\circ\text{C}$ | **IMMEDIATE AOG**. Suspend flight for NDT overhaul. |

To retrain the model at any time:
```bash
python train_condition_model.py
```

---

## 🎯 YOLO Visual Defect Inspection (Ultralytics 8.3.65)

A dedicated page is provided at `/visual_inspection` for uploading aircraft surface photos (wings, fuselage, engine cowls, flaps, rivets):

1. **How `best.pt` works**:
   - The application checks for `models/best.pt`.
   - **If `best.pt` is not present**: The page runs in **Demonstration / Standby Mode**. It displays a standby banner and demonstrates bounding boxes, defect classes, and severity calculations on uploaded aircraft images.
   - **When you are ready to test your custom weights**: Simply drop your trained file into `models/best.pt` (or click **"Upload Custom best.pt"** directly on the web page). The system automatically detects and switches to live Ultralytics YOLO inference without restarting the server!

2. **Common Aircraft Defect Classes**:
   - `Crack` (Wing skin / trailing edge micro-fractures)
   - `Dent` (Hail or ground equipment impact on nacelle/fuselage)
   - `Corrosion` (Skin oxidation near fastener rows)
   - `Missing / Loose Rivet` (Fastener failure)
   - `Delamination` (Composite material separation)

---

## 🚀 Running the Flask Application

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Launch the Application
```bash
python app.py
```

The web dashboard will be available at:
👉 **`http://127.0.0.1:5000`**

### 3. Built-in Virtual Simulation Mode (Testing without Hardware)
If your ESP32 is not currently connected to USB:
- The dashboard **automatically runs in Virtual Simulation Mode** so all gauges, real-time Chart.js graphs, and AI classification cards are immediately live!
- Use the **"Sim Scenario"** dropdown at the top right to test different failure states:
  - `Normal Flight`
  - `Aerodynamic Flutter`
  - `Bearing / Rotor Wear`
  - `Thermal Stress / Overheat`
  - `Critical Multi-Fault Hazard`
- To connect real ESP32 hardware, click the **COM indicator** in the navbar, select your port, and click **Connect**.

---

## 🧪 Automated System Testing

Run the included integration test suite:
```bash
python test_app.py
```
Validates:
- All 4 web page routes (200 OK)
- Live telemetry streaming endpoint
- 5 failure simulation states
- Serial COM ports scanner
- Custom sensor AI prediction engine (100% accuracy)
- YOLO detector & demo mode fallback
- CSV maintenance log generation and download

---

## 📡 REST API Reference

| Endpoint | Method | Description |
|:---|:---|:---|
| `/api/telemetry/live` | `GET` | Current telemetry packet + AI condition prediction |
| `/api/telemetry/history` | `GET` | Recent telemetry buffer for Chart.js streaming |
| `/api/serial/ports` | `GET` | List connected COM ports & current status |
| `/api/serial/connect` | `POST` | Connect to COM port (`{"port": "COM3", "baud": 115200}`) |
| `/api/serial/disconnect` | `POST` | Disconnect serial and revert to virtual simulation |
| `/api/serial/simulate` | `POST` | Set simulation scenario (`NORMAL`, `FLUTTER`, `BEARING`, etc.) |
| `/api/serial/command` | `POST` | Send command to ESP32 (`CALIBRATE` or `PING`) |
| `/api/predict_custom` | `POST` | Run AI condition prediction on custom sensor inputs |
| `/api/inspect_aircraft` | `POST` | Upload aircraft image for YOLO defect inspection |
| `/api/yolo/status` | `GET` | Check if `models/best.pt` is active |
| `/api/yolo/upload_weights` | `POST` | Upload new `best.pt` weights directly from browser |
| `/api/logs/download_csv` | `GET` | Export maintenance audit history as CSV |

---

## 👨‍💻 Developed For
**Algorithmic Electronics** | Project AE532: *AIRcraft Maintenance Prediction using IoT and AI*

