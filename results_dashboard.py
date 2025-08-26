#!/usr/bin/env python3
"""
Dashboard Avancé de Présentation des Résultats
Amazing Customer Segmentation - Analyse et Visualisation Complète
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import json
import joblib
from pathlib import Path
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

# Configuration de la page
st.set_page_config(
    page_title="Amazing Segmentation - Résultats & Analyse",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded"
)

# CSS personnalisé pour un rendu professionnel
st.markdown("""
<style>
    /* Thème général */
    body {
        color: #111827; /* Texte principal plus sombre */
    }
    .main-header {
        background: #1F2937; /* Fond sombre */
        padding: 2rem;
        border-radius: 15px;
        color: #F9FAFB; /* Texte clair */
        text-align: center;
        margin-bottom: 2rem;
    }
    .metric-card {
        background: #FFFFFF;
        padding: 1.5rem;
        border-radius: 10px;
        box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);
        border: 1px solid #E5E7EB;
        margin-bottom: 1rem;
    }
    /* Carte de segment avec contraste élevé */
    .segment-card {
        background: #F9FAFB;
        padding: 1.5rem;
        border-radius: 10px;
        margin-bottom: 1rem;
        border-left: 5px solid #4F46E5; /* Bordure violette plus visible */
        box-shadow: 0 1px 3px 0 rgba(0, 0, 0, 0.1), 0 1px 2px 0 rgba(0, 0, 0, 0.06);
    }
    /* Assurer que tout le texte dans la carte est sombre */
    .segment-card h4, .segment-card p, .segment-card strong {
        color: #111827 !important;
    }
    /* Boîte d'information avec contraste élevé */
    .info-box {
        background: #F3F4F6;
        padding: 1.5rem;
        border-radius: 8px;
        border-left: 5px solid #10B981; /* Bordure verte */
        margin: 1rem 0;
        color: #1F2937; /* Texte sombre */
    }
    .info-box strong {
        color: #059669; /* Titre vert foncé */
    }
