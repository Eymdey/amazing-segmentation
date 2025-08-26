"""
Modèle de Segmentation Client Amazing
Clustering comportemental + Classifieur d'assignation
(Version finale avec rapports et graphiques améliorés)
"""
import numpy as np
import pandas as pd
import polars as pl
from typing import Dict, List, Tuple, Any
from dataclasses import dataclass, asdict
import joblib
import json
from pathlib import Path
import logging
from datetime import datetime

# ML Libraries
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
import xgboost as xgb


# Visualization
import matplotlib.pyplot as plt
import seaborn as sns
import umap

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

@dataclass
class ModelConfig:
    n_clusters_range: Tuple[int, int] = (4, 8)
    pca_n_components: int = 10
    test_size: float = 0.2
    random_state: int = 42
    model_version: str = "v1.4.0" # Version incrémentée
    sampling_size: int = 50000
    xgb_params: Dict[str, Any] = None

    def __post_init__(self):
        # Définit les paramètres par défaut ici pour garder la classe propre
        if self.xgb_params is None:
            self.xgb_params = {
                'objective': 'multi:softprob',
                'n_estimators': 200,
                'learning_rate': 0.05,
                'max_depth': 5,
                'subsample': 0.8,
                'colsample_bytree': 0.8,
                'eval_metric': 'mlogloss',
                'n_jobs': -1,
                'random_state': self.random_state
            }

