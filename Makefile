# Amazing Customer Segmentation - Makefile Complet
# ==========================================

.PHONY: help setup clean build up down logs health test train assign report docker-build docker-run demo-full demo-data demo-dashboard setup-grafana monitoring

# Default target
help:
	@echo "Amazing Customer Segmentation - Available Commands:"
	@echo ""
	@echo "🚀 DÉMARRAGE RAPIDE:"
	@echo "  demo-full          - Déploiement complet automatisé (RECOMMANDÉ)"
	@echo "  demo-dashboard     - Lancer le dashboard de démonstration"
	@echo ""
	@echo "⚙️ GESTION PROJET:"
	@echo "  setup              - Initial setup (create directories, download data if needed)"
	@echo "  clean              - Clean containers and volumes"
	@echo "  build              - Build Docker images"
	@echo "  up                 - Start all services"
	@echo "  down               - Stop all services"
	@echo "  restart            - Clean restart all services"
	@echo "  logs               - Show API logs"
	@echo ""
	@echo "🧪 TESTS & VALIDATION:"
	@echo "  health             - Check all services health"
	@echo "  test               - Run tests on the API"
	@echo "  assign             - Test segment assignment"
	@echo ""
	@echo "🧠 MACHINE LEARNING:"
	@echo "  train              - Run ETL + Model training pipeline"
	@echo "  demo-data          - Generate demonstration data"
	@echo ""
	@echo "📊 MONITORING & DASHBOARDS:"
	@echo "  setup-grafana      - Configure Grafana dashboards automatically"
	@echo "  monitoring         - Show monitoring status"
	@echo ""
	@echo "🐳 DOCKER STANDALONE:"
	@echo "  docker-build       - Build segmentation API Docker image"
	@echo "  docker-run         - Run API in standalone Docker container"
	@echo ""
	@echo "📋 REPORTING:"
	@echo "  report             - Generate project status report"
	@echo "  status             - Show current system status"
	@echo ""

demo-full:
	@echo "🚀 AMAZING SEGMENTATION - DÉPLOIEMENT COMPLET"
	@echo "=============================================="
	@echo "⚡ Lancement du déploiement automatisé..."
	@echo ""
	@echo "📋 Étapes prévues:"
	@echo "  1. Configuration de la structure du projet"
	@echo "  2. Construction et démarrage des services Docker"
	@echo "  3. Génération des données de démonstration"
	@echo "  4. Vérification de la santé des services"
	@echo ""
	@read -p "Continuer? (y/N): " confirm && [ "$$confirm" = "y" ] || exit 1
	@echo "\n--- Étape 1/4 : Configuration de la structure ---"
	@$(MAKE) setup
	@echo "\n--- Étape 2/4 : Construction et démarrage des services ---"
	@$(MAKE) up
	@echo "\n--- Étape 3/4 : Génération des données de démonstration ---"
	@$(MAKE) demo-data
	@echo "\n--- Étape 4/4 : Vérification de la santé des services ---"
	@$(MAKE) health
	@echo "\n\n✅ Déploiement complet terminé avec succès !"
	@$(MAKE) show-access

# 🎮 Dashboard de démonstration interactif
demo-dashboard:
	@echo "🎮 Lancement du dashboard de démonstration..."
	@if ! command -v streamlit >/dev/null 2>&1; then \
		echo "📦 Installation de Streamlit..."; \
		pip install streamlit plotly; \
	fi
	@echo "🛑 Arrêt des processus Streamlit existants..."
	@pkill -f streamlit 2>/dev/null || true
	@lsof -ti:8502 | xargs kill -9 2>/dev/null || true
	@sleep 2
	@echo "🌐 Ouverture du dashboard: http://localhost:8502"
	@echo "💡 Utilisez ce dashboard pour votre soutenance!"
	streamlit run results_dashboard.py --server.port 8502

