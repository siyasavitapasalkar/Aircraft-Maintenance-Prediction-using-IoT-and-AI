"""
YOLO Aircraft Visual Fault & Damage Detector
Supports custom Ultralytics YOLOv8 / YOLO11 weights (models/best.pt)
Includes automatic label correction layer to map training annotation order mismatches.
"""

import os
import cv2
import time
import numpy as np

# -----------------------------------------------------------------------------
# Defect & Component Classification Mapping
# -----------------------------------------------------------------------------
# Correction layer to resolve label order mismatch from data.yaml without retraining:
#  1. Rear_Part_Missing was labeled as Body_Crack (CID 0) -> Remapped to Rear_Part_Missing
#  2. Body_Crack was labeled as Rear_Part_Normal (CID 4) -> Remapped to Body_Crack
#  3. Front_Part_Normal was labeled as Rear_Part_Missing (CID 3) -> Remapped to Front_Part_Normal
#  4. Front_Part_Missing was accurate (CID 2) -> Keeps Front_Part_Missing
#  5. Rear_Part_Normal was labeled as Front_Part_Normal (CID 1) -> Remapped to Rear_Part_Normal

CLASS_ID_CORRECTION_MAP = {
    0: "Rear_Part_Missing",
    1: "Rear_Part_Normal",
    2: "Front_Part_Missing",
    3: "Front_Part_Normal",
    4: "Body_Crack"
}

LABEL_CORRECTION_MAP = {
    "Body_Crack": "Rear_Part_Missing",
    "Front_Part_Normal": "Rear_Part_Normal",
    "Front_Part_Missing": "Front_Part_Missing",
    "Rear_Part_Missing": "Front_Part_Normal",
    "Rear_Part_Normal": "Body_Crack",
    # Lowercase & normalized variants
    "body_crack": "Rear_Part_Missing",
    "front_part_normal": "Rear_Part_Normal",
    "front_part_missing": "Front_Part_Missing",
    "rear_part_missing": "Front_Part_Normal",
    "rear_part_normal": "Body_Crack"
}

# Color palette (BGR format for OpenCV)
CLASS_COLORS = {
    "body_crack": (0, 0, 230),           # Bright Red
    "front_part_missing": (0, 69, 255),   # Red-Orange
    "rear_part_missing": (180, 0, 220),   # Purple-Red
    "front_part_normal": (0, 200, 50),    # Emerald Green
    "rear_part_normal": (0, 200, 50),     # Emerald Green
    # Legacy fallbacks
    "crack": (0, 0, 230),
    "dent": (0, 165, 255),
    "corrosion": (0, 215, 255),
    "default": (0, 140, 255)
}

DEFECT_SEVERITY_MAP = {
    "body_crack": (
        "CRITICAL",
        "Structural fuselage/wing body crack detected. Immediate dye penetrant NDT inspection and structural stop-drilling/patching required."
    ),
    "front_part_missing": (
        "CRITICAL",
        "Forward aerodynamic assembly / nose cowl missing! Aircraft On Ground (AOG). Immediate suspension of flight operations."
    ),
    "rear_part_missing": (
        "CRITICAL",
        "Aft fairing / empennage / tail-cone assembly missing! Aircraft On Ground (AOG). Inspect structural mounting bulkheads."
    ),
    "front_part_normal": (
        "NORMAL",
        "Forward airframe assembly verified intact and in optimal operational condition."
    ),
    "rear_part_normal": (
        "NORMAL",
        "Aft airframe & empennage assembly verified intact and in optimal operational condition."
    ),
    # Legacy fallbacks
    "crack": ("HIGH", "Immediate structural NDT dye penetrant / eddy-current testing required."),
    "dent": ("MODERATE", "Measure depth and diameter against Aircraft Structural Repair Manual (SRM)."),
    "corrosion": ("ELEVATED", "Clean, treat surface with corrosion inhibitor, and prime/repaint.")
}

