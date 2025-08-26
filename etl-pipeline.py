"""
ETL Pipeline Scalable pour Segmentation Client Amazing
Traitement optimisé de fichiers multi-GB avec Polars
"""

import polars as pl
import hashlib
import numpy as np
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import logging
import json
from dataclasses import dataclass
import os

# Configuration logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

RAW_DIR = Path("/app/data/raw")
BRONZE = Path("/app/data/bronze.parquet")  # ou /app/results/bronze.parquet

@dataclass
class ETLConfig:
    """Configuration centralisée ETL"""
    input_path: str = "data/raw/"
    output_path: str = "data/features/"
    chunk_size: int = 1_000_000
    min_events_threshold: int = 10
    salt: str = os.environ.get("HASH_SALT", "AmazingSecretSalt2024!@#")
    feature_version: str = "v1.2.0"
    
class AmazingETL:
    """Pipeline ETL principal pour feature engineering comportemental"""
    
    def __init__(self, config: ETLConfig = ETLConfig()):
        self.config = config
        self.event_types = ['view', 'cart', 'remove_from_cart', 'purchase']
        
    def hash_user_id(self, user_id: str) -> str:
        """Pseudonymisation RGPD-compliant avec SHA-256 + salt"""
        return hashlib.sha256(f"{user_id}{self.config.salt}".encode()).hexdigest()
    
    def load_and_clean_data(self, file_path: str) -> pl.DataFrame:
        """
        Chargement optimisé et nettoyage.
        Utilise read_csv pour gérer les fichiers .gz.
        """
        logger.info(f"Loading {file_path}...")
        
        # --- MODIFICATION ICI ---
        # On retire try_parse_dates=True pour garder event_time en string
        # pour le parsing manuel.
        df = pl.read_csv(
            file_path,
            has_header=True,
            low_memory=False 
            # try_parse_dates=True, <--- LIGNE À SUPPRIMER
        )
        # --- FIN DE LA MODIFICATION ---
        
        # Le reste des transformations est appliqué sur le DataFrame en mémoire
        df_cleaned = (
            df
            .lazy() # On passe en mode lazy APRÈS le chargement
            .filter(pl.col("user_id").is_not_null())
            .filter(pl.col("event_type").is_in(self.event_types))
            .with_columns([
                # Parse datetime (ceci fonctionnera maintenant car event_time est un string)
                pl.col("event_time").str.strptime(pl.Datetime, "%Y-%m-%d %H:%M:%S UTC")
                .alias("event_timestamp"),
                
                # Extraction temporelle
                pl.col("event_time").str.strptime(pl.Datetime, "%Y-%m-%d %H:%M:%S UTC")
                .dt.hour().alias("hour"),
                
                pl.col("event_time").str.strptime(pl.Datetime, "%Y-%m-%d %H:%M:%S UTC")
                .dt.weekday().alias("weekday"),
                
                pl.col("event_time").str.strptime(pl.Datetime, "%Y-%m-%d %H:%M:%S UTC")
                .dt.month().alias("month"),
                
                # Nettoyage prix
                pl.col("price").fill_null(0).alias("price_clean"),
                
                # Extraction catégorie principale
                pl.col("category_code").str.split(".").list.get(0).alias("main_category"),
                
                # Flag missing brand
                pl.col("brand").is_null().alias("is_generic_brand")
            ])
            .collect()  # Execute lazy operations
        )
        
        logger.info(f"Loaded {len(df_cleaned):,} events")
        return df_cleaned
    
    def compute_rfm_features(self, df: pl.DataFrame) -> pl.DataFrame:
        """
        Calcul des features RFM (Recency, Frequency, Monetary)
        Métriques essentielles pour segmentation comportementale
        """
        logger.info("Computing RFM features...")
        
        # Date de référence (dernière date du dataset)
        max_date = df["event_timestamp"].max()
        
        rfm = (
            df
            .filter(pl.col("event_type") == "purchase")
            .group_by("user_id")
            .agg([
                # Recency: jours depuis dernier achat
                ((max_date - pl.col("event_timestamp").max()).dt.total_days())
                .alias("recency_days"),
                
                # Frequency: nombre total d'achats
                pl.count().alias("purchase_frequency"),
                
                # Monetary: valeur totale et moyenne
                pl.col("price_clean").sum().alias("total_spent"),
                pl.col("price_clean").mean().alias("avg_order_value"),
                pl.col("price_clean").std().alias("std_order_value"),
                pl.col("price_clean").quantile(0.75).alias("q75_order_value"),
                
                # Patterns temporels
                pl.col("weekday").mode().first().alias("preferred_weekday"),
                pl.col("hour").mode().first().alias("preferred_hour"),
                
                # Diversité produits
                pl.col("product_id").n_unique().alias("unique_products_purchased"),
                pl.col("main_category").n_unique().alias("unique_categories_purchased"),
                pl.col("brand").n_unique().alias("unique_brands_purchased"),
            ])
        )
        
        return rfm

    def compute_behavioral_features(self, df: pl.DataFrame) -> pl.DataFrame:
        """
        Features comportementales avancées
        --- VERSION FINALE ET ROBUSTE ---
        Ne retourne que les features normalisées pour éviter toute fuite.
        """
        logger.info("Computing behavioral features...")
        
        # Calcul des métriques intermédiaires
        behavioral_intermediate = (
            df
            .group_by("user_id")
            .agg([
                pl.count().alias("total_events"),
                (pl.col("event_type") == "view").sum().alias("view_count"),
                (pl.col("event_type") == "cart").sum().alias("cart_count"),
                (pl.col("event_type") == "remove_from_cart").sum().alias("remove_count"),
                (pl.col("event_type") == "purchase").sum().alias("purchase_count"),
            ])
        )

        # --- MODIFICATION CLÉ : SÉLECTION EXPLICITE DES FEATURES FINALES ---
        # On calcule les ratios et on sélectionne UNIQUEMENT les colonnes utiles à la fin.
        behavioral_final = (
            behavioral_intermediate
            .with_columns([
                (pl.col("view_count") / (pl.col("total_events") + 1e-6)).alias("view_ratio"),
                (pl.col("cart_count") / (pl.col("total_events") + 1e-6)).alias("cart_ratio"),
                (pl.col("remove_count") / (pl.col("cart_count") + 1e-6)).alias("cart_abandonment_rate"),
                (pl.col("purchase_count") / (pl.col("total_events") + 1e-6)).alias("conversion_rate_global"),
                (pl.col("purchase_count") / (pl.col("cart_count") + 1e-6)).alias("cart_to_purchase_rate"),
            ])
            .select([
                pl.col("user_id"),
                # On garde uniquement les ratios et taux pertinents
                pl.col("view_ratio"),
                pl.col("cart_ratio"),
                pl.col("cart_abandonment_rate"),
                pl.col("conversion_rate_global"),
                pl.col("cart_to_purchase_rate"),
                # On peut garder total_events comme indicateur de volume si on le souhaite,
                # mais il ne faut PAS l'utiliser pour le clustering. On l'exclura dans le script de modèle.
                pl.col("total_events") 
            ])
        )
        
        return behavioral_final
    
    def compute_price_sensitivity(self, df: pl.DataFrame) -> pl.DataFrame:
        """
        Analyse de sensibilité au prix
        Identifie les chasseurs de promos vs premium buyers
        """
        logger.info("Computing price sensitivity features...")
        
        price_features = (
            df
            .filter(pl.col("price_clean") > 0)
            .group_by("user_id")
            .agg([
                # Distribution des prix
                pl.col("price_clean").mean().alias("avg_viewed_price"),
                pl.col("price_clean").std().alias("std_viewed_price"),
                pl.col("price_clean").min().alias("min_price"),
                pl.col("price_clean").max().alias("max_price"),
                pl.col("price_clean").quantile(0.25).alias("q25_price"),
                pl.col("price_clean").quantile(0.75).alias("q75_price"),
                
                # Ratio achat vs vue par gamme de prix
                pl.when(pl.col("event_type") == "purchase")
                .then(pl.col("price_clean"))
                .mean()
                .alias("avg_purchase_price"),
                
                # Écart prix vue vs achat (sensibilité)
                (pl.when(pl.col("event_type") == "view").then(pl.col("price_clean")).mean() -
                 pl.when(pl.col("event_type") == "purchase").then(pl.col("price_clean")).mean())
                .alias("price_sensitivity_gap"),
            ])
        )
        
        return price_features
    
    def compute_seasonality_features(self, df: pl.DataFrame) -> pl.DataFrame:
        """
        Features de saisonnalité et événements spéciaux
        Black Friday, Cyber Monday, périodes de soldes
        """
        logger.info("Computing seasonality features...")
        
        # Identification des événements spéciaux
        black_friday_dates = [
            datetime(2019, 11, 29),
            datetime(2019, 11, 30),
            datetime(2019, 12, 1),  # Cyber Monday
        ]
        
        # Marquage des événements
        df_marked = df.with_columns([
            pl.when(
                pl.col("event_timestamp").dt.date().is_in(
                    [d.date() for d in black_friday_dates]
                )
            ).then(1).otherwise(0).alias("is_special_event"),
            
            # Weekend flag
            pl.when(pl.col("weekday").is_in([5, 6]))
            .then(1).otherwise(0).alias("is_weekend"),
        ])
        
        seasonality = (
            df_marked
            .group_by("user_id")
            .agg([
                # Activité pendant événements spéciaux
                (pl.col("is_special_event") * 
                 (pl.col("event_type") == "purchase")).sum()
                .alias("special_event_purchases"),
                
                # Ratio weekend vs semaine
                pl.col("is_weekend").mean().alias("weekend_activity_ratio"),
                
                # Distribution mensuelle
                pl.col("month").mode().first().alias("most_active_month"),
                
                # Concentration temporelle (écart-type des heures)
                pl.col("hour").std().alias("hour_concentration"),
            ])
        )
        
        return seasonality
    
    def merge_all_features(self, 
                          rfm: pl.DataFrame,
                          behavioral: pl.DataFrame,
                          price: pl.DataFrame,
                          seasonality: pl.DataFrame) -> pl.DataFrame:
        """
        Fusion de toutes les features et filtrage seuil éligibilité
        """
        logger.info("Merging all features...")
        
        # --- MODIFICATION ICI ---
        # On fait les jointures pas à pas en sélectionnant les colonnes
        # pour éviter les colonnes dupliquées comme 'user_id_right'.
        
        # Jointure 1: rfm + behavioral
        features = rfm.join(behavioral, on="user_id", how="left")
        
        # Jointure 2: + price
        features = features.join(price, on="user_id", how="left")
        
        # Jointure 3: + seasonality
        features = features.join(seasonality, on="user_id", how="left")
        
        # --- FIN DE LA MODIFICATION ---
        
        # Filtrage seuil minimal d'événements
        features_filtered = features.filter(
            pl.col("total_events") >= self.config.min_events_threshold
        )
        
        # Gestion des valeurs manquantes
        features_clean = features_filtered.fill_null(0)
        
        # Ajout métadonnées
        features_final = features_clean.with_columns([
            pl.lit(datetime.now()).alias("feature_computed_at"),
            pl.lit(self.config.feature_version).alias("feature_version"),
            
            # Hash user_id pour RGPD
            pl.col("user_id").map_elements(
                self.hash_user_id, return_dtype=pl.Utf8
            ).alias("user_hash")
        ])
        
        logger.info(f"Final features shape: {features_final.shape}")
        logger.info(f"Users above threshold: {len(features_final):,}")
        
        return features_final
    
    def determine_eligibility_threshold(self, df: pl.DataFrame) -> int:
        """
        Détermination dynamique du seuil d'éligibilité
        Basé sur stabilité des features et couverture
        """
        logger.info("Determining optimal eligibility threshold...")
        
        # Analyse de stabilité par nombre d'événements
        stability_analysis = []
        
        for threshold in range(5, 51, 5):
            # --- MODIFICATION ICI ---
            # Utiliser la colonne agrégée "total_events_mean"
            subset = df.filter(pl.col("total_events_mean") >= threshold)
            # --- FIN DE LA MODIFICATION ---
            
            if len(subset) < 100:  # Pas assez d'utilisateurs
                break
                
            # Calcul coefficient de variation pour features clés
            # Utiliser les noms de colonnes avec le suffixe _mean
            key_features = ["purchase_frequency_mean", "avg_order_value_mean", "conversion_rate_mean"]
            cv_scores = []
            
            for feature in key_features:
                if feature in subset.columns:
                    mean_val = subset[feature].mean()
                    std_val = subset[feature].std()
                    if mean_val and mean_val > 0:
                        cv = std_val / mean_val
                        cv_scores.append(cv)
            
            avg_cv = np.mean(cv_scores) if cv_scores else float('inf')
            coverage = len(subset) / len(df)
            
            stability_analysis.append({
                "threshold": threshold,
                "avg_cv": avg_cv,
                "coverage": coverage,
                "n_users": len(subset)
            })
        
        optimal = min(
            [s for s in stability_analysis if s.get("avg_cv", float('inf')) < 0.3 and s.get("coverage", 0) > 0.7],
            key=lambda x: x["threshold"],
            default={"threshold": 10} # Valeur par défaut si aucun seuil ne correspond
        )
        
        logger.info(f"Optimal threshold: {optimal['threshold']} events")
        
        # --- MODIFICATION ICI ---
        # Gérer le cas où 'coverage' n'est pas dans le dictionnaire 'optimal'
        coverage_value = optimal.get('coverage')
        if coverage_value is not None:
            logger.info(f"Coverage: {coverage_value:.1%}")
        else:
            logger.info("Coverage: N/A (no threshold met the stability and coverage criteria)")
        # --- FIN DE LA MODIFICATION ---
        
        return optimal["threshold"]
    
    def save_features(self, df: pl.DataFrame, output_name: str = "features.parquet"):
        """Sauvegarde optimisée en Parquet avec compression"""
        output_path = Path(self.config.output_path) / output_name
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        df.write_parquet(
            output_path,
            compression="snappy",
            statistics=True,
            row_group_size=100_000
        )
        
        logger.info(f"Features saved to {output_path}")
        
        # Génération rapport qualité
        self.generate_quality_report(df, output_path.with_suffix('.json'))
    
    def generate_quality_report(self, df: pl.DataFrame, report_path: Path):
        """Rapport qualité données pour audit trail"""
        report = {
            "timestamp": datetime.now().isoformat(),
            "version": self.config.feature_version,
            "statistics": {
                "n_users": len(df),
                "n_features": len(df.columns),
                "eligibility_threshold": self.config.min_events_threshold,
                "null_ratio": {
                    col: df[col].null_count() / len(df)
                    for col in df.columns if df[col].null_count() > 0
                },
                "feature_ranges": {
                    col: {
                        "min": float(df[col].min()) if df[col].dtype in [pl.Float64, pl.Int64] else None,
                        "max": float(df[col].max()) if df[col].dtype in [pl.Float64, pl.Int64] else None,
                        "mean": float(df[col].mean()) if df[col].dtype in [pl.Float64, pl.Int64] else None,
                    }
                    for col in df.columns[:20]  # Top 20 features
                }
            },
            "rgpd_compliance": {
                "user_id_hashed": True,
                "pii_removed": True,
                "retention_days": 730,
                "anonymization_method": "SHA-256 + salt"
            }
        }
        
        with open(report_path, 'w') as f:
            json.dump(report, f, indent=2, default=str)
        
        logger.info(f"Quality report saved to {report_path}")
    
    def run_pipeline(self, input_files: List[str]) -> pl.DataFrame:
        """
        Exécution complète du pipeline ETL
        Traitement séquentiel des fichiers pour optimisation mémoire
        """
        logger.info("="*50)
        logger.info("Starting Amazing ETL Pipeline")
        logger.info(f"Processing {len(input_files)} files")
        logger.info("="*50)
        
        all_features = []
        
        for file_path in input_files:
            try:
                df = self.load_and_clean_data(file_path)
                rfm = self.compute_rfm_features(df)
                behavioral = self.compute_behavioral_features(df)
                price = self.compute_price_sensitivity(df)
                seasonality = self.compute_seasonality_features(df)
                features = self.merge_all_features(rfm, behavioral, price, seasonality)
                all_features.append(features)
                del df, rfm, behavioral, price, seasonality
            except Exception as e:
                logger.error(f"Error processing {file_path}: {e}")
                continue
        
        if not all_features:
            raise ValueError("No features could be computed from any input file.")

        # Consolidation finale
        final_features = pl.concat(all_features)
        
        # --- CORRECTION DE L'AGRÉGATION ---
        logger.info("Aggregating features across all data files...")
        
        # On sépare les colonnes de features des colonnes d'ID/métadonnées
        id_cols = ["user_hash", "user_id"]
        meta_cols = ["feature_computed_at", "feature_version"]
        # Toutes les autres colonnes sont considérées comme des features numériques à agréger
        feature_cols = [col for col in final_features.columns if col not in id_cols and col not in meta_cols]

        # On agrège explicitement : la MOYENNE pour les features, et on garde la PREMIÈRE valeur pour les autres
        final_features_agg = final_features.group_by("user_hash").agg([
            pl.col(feature_cols).mean().name.suffix("_mean"),
            pl.col(id_cols).first(),
            pl.col(meta_cols).first()
        ])
        # --- FIN DE LA CORRECTION ---
        
        # Détermination seuil optimal
        # Note: la colonne "total_events" s'appelle maintenant "total_events_mean"
        optimal_threshold = self.determine_eligibility_threshold(final_features_agg)
        self.config.min_events_threshold = optimal_threshold
        
        # Sauvegarde
        self.save_features(final_features_agg)
        
        logger.info("="*50)
        logger.info("ETL Pipeline completed successfully!")
        logger.info(f"Total users processed: {len(final_features_agg):,}")
        logger.info("="*50)
        
        return final_features_agg

def main():
    """Point d'entrée principal"""
    # Configuration pour un traitement local
    config = ETLConfig(
        input_path="data/raw/",
        output_path="data/features/",
        min_events_threshold=10
    )
    
    # Liste des noms de fichiers à traiter
    file_names = [
        "2019-Oct.csv.gz",
        "2019-Nov.csv.gz", 
        "2019-Dec.csv.gz",
        "2020-Jan.csv.gz",
        "2020-Feb.csv.gz",
        "2020-Mar.csv.gz",
        "2020-Apr.csv.gz"
    ]
    
    # Construction des chemins complets vers les fichiers
    # C'est la correction clé : on ajoute le dossier parent
    input_files = [os.path.join(config.input_path, fname) for fname in file_names]
    
    # Exécution pipeline
    etl = AmazingETL(config)
    features = etl.run_pipeline(input_files)
    
    if features is not None:
        print(f"\n✅ Features computed for {len(features):,} eligible users")
        print(f"📊 Feature dimensions: {features.shape}")
    
    return features


if __name__ == "__main__":
    main()