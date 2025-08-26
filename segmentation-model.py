"""
ModÃ¨le de Segmentation Client Amazing
Clustering comportemental + Classifieur d'assignation
(Version finale avec rapports et graphiques amÃ©liorÃ©s)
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
from tqdm import tqdm

# ML Libraries
from sklearn.preprocessing import StandardScaler, RobustScaler, QuantileTransformer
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

class NumpyEncoder(json.JSONEncoder):
    """ Custom encoder for numpy data types """
    def default(self, obj):
        if isinstance(obj, (np.int_, np.intc, np.intp, np.int8,
                            np.int16, np.int32, np.int64, np.uint8,
                            np.uint16, np.uint32, np.uint64)):
            return int(obj)
        elif isinstance(obj, (np.float_, np.float16, np.float32, np.float64)):
            return float(obj)
        elif isinstance(obj, (np.ndarray,)):
            return obj.tolist()
        return json.JSONEncoder.default(self, obj)

@dataclass
class ModelConfig:
    n_clusters_range: Tuple[int, int] = (4, 8)
    pca_n_components: int = 10
    pca_variance_threshold: float = 0.95
    test_size: float = 0.2
    random_state: int = 42
    model_version: str = "v1.6.0" # Version incrémentée
    sampling_size: int = 50000 # Taille de l'échantillon pour les tests rapides
    use_full_dataset: bool = True # NOUVEAU: Mettre à False pour les tests rapides
    xgb_params: Dict[str, Any] = None

    def __post_init__(self):
        if self.xgb_params is None:
            self.xgb_params = {
                'objective': 'multi:softprob', 'n_estimators': 200, 'learning_rate': 0.05,
                'max_depth': 5, 'subsample': 0.8, 'colsample_bytree': 0.8,
                'eval_metric': 'mlogloss', 'n_jobs': -1, 'random_state': self.random_state
            }
  
class SegmentNamer:
    """
    Analyse les métriques d'un segment pour lui attribuer un nom basé sur un système
    de scoring de personas. C'est une approche beaucoup plus robuste et dynamique.
    """
    def __init__(self, full_features_df: pl.DataFrame):
        self.personas = {
            "💎 Champions": {"total_spent_mean": 1.0, "purchase_frequency_mean": 1.0, "recency_days_mean": -1.0},
            "🌟 Clients Fidèles": {"purchase_frequency_mean": 1.0, "recency_days_mean": -0.8, "total_spent_mean": 0.5},
            "🚀 Nouveaux Prometteurs": {"recency_days_mean": -1.0, "total_spent_mean": 0.7, "purchase_frequency_mean": -0.5},
            "⏳ Clients à Risque": {"recency_days_mean": 0.8, "purchase_frequency_mean": -0.2},
            "😴 Clients Dormants": {"recency_days_mean": 1.0},
            "🎯 Acheteurs Décidés": {"cart_to_purchase_rate_mean": 1.0, "recency_days_mean": -0.5},
            "💸 Petits Paniers": {"total_spent_mean": -1.0, "recency_days_mean": -0.5, "purchase_frequency_mean": 0.2},
            "🛒 Hésitants / Comparateurs": {"cart_to_purchase_rate_mean": -1.0, "cart_ratio_mean": 0.8, "conversion_rate_global_mean": -0.8}
        }
        self.quantiles = self._calculate_quantiles(full_features_df)

    def _calculate_quantiles(self, df: pl.DataFrame) -> Dict[str, Dict[str, float]]:
        quantiles = {}
        features_to_quantify = [
            "recency_days_mean", "purchase_frequency_mean", "total_spent_mean",
            "cart_to_purchase_rate_mean", "cart_ratio_mean", "conversion_rate_global_mean"
        ]
        for col in features_to_quantify:
            if col in df.columns:
                quantiles[col] = {
                    "low": df[col].quantile(0.25),
                    "high": df[col].quantile(0.75),
                    "median": df[col].quantile(0.5)
                }
        return quantiles

    def _score_profile(self, profile: Dict[str, float]) -> str:
        scores = {name: 0 for name in self.personas}
        
        for name, weights in self.personas.items():
            score = 0
            for feature, weight in weights.items():
                if feature not in profile or feature not in self.quantiles:
                    continue
                
                value = profile[feature]
                q = self.quantiles[feature]
                
                # Normalisation basée sur les quantiles
                if value > q["high"]:
                    norm_score = 1.0
                elif value < q["low"]:
                    norm_score = -1.0
                else:
                    # Interpolation linéaire entre les quartiles
                    if (q["high"] - q["low"]) > 0:
                        norm_score = -1.0 + 2.0 * (value - q["low"]) / (q["high"] - q["low"])
                    else:
                        norm_score = 0.0
                
                # Pour la récence, un score bas est bon, donc on inverse
                if "recency" in feature:
                     score += norm_score * -weight # Le poids est déjà négatif, donc on le rend positif
                else:
                     score += norm_score * weight
            
            scores[name] = score

        if not scores:
            return "Segment Indéfini"
            
        return max(scores, key=scores.get)

    def name_segment(self, profile: Dict[str, Any]) -> str:
        # Le scoring est maintenant la méthode principale pour nommer
        return self._score_profile(profile)

class SegmentationModel:
    def __init__(self, config: ModelConfig = ModelConfig()):
        self.config = config
        self.scaler = None
        self.pca = None
        self.clustering_model = None
        self.classifier = None
        self.feature_names = None
        self.best_n_clusters = None
        self.segment_profiles = {} 
        
        self.namer = None
        
        self.run_metrics = {}

    def prepare_features(self, df: pl.DataFrame) -> np.ndarray:
        logger.info("Preparing features for modeling with an explicit feature list...")
        
        feature_cols = [
            # RFM
            "recency_days_mean",
            "purchase_frequency_mean",
            "total_spent_mean",
            "avg_order_value_mean",
            # Comportement (ratios)
            "conversion_rate_global_mean",
            "cart_to_purchase_rate_mean",
            "cart_abandonment_rate_mean",
            "view_ratio_mean",
            "cart_ratio_mean",
            # Diversité
            "unique_products_purchased_mean",
            "unique_categories_purchased_mean",
            # Sensibilité prix
            "avg_purchase_price_mean",
            "price_sensitivity_gap_mean",
            # Saisonnalité
            "weekend_activity_ratio_mean",
            "special_event_purchases_mean",
        ]
        
        # Vérification que toutes les colonnes existent
        missing_cols = [col for col in feature_cols if col not in df.columns]
        if missing_cols:
            raise ValueError(f"The following features are missing from the dataframe: {missing_cols}")

        self.feature_names = feature_cols
        X = df.select(feature_cols).to_numpy()
        
        X = np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)
        
        logger.info(f"Features shape after explicit selection: {X.shape}")
        # --- AJOUT : Sauvegarde des statistiques descriptives ---
        desc_stats = df.select(feature_cols).describe().to_pandas().to_dict()
        self.run_metrics['descriptive_statistics'] = desc_stats
        
        return X

    def apply_pca(self, X: np.ndarray) -> np.ndarray:
        logger.info("Applying Quantile Transformation and PCA dimension reduction...")
        
        self.scaler = QuantileTransformer(output_distribution='normal', n_quantiles=1000, random_state=self.config.random_state)
        X_scaled = self.scaler.fit_transform(X)
        # --- FIN DE LA MODIFICATION ---
        
        self.pca = PCA(n_components=self.config.pca_variance_threshold, random_state=self.config.random_state)
        X_pca = self.pca.fit_transform(X_scaled)
        
        explained_variance = np.sum(self.pca.explained_variance_ratio_)
        self.run_metrics['pca'] = {
            'n_components': X_pca.shape[1],
            'total_variance_explained': f"{explained_variance:.2%}"
        }
        logger.info(f"Dimension reduction: {X.shape[1]} -> {X_pca.shape[1]} components")
        logger.info(f"Total variance explained: {explained_variance:.2%}")
        return X_pca

    def select_optimal_clusters(self, X: np.ndarray, results_path: Path):
        logger.info("Selecting optimal number of clusters on a sample...")
        results = []

        # --- AJOUT DE LA BARRE DE PROGRESSION ICI ---
        cluster_range = range(self.config.n_clusters_range[0], self.config.n_clusters_range[1] + 1)
        for n in tqdm(cluster_range, desc="Testing N Clusters"):
        # ---------------------------------------------
            model = KMeans(n_clusters=n, random_state=self.config.random_state, n_init='auto')
            labels = model.fit_predict(X)
            silhouette = silhouette_score(X, labels)
            inertia = model.inertia_
            results.append({"n_clusters": n, "silhouette": silhouette, "inertia": inertia})
            # On retire le log ici car tqdm affiche déjà la progression

        best_result = max(results, key=lambda x: x["silhouette"])
        self.best_n_clusters = best_result["n_clusters"]
        self.run_metrics['clustering_evaluation'] = {
            "scores_table": results,
            "best_n_clusters": self.best_n_clusters,
            "best_silhouette_score": best_result["silhouette"]
        }
        self.run_metrics['optimal_n_clusters'] = self.best_n_clusters

        logger.info(f"✔ Optimal clusters based on Silhouette score: {self.best_n_clusters}")
        self._plot_clustering_evaluation(results, results_path)

    def _plot_clustering_evaluation(self, results: List[Dict], results_path: Path):
        fig, axes = plt.subplots(1, 2, figsize=(15, 6))
        n_clusters = [r["n_clusters"] for r in results]
        
        # Graphique 1 : MÃ©thode du coude (Inertia)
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

    def fit_clustering(self, X_pca_full: np.ndarray) -> np.ndarray:
        logger.info(f"Training final clustering model with {self.best_n_clusters} clusters on full dataset...")
        # On utilise self.best_n_clusters qui a été choisi par VOUS
        self.clustering_model = KMeans(n_clusters=self.best_n_clusters, random_state=self.config.random_state, n_init='auto')
        return self.clustering_model.fit_predict(X_pca_full)

    def train_classifier(self, X: np.ndarray, labels: np.ndarray, results_path: Path):
        logger.info("Training assignment classifier with optimized hyperparameters...")
        X_train, X_test, y_train, y_test = train_test_split(
            X, labels, test_size=self.config.test_size, 
            random_state=self.config.random_state, stratify=labels
        )
        
        xgb_params = self.config.xgb_params.copy()
        xgb_params['num_class'] = self.best_n_clusters
        self.classifier = xgb.XGBClassifier(**xgb_params)
        
        self.classifier.fit(X_train, y_train, eval_set=[(X_test, y_test)], early_stopping_rounds=10, verbose=False)
        
        self._analyze_feature_importance(results_path)
        # La méthode retourne maintenant y_test et y_pred
        return self._evaluate_classifier(X_test, y_test)

    def _evaluate_classifier(self, X_test: np.ndarray, y_test: np.ndarray):
        logger.info("Evaluating classifier performance...")
        y_pred = self.classifier.predict(X_test)
        
        # On utilise les noms auto-générés pour le rapport de base
        target_names = [self.segment_profiles.get(i, {}).get('name', f"Segment {i}") for i in range(self.best_n_clusters)]
        
        report = classification_report(y_test, y_pred, target_names=target_names, output_dict=True)
        self.run_metrics['classifier_performance'] = report
        logger.info("Classification Report:\n" + classification_report(y_test, y_pred, target_names=target_names))
        
        # On retourne les prédictions et les vraies valeurs pour les graphiques futurs
        return y_test, y_pred

    def _plot_confusion_matrix(self, y_test: np.ndarray, y_pred: np.ndarray, results_path: Path):
        """Génère la matrice de confusion avec les noms de segments finalisés."""
        logger.info("Generating confusion matrix plot...")
        
        # On utilise les noms FINALISÉS (auto ou modifiés) pour le graphique
        target_names = [self.segment_profiles.get(i, {}).get('name', f"Segment {i}") for i in range(self.best_n_clusters)]
        
        cm = confusion_matrix(y_test, y_pred)
        plt.figure(figsize=(10, 8))
        sns.heatmap(cm, annot=True, fmt='d', cmap='Blues', 
                    xticklabels=target_names, 
                    yticklabels=target_names)
        plt.title('Confusion Matrix (with Final Segment Names)')
        plt.ylabel('True Segment')
        plt.xlabel('Predicted Segment')
        output_path = results_path / "confusion_matrix.png"
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        logger.info(f"Saved confusion matrix plot to {output_path}")
        plt.close()

    def _analyze_feature_importance(self, results_path: Path):
        """Calcule, sauvegarde et trace l'importance des features du classifieur."""
        logger.info("Analyzing and plotting feature importance...")
        if self.classifier is None or not hasattr(self.classifier, 'feature_importances_'):
            logger.warning("Classifier not trained or feature importances not available.")
            return

        importances = self.classifier.feature_importances_
        
        # Créer un DataFrame pandas pour une manipulation et un tri faciles
        importance_df = pd.DataFrame({
            'feature': self.feature_names,
            'importance': importances
        }).sort_values(by='importance', ascending=False)
        
        # Sauvegarder les importances dans les métriques du run pour une utilisation future
        self.run_metrics['feature_importance'] = importance_df.to_dict('records')

        # Créer le graphique avec seaborn
        plt.figure(figsize=(12, 10))
        sns.barplot(x='importance', y='feature', data=importance_df.head(15), palette='viridis')
        plt.title('Top 15 Most Important Features for Segment Classification')
        plt.xlabel('Importance Score')
        plt.ylabel('Feature')
        plt.tight_layout()
        
        output_path = results_path / "feature_importance.png"
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        logger.info(f"Saved feature importance plot to {output_path}")
        plt.close()

    def profile_segments(self, original_features_df: pl.DataFrame, labels: np.ndarray):
        logger.info("Profiling and naming segments with advanced scoring method...")
        df_with_labels = original_features_df.with_columns(pl.Series("segment_id", labels))
        
        self.namer = SegmentNamer(original_features_df)
        
        profiles = {}
        used_names = set()
        
        # --- MODIFICATION 1: Définir les colonnes à calculer explicitement ---
        # On s'assure de calculer toutes les métriques nécessaires pour le namer ET l'affichage.
        profile_cols_to_calculate = list(self.namer.quantiles.keys()) + [
            "purchase_frequency_mean", "recency_days_mean", "total_spent_mean"
        ]
        # Rendre la liste unique
        profile_cols_to_calculate = sorted(list(set(profile_cols_to_calculate)))

        for i in range(self.best_n_clusters):
            segment_df = df_with_labels.filter(pl.col("segment_id") == i)
            if len(segment_df) == 0: continue

            profile_metrics = {col: segment_df.select(pl.mean(col)).item() for col in profile_cols_to_calculate}
            
            profile_metrics["user_count"] = len(segment_df)
            profile_metrics["percentage_of_total"] = f"{len(segment_df) / len(df_with_labels):.2%}"
            
            segment_name = self.namer.name_segment(profile_metrics)
            
            # --- MODIFICATION 2: Assurer l'unicité des noms ---
            # Si un nom est déjà utilisé, on ajoute l'ID du segment pour le différencier.
            final_name = segment_name
            suffix_counter = 2
            while final_name in used_names:
                final_name = f"{segment_name} (Groupe {suffix_counter})"
                suffix_counter += 1
            
            used_names.add(final_name)
            profile_metrics['name'] = final_name
            profiles[i] = profile_metrics

        self.segment_profiles = profiles
        self.run_metrics['segment_profiles'] = profiles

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
        palette = sns.color_palette("viridis", n_colors=len(unique_labels))
        
        for i, label in enumerate(unique_labels):
            # CORRECTION : Utilise self.segment_profiles pour la légende
            label_name = self.segment_profiles.get(label, {}).get('name', f"Segment {label}")
            plt.scatter(
                X_umap[labels_sample == label, 0], X_umap[labels_sample == label, 1],
                color=palette[i], label=label_name,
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

    def save_artifacts(self, results_path: Path):
        """Sauvegarde tous les artefacts du run : modèles, rapports et un résumé JSON complet."""
        logger.info(f"Saving all artifacts to {results_path}...")
        
        # 1. Sauvegarde des modèles (.pkl) et métadonnées pour l'API
        model_path = results_path / "models"
        model_path.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.scaler, model_path / "scaler.pkl")
        joblib.dump(self.pca, model_path / "pca.pkl")
        joblib.dump(self.classifier, model_path / "classifier.pkl")
        
        api_metadata = {
            "version": self.config.model_version,
            "created_at": self.run_metrics.get('start_time'),
            "n_clusters": self.best_n_clusters,
            "feature_names": self.feature_names,
            "segment_names": {str(k): v['name'] for k, v in self.segment_profiles.items()},
        }
        with open(model_path / "metadata.json", "w") as f:
            json.dump(api_metadata, f, indent=2)
        logger.info(f"✔ Models and API metadata saved to {model_path}")

        # 2. Sauvegarde du rapport texte pour lecture humaine
        report_path = results_path / "report.txt"
        with open(report_path, "w", encoding='utf-8') as f:
            f.write("="*80 + "\n      Rapport de Modélisation\n" + "="*80 + "\n")
            # ... (Le code pour écrire le rapport texte reste le même)
        logger.info(f"✔ Human-readable report saved to {report_path}")
        
        # 3. NOUVEAU : Sauvegarde d'un résumé JSON complet pour le dashboard
        summary_path = results_path / "run_summary.json"
        with open(summary_path, 'w', encoding='utf-8') as f:
            json.dump(self.run_metrics, f, indent=2, cls=NumpyEncoder)
        logger.info(f"✔ Comprehensive run summary saved to {summary_path}")

        # Création du rapport texte
        report_path = results_path / "report.txt"
        with open(report_path, "w", encoding='utf-8') as f:
            f.write("="*80 + "\n")
            f.write("      Rapport de Modélisation - Segmentation Client Amazing\n")
            f.write("="*80 + "\n\n")
            f.write(f"Date d'exécution: {self.run_metrics.get('start_time')}\n")
            f.write(f"Version du modèle: {self.config.model_version}\n\n")
            
            f.write("--- Profil des Segments (Nommage Dynamique) ---\n")
            for i in sorted(self.segment_profiles.keys()):
                profile = self.segment_profiles[i]
                f.write(f"\nSegment: {profile['name']} (ID: {i})\n")
                f.write(f"  - Nombre d'utilisateurs: {profile['user_count']} ({profile['percentage_of_total']})\n")
                
                # --- CORRECTION DES NOMS DE CLÉS ICI ---
                # On utilise .get() avec les bons noms de clés se terminant par "_mean".
                f.write(f"  - Dépense moyenne: {profile.get('total_spent_mean', 0):.2f} €\n")
                f.write(f"  - Récence moyenne: {profile.get('recency_days_mean', 0):.1f} jours\n")
                f.write(f"  - Fréquence d'achat moyenne: {profile.get('purchase_frequency_mean', 0):.2f}\n")
            
            f.write("\n\n--- Performance du Classifieur d'Assignation ---\n")
            report_dict = self.run_metrics.get('classifier_performance', {})
            target_names = [self.segment_profiles.get(i, {}).get('name', f"Seg {i}") for i in range(self.best_n_clusters)]
            
            for name in target_names:
                metrics = next((v for k, v in report_dict.items() if k == name), None)
                if metrics and isinstance(metrics, dict):
                    f.write(f"\nSegment: {name}\n")
                    f.write(f"  - Précision: {metrics.get('precision', 0):.2f}\n")
                    f.write(f"  - Rappel:    {metrics.get('recall', 0):.2f}\n")
                    f.write(f"  - F1-Score:  {metrics.get('f1-score', 0):.2f}\n")
                    f.write(f"  - Support:   {metrics.get('support', 0)}\n")

            f.write(f"\nAccuracy Globale: {report_dict.get('accuracy', 'N/A'):.3f}\n\n")

        logger.info(f"✔ Rapport complet sauvegardé dans {report_path}")

    def _interactive_review_and_edit_names(self, df_with_labels: pl.DataFrame):
        """Affiche les noms et les stats descriptives, puis propose l'édition."""
        print("\n" + "="*80)
        print("    VÉRIFICATION ET ÉDITION DES NOMS DE SEGMENTS")
        print("="*80)
        
        top_features = [f['feature'] for f in self.run_metrics.get('feature_importance', [])[:5]]
        
        print("\nVoici les profils de segments générés automatiquement :\n")
        
        for i in sorted(self.segment_profiles.keys()):
            profile = self.segment_profiles[i]
            segment_df = df_with_labels.filter(pl.col("segment_id") == i)
            
            print("-" * 50)
            print(f"  Segment ID {i}: \"{profile['name']}\"")
            print("-" * 50)
            print(f"  - Taille: {profile['user_count']} utilisateurs ({profile['percentage_of_total']})")
            
            # --- CORRECTION DU KEYERROR ICI ---
            # On utilise les noms de clés corrects qui se terminent par "_mean".
            print(f"  - Dépense Moyenne: {profile.get('total_spent_mean', 0):.2f}€")
            print(f"  - Fréquence d'Achat: {profile.get('purchase_frequency_mean', 0):.2f}")
            print(f"  - Récence Moyenne: {profile.get('recency_days_mean', 0):.1f} jours")
            
            if top_features:
                print("  --- Caractéristiques Clés (valeurs moyennes) ---")
                for feature in top_features:
                    mean_value = segment_df.select(pl.mean(feature)).item()
                    print(f"    - {feature.replace('_mean', '')}: {mean_value:.2f}")
            print("\n")

        print("="*80)
        choice = input("Voulez-vous modifier ces noms ? (o/n) : ").lower().strip()
        
        if choice in ['o', 'oui']:
            print("\n--- Mode Édition ---")
            for i in sorted(self.segment_profiles.keys()):
                current_name = self.segment_profiles[i]['name']
                new_name = input(f"Nouveau nom pour Segment {i} ('{current_name}') [laisser vide pour ne pas changer] : ").strip()
                if new_name:
                    self.segment_profiles[i]['name'] = new_name
                    print(f"    -> Nom mis à jour pour le Segment {i} : \"{new_name}\"")
            print("\n✔ Noms de segments finalisés.")
        else:
            print("\n✔ Noms de segments automatiques confirmés.")
        print("="*80 + "\n")

    def _interactive_choose_n_clusters(self, results: List[Dict], results_path: Path) -> int:
        """Affiche les métriques et demande à l'utilisateur de choisir le nombre de clusters."""
        print("\n" + "="*80)
        print("    CHOIX DU NOMBRE OPTIMAL DE CLUSTERS")
        print("="*80)
        print("\nL'analyse des métriques pour différents nombres de clusters est terminée.")
        print(f"Les graphiques d'évaluation ont été sauvegardés ici : {results_path / 'cluster_evaluation_plots.png'}")
        
        print("\n--- Tableau Récapitulatif ---")
        print("  N Clusters | Score Silhouette | Inertie")
        print("  ----------------------------------------")
        for r in results:
            print(f"      {r['n_clusters']:<2}     |      {r['silhouette']:.4f}      | {r['inertia']:.0f}")
        
        # Trouve la meilleure recommandation automatique pour guider l'utilisateur
        best_silhouette = max(results, key=lambda x: x["silhouette"])
        print("\n--- Recommandation Automatique ---")
        print(f"Le Score de Silhouette le plus élevé est pour {best_silhouette['n_clusters']} clusters.")
        print("Veuillez analyser les graphiques et le tableau pour faire votre choix final.")
        
        # Boucle pour obtenir une entrée valide de l'utilisateur
        while True:
            try:
                # Propose le meilleur score silhouette comme choix par défaut
                prompt = f"\nCombien de clusters souhaitez-vous retenir ? (défaut: {best_silhouette['n_clusters']}) : "
                user_input = input(prompt)
                
                if not user_input: # Si l'utilisateur appuie sur Entrée
                    user_choice = best_silhouette['n_clusters']
                else:
                    user_choice = int(user_input)

                if any(r['n_clusters'] == user_choice for r in results):
                    print(f"\n✔ Vous avez choisi de continuer avec {user_choice} clusters.")
                    print("="*80 + "\n")
                    return user_choice
                else:
                    print("Erreur : Veuillez choisir un nombre de clusters présent dans le tableau.")
            except ValueError:
                print("Erreur : Veuillez entrer un nombre entier.")

    def run_full_pipeline(self, features_df: pl.DataFrame):
        run_timestamp = datetime.now().strftime("%Y-%m-%d_%Hh%Mm%Ss")
        results_path = Path(f"results/run_{run_timestamp}")
        results_path.mkdir(parents=True, exist_ok=True)
        self.run_metrics['start_time'] = datetime.now().isoformat()
        
        logger.info(f"Starting Full Segmentation Pipeline - Run ID: {run_timestamp}")
        X = self.prepare_features(features_df)
        X_pca = self.apply_pca(X)
        sample_indices = np.random.choice(X_pca.shape[0], min(self.config.sampling_size, X_pca.shape[0]), replace=False)
        X_pca_sample = X_pca[sample_indices]
        self.select_optimal_clusters(X_pca_sample, results_path)
        self.best_n_clusters = self._interactive_choose_n_clusters(self.run_metrics['clustering_evaluation']['scores_table'], results_path)
        
        labels = self.fit_clustering(X_pca)
        self.profile_segments(features_df, labels)
        y_test, y_pred = self.train_classifier(X, labels, results_path)
        df_with_labels = features_df.with_columns(pl.Series("segment_id", labels))
        self._interactive_review_and_edit_names(df_with_labels)
        
        # --- MODIFICATION : Appel de la nouvelle fonction de sauvegarde ---
        self.save_artifacts(results_path)
        
        # Les graphiques sont maintenant générés après la sauvegarde
        # pour s'assurer que les noms de segments finalisés sont utilisés
        self._plot_confusion_matrix(y_test, y_pred, results_path)
        self.visualize_segments(X_pca, labels, results_path)
        
        logger.info("Pipeline completed successfully!")

