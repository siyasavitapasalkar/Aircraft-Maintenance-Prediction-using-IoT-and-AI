"""
Condition Predictor Module
Loads the trained Random Forest model and predicts aircraft maintenance state
based on real-time MPU6050 and Thermistor sensor readings.
"""

import os
import json
import pickle
import numpy as np

# Fallback definitions
DEFAULT_CLASSES = [
    {
        "id": 0,
        "name": "Normal Flight / Optimal",
        "severity": "LOW",
        "color": "#10b981",
        "description": "Aircraft systems operating within normal ISO vibrational and thermal baselines.",
        "action": "Routine pre-flight / post-flight check. Cleared for flight."
    },
    {
        "id": 1,
        "name": "Aerodynamic Surface Flutter",
        "severity": "MODERATE",
        "color": "#f59e0b",
        "description": "Harmonic oscillation in control surfaces / wing tips or trim tab flutter.",
        "action": "Inspect aileron/elevator hinges, trim tab linkages, and damper assemblies."
    },
    {
        "id": 2,
        "name": "Engine Bearing / Gearbox Wear",
        "severity": "ELEVATED",
        "color": "#f97316",
        "description": "Elevated dynamic acceleration caused by bearing race spalling or rotor imbalance.",
        "action": "Schedule borescope inspection of turbine/engine mount and analyze oil sample."
    },
    {
        "id": 3,
        "name": "Thermal Stress / Overheating",
        "severity": "HIGH",
        "color": "#ef4444",
        "description": "Thermistor reading indicates abnormal thermal accumulation in nacelle/avionics.",
        "action": "Inspect cooling air ducts, heat exchangers, and thermal insulation immediately."
    },
    {
        "id": 4,
        "name": "Critical Structural / Mechanical Hazard",
        "severity": "CRITICAL",
        "color": "#b91c1c",
        "description": "Severe multi-variable excursion: excessive resonance combined with elevated heat.",
        "action": "IMMEDIATE AOG (Aircraft On Ground). Suspend flight operations for full NDT overhaul."
    }
]

FEATURE_COLS = ['ax', 'ay', 'az', 'gx', 'gy', 'gz', 'vib_dynamic', 'tot_g', 'temp', 'gyro_magnitude']