</style>
""", unsafe_allow_html=True)


class ResultsDashboard:
    def __init__(self):
        self.results_path = Path("results")
        self.available_runs = self.get_available_runs()
        
    def get_available_runs(self):
        runs = []
        if self.results_path.exists():
            for run_dir in sorted(self.results_path.glob("run_*"), reverse=True):
                if (run_dir / "run_summary.json").exists():
                    run_name = run_dir.name.replace("run_", "")
                    runs.append({'path': run_dir, 'display': f"📊 {run_name}"})
        return runs
    
    def load_run_data(self, run_path):
        data = {'path': run_path}
        summary_path = run_path / "run_summary.json"
        if summary_path.exists():
            with open(summary_path, 'r', encoding='utf-8') as f:
                data['summary'] = json.load(f)
        report_path = run_path / "report.txt"
        if report_path.exists():
            with open(report_path, 'r', encoding='utf-8') as f:
                data['report'] = f.read()
        data['images'] = {
            'clustering': run_path / "cluster_evaluation_plots.png",
            'confusion': run_path / "confusion_matrix.png",
            'importance': run_path / "feature_importance.png",
            'visualization': run_path / "segments_visualization.png"
        }
        return data
    
    def extract_metrics_from_report(self, report_text):
        """Extrait les métriques clés du rapport"""
        metrics = {}
        
        # Extraction basique des métriques
        lines = report_text.split('\n')
        for line in lines:
            if 'Accuracy Globale:' in line:
                try:
                    metrics['accuracy'] = float(line.split(':')[1].strip().replace('N/A', '0'))
                except:
                    metrics['accuracy'] = 0
            elif 'total_variance_explained' in line:
                try:
                    # Gère le format JSON
                    clean_line = line.replace('"', '').replace(',', '')
                    metrics['pca_variance'] = clean_line.split(':')[1].strip()
                except:
                    pass
            elif 'Nombre de clusters optimal' in line:
                try:
                    metrics['n_clusters'] = int(line.split(':')[1].strip())
                except:
                    pass
        
        return metrics
   
    def parse_segment_profiles(self, report_text):
        """Parse les profils directement depuis le rapport, avec toutes les métriques."""
        profiles = []
        current_segment = None
        
        try:
            # --- CORRECTION DÉFINITIVE DE LA LOGIQUE DE DÉCOUPAGE ---
            # 1. On prend tout ce qui se trouve APRES l'en-tête des profils.
            after_header = report_text.split("--- Profil des Segments")[1]
            # 2. Sur ce résultat, on prend tout ce qui se trouve AVANT l'en-tête de la section suivante.
            profile_section = after_header.split("--- Performance du Classifieur d'Assignation ---")[0]

        except IndexError:
            # Cette erreur se produira si l'un des en-têtes n'est pas trouvé.
            return []

        for line in profile_section.strip().split('\n'):
            cleaned_line = line.strip()
            if not cleaned_line: continue

            if cleaned_line.startswith('Segment:'):
                if current_segment:
                    profiles.append(current_segment)
                
                name_part = cleaned_line.split(':', 1)[1].strip()
                current_segment = {'name': name_part}
                
            elif current_segment and ':' in cleaned_line:
                key, _, value = map(str.strip, cleaned_line.partition(':'))
                clean_key = key.replace('- ', '').strip()

                if "Nombre d'utilisateurs" in clean_key:
                    current_segment['user_count'] = value.split('(')[0].strip()
                    current_segment['percentage'] = value.split('(')[1].replace(')', '').strip()
                elif "Dépense moyenne" in clean_key:
                    current_segment['avg_spent'] = value
                elif "Récence moyenne" in clean_key:
                    current_segment['avg_recency'] = value
                elif "Fréquence d'achat moyenne" in clean_key:
                    current_segment['avg_frequency'] = value
        
        if current_segment:
            profiles.append(current_segment)
        
        return profiles
   
    def _get_segment_color_map(self, profiles):
        """Palette déterministe partagée entre les graphiques."""
        palette = px.colors.qualitative.Vivid
        segments = sorted({str(p.get('name', 'N/A')) for p in profiles})  # tri alpha = mapping stable
        return {seg: palette[i % len(palette)] for i, seg in enumerate(segments)}

    def create_segment_distribution_chart(self, profiles):
        if not profiles:
            return None

        df = pd.DataFrame(profiles).copy()
        if 'user_count' not in df.columns:
            return None
        df['user_count'] = pd.to_numeric(df['user_count'], errors='coerce').fillna(0)

        color_map = self._get_segment_color_map(profiles)
        order = list(color_map.keys())

        fig = px.pie(
            df,
            values='user_count',
            names='name',
            color='name',                              # ← clé de couleur
            category_orders={'name': order},           # ← ordre identique aux barres
            color_discrete_map=color_map,              # ← mapping commun
            title="<b>Distribution des Segments Clients</b>",
            hole=0.4
        )

        fig.update_traces(
            textposition='inside',
            textinfo='percent',
            texttemplate='%{percent}',
            hovertemplate='<b>%{label}</b><br>Clients: %{value:,} (%{percent})<extra></extra>'
        )
        fig.update_layout(
            height=460,
            showlegend=True,
            legend=dict(orientation='v', y=0.5, yanchor='middle', x=1.02, xanchor='left'),
            margin=dict(t=80, r=140, b=40, l=80),
            uniformtext_minsize=10,
            uniformtext_mode='hide'
        )
        return fig

    def render_segments_details(self, profiles):
        st.markdown("### 🎯 Profils Détaillés des Segments")
        if not profiles:
            st.warning("Aucun profil de segment disponible.")
            return

        # Display segments in columns for a cleaner layout
        for i in range(0, len(profiles), 2):
            cols = st.columns(2)
            for j, col in enumerate(cols):
                if i + j < len(profiles):
                    p = profiles[i + j]
                    with col:
                        st.markdown(f"""
                        <div class="segment-card">
                            <h4>{p['name']}</h4><hr>
                            <p><strong>👥 Taille :</strong> {p.get('user_count', 'N/A')} clients ({p.get('percentage', 'N/A')})</p>
                            <p><strong>💰 Dépense Moyenne :</strong> {p.get('avg_spent', 'N/A')}</p>
                            
                            <p><strong>🔄 Fréquence d'Achat :</strong> {p.get('avg_frequency', 'N/A')}</p>
                            
                            <p><strong>⏰ Récence Moyenne :</strong> {p.get('avg_recency', 'N/A')}</p>
                        </div>
                        """, unsafe_allow_html=True)

    def create_feature_importance_chart(self, summary):
        if not summary or 'feature_importance' not in summary: return None
        df = pd.DataFrame(summary['feature_importance']).sort_values(by='importance', ascending=True).tail(15)
        fig = px.bar(df, x='importance', y='feature', orientation='h', title='<b>Top 15 Features les Plus Importantes</b>',
                     color='importance', color_continuous_scale=px.colors.sequential.Viridis)
        fig.update_layout(height=500, yaxis_title=None)
        return fig

    def create_metrics_comparison_chart(self, profiles):
        if not profiles:
            return None

        df = pd.DataFrame([{
            'Segment': p.get('name', 'N/A'),
            'Depense': float(p.get('total_spent_mean', 0.0)),
            'Frequence': float(p.get('purchase_frequency_mean', 0.0)),
            'Recence': float(p.get('recency_days_mean', 0.0))
        } for p in profiles])

        fig = make_subplots(
            rows=1, cols=3,
            subplot_titles=("Dépense Moyenne (€)", "Fréquence d'Achat", "Récence (jours)")
        )

        color_map = self._get_segment_color_map(profiles)
        order = list(color_map.keys())

        # Un trace par segment pour bénéficier d’une légende exploitable
        for seg in order:
            row = df[df['Segment'] == seg].iloc[0]

            fig.add_trace(
                go.Bar(
                    x=[seg], y=[row['Depense']],
                    name=seg, marker_color=color_map[seg],
                    text=[f"{row['Depense']:.0f}"], textposition='outside'
                ),
                row=1, col=1
            )
            fig.add_trace(
                go.Bar(
                    x=[seg], y=[row['Frequence']],
                    name=seg, marker_color=color_map[seg],
                    text=[f"{row['Frequence']:.2f}"], textposition='outside',
                    showlegend=False
                ),
                row=1, col=2
            )
            fig.add_trace(
                go.Bar(
                    x=[seg], y=[row['Recence']],
                    name=seg, marker_color=color_map[seg],
                    text=[f"{row['Recence']:.0f}"], textposition='outside',
                    showlegend=False
                ),
                row=1, col=3
            )

        # Ranges avec marge pour les labels externes
        def _yrange(series, pad=0.28):
            m = series.max() if len(series) > 0 else 1.0
            return [0, m * (1 + pad)]

        fig.update_yaxes(range=_yrange(df['Depense']),   row=1, col=1)
        fig.update_yaxes(range=_yrange(df['Frequence']), row=1, col=2)
        fig.update_yaxes(range=_yrange(df['Recence']),   row=1, col=3)

        # Pas de noms de segments sous les barres
        for c in (1, 2, 3):
            fig.update_xaxes(showticklabels=False, row=1, col=c)

        # Titre + légende au-dessus, sans chevauchement
        fig.update_layout(
            height=600,
            barmode='group',
            title=dict(text="<b>Comparaison des Métriques RFM par Segment</b>", y=0.96),
            legend=dict(
                orientation='h',
                y=1.22, yanchor='bottom',   # ← plus haut que les titres
                x=0.0,  xanchor='left'
            ),
            margin=dict(t=200, r=20, b=40, l=10),
            uniformtext_minsize=10,
            uniformtext_mode='hide'
)
        return fig

    def create_feature_importance_chart(self, summary):
        if not summary or 'feature_importance' not in summary: return None
        df = pd.DataFrame(summary['feature_importance']).sort_values(by='importance', ascending=True).tail(15)
        fig = px.bar(df, x='importance', y='feature', orientation='h', title='<b>Top 15 Features les Plus Importantes</b>',
                     color='importance', color_continuous_scale=px.colors.sequential.Viridis)
        fig.update_layout(height=500, yaxis_title=None)
        return fig

    def render_header(self):
        st.markdown("<div class='main-header'><h1>🎯 Amazing Customer Segmentation</h1><h3>Dashboard d'Analyse des Résultats</h3></div>", unsafe_allow_html=True)
    
    def render_run_selector(self):
        if not self.available_runs:
            st.error("❌ Aucun résultat trouvé dans le dossier 'results/'")
            return None
        return st.selectbox("📂 Sélectionner un résultat d'entraînement:", options=self.available_runs, format_func=lambda x: x['display'])

    def render_overview_tab(self, n_clusters, pca_var, version, accuracy, profiles):
        st.markdown("### 📊 Métriques Globales")
        col1, col2, col3, col4 = st.columns(4)
        with col1: st.metric("🎯 Précision Globale", f"{accuracy:.1%}" if accuracy else "N/A")
        with col2: st.metric("📍 Segments Identifiés", n_clusters)
        with col3: st.metric("📈 Variance Expliquée", pca_var)
        with col4: st.metric("🔖 Version Modèle", version)
        st.markdown("### 📊 Distribution et Analyse des Segments")
        col1, col2 = st.columns([1, 1])
        with col1:
            fig1 = self.create_segment_distribution_chart(profiles)
            if fig1 is not None:
                st.plotly_chart(fig1, use_container_width=True)
            else:
                st.info("Distribution indisponible (données manquantes)")

        with col2:
            fig2 = self.create_metrics_comparison_chart(profiles)
            if fig2 is not None:
                st.plotly_chart(fig2, use_container_width=True)
            else:
                st.info("Comparaison indisponible (données manquantes)")

    def render_segments_tab(self, profiles):
        st.markdown("### 🎯 Profils Détaillés des Segments")
        if not profiles:
            st.warning("Aucun profil de segment disponible")
            return

        # 1) Charger descriptions (CSV)
        seg_path = Path("data/segmentation_data.csv")
        if not seg_path.exists():
            # fallback utile en dev
            seg_path = Path("/mnt/data/segmentation_data.csv")
        desc_map = {}
        try:
            seg_df = pd.read_csv(seg_path)
            # Index par Segment ID -> dict avec Nom Suggéré + Analyse
            desc_map = seg_df.set_index('Segment ID').to_dict(orient='index')
        except Exception as e:
            st.info(f"ℹ️ Descriptions introuvables ({e}). On continue sans enrichissement.")

        # 2) Enrichir profils : segment_id + descriptions + stats complémentaires
        #    - CA estimé = user_count * total_spent_mean
        #    - Part du CA = CA_segment / CA_total
        #    - Score RFM (0–100) = 50% dépense, 30% fréquence, 20% récence (inversée)
        for i, p in enumerate(profiles):
            p['segment_id'] = i
            extra = desc_map.get(i, {})
            p['nom_suggere'] = extra.get('Nom Suggéré', '')
            p['analyse_justif'] = extra.get('Analyse et Justification', '')
            p['ca_estime'] = float(p.get('total_spent_mean', 0.0)) * float(p.get('user_count', 0))

        total_ca = sum(p.get('ca_estime', 0.0) for p in profiles) or 1.0
        for p in profiles:
            p['ca_part'] = p['ca_estime'] / total_ca

        def _minmax(vals):
            s = pd.Series(vals, dtype=float)
            if s.max() == s.min():
                return [0.5] * len(s)
            return ((s - s.min()) / (s.max() - s.min())).tolist()

        dep = _minmax([p.get('total_spent_mean', 0.0) for p in profiles])
        fre = _minmax([p.get('purchase_frequency_mean', 0.0) for p in profiles])
        rec = _minmax([p.get('recency_days_mean', 0.0) for p in profiles])
        rec = [1 - x for x in rec]  # plus faible récence = mieux

        for idx, p in enumerate(profiles):
            p['rfm_score'] = 100 * (0.5 * dep[idx] + 0.3 * fre[idx] + 0.2 * rec[idx])

        # 3) Affichage 2 colonnes avec infos enrichies
        for i in range(0, len(profiles), 2):
            cols = st.columns(2)
            for j, col in enumerate(cols):
                if i + j < len(profiles):
                    p = profiles[i + j]
                    with col:
                        st.markdown(f"""
                        <div class="segment-card">
                            <h4>{p.get('name', 'N/A')}</h4><hr>
                            <p><strong>🏷️ Nom suggéré :</strong> {p.get('nom_suggere', '')}</p>
                            <p><strong>👥 Taille :</strong> {p.get('user_count', 0):,} clients ({p.get('percentage_of_total', '0%')})</p>
                            <p><strong>💰 Dépense Moy :</strong> {p.get('total_spent_mean', 0):.2f} €</p>
                            <p><strong>🔄 Fréquence :</strong> {p.get('purchase_frequency_mean', 0):.2f}</p>
                            <p><strong>⏰ Récence :</strong> {p.get('recency_days_mean', 0):.1f} jours</p>
                            <p><strong>💶 CA estimé :</strong> {p.get('ca_estime', 0):,.0f} € ({p.get('ca_part', 0):.1%})</p>
                            <p><strong>⭐ Score RFM :</strong> {p.get('rfm_score', 0):.0f}/100</p>
                            {"<p><strong>📝 Description :</strong> " + p.get('analyse_justif','') + "</p>" if p.get('analyse_justif') else ""}
                        </div>
                        """, unsafe_allow_html=True)

    
    def render_models_tab(self, data, summary):
        st.markdown("### 🧠 Analyse des Modèles")
        # --- MODIFICATION : Remplacement du tableau par le nouveau graphique ---
        if summary:
            fig = self.create_feature_importance_chart(summary)
            if fig: st.plotly_chart(fig, use_container_width=True)
        images = data.get('images', {})
        ordered_keys = [
            ('clustering',   "Évaluation Clustering"),
            ('confusion',    "Matrice de Confusion"),
            ('visualization',"Projection des Segments")
        ]
        thumbs = [(lbl, images.get(k)) for k, lbl in ordered_keys
                if images.get(k) and images.get(k).exists()]

        if thumbs:
            cols = st.columns(2)
            pairs = list(zip(cols * ((len(thumbs)+1)//2), thumbs))  # recycle les colonnes
            for col, (label, path) in pairs:
                with col:
                    st.caption(label)
                    st.image(str(path), use_column_width=True)

    def render_pipeline_tab(self):
        st.markdown("### 🔄 Architecture du Pipeline de Segmentation")

        # Priorité au fichier du dossier data/ ; fallback sur /mnt/data/ si besoin
        img_path = Path("data") / "Structure Projet.png"
        if not img_path.exists():
            img_path = Path("/mnt/data") / "Structure Projet.png"

        if img_path.exists():
            st.image(str(img_path), caption="Structure du Projet", use_column_width=True)
        else:
            st.warning("Image 'Structure Projet.png' introuvable dans 'data/'.")


        st.markdown("""
            <div class="info-box">
                <strong>Description du Flux :</strong>
                <ol>
                    <li><strong>Data & Processing :</strong> Les données brutes sont ingérées et transformées en features par un pipeline ETL robuste, orchestré par Airflow.</li>
                    <li><strong>Machine Learning :</strong> Les features sont utilisées pour entraîner les modèles de clustering (KMeans) et de classification (XGBoost), qui sont ensuite versionnés.</li>
                    <li><strong>Serving & Ops :</strong> Les modèles sont servis via une API FastAPI performante et une base PostgreSQL pour stocker les résultats.</li>
                    <li><strong>Orchestration & Monitoring :</strong> L'ensemble du pipeline est supervisé. Airflow gère l'exécution des tâches ETL et d'entraînement, tandis que Grafana monitorent la performance de l'API en production.</li>
                </ol>
            </div>
            """, unsafe_allow_html=True)
    
    def render_report_tab(self, data, summary):
        # --- MODIFICATION : Ajout de l'affichage du JSON brut ---
        st.markdown("### 📄 Contenu du Fichier `run_summary.json`")
        if summary:
            st.json(summary, expanded=False)
        else:
            st.warning("Fichier `run_summary.json` non disponible pour ce run.")
        st.markdown("### 📝 Rapport Technique Détaillé (.txt)")
        report_text = data.get('report', '')
        if report_text:
            st.text_area("Contenu du rapport texte :", report_text, height=400)
        else:
            st.warning("Rapport texte non disponible pour ce run.")

    def parse_profiles_from_report(self, report_text):
        """Parse les profils directement depuis le rapport (méthode de secours)."""
        profiles = []
        current_segment = None
        
        try:
            after_header = report_text.split("--- Profil des Segments")[1]
            profile_section = after_header.split("--- Performance du Classifieur d'Assignation ---")[0]
        except IndexError:
            return []

        for line in profile_section.strip().split('\n'):
            cleaned_line = line.strip()
            if not cleaned_line: continue

            if cleaned_line.startswith('Segment:'):
                if current_segment:
                    profiles.append(current_segment)
                name_part = cleaned_line.split(':', 1)[1].strip()
                current_segment = {'name': name_part}
            elif current_segment and ':' in cleaned_line:
                key, _, value = map(str.strip, cleaned_line.partition(':'))
                clean_key = key.replace('- ', '').strip()

                if "Nombre d'utilisateurs" in clean_key:
                    current_segment['user_count'] = value.split('(')[0].strip()
                    current_segment['percentage'] = value.split('(')[1].replace(')', '').strip()
                elif "Dépense moyenne" in clean_key:
                    current_segment['avg_spent'] = value
                elif "Récence moyenne" in clean_key:
                    current_segment['avg_recency'] = value
                elif "Fréquence d'achat moyenne" in clean_key:
                    current_segment['avg_frequency'] = value
        
        if current_segment:
            profiles.append(current_segment)
        
        return profiles

    def run(self):
        self.render_header()
        selected_run = self.render_run_selector()
        if not selected_run: return
        
        data = self.load_run_data(selected_run['path'])
        summary = data.get('summary')
        
        if summary:
            st.success("✅ Fichier `run_summary.json` trouvé. Affichage des données structurées.", icon="💡")
            accuracy = summary.get('classifier_performance', {}).get('accuracy', 0)
            n_clusters = summary.get('clustering_evaluation', {}).get('best_n_clusters', 'N/A')
            pca_var = summary.get('pca', {}).get('total_variance_explained', 'N/A')
            version = summary.get('version', '1.6')
            profiles = list(summary.get('segment_profiles', {}).values())
        else:
            st.warning("⚠️ Fichier `run_summary.json` non trouvé. Les fonctionnalités seront limitées.")
            accuracy, n_clusters, pca_var, version, profiles = 0, 'N/A', 'N/A', 'N/A', []

        # --- CORRECTION DE LA CLÉ ICI ---
        # On utilise 'display' qui contient déjà la date formatée.
        st.markdown(f"""
        <div class="info-box">
        <strong>Run sélectionné:</strong> {selected_run['display']} | 🔖 <strong>Version:</strong> {version} | 
        📍 <strong>Clusters:</strong> {n_clusters} | 🎯 <strong>Accuracy:</strong> {accuracy:.1%}
        </div>""", unsafe_allow_html=True)
        
        tabs = st.tabs(["📊 Vue d'Ensemble", "🎯 Segments Détaillés", "🧠 Analyse Modèles", "🔄 Pipeline & Architecture", "📝 Rapport Complet"])
        
        with tabs[0]: self.render_overview_tab(n_clusters, pca_var, version, accuracy, profiles)
        with tabs[1]: self.render_segments_tab(profiles)
        with tabs[2]: self.render_models_tab(data, summary)
        with tabs[3]: self.render_pipeline_tab()
        with tabs[4]: self.render_report_tab(data, summary)

if __name__ == "__main__":
    dashboard = ResultsDashboard()
    dashboard.run()