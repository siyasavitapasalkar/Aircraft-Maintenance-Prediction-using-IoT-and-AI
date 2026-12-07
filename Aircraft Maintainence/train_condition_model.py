"""
Aircraft Condition Prediction Model Trainer
Trains an AI Classifier using realistic aeronautical vibration & thermal data.
Models 5 aircraft health states according to ISO 10816 vibration severity and aeronautical thermal thresholds.
"""

import os
import json
import pickle
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import classification_report, confusion_matrix, accuracy_score

# Condition classes
CONDITION_CLASSES = [
    {
        "id": 0,
        "name": "Normal Flight / Optimal",
        "severity": "LOW",
        "color": "#10b981", # Green
        "description": "Aircraft systems operating within normal ISO vibrational and thermal baselines.",
        "action": "Routine pre-flight / post-flight check. Cleared for flight."
    },
    {
        "id": 1,
        "name": "Aerodynamic Surface Flutter",
        "severity": "MODERATE",
        "color": "#f59e0b", # Yellow-Orange
        "description": "Harmonic oscillation in control surfaces / wing tips or trim tab flutter.",
        "action": "Inspect aileron/elevator hinges, trim tab linkages, and damper assemblies."
    },
    {
        "id": 2,
        "name": "Engine Bearing / Gearbox Wear",
        "severity": "ELEVATED",
        "color": "#f97316", # Orange
        "description": "Elevated dynamic acceleration caused by bearing race spalling or rotor imbalance.",
        "action": "Schedule borescope inspection of turbine/engine mount and analyze oil sample."
    },
    {
        "id": 3,
        "name": "Thermal Stress / Overheating",
        "severity": "HIGH",
        "color": "#ef4444", # Red
        "description": "Thermistor reading indicates abnormal thermal accumulation in nacelle/avionics.",
        "action": "Inspect cooling air ducts, heat exchangers, and thermal insulation immediately."
    },
    {
        "id": 4,
        "name": "Critical Structural / Mechanical Hazard",
        "severity": "CRITICAL",
        "color": "#b91c1c", # Dark Red
        "description": "Severe multi-variable excursion: excessive resonance combined with elevated heat.",
        "action": "IMMEDIATE AOG (Aircraft On Ground). Suspend flight operations for full NDT overhaul."
    }
]

def generate_synthetic_telemetry(num_samples_per_class=1000, random_seed=42):
    """
    Generates physically consistent telemetry data for 5 aircraft maintenance states.
    Features: ax, ay, az, gx, gy, gz, vib_dynamic, tot_g, temp, gyro_magnitude
    """
    np.random.seed(random_seed)
    records = []

    for c in CONDITION_CLASSES:
        cls_id = c["id"]
        for _ in range(num_samples_per_class):
            if cls_id == 0:
                # Normal Cruise: static 1g on Z, minimal lateral g, low vibration, steady gyro, normal temp (22-45°C)
                ax = np.random.normal(0.0, 0.04)
                ay = np.random.normal(0.0, 0.04)
                az = np.random.normal(1.0, 0.05)
                gx = np.random.normal(0.0, 1.2)
                gy = np.random.normal(0.0, 1.2)
                gz = np.random.normal(0.0, 0.8)
                temp = np.random.uniform(22.0, 48.0) + np.random.normal(0, 1.0)

            elif cls_id == 1:
                # Aero Flutter: elevated gyro rates (oscillations), moderate lateral vibration, normal temp
                phase = np.random.uniform(0, 2 * np.pi)
                osc_mag = np.random.uniform(15.0, 40.0)
                gx = osc_mag * np.sin(phase) + np.random.normal(0, 2.0)
                gy = (osc_mag * 0.7) * np.cos(phase) + np.random.normal(0, 2.0)
                gz = np.random.normal(0.0, 5.0)

                ax = np.random.normal(0.0, 0.18)
                ay = np.random.normal(0.0, 0.20)
                az = np.random.normal(1.0, 0.15)
                temp = np.random.uniform(24.0, 52.0)

            elif cls_id == 2:
                # Bearing/Engine Wear: high dynamic vibration (0.45 - 1.25g), moderate gyro, elevated temp (55-78°C)
                high_freq_vib = np.random.uniform(0.50, 1.20)
                ax = np.random.normal(0.0, high_freq_vib * 0.5)
                ay = np.random.normal(0.0, high_freq_vib * 0.5)
                az = 1.0 + np.random.normal(0.0, high_freq_vib * 0.7)

                gx = np.random.normal(0.0, 6.0)
                gy = np.random.normal(0.0, 6.0)
                gz = np.random.normal(0.0, 4.0)
                temp = np.random.uniform(58.0, 80.0)

            elif cls_id == 3:
                # Thermal Overheat: temperature >= 85°C up to 115°C, normal to moderate vibration
                ax = np.random.normal(0.0, 0.08)
                ay = np.random.normal(0.0, 0.08)
                az = np.random.normal(1.0, 0.10)
                gx = np.random.normal(0.0, 2.5)
                gy = np.random.normal(0.0, 2.5)
                gz = np.random.normal(0.0, 2.0)
                temp = np.random.uniform(85.0, 115.0)

            elif cls_id == 4:
                # Critical Fault: Severe vibration (>1.3g) combined with excessive heat (>85°C) or gyro spikes
                ax = np.random.normal(0.0, 0.75)
                ay = np.random.normal(0.0, 0.75)
                az = np.random.normal(1.0, 0.95)
                gx = np.random.normal(0.0, 28.0)
                gy = np.random.normal(0.0, 28.0)
                gz = np.random.normal(0.0, 20.0)
                temp = np.random.uniform(88.0, 125.0)

            # Derived feature computations
            tot_g = np.sqrt(ax**2 + ay**2 + az**2)
            vib_dynamic = abs(tot_g - 1.0)
            gyro_magnitude = np.sqrt(gx**2 + gy**2 + gz**2)

            records.append({
                "ax": round(float(ax), 4),
                "ay": round(float(ay), 4),
                "az": round(float(az), 4),
                "gx": round(float(gx), 3),
                "gy": round(float(gy), 3),
                "gz": round(float(gz), 3),
                "vib_dynamic": round(float(vib_dynamic), 4),
                "tot_g": round(float(tot_g), 4),
                "temp": round(float(temp), 2),
                "gyro_magnitude": round(float(gyro_magnitude), 3),
                "label": cls_id
            })

    df = pd.DataFrame(records)
    return df

