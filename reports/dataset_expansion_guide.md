# Dataset Cleanup & Expanded Crop Model Guide

## 1. Current Dataset Audit (`backend/dataset/`)

After running `python clean_dataset.py --apply` and `python analyze_dataset.py`:

- **Total images**: `7,555` (down from `7,561` after removing `6` exact intra-class duplicates in `Tomato___healthy`)
- **Corrupt images**: `0`
- **Intra-class duplicate files remaining**: `0`
- **Cross-class SHA-256 collisions**: `1,901` identical files shared between `Potato___Late_blight` and `Tomato___Late_blight`

### Current Class Distribution

| Class Folder | Image Count | Notes |
| --- | ---: | --- |
| `Potato___Early_blight` | 1,000 | Included in clean split |
| `Potato___healthy` | 152 | Smallest class (12.559:1 imbalance vs largest) |
| `Potato___Late_blight` | 1,909 | 1,901 files collide by SHA-256 with `Tomato___Late_blight` |
| `Tomato___Early_blight` | 1,000 | Included in clean split |
| `Tomato___healthy` | 1,585 | Cleaned of 6 intra-class duplicates |
| `Tomato___Late_blight` | 1,909 | 1,901 files collide by SHA-256 with `Potato___Late_blight` |

Because of the `1,901` cross-class collisions, `train_and_evaluate.py` excludes `Potato___Late_blight` and `Tomato___Late_blight` from the leak-free 4-class evaluation in `reports/model_evaluation.json` (`563` test samples, `0.973` 4-class test accuracy — **not** 6-class accuracy).

---

## 2. Why Chilli, Brinjal, Okra, Spinach, Coriander, and Rose Cannot Be Trained Yet

Only the 6 Potato and Tomato folders exist in `backend/dataset/`. No labeled leaf images for Chilli, Brinjal, Okra, Spinach, Coriander, or Rose are bundled in the repository. Until those labeled images are collected and placed into `backend/dataset/`, offline CNN inference remains scoped to Potato and Tomato, while other crops use the online Gemini Vision second-opinion path when configured.

---

## 3. Step-by-Step Pipeline to Expand & Retrain Safely

1. **Resolve the `1,901` Late Blight cross-class collisions**
   - Inspect `reports/dataset_cleanup_report.json` (`cross_class_collisions_sample`).
   - Verify whether those `1,901` images belong to Potato or Tomato (or remove the mislabeled copies from the wrong folder) so `clean_dataset.py` reports `cross_class_collision_groups: 0`.
2. **Import new terrace crop folders or `.zip` archives safely** using `backend/import_dataset.py` (minimum ~150–300 clear leaf photos per class recommended), for example:
   - `Chilli___healthy`, `Chilli___leaf_curl`, `Chilli___anthracnose`
   - `Brinjal___healthy`, `Brinjal___leaf_spot`
   - `Okra___healthy`, `Okra___yellow_vein_mosaic`
   - `Spinach___healthy`, `Spinach___leaf_spot`
   - `Coriander___healthy`, `Coriander___powdery_mildew`
   - `Rose___healthy`, `Rose___black_spot`

   ```powershell
   .\.venv\Scripts\python.exe import_dataset.py --source "C:\path\to\crop_leaves_folder_or_zip"
   ```
   `import_dataset.py` automatically verifies image integrity, checks minimum `64×64` resolution, skips exact SHA-256 duplicates, and blocks cross-class hash collisions.

3. **Audit before training** (PowerShell inside `backend/`):
   ```powershell
   .\.venv\Scripts\python.exe clean_dataset.py --apply
   .\.venv\Scripts\python.exe analyze_dataset.py
   ```
   Confirm `corrupt_files: []`, `intra_class_duplicate_files: 0`, and `cross_class_collision_groups: 0`.
4. **Train, evaluate on a leak-free split, and promote when all classes pass**:
   ```powershell
   .\.venv\Scripts\python.exe train_and_evaluate.py --epochs 8 --export-tflite --promote
   ```
   `--promote` updates `plant_disease_model.keras`, `plant_disease_model.tflite`, and `class_names.json` **only** if `excluded_classes_from_clean_split` is empty, `test_samples >= 50`, and test accuracy is `>= 0.70`. Matching English & Tamil disease guidance for `leaf curl`, `anthracnose`, `leaf spot`, `yellow vein mosaic`, `powdery mildew`, and `black spot` is already built into `backend/main.py` (`disease_guidance`).