class SegmentationModel:
    def __init__(self, config: ModelConfig = ModelConfig()):
        self.config = config
        self.scaler = None
        self.pca = None
        self.clustering_model = None
        self.classifier = None
        self.feature_names = None
        self.best_n_clusters = None
        self.segment_names = {
            0: "Consommateurs Standards", 1: " Visiteurs Occasionnels", 2: "Clients à Forte Valeur",
            3: "Acheteurs de Biens Chers", 4: "📱 Mobile First", 5: "🛒 Paniers Abandonnés",
            6: "⭐ VIP Engagés", 7: "🆕 Nouveaux Prudents"
        }
        # Dictionnaire pour stocker les métriques
        self.run_metrics = {}

    def prepare_features(self, df: pl.DataFrame) -> np.ndarray:
        logger.info("Preparing features for modeling...")
        feature_cols = [
            col for col in df.columns 
            if df[col].dtype in [pl.Float64, pl.Int64, pl.Float32, pl.Int32]
            and '_mean' in col
        ]
        self.feature_names = feature_cols
        X = df.select(feature_cols).to_numpy()
        X = np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)
        logger.info(f"Features shape: {X.shape}")
        return X

    def apply_pca(self, X: np.ndarray) -> np.ndarray:
        logger.info("Applying PCA dimension reduction...")
        self.scaler = StandardScaler()
        X_scaled = self.scaler.fit_transform(X)
        self.pca = PCA(n_components=self.config.pca_n_components, random_state=self.config.random_state)
        X_pca = self.pca.fit_transform(X_scaled)
        
        explained_variance = np.sum(self.pca.explained_variance_ratio_)
        self.run_metrics['pca'] = {
            'n_components': X_pca.shape[1],
            'total_variance_explained': f"{explained_variance:.2%}"
        }
        logger.info(f"Dimension reduction: {X.shape[1]} → {X_pca.shape[1]} components")
        logger.info(f"Total variance explained: {explained_variance:.2%}")
        return X_pca

    def select_optimal_clusters(self, X: np.ndarray, results_path: Path):
        logger.info("Selecting optimal number of clusters on a sample...")
        results = []
        for n in range(self.config.n_clusters_range[0], self.config.n_clusters_range[1] + 1):
            model = KMeans(n_clusters=n, random_state=self.config.random_state, n_init='auto')
            labels = model.fit_predict(X)
            silhouette = silhouette_score(X, labels)
            inertia = model.inertia_ # Inertie pour la méthode du coude
            results.append({"n_clusters": n, "silhouette": silhouette, "inertia": inertia})
            logger.info(f"n_clusters={n}: silhouette={silhouette:.3f}, inertia={inertia:.0f}")
        
        best_result = max(results, key=lambda x: x["silhouette"])
        self.best_n_clusters = best_result["n_clusters"]
        self.run_metrics['clustering_evaluation'] = results
        self.run_metrics['optimal_n_clusters'] = self.best_n_clusters
        
        logger.info(f"✓ Optimal clusters based on Silhouette score: {self.best_n_clusters}")
        self._plot_clustering_evaluation(results, results_path)

    def _plot_clustering_evaluation(self, results: List[Dict], results_path: Path):
        fig, axes = plt.subplots(1, 2, figsize=(15, 6))
        n_clusters = [r["n_clusters"] for r in results]
        
        # Graphique 1 : Méthode du coude (Inertia)
        inertia = [r["inertia"] for r in results]
        axes[0].plot(n_clusters, inertia, 'go-')
        axes[0].set_title("Elbow Method (Inertia)")
        axes[0].set_xlabel("Number of Clusters")
        axes[0].set_ylabel("Inertia (Within-cluster sum of squares)")
        axes[0].grid(True, alpha=0.3)
        
        # Graphique 2 : Score de Silhouette
        silhouette = [r["silhouette"] for r in results]
        axes[1].plot(n_clusters, silhouette, 'bo-')
        axes[1].set_title("Silhouette Score")
        axes[1].set_xlabel("Number of Clusters")
        axes[1].set_ylabel("Silhouette Score")
        axes[1].grid(True, alpha=0.3)
        
        fig.suptitle("Cluster Number Evaluation (on Sample)", fontsize=16)
        output_path = results_path / "cluster_evaluation_plots.png"
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        logger.info(f"Saved clustering evaluation plots to {output_path}")
        plt.close(fig)

    def fit_clustering(self, X_pca_sample: np.ndarray, X_pca_full: np.ndarray, results_path: Path) -> np.ndarray:
        self.select_optimal_clusters(X_pca_sample, results_path)
        logger.info(f"Training final clustering model with {self.best_n_clusters} clusters on full dataset...")
        self.clustering_model = KMeans(n_clusters=self.best_n_clusters, random_state=self.config.random_state, n_init='auto')
        return self.clustering_model.fit_predict(X_pca_full)

    def train_classifier(self, X: np.ndarray, labels: np.ndarray, results_path: Path):
        logger.info("Training assignment classifier with optimized hyperparameters...")
        X_train, X_test, y_train, y_test = train_test_split(X, labels, test_size=self.config.test_size, random_state=self.config.random_state, stratify=labels)
        
        # Utilisation des hyperparamètres optimisés
        self.classifier = xgb.XGBClassifier(**self.config.xgb_params)
        
        self.classifier.fit(X_train, y_train, eval_set=[(X_test, y_test)], early_stopping_rounds=10, verbose=False)
        
        # L'évaluation est maintenant dans une fonction dédiée
        self._evaluate_classifier(X_test, y_test, results_path)
        self._analyze_feature_importance(results_path)

    def _evaluate_classifier(self, X_test: np.ndarray, y_test: np.ndarray, results_path: Path):
        logger.info("Evaluating classifier performance...")
        y_pred = self.classifier.predict(X_test)
        
        # Rapport de classification
        report = classification_report(y_test, y_pred, target_names=[self.segment_names.get(i, f"Seg {i}") for i in range(self.best_n_clusters)], output_dict=True)
        self.run_metrics['classifier_performance'] = report
        logger.info("Classification Report:\n" + classification_report(y_test, y_pred, target_names=[self.segment_names.get(i, f"Seg {i}") for i in range(self.best_n_clusters)]))
        
        # Matrice de confusion
        cm = confusion_matrix(y_test, y_pred)
        plt.figure(figsize=(10, 8))
        sns.heatmap(cm, annot=True, fmt='d', cmap='Blues', 
                    xticklabels=[self.segment_names.get(i, f"Seg {i}") for i in range(self.best_n_clusters)], 
                    yticklabels=[self.segment_names.get(i, f"Seg {i}") for i in range(self.best_n_clusters)])
        plt.title('Confusion Matrix')
        plt.ylabel('True Segment')
        plt.xlabel('Predicted Segment')
        output_path = results_path / "confusion_matrix.png"
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        logger.info(f"Saved confusion matrix plot to {output_path}")
        plt.close()

    def _analyze_feature_importance(self, results_path: Path):
        logger.info("Analyzing and plotting feature importance...")
        importance_df = pd.DataFrame({
            'feature': self.feature_names,
            'importance': self.classifier.feature_importances_
        }).sort_values('importance', ascending=False)
        self.run_metrics['feature_importance'] = importance_df.head(15).to_dict('records')

        plt.figure(figsize=(10, 8))
        sns.barplot(x='importance', y='feature', data=importance_df.head(15), palette='viridis')
        plt.title('Top 15 Most Important Features')
        plt.xlabel('Importance Score (XGBoost)')
        plt.ylabel('Feature')
        plt.grid(True, axis='x', linestyle='--', alpha=0.6)
        plt.tight_layout()
        output_path = results_path / "feature_importance.png"
        plt.savefig(output_path, dpi=150)
        logger.info(f"Saved feature importance plot to {output_path}")
        plt.close()

    def profile_segments(self, original_features_df: pl.DataFrame, labels: np.ndarray) -> Dict[str, Any]:
        logger.info("Profiling segments...")
        df_with_labels = original_features_df.with_columns(pl.Series("segment_id", labels))
        
        profiles = {}
        for i in range(self.best_n_clusters):
            segment_name = self.segment_names.get(i, f"Segment {i}")
            segment_df = df_with_labels.filter(pl.col("segment_id") == i)
            
            if len(segment_df) == 0: continue

            profiles[segment_name] = {
                "user_count": len(segment_df),
                "percentage_of_total": f"{len(segment_df) / len(df_with_labels):.2%}",
                "avg_total_spent": segment_df.select(pl.mean("total_spent_mean")).item(),
                "avg_recency_days": segment_df.select(pl.mean("recency_days_mean")).item(),
                "avg_purchase_frequency": segment_df.select(pl.mean("purchase_frequency_mean")).item(),
                "avg_conversion_rate": segment_df.select(pl.mean("conversion_rate_mean")).item(),
            }
        self.run_metrics['segment_profiles'] = profiles
        return profiles

    def visualize_segments(self, X: np.ndarray, labels: np.ndarray, results_path: Path):
        logger.info("Creating segment visualizations...")
        sample_size = min(5000, len(X))
        np.random.seed(self.config.random_state)
        sample_indices = np.random.choice(len(X), sample_size, replace=False)
        X_sample, labels_sample = X[sample_indices], labels[sample_indices]
        
        reducer = umap.UMAP(n_components=2, random_state=self.config.random_state)
        X_umap = reducer.fit_transform(X_sample)
        
        plt.figure(figsize=(12, 10))
        unique_labels = np.unique(labels_sample)
        palette = sns.color_palette("viridis", n_colors=self.best_n_clusters)
        
        for i, label in enumerate(unique_labels):
            plt.scatter(
                X_umap[labels_sample == label, 0], X_umap[labels_sample == label, 1],
                color=palette[i], label=self.segment_names.get(label, f"Seg {label}"),
                alpha=0.7, s=20
            )
        
        plt.title("UMAP Visualization of Customer Segments")
        plt.xlabel("UMAP Component 1")
        plt.ylabel("UMAP Component 2")
        plt.legend(title="Segments")
        plt.grid(True, alpha=0.3)
        output_path = results_path / "segments_visualization.png"
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        logger.info(f"Saved UMAP visualization to {output_path}")
        plt.close()

    def save_model_and_report(self, results_path: Path):
        # Sauvegarde des modèles
        model_path = results_path / "models"
        model_path.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.scaler, model_path / "scaler.pkl")
        joblib.dump(self.pca, model_path / "pca.pkl")
        joblib.dump(self.classifier, model_path / "classifier.pkl")
        metadata = {
            "version": self.config.model_version,
            "created_at": self.run_metrics.get('start_time'),
            "n_clusters": self.best_n_clusters,
            "feature_names": self.feature_names,
            "segment_names": {str(k): v for k, v in self.segment_names.items()},
        }
        with open(model_path / "metadata.json", "w") as f:
            json.dump(metadata, f, indent=2)
        logger.info(f"✓ Models and metadata saved to {model_path}")

        # Création du rapport texte
        report_path = results_path / "report.txt"
        with open(report_path, "w") as f:
            f.write("="*80 + "\n")
            f.write("      Rapport de Modélisation - Segmentation Client Amazing\n")
            f.write("="*80 + "\n\n")
            f.write(f"Date d'exécution: {self.run_metrics.get('start_time')}\n")
            f.write(f"Version du modèle: {self.config.model_version}\n\n")
            
            f.write("--- Configuration ---\n")
            f.write(json.dumps(asdict(self.config), indent=2) + "\n\n")
            
            f.write("--- PCA ---\n")
            f.write(json.dumps(self.run_metrics.get('pca'), indent=2) + "\n\n")
            
            f.write("--- Évaluation du Clustering (sur échantillon) ---\n")
            for res in self.run_metrics.get('clustering_evaluation', []):
                f.write(f"  - N Clusters: {res['n_clusters']}, Silhouette: {res['silhouette']:.4f}, Inertia: {res['inertia']:.2f}\n")
            f.write(f"\nNombre de clusters optimal choisi: {self.best_n_clusters}\n\n")
            
            f.write("--- Performance du Classifieur d'Assignation ---\n")
            f.write(json.dumps(self.run_metrics.get('classifier_performance'), indent=2) + "\n\n")

            f.write("--- Performance du Classifieur d'Assignation ---\n")
            report_dict = self.run_metrics.get('classifier_performance', {})
            # Formatage du rapport pour lisibilité
            for class_name, metrics in report_dict.items():
                if isinstance(metrics, dict):
                    f.write(f"\nSegment: {class_name}\n")
                    f.write(f"  - Précision: {metrics['precision']:.2f}\n")
                    f.write(f"  - Rappel:    {metrics['recall']:.2f}\n")
                    f.write(f"  - F1-Score:  {metrics['f1-score']:.2f}\n")
                    f.write(f"  - Support:   {metrics['support']}\n")
            f.write(f"\nAccuracy Globale: {report_dict.get('accuracy', 'N/A'):.3f}\n\n")

            
            f.write("--- Profil des Segments ---\n")
            for name, profile in self.run_metrics.get('segment_profiles', {}).items():
                f.write(f"\nSegment: {name}\n")
                f.write(f"  - Nombre d'utilisateurs: {profile['user_count']} ({profile['percentage_of_total']})\n")
                f.write(f"  - Dépense moyenne: {profile['avg_total_spent']:.2f} €\n")
                f.write(f"  - Récence moyenne: {profile['avg_recency_days']:.1f} jours\n")
                f.write(f"  - Fréquence d'achat moyenne: {profile['avg_purchase_frequency']:.2f}\n")
            
        logger.info(f"✓ Rapport complet sauvegardé dans {report_path}")

    def run_full_pipeline(self, features_df: pl.DataFrame):
        run_timestamp = datetime.now().strftime("%Y-%m-%d_%Hh%Mm%Ss")
        results_path = Path(f"results/run_{run_timestamp}")
        results_path.mkdir(parents=True, exist_ok=True)
        self.run_metrics['start_time'] = datetime.now().isoformat()
        
        logger.info("="*60 + f"\nStarting Full Segmentation Pipeline - Run ID: {run_timestamp}\n" + "="*60)
        logger.info(f"Tous les résultats seront sauvegardés dans: {results_path}")

        X = self.prepare_features(features_df)
        X_pca = self.apply_pca(X)

        logger.info(f"Taking a sample of {self.config.sampling_size} for optimal cluster selection...")
        np.random.seed(self.config.random_state)
        sample_indices = np.random.choice(X_pca.shape[0], min(self.config.sampling_size, X_pca.shape[0]), replace=False)
        X_pca_sample = X_pca[sample_indices]

        labels = self.fit_clustering(X_pca_sample, X_pca, results_path)
        self.train_classifier(X, labels, results_path) # Passe le results_path
        self.profile_segments(features_df, labels)
        self.visualize_segments(X_pca, labels, results_path)
        self.save_model_and_report(results_path)
        
        logger.info("="*60 + "\nPipeline completed successfully!\n" + "="*60)


def main():
    features_df = pl.read_parquet("data/features/features.parquet")
    model = SegmentationModel()
    model.run_full_pipeline(features_df)

if __name__ == "__main__":
    main()