class AircraftYOLODetector:
    def __init__(self, model_dir="models", model_filename="best.pt"):
        self.model_dir = model_dir
        self.model_filename = model_filename
        self.model_path = os.path.join(model_dir, model_filename)
        self.model = None
        self.is_custom_model_loaded = False
        self.raw_model_class_names = {}
        self.model_class_names = {}
        self.last_checked_mtime = 0

        self.reload_model()

    def get_status(self) -> dict:
        """Returns status of YOLO weights"""
        exists = os.path.exists(self.model_path)
        file_size_mb = 0
        mtime = None

        if exists:
            stat = os.stat(self.model_path)
            file_size_mb = round(stat.st_size / (1024 * 1024), 2)
            mtime = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(stat.st_mtime))

        return {
            "model_path": self.model_path,
            "weights_found": exists,
            "is_custom_model_loaded": self.is_custom_model_loaded,
            "file_size_mb": file_size_mb,
            "last_modified": mtime,
            "class_names": self.model_class_names,
            "raw_class_names": self.raw_model_class_names,
            "remapping_active": True,
            "status_message": "Custom YOLO 'best.pt' Active & Loaded (Label Mapping Active)" if self.is_custom_model_loaded else "Demo / Standby Mode (best.pt not yet placed in models/)"
        }

    def reload_model(self):
        """Attempts to load or reload models/best.pt via ultralytics"""
        if os.path.exists(self.model_path):
            try:
                from ultralytics import YOLO
                print(f"Loading custom YOLO weights from: {self.model_path}")
                self.model = YOLO(self.model_path)
                self.raw_model_class_names = getattr(self.model, "names", {})

                # Apply remapping to build corrected class names dict
                self.model_class_names = {}
                for cid, raw_name in self.raw_model_class_names.items():
                    corrected_name = CLASS_ID_CORRECTION_MAP.get(
                        int(cid),
                        LABEL_CORRECTION_MAP.get(raw_name, raw_name)
                    )
                    self.model_class_names[int(cid)] = corrected_name

                self.is_custom_model_loaded = True
                self.last_checked_mtime = os.path.getmtime(self.model_path)
                print(f"Loaded custom YOLO model with corrected classes: {self.model_class_names}")
                return True
            except Exception as e:
                print(f"Failed to load custom YOLO weights: {e}")
                self.is_custom_model_loaded = False
                self.model = None
                return False
        else:
            self.is_custom_model_loaded = False
            self.model = None
            return False

    def detect(self, image_path: str, output_path: str, conf_thresh: float = 0.25) -> dict:
        """
        Runs defect detection on aircraft image.
        If models/best.pt exists, runs true inference with Ultralytics YOLO.
        Otherwise, runs realistic aerospace demonstration mode with annotated visualization.
        """
        # Check if user updated best.pt in the meantime
        if os.path.exists(self.model_path):
            current_mtime = os.path.getmtime(self.model_path)
            if not self.is_custom_model_loaded or current_mtime != self.last_checked_mtime:
                self.reload_model()

        img = cv2.imread(image_path)
        if img is None:
            raise ValueError(f"Could not read image from {image_path}")

        orig_h, orig_w = img.shape[:2]

        if self.is_custom_model_loaded and self.model is not None:
            return self._run_custom_inference(img, output_path, conf_thresh)
        else:
            return self._run_demo_inference(img, output_path)

    def _run_custom_inference(self, img, output_path: str, conf_thresh: float) -> dict:
        """Executes actual Ultralytics YOLO inference with user's best.pt and applies label correction"""
        start_time = time.time()
        results = self.model.predict(source=img, conf=conf_thresh, verbose=False)
        inference_time_ms = round((time.time() - start_time) * 1000, 1)

        annotated_img = img.copy()
        detections = []

        if len(results) > 0 and len(results[0].boxes) > 0:
            boxes = results[0].boxes
            for box in boxes:
                xyxy = box.xyxy[0].cpu().numpy().astype(int)
                conf = float(box.conf[0].cpu().numpy())
                cls_id = int(box.cls[0].cpu().numpy())

                # Apply remapping to resolve data.yaml label order mismatch
                raw_name = self.raw_model_class_names.get(cls_id, f"fault_class_{cls_id}")
                cls_name = CLASS_ID_CORRECTION_MAP.get(
                    cls_id,
                    LABEL_CORRECTION_MAP.get(raw_name, raw_name)
                )

                x1, y1, x2, y2 = xyxy
                clean_cls = cls_name.lower().replace(" ", "_")
                color = CLASS_COLORS.get(clean_cls, CLASS_COLORS["default"])

                severity, action = DEFECT_SEVERITY_MAP.get(
                    clean_cls,
                    ("MODERATE", "Inspect according to aircraft structural maintenance manual.")
                )

                # Draw bounding box
                cv2.rectangle(annotated_img, (x1, y1), (x2, y2), color, 2)

                # Draw label banner
                display_label = f"{cls_name.upper()} {conf*100:.1f}% [{severity}]"
                font_scale = max(0.42, min(0.65, annotated_img.shape[1] / 1200))
                (tw, th), baseline = cv2.getTextSize(display_label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 1)

                label_y1 = max(0, y1 - th - 8)
                label_y2 = y1
                cv2.rectangle(annotated_img, (x1, label_y1), (x1 + tw + 10, label_y2), color, -1)
                cv2.putText(annotated_img, display_label, (x1 + 5, label_y2 - 4),
                            cv2.FONT_HERSHEY_SIMPLEX, font_scale, (255, 255, 255), 1, cv2.LINE_AA)

                detections.append({
                    "id": len(detections) + 1,
                    "class_name": cls_name,
                    "raw_class_name": raw_name,
                    "confidence": round(conf * 100, 1),
                    "bbox": [int(x1), int(y1), int(x2), int(y2)],
                    "severity": severity,
                    "action": action
                })

        cv2.imwrite(output_path, annotated_img)

        # Separate actual defect faults from normal component checks
        fault_detections = [d for d in detections if d["severity"] not in ("NORMAL", "CLEAR")]

        if len(fault_detections) > 0:
            overall_status = "DEFECTS_DETECTED"
            severities = [d["severity"] for d in fault_detections]
            if "CRITICAL" in severities:
                max_severity = "CRITICAL"
            elif "HIGH" in severities:
                max_severity = "HIGH"
            elif "ELEVATED" in severities:
                max_severity = "ELEVATED"
            else:
                max_severity = "MODERATE"
        else:
            overall_status = "INSPECTION_NORMAL" if len(detections) > 0 else "NO_OBJECTS_DETECTED"
            max_severity = "NORMAL" if len(detections) > 0 else "CLEAR"

        return {
            "mode": "CUSTOM_YOLO_BEST_PT",
            "weights_file": self.model_filename,
            "status": overall_status,
            "max_severity": max_severity,
            "total_defects": len(detections),
            "total_faults": len(fault_detections),
            "detections": detections,
            "inference_time_ms": inference_time_ms,
            "image_dims": {"width": img.shape[1], "height": img.shape[0]}
        }

    def _run_demo_inference(self, img, output_path: str) -> dict:
        """
        Demonstration Mode: Provides realistic defect detection simulation
        when user has not yet dropped best.pt into the models/ folder.
        """
        h, w = img.shape[:2]
        annotated_img = img.copy()

        demo_defects = [
            {
                "class_name": "Body_Crack",
                "clean_cls": "body_crack",
                "rel_bbox": [0.22, 0.35, 0.44, 0.58],
                "confidence": 92.4,
                "severity": "CRITICAL",
                "action": "Structural fuselage/wing body crack detected. Immediate dye penetrant NDT inspection required."
            },
            {
                "class_name": "Front_Part_Missing",
                "clean_cls": "front_part_missing",
                "rel_bbox": [0.60, 0.25, 0.78, 0.45],
                "confidence": 88.7,
                "severity": "CRITICAL",
                "action": "Forward aerodynamic assembly missing! Ground aircraft immediately (AOG)."
            },
            {
                "class_name": "Rear_Part_Normal",
                "clean_cls": "rear_part_normal",
                "rel_bbox": [0.38, 0.68, 0.58, 0.86],
                "confidence": 84.1,
                "severity": "NORMAL",
                "action": "Aft airframe & empennage assembly verified intact and operational."
            }
        ]

        detections = []
        for i, item in enumerate(demo_defects):
            rx1, ry1, rx2, ry2 = item["rel_bbox"]
            x1, y1 = int(rx1 * w), int(ry1 * h)
            x2, y2 = int(rx2 * w), int(ry2 * h)

            color = CLASS_COLORS.get(item["clean_cls"], (0, 0, 255))
            severity = item["severity"]
            cls_name = item["class_name"]
            conf = item["confidence"]

            cv2.rectangle(annotated_img, (x1, y1), (x2, y2), color, 2)
            cl = int(min(w, h) * 0.04)
            cv2.line(annotated_img, (x1, y1), (x1 + cl, y1), color, 4)
            cv2.line(annotated_img, (x1, y1), (x1, y1 + cl), color, 4)
            cv2.line(annotated_img, (x2, y2), (x2 - cl, y2), color, 4)
            cv2.line(annotated_img, (x2, y2), (x2, y2 - cl), color, 4)

            label = f"[DEMO] {cls_name.upper()} {conf:.1f}% [{severity}]"
            font_scale = max(0.42, min(0.65, w / 1300))
            (tw, th), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 1)

            label_y1 = max(0, y1 - th - 8)
            label_y2 = y1
            cv2.rectangle(annotated_img, (x1, label_y1), (x1 + tw + 10, label_y2), color, -1)
            cv2.putText(annotated_img, label, (x1 + 5, label_y2 - 4),
                        cv2.FONT_HERSHEY_SIMPLEX, font_scale, (255, 255, 255), 1, cv2.LINE_AA)

            detections.append({
                "id": i + 1,
                "class_name": cls_name,
                "confidence": conf,
                "bbox": [x1, y1, x2, y2],
                "severity": severity,
                "action": item["action"]
            })

        banner_h = max(30, int(h * 0.05))
        cv2.rectangle(annotated_img, (0, 0), (w, banner_h), (30, 30, 30), -1)
        banner_text = "DEMO / STANDBY MODE: Add 'best.pt' to models/ folder to activate custom weights"
        cv2.putText(annotated_img, banner_text, (15, int(banner_h * 0.7)),
                    cv2.FONT_HERSHEY_SIMPLEX, max(0.4, min(0.6, w / 1400)), (0, 215, 255), 1, cv2.LINE_AA)

        cv2.imwrite(output_path, annotated_img)

        return {
            "mode": "DEMO_STANDBY_MODE",
            "weights_file": "best.pt (Pending user upload)",
            "status": "DEFECTS_DETECTED (DEMO)",
            "max_severity": "CRITICAL",
            "total_defects": len(detections),
            "total_faults": 2,
            "detections": detections,
            "inference_time_ms": 14.5,
            "image_dims": {"width": w, "height": h},
            "notice": "Trained weights 'best.pt' not found in models/ folder. Showing simulated inspection output."
        }
