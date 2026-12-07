"""
Video Frame Extractor for YOLO Dataset Training
Extracts 20 evenly-spaced frames from each video in the 'Videos' directory
and saves them to the 'images' folder.
"""

import os
import cv2
import numpy as np

def extract_frames(video_dir="Videos", output_dir="images", frames_per_video=20):
    # Ensure output directory exists
    os.makedirs(output_dir, exist_ok=True)

    # Allowed video extensions
    valid_exts = ('.mp4', '.avi', '.mov', '.mkv', '.webm', '.flv')
    
    # List and sort video files
    video_files = [
        f for f in os.listdir(video_dir)
        if f.lower().endswith(valid_exts) and os.path.isfile(os.path.join(video_dir, f))
    ]
    video_files.sort()

    print("=" * 65)
    print(f"  AIRCRAFT DEFECT VIDEO FRAME EXTRACTOR (FOR YOLO TRAINING)")
    print("=" * 65)
    print(f" Source Directory  : {video_dir}")
    print(f" Output Directory  : {output_dir}")
    print(f" Target Frames/Vid : {frames_per_video}")
    print(f" Videos Found ({len(video_files)}): {video_files}")
    print("-" * 65)

    total_extracted_all = 0

    for v_idx, v_name in enumerate(video_files, 1):
        v_path = os.path.join(video_dir, v_name)
        base_name = os.path.splitext(v_name)[0]

        cap = cv2.VideoCapture(v_path)
        if not cap.isOpened():
            print(f" [ERROR] Could not open video file: {v_path}")
            continue

        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        duration_sec = total_frames / fps if fps > 0 else 0

        print(f"\nProcessing Video [{v_idx}/{len(video_files)}]: {v_name}")
        print(f"  - Dimensions : {width}x{height}")
        print(f"  - FPS        : {fps:.2f}")
        print(f"  - Total Count: {total_frames} frames (~{duration_sec:.1f}s)")

        if total_frames <= 0:
            print(f"  [WARN] Video reported 0 frames. Attempting sequential read...")
            # Fallback for streams/improper headers: read until end
            frames = []
            while True:
                ret, frame = cap.read()
                if not ret:
                    break
                frames.append(frame)
            total_frames = len(frames)
            indices = np.linspace(0, total_frames - 1, min(frames_per_video, total_frames), dtype=int)
            extracted_count = 0
            for out_idx, f_idx in enumerate(indices, 1):
                out_filename = f"video_{base_name}_frame_{out_idx:02d}.jpg"
                out_path = os.path.join(output_dir, out_filename)
                cv2.imwrite(out_path, frames[f_idx], [cv2.IMWRITE_JPEG_QUALITY, 95])
                extracted_count += 1
            cap.release()
            print(f"  -> Extracted {extracted_count} frames.")
            total_extracted_all += extracted_count
            continue

        # Calculate evenly-spaced frame indices across the video
        # Avoid the very first/last frame if possible to skip blank black fades
        start_frame = int(total_frames * 0.02)
        end_frame = int(total_frames * 0.98)
        if end_frame <= start_frame:
            start_frame = 0
            end_frame = total_frames - 1

        target_indices = np.linspace(start_frame, end_frame, frames_per_video, dtype=int)
        extracted_count = 0

        for out_idx, target_idx in enumerate(target_indices, 1):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(target_idx))
            ret, frame = cap.read()
            if not ret:
                # Try reading sequentially if set fails
                continue

            out_filename = f"video_{base_name}_frame_{out_idx:02d}.jpg"
            out_path = os.path.join(output_dir, out_filename)

            # Save with high-quality JPEG compression
            cv2.imwrite(out_path, frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
            extracted_count += 1

        cap.release()
        print(f"  -> Successfully saved {extracted_count} frames to '{output_dir}/'")
        total_extracted_all += extracted_count

    print("\n" + "=" * 65)
    print(f" EXTRACTION COMPLETE!")
    print(f" Total Extracted Frames: {total_extracted_all} across {len(video_files)} videos.")
    print(f" Saved In: {os.path.abspath(output_dir)}")
    print("=" * 65)

if __name__ == "__main__":
    extract_frames()