# Setup project structure
setup:
	@echo "🚀 Setting up Amazing Segmentation project..."
	mkdir -p data/raw data/features results airflow/dags airflow/logs
	mkdir -p infra/monitoring/grafana/provisioning/datasources
	mkdir -p infra/monitoring/grafana/provisioning/dashboards
	@echo "📁 Project structure created"
	@echo "💡 Next steps:"
	@echo "   1. Run 'make demo-full' for complete automated setup"
	@echo "   2. Or run 'make train' then 'make up' for manual setup"

# Clean everything
clean:
	@echo "🧹 Cleaning Docker containers and volumes..."
	docker-compose down -v --remove-orphans
	docker system prune -f
	@echo "✅ Cleanup completed"

# Build Docker images
build:
	@echo "🔨 Building Docker images..."
	docker-compose build --no-cache
	@echo "✅ Images built successfully"

# Start all services
up:
	@echo "🚀 Starting Amazing Segmentation services..."
	docker-compose up -d
	@echo "⏳ Waiting for services to be ready..."
	sleep 15
	@echo "✅ Services started!"
	@$(MAKE) show-access

# Stop all services
down:
	@echo "🛑 Stopping services..."
	docker-compose down
	@echo "✅ Services stopped"

# Clean restart all services
restart:
	@echo "🔄 Clean restart of all services..."
	@$(MAKE) clean
	@$(MAKE) build
	@$(MAKE) up

# Show API logs
logs:
	@echo "📋 Showing API logs..."
	docker-compose logs -f segmentation-api

# Check all services health
health:
	@echo "🩺 Checking services health..."
	@echo ""
	@echo "📊 API Segmentation:"
	@curl -s http://localhost:8080/health | jq '.' || echo "❌ API not responding"
	@echo ""
	@echo "📈 Grafana:"
	@curl -s http://localhost:3001/api/health || echo "❌ Grafana not responding"
	@echo ""
	@echo "🐘 PostgreSQL:"
	@docker-compose exec -T db pg_isready -U postgres || echo "❌ PostgreSQL not responding"
	@echo ""
	@echo "📊 Prometheus:"
	@curl -s http://localhost:9090/-/healthy || echo "❌ Prometheus not responding"

# Run comprehensive tests
test:
	@echo "🧪 Testing Amazing Segmentation system..."
	@echo "⏳ Waiting for API to be ready..."
	@for i in $$(seq 1 30); do \
		if curl -s http://localhost:8080/health > /dev/null 2>&1; then \
			echo "✅ API is ready!"; \
			break; \
		fi; \
		echo "Attempt $$i/30..."; \
		sleep 2; \
	done
	@echo ""
	@echo "1. 🏠 Root endpoint..."
	@curl -s http://localhost:8080/ | jq '.' || echo "❌ Root endpoint failed"
	@echo ""
	@echo "2. 🩺 Health check..."
	@curl -s http://localhost:8080/health | jq '.' || echo "❌ Health check failed"
	@echo ""
	@echo "3. 📊 Segment profiles..."
	@curl -s http://localhost:8080/segments/profiles | jq '.' | head -20 || echo "❌ Segment profiles failed"
	@echo ""
	@echo "4. 📈 Metrics endpoint..."
	@curl -s http://localhost:8080/metrics | head -10 || echo "❌ Metrics failed"

# Run training pipeline
train:
	@echo "🎯 Running ETL + Training pipeline..."
	@if [ ! -f "data/raw/2019-Oct.csv.gz" ]; then \
		echo "❌ No training data found in data/raw/"; \
		echo "💡 For DEMO: Run 'make demo-data' to generate sample data"; \
		echo "📥 For REAL: Download data files from MSPR specification"; \
		exit 1; \
	fi
	python etl-pipeline.py
	python segmentation-model.py
	@echo "✅ Training completed! Models saved in results/"

# Retrain model only (skips ETL)
retrain-model:
	@echo "🧠 Retraining model using existing features..."
	@if [ ! -f "data/features/features.parquet" ]; then \
		echo "❌ Feature file not found at data/features/features.parquet"; \
		echo "💡 Run 'make train' first to generate features"; \
		exit 1; \
	fi
	python -u segmentation-model.py
	@echo "✅ Model retraining completed!"
				
