"""
YOLOv8 Aircraft Defect Model Trainer
Trains Ultralytics YOLOv8 using dataset.yaml (train/val split)
and automatically places the resulting 'best.pt' into 'models/best.pt'
"""

import os
import shutil

def train_model(epochs=50, imgsz=640, batch=16, model_size="yolov8n.pt"):
    try:
        from ultralytics import YOLO
    except ImportError:
        print("Please ensure ultralytics is installed: pip install ultralytics==8.3.65")
        return

    print("=" * 65)
    print("  TRAINING AIRCRAFT DEFECT DETECTION MODEL (ULTRALYTICS YOLO)")
    print("=" * 65)
    print(f" Configuration : dataset.yaml")
    print(f" Base Weights  : {model_size}")
    print(f" Target Epochs : {epochs}")
    print(f" Image Size    : {imgsz}")
    print(f" Batch Size    : {batch}")
    print("-" * 65)

    # Initialize model
    model = YOLO(model_size)

    # Train
    results = model.train(
        data="dataset.yaml",
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        name="aircraft_defect_model",
        save=True
    )

    # Check for best.pt and copy to models/best.pt
    save_dir = getattr(results, "save_dir", None) or os.path.join("runs", "detect", "aircraft_defect_model")
    src_best = os.path.join(save_dir, "weights", "best.pt")
    dst_best = os.path.join("models", "best.pt")

    if os.path.exists(src_best):
        os.makedirs("models", exist_ok=True)
        shutil.copy2(src_best, dst_best)
        print("\n" + "=" * 65)
        print(f" [SUCCESS] Training complete!")
        print(f" Model weights automatically saved to: {os.path.abspath(dst_best)}")
        print(" The Flask Dashboard visual inspection page will now use your custom weights!")
        print("=" * 65)
    else:
        print(f"\n[INFO] Training finished. Check weights in: {save_dir}")

if __name__ == "__main__":
    train_model()