class AircraftConditionPredictor:
    def __init__(self, model_dir="models"):
        self.model_dir = model_dir
        self.model_path = os.path.join(model_dir, "aircraft_condition_model.pkl")
        self.scaler_path = os.path.join(model_dir, "scaler.pkl")
        self.meta_path = os.path.join(model_dir, "model_metadata.json")

        self.model = None
        self.scaler = None
        self.classes = DEFAULT_CLASSES
        self.is_loaded = False
        self.load_model()

    def load_model(self):
        try:
            if os.path.exists(self.model_path) and os.path.exists(self.scaler_path):
                with open(self.model_path, "rb") as f:
                    self.model = pickle.load(f)
                with open(self.scaler_path, "rb") as f:
                    self.scaler = pickle.load(f)

                if os.path.exists(self.meta_path):
                    with open(self.meta_path, "r") as f:
                        meta = json.load(f)
                        self.classes = meta.get("classes", DEFAULT_CLASSES)

                self.is_loaded = True
                print("Aircraft Condition AI Model successfully loaded.")
            else:
                print("Model files not found. Using aeronautical threshold fallback engine.")
                self.is_loaded = False
        except Exception as e:
            print(f"Error loading model: {e}. Falling back to rule-based engine.")
            self.is_loaded = False

    def predict(self, telemetry: dict) -> dict:
        """
        Takes raw telemetry dict containing:
        ax, ay, az, gx, gy, gz, temp, [vib], [tot_g]
        Returns detailed prediction payload.
        """
        ax = float(telemetry.get("ax", 0.0))
        ay = float(telemetry.get("ay", 0.0))
        az = float(telemetry.get("az", 1.0))
        gx = float(telemetry.get("gx", 0.0))
        gy = float(telemetry.get("gy", 0.0))
        gz = float(telemetry.get("gz", 0.0))
        temp = float(telemetry.get("temp", 25.0))

        # Calculate derived physics variables
        tot_g = float(telemetry.get("tot_g", np.sqrt(ax**2 + ay**2 + az**2)))
        vib_dynamic = float(telemetry.get("vib", abs(tot_g - 1.0)))
        gyro_magnitude = np.sqrt(gx**2 + gy**2 + gz**2)

        # Check for Hardware Fuel Tank Failure Switch (Pin 35 to GND)
        fuel_failed = bool(
            telemetry.get("fuel_tank_failure") in [1, "1", True] or
            str(telemetry.get("fuel_status", "")).upper() == "FAILURE"
        )

        if fuel_failed:
            return {
                "condition_id": 5,
                "condition_name": "Critical Fuel Tank System Failure",
                "severity": "CRITICAL",
                "color": "#dc2626",
                "description": "EMERGENCY: Fuel tank pressure loss / integrity sensor on Pin 35 activated! High probability of fuel starvation, wing tank puncture, or fuel leak hazard.",
                "action": "IMMEDIATE EMERGENCY SHUTDOWN & GROUNDING (AOG): Isolate fuel feed shutoff valves, depressurize auxiliary tanks, and inspect wing tank cell integrity.",
                "confidence": 99.9,
                "probabilities": {
                    "Normal Flight / Optimal": 0.0,
                    "Aerodynamic Surface Flutter": 0.0,
                    "Engine Bearing / Gearbox Wear": 0.0,
                    "Thermal Stress / Overheating": 0.0,
                    "Critical Structural / Mechanical Hazard": 0.1,
                    "Critical Fuel Tank System Failure": 99.9
                },
                "features": {
                    "ax": round(ax, 3),
                    "ay": round(ay, 3),
                    "az": round(az, 3),
                    "gx": round(gx, 2),
                    "gy": round(gy, 2),
                    "gz": round(gz, 2),
                    "vib_dynamic": round(vib_dynamic, 3),
                    "tot_g": round(tot_g, 3),
                    "temp": round(temp, 1),
                    "gyro_mag": round(gyro_magnitude, 2),
                    "fuel_tank_failure": 1,
                    "fuel_status": "FAILURE"
                },
                "fuel_tank_failure": True,
                "fuel_status": "FAILURE"
            }

        # Keep the trained model, but reject implausible fault labels when the
        # live sensor values do not meet the prototype's own fault thresholds.
        # This prevents a small orientation change from immediately becoming Flutter.
        if self.is_loaded and self.model is not None and self.scaler is not None:
            try:
                features = np.array([[ax, ay, az, gx, gy, gz, vib_dynamic, tot_g, temp, gyro_magnitude]], dtype=float)
                features_scaled = self.scaler.transform(features)
                predicted_id = int(self.model.predict(features_scaled)[0])

                raw_probs = self.model.predict_proba(features_scaled)[0].astype(float)
                raw_probs = np.clip(raw_probs, 0.0, None)
                total_prob = float(raw_probs.sum())
                if not np.isfinite(total_prob) or total_prob <= 0:
                    raise ValueError("Model returned invalid probabilities")
                raw_probs = raw_probs / total_prob

                # Match model probability columns to their actual class IDs.
                model_class_ids = list(getattr(self.model, "classes_", range(len(raw_probs))))
                prob_by_id = {
                    int(model_class_ids[i]): float(raw_probs[i])
                    for i in range(min(len(model_class_ids), len(raw_probs)))
                }

                # Conservative plausibility gates for the five prototype classes.
                fault_supported = {
                    1: (gyro_magnitude >= 15.0 or vib_dynamic >= 0.18),
                    2: (vib_dynamic >= 0.45),
                    3: (temp >= 82.0),
                    4: (vib_dynamic > 1.2 or (vib_dynamic > 0.8 and temp > 80.0)),
                }

                if predicted_id != 0 and not fault_supported.get(predicted_id, False):
                    # Use the existing rule-based baseline for small/ordinary movement.
                    class_id, confidence, probs = self._rule_based_fallback(
                        vib_dynamic, gyro_magnitude, temp
                    )
                else:
                    class_id = predicted_id
                    confidence = prob_by_id.get(class_id, max(prob_by_id.values()))
                    probs = [
                        prob_by_id.get(int(c.get("id", i)), 0.0)
                        for i, c in enumerate(self.classes)
                    ]
                    prob_sum = sum(probs)
                    if prob_sum > 0:
                        probs = [v / prob_sum for v in probs]
                    else:
                        raise ValueError("Model probabilities do not match metadata classes")
            except Exception as e:
                print(f"Inference error: {e}. Using threshold fallback.")
                class_id, confidence, probs = self._rule_based_fallback(vib_dynamic, gyro_magnitude, temp)
        else:
            class_id, confidence, probs = self._rule_based_fallback(vib_dynamic, gyro_magnitude, temp)

        # Guard against malformed values before sending percentages to the dashboard.
        probs = np.asarray(probs, dtype=float)
        probs = np.clip(np.nan_to_num(probs, nan=0.0, posinf=0.0, neginf=0.0), 0.0, None)
        prob_sum = float(probs.sum())
        if prob_sum <= 0:
            probs = np.array([1.0, 0.0, 0.0, 0.0, 0.0], dtype=float)
        else:
            probs = probs / prob_sum
        confidence = float(np.clip(np.nan_to_num(confidence, nan=0.0, posinf=0.0, neginf=0.0), 0.0, 1.0))

        class_info = next((c for c in self.classes if c["id"] == class_id), self.classes[0])

        return {
            "condition_id": class_id,
            "condition_name": class_info["name"],
            "severity": class_info["severity"],
            "color": class_info["color"],
            "description": class_info["description"],
            "action": class_info["action"],
            "confidence": round(confidence * 100, 1),
            "probabilities": {
                c["name"]: round(probs[i] * 100, 1) if i < len(probs) else 0.0
                for i, c in enumerate(self.classes)
            },
            "features": {
                "ax": round(ax, 3),
                "ay": round(ay, 3),
                "az": round(az, 3),
                "gx": round(gx, 2),
                "gy": round(gy, 2),
                "gz": round(gz, 2),
                "vib_dynamic": round(vib_dynamic, 3),
                "tot_g": round(tot_g, 3),
                "temp": round(temp, 1),
                "gyro_mag": round(gyro_magnitude, 2),
                "fuel_tank_failure": 0,
                "fuel_status": "NORMAL"
            },
            "fuel_tank_failure": False,
            "fuel_status": "NORMAL"
        }

    def _rule_based_fallback(self, vib_dynamic, gyro_mag, temp):
        """Standard aeronautical physics limits based on ISO 10816 standards"""
        if vib_dynamic > 1.2 or (vib_dynamic > 0.8 and temp > 80.0):
            return 4, 0.95, [0.01, 0.02, 0.03, 0.04, 0.90] # Critical
        elif temp >= 82.0:
            return 3, 0.92, [0.02, 0.03, 0.03, 0.90, 0.02] # Overheat
        elif vib_dynamic >= 0.45:
            return 2, 0.88, [0.03, 0.05, 0.85, 0.04, 0.03] # Bearing wear
        elif gyro_mag >= 15.0 or vib_dynamic >= 0.18:
            return 1, 0.85, [0.05, 0.82, 0.05, 0.04, 0.04] # Flutter
        else:
            return 0, 0.96, [0.94, 0.02, 0.02, 0.01, 0.01] # Normal