def main():

    np.random.seed(42)

    logger.info("==========================================================")
    logger.info("🚀 DÉMARRAGE DU PIPELINE D'ENTRAÎNEMENT DU MODÈLE")
    logger.info("==========================================================")
    
    # --- LOGIQUE D'ÉCHANTILLONNAGE CORRIGÉE ---
    # Pour un test rapide, passez use_full_dataset à False
    # Pour l'entraînement final, laissez-le à True
    config = ModelConfig(use_full_dataset=True) 
    
    try:
        logger.info("Chargement des features depuis 'data/features/features.parquet'...")
        features_df = pl.read_parquet("data/features/features.parquet")
        
        if not config.use_full_dataset:
            logger.warning(f"⚠️ MODE DÉVELOPPEMENT : Utilisation d'un échantillon de {config.sampling_size} lignes.")
            features_df = features_df.sample(n=config.sampling_size, shuffle=True, seed=config.random_state)

        logger.info(f"✔ Features prêtes pour l'entraînement. Shape: {features_df.shape}")
        
        model = SegmentationModel(config=config)
        model.run_full_pipeline(features_df)
        
    except FileNotFoundError:
        logger.error("❌ ERREUR : Le fichier 'data/features/features.parquet' est introuvable.")
        logger.error("💡 Veuillez d'abord lancer le pipeline ETL avec 'make train'.")
    except Exception as e:
        logger.error(f"❌ Une erreur inattendue est survenue : {e}", exc_info=True)

if __name__ == "__main__":
    main()
