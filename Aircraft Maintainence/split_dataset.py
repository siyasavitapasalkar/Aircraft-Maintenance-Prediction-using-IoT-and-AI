"""
YOLO Dataset Splitter (80% Train / 20% Val)
Splits 20 frames per video into:
 - Train: First 16 frames (80%) -> train/images & train/labels
 - Val  : Remaining 4 frames (20%) -> val/images & val/labels
"""

import os
import shutil

def split_yolo_dataset(
    images_dir="images",
    labels_dir="labels",
    train_dir="train",
    val_dir="val",
    num_videos=5,
    frames_per_video=20,
    train_frames_per_video=16
):
    # Setup directories
    train_img_dir = os.path.join(train_dir, "images")
    train_lbl_dir = os.path.join(train_dir, "labels")
    val_img_dir = os.path.join(val_dir, "images")
    val_lbl_dir = os.path.join(val_dir, "labels")

    for d in [train_img_dir, train_lbl_dir, val_img_dir, val_lbl_dir]:
        os.makedirs(d, exist_ok=True)

    print("=" * 65)
    print("  SPLITTING AIRCRAFT YOLO DATASET (TRAIN / VAL)")
    print("=" * 65)
    print(f" Source Images : {images_dir}")
    print(f" Source Labels : {labels_dir}")
    print(f" Train Output  : {train_dir} (16 frames/video = 80%)")
    print(f" Val Output    : {val_dir}   (4 frames/video = 20%)")
    print("-" * 65)

    train_count = 0
    val_count = 0

    for v in range(1, num_videos + 1):
        v_train = 0
        v_val = 0
        for f in range(1, frames_per_video + 1):
            img_name = f"video_{v}_frame_{f:02d}.jpg"
            lbl_name = f"video_{v}_frame_{f:02d}.txt"

            src_img = os.path.join(images_dir, img_name)
            src_lbl = os.path.join(labels_dir, lbl_name)

            if not os.path.exists(src_img):
                print(f"  [WARN] Missing image: {src_img}")
                continue

            if f <= train_frames_per_video:
                # 1st 16 frames -> Train
                dst_img = os.path.join(train_img_dir, img_name)
                dst_lbl = os.path.join(train_lbl_dir, lbl_name)
                shutil.copy2(src_img, dst_img)
                if os.path.exists(src_lbl):
                    shutil.copy2(src_lbl, dst_lbl)
                v_train += 1
                train_count += 1
            else:
                # Remaining 4 frames -> Val
                dst_img = os.path.join(val_img_dir, img_name)
                dst_lbl = os.path.join(val_lbl_dir, lbl_name)
                shutil.copy2(src_img, dst_img)
                if os.path.exists(src_lbl):
                    shutil.copy2(src_lbl, dst_lbl)
                v_val += 1
                val_count += 1

        print(f" Video {v}: {v_train} train frames (01-16), {v_val} val frames (17-20)")

    print("-" * 65)
    print(f" Final Counts:")
    print(f"   - Train Images : {len(os.listdir(train_img_dir))}")
    print(f"   - Train Labels : {len(os.listdir(train_lbl_dir))}")
    print(f"   - Val Images   : {len(os.listdir(val_img_dir))}")
    print(f"   - Val Labels   : {len(os.listdir(val_lbl_dir))}")
    print("=" * 65)

    # Generate dataset.yaml for YOLO training
    workspace_dir = os.path.abspath(".")
    clean_path = workspace_dir.replace("\\", "/")
    yaml_content = f"""# Aircraft Defect YOLOv8 Dataset Configuration
path: {clean_path}
train: train/images
val: val/images

# Number of classes
nc: 5

# Class names
names:
  0: Crack
  1: Dent
  2: Corrosion
  3: Missing_Rivet
  4: Scratch_Delamination
"""
    yaml_path = os.path.join(workspace_dir, "dataset.yaml")
    with open(yaml_path, "w") as f:
        f.write(yaml_content)

    print(f" Created YOLO configuration file: {yaml_path}")
    print(" Ready for Ultralytics YOLO training!")

if __name__ == "__main__":
    split_yolo_dataset()
