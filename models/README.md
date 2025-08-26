# Model Files

This directory contains the trained models for customer segmentation.

## Files:
- `scaler.pkl`: StandardScaler for feature normalization
- `pca.pkl`: PCA transformer for dimension reduction
- `clustering.pkl`: K-Means clustering model
- `classifier.pkl`: XGBoost classifier for segment assignment
- `metadata.json`: Model metadata and configuration

## Training:
To train real models, run:
```bash
python -m modeling.train --features data/features/features.parquet
```
