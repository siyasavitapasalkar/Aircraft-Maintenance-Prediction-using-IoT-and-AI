"""
Serial Reader & Telemetry Manager
Handles USB/UART Serial communication with ESP32, parses JSON telemetry,
buffers historical data, and provides simulated data for testing without hardware.
"""

import time
import json
import random
import threading
from collections import deque
import serial
import serial.tools.list_ports

from condition_predictor import AircraftConditionPredictor

class TelemetryManager:
    def __init__(self, buffer_size=300):
        self.buffer_size = buffer_size
        self.history = deque(maxlen=buffer_size)
        self.current_telemetry = {
            "ax": 0.0, "ay": 0.0, "az": 1.0,
            "gx": 0.0, "gy": 0.0, "gz": 0.0,
            "vib": 0.01, "tot_g": 1.00, "temp": 28.0,
            "raw_adc": 2048, "v_mv": 1650, "r_ntc": 10000, "mode": 1,
            "fuel_tank_failure": 0, "fuel_status": "NORMAL",
            "timestamp": time.strftime("%H:%M:%S"),
            "status": "AWAITING_DATA"
        }
        self.current_prediction = None
        self.lock = threading.Lock()

        # Serial configuration
        self.serial_port = None
        self.port_name = None
        self.baud_rate = 115200
        self.is_connected = False
        self.serial_thread = None
        self.stop_serial_event = threading.Event()

        # Simulation mode configuration
        self.is_simulation_mode = True # Default to simulated data so dashboard is immediately alive!
        self.simulation_scenario = "NORMAL"
        self.sim_thread = None
        self.stop_sim_event = threading.Event()

        # AI Condition Predictor
        self.predictor = AircraftConditionPredictor()

        # Initialize baseline prediction immediately
        self.current_prediction = self.predictor.predict(self.current_telemetry)
        self.history.append({
            "telemetry": self.current_telemetry,
            "prediction": self.current_prediction,
            "timestamp": self.current_telemetry["timestamp"],
            "epoch": time.time()
        })

        # Start initial simulation worker
        self.start_simulation()

    # -------------------------------------------------------------------------
    # COM Port Management
    # -------------------------------------------------------------------------
    @staticmethod
    def list_available_ports():
        """Returns list of connected COM ports and descriptions"""
        ports = serial.tools.list_ports.comports()
        port_list = []
        for p in ports:
            port_list.append({
                "port": p.device,
                "description": p.description,
                "hwid": p.hwid
            })
        return port_list

    def connect_serial(self, port: str, baud: int = 115200):
        """Connects to ESP32 on specified COM port"""
        with self.lock:
            if self.is_connected:
                self.disconnect_serial_internal()

            # Pause simulation if connecting to real hardware
            self.stop_simulation()

            try:
                self.serial_port = serial.Serial(port, baudrate=baud, timeout=1.0)
                self.port_name = port
                self.baud_rate = baud
                self.is_connected = True
                self.is_simulation_mode = False

                self.stop_serial_event.clear()
                self.serial_thread = threading.Thread(target=self._serial_worker, daemon=True)
                self.serial_thread.start()
                return True, f"Successfully connected to ESP32 on {port} @ {baud} bps"
            except Exception as e:
                self.is_connected = False
                self.serial_port = None
                # Resume simulation so dashboard does not freeze
                self.start_simulation()
                return False, f"Connection to {port} failed: {str(e)}"

    def disconnect_serial(self):
        """User disconnects serial port"""
        with self.lock:
            self.disconnect_serial_internal()
            self.start_simulation()
            return True, "Serial port disconnected. Reverted to simulation mode."

    def disconnect_serial_internal(self):
        self.stop_serial_event.set()
        if self.serial_port and self.serial_port.is_open:
            try:
                self.serial_port.close()
            except Exception:
                pass
        self.serial_port = None
        self.is_connected = False

    def send_command(self, cmd: str):
        """Sends command to ESP32 (e.g. CALIBRATE or PING)"""
        with self.lock:
            if self.is_connected and self.serial_port and self.serial_port.is_open:
                try:
                    self.serial_port.write((cmd.strip() + "\n").encode('utf-8'))
                    return True, f"Command '{cmd}' sent to ESP32"
                except Exception as e:
                    return False, f"Failed to send command: {e}"
            return False, "Serial port is not connected."

    # -------------------------------------------------------------------------
    # Serial Worker Thread
    # -------------------------------------------------------------------------
    def _serial_worker(self):
        """Daemon thread reading lines from ESP32 with robust JSON auto-repair"""
        buffer = ""
        while not self.stop_serial_event.is_set():
            if not self.serial_port or not self.serial_port.is_open:
                break

            try:
                line = self.serial_port.readline().decode('utf-8', errors='ignore').strip()
                if not line:
                    continue

                # Robust JSON parser: search for matching braces
                start_idx = line.find("{")
                end_idx = line.rfind("}")

                parsed = False
                if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                    try:
                        json_str = line[start_idx:end_idx + 1]
                        data = json.loads(json_str)
                        self._process_incoming_packet(data)
                        parsed = True
                    except json.JSONDecodeError:
                        pass
                elif not line.startswith("{") and line.endswith("}") and ('"ax"' in line or '"temp"' in line):
                    # Auto-repair split lines with missing opening brace
                    try:
                        data = json.loads("{" + line)
                        self._process_incoming_packet(data)
                        parsed = True
                    except Exception:
                        pass

                if not parsed and ("MPU6050" in line or "status" in line or "Calibrat" in line or "Thermistor" in line):
                    print(f"[ESP32 System Msg]: {line}")

            except json.JSONDecodeError:
                continue
            except serial.SerialException as se:
                print(f"Serial read error: {se}")
                break
            except Exception as e:
                print(f"Unexpected reader error: {e}")
                time.sleep(0.05)

        self.is_connected = False

    # -------------------------------------------------------------------------
    # Simulation Engine (Allows testing without physical ESP32)
    # -------------------------------------------------------------------------
    def start_simulation(self):
        """Starts virtual telemetry simulation generator"""
        if self.sim_thread and self.sim_thread.is_alive():
            return
        self.is_simulation_mode = True
        self.stop_sim_event.clear()
        self.sim_thread = threading.Thread(target=self._simulation_worker, daemon=True)
        self.sim_thread.start()

    def stop_simulation(self):
        self.stop_sim_event.set()

    def set_simulation_scenario(self, scenario: str):
        """Changes the simulated flight/fault scenario"""
        allowed = ["NORMAL", "FLUTTER", "BEARING", "OVERHEAT", "CRITICAL", "FUEL_FAILURE"]
        scenario = scenario.upper()
        if scenario in allowed:
            self.simulation_scenario = scenario
            return True, f"Simulation scenario set to {scenario}"
        return False, f"Invalid scenario. Allowed: {allowed}"

    def _simulation_worker(self):
        """Generates realistic telemetry stream at ~5 Hz (200ms)"""
        t = 0.0
        while not self.stop_sim_event.is_set():
            if not self.is_simulation_mode:
                break

            now_str = time.strftime("%H:%M:%S")
            t += 0.2

            fuel_failure = 0
            fuel_status = "NORMAL"

            if self.simulation_scenario == "NORMAL":
                ax = random.gauss(0.0, 0.03)
                ay = random.gauss(0.0, 0.03)
                az = 1.0 + random.gauss(0.0, 0.04)
                gx = random.gauss(0.0, 0.8)
                gy = random.gauss(0.0, 0.8)
                gz = random.gauss(0.0, 0.5)
                temp = 28.0 + 2.0 * random.random()

            elif self.simulation_scenario == "FLUTTER":
                # Control surface harmonic flutter
                flutter_freq = 3.5
                gx = 24.0 * random.uniform(0.8, 1.2) * (0.8 * float(time.time() % 2 - 1))
                gy = 18.0 * random.uniform(0.7, 1.1) * (0.8 * float(time.time() % 3 - 1.5))
                gz = random.gauss(0.0, 4.0)
                ax = random.gauss(0.0, 0.18)
                ay = random.gauss(0.0, 0.22)
                az = 1.0 + random.gauss(0.0, 0.15)
                temp = 32.5 + random.uniform(0, 3)

            elif self.simulation_scenario == "BEARING":
                # Engine / rotor vibration
                vib_intensity = random.uniform(0.65, 1.10)
                ax = random.gauss(0.0, vib_intensity * 0.5)
                ay = random.gauss(0.0, vib_intensity * 0.5)
                az = 1.0 + random.gauss(0.0, vib_intensity * 0.6)
                gx = random.gauss(0.0, 6.0)
                gy = random.gauss(0.0, 6.0)
                gz = random.gauss(0.0, 3.5)
                temp = 68.0 + random.uniform(0, 6)

            elif self.simulation_scenario == "OVERHEAT":
                ax = random.gauss(0.0, 0.06)
                ay = random.gauss(0.0, 0.06)
                az = 1.0 + random.gauss(0.0, 0.07)
                gx = random.gauss(0.0, 1.5)
                gy = random.gauss(0.0, 1.5)
                gz = random.gauss(0.0, 1.0)
                temp = 92.0 + random.uniform(0, 8)

            elif self.simulation_scenario == "CRITICAL":
                ax = random.gauss(0.0, 0.8)
                ay = random.gauss(0.0, 0.8)
                az = 1.0 + random.gauss(0.0, 1.1)
                gx = random.gauss(0.0, 26.0)
                gy = random.gauss(0.0, 26.0)
                gz = random.gauss(0.0, 18.0)
                temp = 96.0 + random.uniform(0, 10)

            elif self.simulation_scenario == "FUEL_FAILURE":
                # GPIO32 switch triggered: Fuel tank leak / pressure loss
                ax = random.gauss(0.0, 0.08)
                ay = random.gauss(0.0, 0.08)
                az = 1.0 + random.gauss(0.0, 0.09)
                gx = random.gauss(0.0, 1.5)
                gy = random.gauss(0.0, 1.5)
                gz = random.gauss(0.0, 1.0)
                temp = 31.0 + random.uniform(0, 3)
                fuel_failure = 1
                fuel_status = "FAILURE"

            tot_g = (ax**2 + ay**2 + az**2)**0.5
            vib = abs(tot_g - 1.0)

            packet = {
                "ax": round(ax, 3),
                "ay": round(ay, 3),
                "az": round(az, 3),
                "gx": round(gx, 2),
                "gy": round(gy, 2),
                "gz": round(gz, 2),
                "vib": round(vib, 3),
                "tot_g": round(tot_g, 3),
                "temp": round(temp, 1),
                "fuel_tank_failure": fuel_failure,
                "fuel_status": fuel_status,
                "status": f"SIMULATED ({self.simulation_scenario})"
            }

            self._process_incoming_packet(packet)
            time.sleep(0.2) # 5 Hz

    # -------------------------------------------------------------------------
    # Packet Processing & AI Prediction Attachment
    # -------------------------------------------------------------------------
    def _process_incoming_packet(self, data: dict):
        """Processes telemetry dictionary and appends timestamp & AI prediction"""
        timestamp = time.strftime("%H:%M:%S")
        data["timestamp"] = timestamp

        # Ensure fuel switch status is properly formatted
        raw_fuel = data.get("fuel_tank_failure", 0)
        fuel_status_str = str(data.get("fuel_status", "NORMAL")).upper()
        if raw_fuel in [1, "1", True] or fuel_status_str == "FAILURE":
            data["fuel_tank_failure"] = 1
            data["fuel_status"] = "FAILURE"
        else:
            data["fuel_tank_failure"] = 0
            data["fuel_status"] = "NORMAL"

        # Auto-correct inverted negative temperatures from old/uncalibrated firmware
        try:
            raw_temp = float(data.get("temp", 25.0))
            if raw_temp < -5.0:
                import math
                k = raw_temp + 273.15
                inv_t = (1.0 / k) - (1.0 / 298.15)
                r_old = 10000.0 * math.exp(3950.0 * inv_t)
                ratio = r_old / 10000.0  # equals (4095/ADC - 1)
                r_true = 81723.0 / ratio # NTC-to-GND calibrated with ~82K series pull-up
                steinhart = math.log(r_true / 10000.0) / 3950.0 + (1.0 / 298.15)
                data["temp"] = round(1.0 / steinhart - 273.15, 1)
        except Exception:
            pass

        # Run AI Condition Predictor
        prediction = self.predictor.predict(data)

        record = {
            "telemetry": data,
            "prediction": prediction,
            "timestamp": timestamp,
            "epoch": time.time()
        }

        with self.lock:
            self.current_telemetry = data
            self.current_prediction = prediction
            self.history.append(record)

    # -------------------------------------------------------------------------
    # Getters
    # -------------------------------------------------------------------------
    def get_latest_state(self):
        """Returns the current state snapshot"""
        with self.lock:
            return {
                "connected": self.is_connected,
                "port": self.port_name,
                "baud": self.baud_rate,
                "is_simulation": self.is_simulation_mode,
                "simulation_scenario": self.simulation_scenario,
                "telemetry": self.current_telemetry,
                "prediction": self.current_prediction
            }

    def get_history(self, limit=50):
        """Returns the last N history records"""
        with self.lock:
            records = list(self.history)
            return records[-limit:] if limit < len(records) else records