def train_and_export():
    print("Generating aeronautical IoT dataset...")
    df = generate_synthetic_telemetry(num_samples_per_class=1200)
    print(f"Total dataset size: {len(df)} samples across 5 conditions.")

    feature_cols = ['ax', 'ay', 'az', 'gx', 'gy', 'gz', 'vib_dynamic', 'tot_g', 'temp', 'gyro_magnitude']
    X = df[feature_cols].values
    y = df['label'].values

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)

    print("Fitting StandardScaler...")
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    print("Training Random Forest Classifier for Aircraft Maintenance Condition...")
    clf = RandomForestClassifier(
        n_estimators=120,
        max_depth=16,
        min_samples_split=4,
        random_state=42,
        class_weight="balanced",
        n_jobs=-1
    )
    clf.fit(X_train_scaled, y_train)

    y_pred = clf.predict(X_test_scaled)
    acc = accuracy_score(y_test, y_pred)
    print(f"\nModel Test Accuracy: {acc * 100:.2f}%")
    print("\nClassification Report:")
    target_names = [c["name"] for c in CONDITION_CLASSES]
    print(classification_report(y_test, y_pred, target_names=target_names))

    # Feature Importance
    importances = clf.feature_importances_
    print("Feature Importances:")
    for col, imp in sorted(zip(feature_cols, importances), key=lambda x: x[1], reverse=True):
        print(f"  - {col:15s}: {imp * 100:.2f}%")

    # Save models
    os.makedirs("models", exist_ok=True)
    model_path = os.path.join("models", "aircraft_condition_model.pkl")
    scaler_path = os.path.join("models", "scaler.pkl")
    meta_path = os.path.join("models", "model_metadata.json")

    with open(model_path, "wb") as f:
        pickle.dump(clf, f)
    with open(scaler_path, "wb") as f:
        pickle.dump(scaler, f)

    metadata = {
        "feature_cols": feature_cols,
        "classes": CONDITION_CLASSES,
        "accuracy": float(acc),
        "algorithm": "RandomForestClassifier",
        "n_estimators": 120
    }
    with open(meta_path, "w") as f:
        json.dump(metadata, f, indent=2)

    # Save a CSV sample of dataset for inspection
    df.to_csv(os.path.join("models", "aircraft_telemetry_training_sample.csv"), index=False)
    print(f"\nSuccessfully saved model to: {model_path}")
    print(f"Successfully saved scaler to: {scaler_path}")
    print(f"Successfully saved metadata to: {meta_path}")

if __name__ == "__main__":
    train_and_export()

