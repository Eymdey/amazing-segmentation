# 🚀 Guide de Démarrage Rapide - Segmentation avec Supabase

## 📋 Prérequis

- Docker & Docker Compose
- Python 3.11+
- Compte Supabase (gratuit) ou Docker pour Supabase local
- 8GB RAM minimum

## 🎯 Option 1 : Supabase Cloud (Recommandé - Plus Simple!)

### 1️⃣ Créer un projet Supabase

1. Allez sur [https://supabase.com](https://supabase.com)
2. Créez un compte gratuit
3. Créez un nouveau projet "amazing-segmentation"
4. Notez vos credentials :
   - **Project URL** : `https://xxxxx.supabase.co`
   - **Anon Key** : Dans Settings → API
   - **Service Key** : Dans Settings → API (secret!)

### 2️⃣ Initialiser la base de données

```bash
# Connectez-vous à Supabase SQL Editor
# Copiez-collez le contenu du fichier supabase-schema.sql
# Exécutez le script
```

Ou via CLI :

```bash
# Installer Supabase CLI
npm install -g supabase

# Login
supabase login

# Link au projet
supabase link --project-ref xxxxx

# Exécuter les migrations
supabase db push
```

### 3️⃣ Configuration de l'application

```bash
# Créer le fichier .env
cat > .env << EOF
SUPABASE_URL=https://xxxxx.supabase.co
SUPABASE_ANON_KEY=your-anon-key-here
SUPABASE_SERVICE_KEY=your-service-key-here
REDIS_HOST=localhost
REDIS_PORT=6379
USE_CACHE=false
MODEL_PATH=./models
HASH_SALT=AmazingSecretSalt2024!
PORT=8080
LOG_LEVEL=INFO
ENV=production
EOF
```

### 4️⃣ Installation des dépendances

```bash
# Créer environnement virtuel
python3.11 -m venv venv
source venv/bin/activate  # Sur Windows: venv\Scripts\activate

# Installer les packages
pip install --upgrade pip
pip install -r requirements.txt
```

### 5️⃣ Requirements.txt pour Supabase

```txt
# Core
polars==0.20.3
numpy==1.26.3
pandas==2.1.4

# ML
scikit-learn==1.4.0
xgboost==2.0.3
hdbscan==0.8.33
umap-learn==0.5.5
shap==0.44.1
joblib==1.3.2

# API
fastapi==0.109.0
uvicorn==0.27.0
pydantic==2.5.3

# Supabase
supabase==2.3.0
gotrue==2.1.0
postgrest==0.13.0
realtime==1.0.2
storage3==0.6.1

# Cache (optional)
redis==5.0.1

# Monitoring
prometheus-client==0.19.0
mlflow==2.10.0

# Utilities
python-dotenv==1.0.0
httpx==0.26.0
python-multipart==0.0.6

# Visualization
matplotlib==3.8.2
seaborn==0.13.1
```

### 6️⃣ Télécharger les données d'exemple

```bash
# Créer les dossiers
mkdir -p data/raw models

# Télécharger un échantillon de données
wget https://data.rees46.com/datasets/marketplace/2019-Nov-sample.csv.gz -P data/raw/

# Ou utiliser le dataset complet (attention : 2.7GB)
# wget https://data.rees46.com/datasets/marketplace/2019-Nov.csv.gz -P data/raw/
```

### 7️⃣ Entraîner le modèle

```bash
# ETL Pipeline
python -m etl.pipeline \
    --input data/raw \
    --output data/features

# Training
python -m modeling.train \
    --features data/features/features.parquet \
    --output models/

# Le modèle sera sauvegardé dans models/
```

### 8️⃣ Lancer l'API

```bash
# Démarrer l'API
python -m serving_supabase

# L'API sera disponible sur http://localhost:8080
# Documentation : http://localhost:8080/docs
```

### 9️⃣ Tester l'API

```bash
# Health check
curl http://localhost:8080/health | jq

# Prédiction simple
curl -X POST http://localhost:8080/segment/predict \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "test_user_123",
    "events": [
      {"event_type": "view", "product_id": "1", "price": 29.99},
      {"event_type": "cart", "product_id": "1", "price": 29.99},
      {"event_type": "view", "product_id": "2", "price": 49.99},
      {"event_type": "view", "product_id": "3", "price": 19.99},
      {"event_type": "purchase", "product_id": "1", "price": 29.99},
      {"event_type": "view", "product_id": "4", "price": 39.99},
      {"event_type": "cart", "product_id": "4", "price": 39.99},
      {"event_type": "view", "product_id": "5", "price": 59.99},
      {"event_type": "view", "product_id": "6", "price": 24.99},
      {"event_type": "purchase", "product_id": "4", "price": 39.99}
    ]
  }' | jq
```

---

## 🐳 Option 2 : Supabase Local avec Docker

### 1️⃣ Cloner le projet

```bash
git clone https://github.com/amazing/segmentation.git
cd segmentation
```

### 2️⃣ Démarrer Supabase Local

```bash
# Démarrer tous les services
docker-compose up -d

# Vérifier que tout est lancé
docker-compose ps

# Les services seront disponibles sur :
# - Supabase Studio : http://localhost:3000
# - PostgreSQL : localhost:5432
# - API REST : http://localhost:8000
# - Segmentation API : http://localhost:8080
```

### 3️⃣ Initialiser la base de données

```bash
# Exécuter les migrations
docker-compose exec supabase-db psql -U postgres -f /docker-entrypoint-initdb.d/init.sql

# Ou via Supabase Studio UI
# Allez sur http://localhost:3000
# SQL Editor → New Query → Coller le schema → Run
```

### 4️⃣ Entraîner et déployer

```bash
# Entraîner le modèle
docker-compose exec segmentation-api python -m modeling.train

# L'API est déjà lancée sur http://localhost:8080
```

---

## 📊 Dashboard Supabase

### Accéder aux données

1. Connectez-vous à Supabase Dashboard
2. Allez dans **Table Editor**
3. Visualisez les tables :
   - `customer_segments` : Segments assignés
   - `segment_definitions` : Définitions
   - `v_segment_distribution` : Distribution

### Requêtes SQL utiles

```sql
-- Distribution actuelle
SELECT * FROM segmentation.v_segment_distribution;

-- Top users par segment
SELECT 
    segment_label,
    COUNT(*) as users,
    AVG(confidence_score) as avg_confidence
FROM segmentation.customer_segments
WHERE model_version = 'v1.2.0'
GROUP BY segment_label
ORDER BY users DESC;

-- Journey d'un utilisateur
SELECT * FROM segmentation.v_user_journey
WHERE user_hash = 'abc123...'
ORDER BY transition_date DESC;
```

---

## 🔧 Makefile Simplifié pour Supabase

```makefile
# Makefile pour Supabase
.PHONY: help setup run test clean

help:
	@echo "Commands:"
	@echo "  make setup    - Install dependencies"
	@echo "  make db-init  - Initialize Supabase database"
	@echo "  make train    - Train the model"
	@echo "  make run      - Run the API"
	@echo "  make test     - Run tests"
	@echo "  make docker   - Run with Docker"

setup:
	python -m venv venv
	./venv/bin/pip install -r requirements.txt

db-init:
	@echo "Initializing Supabase database..."
	@echo "Go to your Supabase Dashboard > SQL Editor"
	@echo "Paste the content of supabase-schema.sql"

train:
	./venv/bin/python -m etl.pipeline
	./venv/bin/python -m modeling.train

run:
	./venv/bin/python -m serving_supabase

test:
	./venv/bin/pytest tests/ -v

docker:
	docker-compose up -d

docker-stop:
	docker-compose down

clean:
	rm -rf venv __pycache__ .pytest_cache
	find . -type f -name "*.pyc" -delete
```

---

## 🎯 Commandes Rapides

```bash
# Setup complet en une ligne (Supabase Cloud)
make setup && make train && make run

# Setup complet Docker
docker-compose up -d && sleep 30 && docker-compose exec segmentation-api make train

# Monitoring
docker-compose logs -f segmentation-api

# Accès Jupyter pour analyse
# http://localhost:8888 (token: amazing2024)
```

---

## 🆘 Troubleshooting

### Erreur de connexion Supabase

```bash
# Vérifier les credentials
echo $SUPABASE_URL
echo $SUPABASE_ANON_KEY

# Test de connexion
curl $SUPABASE_URL/rest/v1/ \
  -H "apikey: $SUPABASE_ANON_KEY" \
  -H "Authorization: Bearer $SUPABASE_ANON_KEY"
```

### Erreur de modèle

```bash
# Vérifier que les modèles sont présents
ls -la models/

# Re-entraîner si nécessaire
python -m modeling.train --force
```

### Performance lente

```bash
# Activer le cache Redis
docker run -d -p 6379:6379 redis:alpine
export USE_CACHE=true
```

---

## 📈 Métriques & Monitoring

### Grafana Dashboard
- URL : http://localhost:3001
- Login : admin/admin
- Dashboard : Segmentation Metrics

### Prometheus
- URL : http://localhost:9090
- Requêtes utiles :
  ```
  rate(segmentation_predictions_total[5m])
  histogram_quantile(0.99, segmentation_prediction_duration_seconds)
  ```

### Supabase Logs
```bash
# Via Dashboard
Supabase Dashboard → Logs → API

# Via CLI
supabase logs --tail
```

---

## 🎉 Félicitations !

Votre système de segmentation est maintenant opérationnel avec Supabase ! 

**Prochaines étapes :**
1. Configurer les webhooks pour mise à jour temps réel
2. Activer les Edge Functions pour logique métier
3. Configurer les backups automatiques
4. Mettre en place le monitoring production

**Support :**
- Documentation Supabase : https://supabase.com/docs
- Discord Amazing : https://discord.gg/amazing
- Email : segmentation@amazing.com