# Generate demonstration data
demo-data:
	@echo "🎲 Generating demonstration data..."
	@if ! docker-compose ps db | grep -q "Up"; then \
		echo "❌ Database not running. Starting services..."; \
		$(MAKE) up; \
		sleep 10; \
	fi
	# Exécute le script DANS le conteneur, pas sur le Mac
	docker-compose exec segmentation-api python demo_data_generator.py
	@echo "✅ Demo data generated!"

# Setup Grafana dashboards automatically
setup-grafana:
	@echo "📊 Setting up Grafana dashboards..."
	@if ! docker-compose ps grafana | grep -q "Up"; then \
		echo "❌ Grafana not running. Starting services..."; \
		$(MAKE) up; \
		sleep 15; \
	fi
	docker-compose exec segmentation-api python grafana_setup.py \
	@echo "✅ Grafana dashboards configured!"
	@echo "🔗 Access: http://localhost:3001 (admin/admin123)"

# Test segment assignment with realistic example
assign:
	@echo "🔮 Testing segment assignment with realistic scenario..."
	@curl -X POST "http://localhost:8080/predict" \
		-H "Content-Type: application/json" \
		-d '{ \
			"user_id": "demo_premium_customer", \
			"events": [ \
				{"event_type": "view", "product_id": "premium_watch", "price": 299.99}, \
				{"event_type": "view", "product_id": "luxury_bag", "price": 450.00}, \
				{"event_type": "cart", "product_id": "premium_watch", "price": 299.99}, \
				{"event_type": "view", "product_id": "designer_shoes", "price": 180.00}, \
				{"event_type": "purchase", "product_id": "premium_watch", "price": 299.99}, \
				{"event_type": "view", "product_id": "premium_headphones", "price": 249.99}, \
				{"event_type": "cart", "product_id": "luxury_bag", "price": 450.00}, \
				{"event_type": "purchase", "product_id": "luxury_bag", "price": 450.00}, \
				{"event_type": "view", "product_id": "premium_perfume", "price": 120.00}, \
				{"event_type": "view", "product_id": "luxury_wallet", "price": 89.99}, \
				{"event_type": "cart", "product_id": "premium_headphones", "price": 249.99}, \
				{"event_type": "purchase", "product_id": "premium_headphones", "price": 249.99} \
			] \
		}' | jq '.'

# Show monitoring status
monitoring:
	@echo "📊 Amazing Segmentation - Monitoring Status"
	@echo "==========================================="
	@echo ""
	@echo "🐳 Docker Services:"
	@docker-compose ps || echo "  No containers running"
	@echo ""
	@echo "📊 Service Health:"
	@$(MAKE) health
	@echo ""
	@echo "💾 Available Models:"
	@ls -la results/*/models/*.pkl 2>/dev/null | tail -5 || echo "  No models found"
	@echo ""
	@echo "📈 Recent Predictions (if DB available):"
	@docker-compose exec -T db psql -U postgres -d amazing_db -c "SELECT segment_label, COUNT(*) FROM segmentation.customer_segments WHERE assigned_at >= NOW() - INTERVAL '1 hour' GROUP BY segment_label LIMIT 5;" 2>/dev/null || echo "  Database not accessible"

# Generate comprehensive project report
report:
	@echo "📊 Amazing Segmentation - Project Report"
	@echo "========================================"
	@echo "📅 Generated: $$(date)"
	@echo ""
	@echo "🔍 Project Status:"
	@echo "  - Models: $$(ls -la results/ 2>/dev/null | grep -c '^d') training runs completed"
	@echo "  - Docker images: $$(docker images | grep -c amazing) built"
	@echo "  - Services defined: $$(docker-compose config --services 2>/dev/null | wc -l)"
	@echo ""
	@echo "📁 Project Structure:"
	@find . -type d -name ".git" -prune -o -type d -print | head -15
	@echo ""
	@echo "📋 Recent Model Runs:"
	@ls -la results/ 2>/dev/null | head -10 || echo "  No results yet"
	@echo ""
	@echo "🐳 Docker Status:"
	@docker-compose ps 2>/dev/null || echo "  No containers running"
	@echo ""
	@echo "📊 System Resources:"
	@echo "  - Disk usage: $$(du -sh . 2>/dev/null || echo 'N/A')"
	@echo "  - Available space: $$(df -h . | tail -1 | awk '{print $$4}' || echo 'N/A')"

# Build standalone Docker image
docker-build:
	@echo "🐳 Building segmentation API Docker image..."
	docker build -t amazing-segmentation:latest .
	@echo "✅ Docker image built: amazing-segmentation:latest"

# Run standalone Docker container
docker-run:
	@echo "🚀 Running segmentation API in standalone mode..."
	@if [ ! -d "results" ] || [ -z "$$(find results -name "*.pkl" 2>/dev/null)" ]; then \
		echo "❌ Models not found. Run 'make train' or 'make demo-full' first"; \
		exit 1; \
	fi
	@LATEST_MODEL=$$(find results -name "models" -type d | head -1); \
	if [ -z "$$LATEST_MODEL" ]; then \
		echo "❌ No model directory found"; \
		exit 1; \
	fi; \
	echo "📦 Using models from: $$LATEST_MODEL"; \
	docker run -d --name amazing-api \
		-p 8080:8080 \
		-v "$$(pwd)/$$LATEST_MODEL:/app/models:ro" \
		-e MODEL_PATH=/app/models \
		amazing-segmentation:latest
	@echo "✅ API running at http://localhost:8080"

# Show current status with enhanced info
status:
	@echo "📊 Amazing Segmentation - Current Status"
	@echo "========================================"
	@echo "🐳 Docker containers:"
	@docker-compose ps 2>/dev/null || echo "  No containers running"
	@echo ""
	@echo "💾 Available models:"
	@ls -la results/*/models/*.pkl 2>/dev/null | tail -3 || echo "  No models found"
	@echo ""
	@echo "📡 Service status:"
	@if curl -s http://localhost:8080/health >/dev/null 2>&1; then \
		echo "  ✅ API: Operational"; \
	else \
		echo "  ❌ API: Not responding"; \
	fi
	@if curl -s http://localhost:3001/api/health >/dev/null 2>&1; then \
		echo "  ✅ Grafana: Operational"; \
	else \
		echo "  ❌ Grafana: Not responding"; \
	fi

airflow-up:
\tdocker compose up -d airflow-standalone

airflow-reload:
\t# Recharge les DAGs (webserver/scheduler tournent déjà)
\tdocker compose exec airflow-standalone bash -lc "airflow dags list"

airflow-trigger:
# Lance tout de suite un run manuel pour test
docker compose exec airflow-standalone bash -lc "airflow dags trigger monthly_segmentation"

# Show access information
show-access:
	@echo ""
	@echo "🔗 AMAZING SEGMENTATION - SERVICES ACCESS"
	@echo "=========================================="
	@echo "📊 API Segmentation:     http://localhost:8080"
	@echo "📖 API Documentation:    http://localhost:8080/docs"
	@echo "📈 Grafana Dashboards:   http://localhost:3001 (admin/admin123)"
	@echo "⚡ Airflow:              http://localhost:8081 (admin/admin123)"
	@echo "📉 Prometheus:           http://localhost:9090"
	@echo ""
	@echo "🎮 DEMO DASHBOARD:"
	@echo "   Run: make demo-dashboard"
	@echo "   URL: http://localhost:8502"
	@echo ""
	@echo "🧪 QUICK TESTS:"
	@echo "   Health: make health"
	@echo "   Predict: make assign" 
	@echo "   Full tests: python3 simple_test.py"
	@echo ""
	@echo "🎯 READY FOR SOUTENANCE!"
	@echo "=========================================="
