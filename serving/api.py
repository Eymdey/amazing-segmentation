# serving/api.py

"""
API de Serving avec PostgreSQL pour Segmentation Client Amazing
FastAPI + PostgreSQL direct (sans Supabase pour éviter les conflits)
Version corrigée avec gestion des métriques Prometheus
"""

import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from contextlib import asynccontextmanager
import hashlib
import psycopg2
from psycopg2.extras import Json, RealDictCursor

import joblib
import numpy as np
import uvicorn
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator, ConfigDict
from prometheus_client import Counter, Histogram, generate_latest, REGISTRY, CollectorRegistry
import redis

# ============================================================================
# Configuration
# ============================================================================

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class Config:
    # Configuration pour PostgreSQL direct au lieu de Supabase
    DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:your-super-secret-password@db:5432/amazing_db")
    MODEL_PATH = os.getenv("MODEL_PATH", "/app/models")
    SALT = os.getenv("HASH_SALT", "AmazingSecretSalt2024!@#")
    REDIS_HOST = os.getenv("REDIS_HOST", "redis")
    REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
    CACHE_TTL = int(os.getenv("CACHE_TTL", "3600"))
    USE_CACHE = os.getenv("USE_CACHE", "true").lower() == "true"
    PORT = int(os.getenv("PORT", "8080"))
    ENV = os.getenv("ENV", "production")

config = Config()

# ============================================================================
# Métriques Prometheus (avec gestion des doublons)
# ============================================================================

def create_metrics():
    """Crée ou récupère les métriques Prometheus en évitant les doublons"""
    try:
        # Nettoyer le registry par précaution
        collectors_to_remove = []
        for collector in REGISTRY._collector_to_names:
            if any('segmentation_' in name for name in REGISTRY._collector_to_names[collector]):
                collectors_to_remove.append(collector)
        
        for collector in collectors_to_remove:
            try:
                REGISTRY.unregister(collector)
            except KeyError:
                pass
        
        # Créer les nouvelles métriques
        prediction_counter = Counter('segmentation_predictions_total', 'Total predictions')
        prediction_latency = Histogram('segmentation_prediction_duration_seconds', 'Prediction latency')
        error_counter = Counter('segmentation_errors_total', 'Total errors', ['error_type'])
        
        logger.info("✅ Prometheus metrics created successfully")
        return prediction_counter, prediction_latency, error_counter
        
    except Exception as e:
        logger.warning(f"⚠️ Failed to create Prometheus metrics: {e}")
        # Créer des métriques factices si Prometheus échoue
        class DummyMetric:
            def inc(self): pass
            def time(self): return self
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def labels(self, **kwargs): return self
        
        dummy = DummyMetric()
        return dummy, dummy, dummy

# Initialiser les métriques
prediction_counter, prediction_latency, error_counter = create_metrics()

# ============================================================================
# Database Manager (PostgreSQL direct)
# ============================================================================

class DatabaseManager:
    def __init__(self):
        self.conn_str = config.DATABASE_URL
        self._connection = None

    def get_conn(self):
        if self._connection is None or self._connection.closed:
            try:
                self._connection = psycopg2.connect(self.conn_str)
                self._connection.autocommit = True
                logger.info("✅ Database connection established")
            except Exception as e:
                logger.error(f"❌ Failed to connect to database: {e}")
                raise
        return self._connection

    async def health_check(self) -> bool:
        try:
            conn = self.get_conn()
            cur = conn.cursor()
            cur.execute("SELECT 1")
            result = cur.fetchone()
            cur.close()
            return result is not None
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return False

    def get_segment_definitions(self) -> Dict[int, Dict]:
        """Récupère les définitions de segments depuis la base"""
        try:
            conn = self.get_conn()
            cur = conn.cursor(cursor_factory=RealDictCursor)
            cur.execute("SELECT * FROM segmentation.segment_definitions WHERE is_active = true")
            rows = cur.fetchall()
            cur.close()
            
            definitions = {}
            for row in rows:
                definitions[row['segment_id']] = dict(row)
            
            logger.info(f"✅ Loaded {len(definitions)} segment definitions from database")
            return definitions
        except Exception as e:
            logger.error(f"❌ Failed to load segment definitions: {e}")
            # Retourner des définitions par défaut si la base échoue
            return {
                0: {'segment_id': 0, 'segment_label': '🎯 Chasseurs de Promos', 'segment_description': 'Clients sensibles aux prix'},
                1: {'segment_id': 1, 'segment_label': '💎 Premium Loyaux', 'segment_description': 'Clients haute valeur'},
                2: {'segment_id': 2, 'segment_label': '🔄 Explorateurs', 'segment_description': 'Diversité catégories'},
                3: {'segment_id': 3, 'segment_label': '⚡ Flash Buyers', 'segment_description': 'Achat impulsif'},
                4: {'segment_id': 4, 'segment_label': '📱 Mobile First', 'segment_description': 'Usage mobile dominant'}
            }

db_manager = DatabaseManager()

class ModelManager:
    def __init__(self):
        self.scaler = None
        self.pca = None
        self.classifier = None
        self.metadata = None
        self.redis_client = None
        self.feature_names = None
        self.segment_definitions = {}

    def load_models(self):
        try:
            model_path = Path(config.MODEL_PATH)
            
            # Vérifier que les fichiers existent
            required_files = ['scaler.pkl', 'pca.pkl', 'classifier.pkl', 'metadata.json']
            missing_files = []
            
            for file in required_files:
                if not (model_path / file).exists():
                    missing_files.append(file)
            
            if missing_files:
                logger.warning(f"⚠️ Missing model files: {missing_files}")
                logger.warning("🎯 Run 'make train' to generate models")
                # Créer des modèles factices pour éviter le crash
                self._create_dummy_models()
                return
            
            self.scaler = joblib.load(model_path / "scaler.pkl")
            self.pca = joblib.load(model_path / "pca.pkl")
            self.classifier = joblib.load(model_path / "classifier.pkl")
            with open(model_path / "metadata.json", "r") as f:
                self.metadata = json.load(f)
                self.feature_names = self.metadata["feature_names"]
            logger.info(f"✅ Models loaded from {model_path} (Version: {self.metadata['version']})")
            
        except Exception as e:
            logger.error(f"❌ Failed to load models: {e}")
            logger.warning("🔄 Creating dummy models to prevent crash")
            self._create_dummy_models()

    def _create_dummy_models(self):
        """Crée des modèles factices pour éviter les crashes"""
        from sklearn.preprocessing import StandardScaler
        from sklearn.decomposition import PCA
        from sklearn.dummy import DummyClassifier
        import numpy as np
        
        self.scaler = StandardScaler()
        self.pca = PCA(n_components=5)
        self.classifier = DummyClassifier(strategy='constant', constant=0)
        
        # Fit avec des données factices
        dummy_data = np.random.rand(100, 10)
        self.scaler.fit(dummy_data)
        self.pca.fit(dummy_data)
        self.classifier.fit(dummy_data, np.zeros(100))
        
        self.metadata = {
            "version": "dummy-v1.0.0",
            "feature_names": [f"feature_{i}_mean" for i in range(10)]
        }
        self.feature_names = self.metadata["feature_names"]
        
        logger.info("✅ Dummy models created successfully")

    def load_segment_definitions(self):
        """Charge les définitions depuis la base de données"""
        self.segment_definitions = db_manager.get_segment_definitions()

    def init_cache(self):
        if not config.USE_CACHE:
            logger.info("Cache disabled")
            return
        try:
            self.redis_client = redis.Redis(host=config.REDIS_HOST, port=config.REDIS_PORT, decode_responses=True, socket_connect_timeout=2)
            self.redis_client.ping()
            logger.info("✅ Redis cache connected")
        except Exception as e:
            logger.warning(f"⚠️ Redis connection failed: {e}. Running without cache.")
            self.redis_client = None

    def hash_user_id(self, user_id: str) -> str:
        return hashlib.sha256(f"{user_id}{config.SALT}".encode()).hexdigest()

    def compute_features_from_events(self, events: List[Dict[str, Any]]) -> Tuple[Dict[str, float], np.ndarray]:
        features_dict = {
            'total_events_mean': len(events),
            'view_count_mean': sum(1 for e in events if e.get('event_type') == 'view'),
            'cart_count_mean': sum(1 for e in events if e.get('event_type') == 'cart'),
            'purchase_count_mean': sum(1 for e in events if e.get('event_type') == 'purchase'),
            'unique_products_purchased_mean': len(set(e.get('product_id') for e in events if e.get('event_type') == 'purchase')),
            'avg_viewed_price_mean': float(np.mean([e.get('price', 0) for e in events if e.get('price') is not None and e.get('price') > 0])) if any(e.get('price', 0) > 0 for e in events) else 0,
        }
        
        # Calcul du taux de conversion
        if features_dict['total_events_mean'] > 0:
            features_dict['conversion_rate_mean'] = features_dict['purchase_count_mean'] / features_dict['total_events_mean']
        else:
            features_dict['conversion_rate_mean'] = 0
        
        # Padding pour correspondre aux features attendues
        feature_vector = np.zeros(len(self.feature_names))
        for i, fname in enumerate(self.feature_names):
            if i < len(feature_vector):
                feature_vector[i] = features_dict.get(fname, 0)
                
        return features_dict, feature_vector.reshape(1, -1)

    def predict(self, user_events: "UserEvents") -> "PredictionResponse":
        try:
            with prediction_latency.time():
                user_hash = self.hash_user_id(user_events.user_id)
                if self.redis_client and (cached := self.redis_client.get(f"segment:{user_hash}")):
                    logger.info(f"Cache hit for user {user_hash[:8]}...")
                    return PredictionResponse(**json.loads(cached))

                features_dict, feature_vector = self.compute_features_from_events(user_events.events)
                features_scaled = self.scaler.transform(feature_vector)
                features_pca = self.pca.transform(features_scaled)
                
                segment_id = int(self.classifier.predict(features_pca)[0])
                
                # Gérer les probabilities pour les modèles dummy
                try:
                    probabilities = self.classifier.predict_proba(features_pca)[0]
                    confidence = float(np.max(probabilities))
                except:
                    confidence = 0.5  # Valeur par défaut pour les modèles dummy
                
                segment_info = self.segment_definitions.get(segment_id, {'segment_label': f'Segment {segment_id}'})

                response = PredictionResponse(
                    user_hash=user_hash,
                    segment_id=segment_id,
                    segment_label=segment_info['segment_label'],
                    confidence=confidence,
                    features=features_dict,
                    assigned_at=datetime.now().isoformat(),
                    ml_model_version=self.metadata["version"]
                )

                if self.redis_client:
                    self.redis_client.setex(f"segment:{user_hash}", config.CACHE_TTL, response.model_dump_json())
                
                prediction_counter.inc()
                return response
                
        except Exception as e:
            error_counter.labels(error_type="prediction").inc()
            logger.error(f"Prediction error: {e}")
            raise

model_manager = ModelManager()

# ============================================================================
# Pydantic Models (corrigés pour V2)
# ============================================================================
class UserEvents(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    
    user_id: str = Field(..., description="User identifier")
    events: List[Dict[str, Any]] = Field(..., description="List of user events")
    
    @field_validator('events')
    @classmethod
    def validate_events(cls, v):
        if len(v) < 10: 
            raise ValueError("Minimum 10 events required for segmentation")
        return v

class PredictionResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    
    user_hash: str
    segment_id: int
    segment_label: str
    confidence: float
    features: Dict[str, float]
    assigned_at: str
    ml_model_version: str

class HealthResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    
    status: str
    timestamp: str
    ml_model_loaded: bool
    database_connected: bool
    cache_connected: bool

# ============================================================================
# FastAPI Application
# ============================================================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("🚀 Starting Amazing Segmentation Service...")
    
    try:
        model_manager.load_models()
        model_manager.load_segment_definitions()
        model_manager.init_cache()
        logger.info("✅ Service ready!")
    except Exception as e:
        logger.error(f"❌ Service startup error: {e}")
        logger.warning("⚠️ Service starting in degraded mode")
    
    yield
    
    logger.info("👋 Shutting down...")
    if model_manager.redis_client: 
        model_manager.redis_client.close()

app = FastAPI(title="Amazing Customer Segmentation API", version="1.2.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

# ============================================================================
# Helper Functions
# ============================================================================
def save_prediction_to_database(prediction: PredictionResponse):
    try:
        conn = db_manager.get_conn()
        cur = conn.cursor()
        # Utilisation de la fonction SQL d'assignation
        cur.execute(
            "SELECT segmentation.assign_segment(%s, %s, %s, %s, %s, %s);",
            (
                prediction.user_hash,
                prediction.segment_id,
                prediction.confidence,
                Json(prediction.features),
                int(prediction.features.get('total_events_mean', 10)),
                prediction.ml_model_version
            )
        )
        result = cur.fetchone()
        cur.close()
        logger.info(f"✅ Saved prediction for {prediction.user_hash[:8]}... to Database (ID: {result[0] if result else 'N/A'})")
    except Exception as e:
        error_counter.labels(error_type="database").inc()
        logger.error(f"❌ Failed to save to Database: {e}")

# ============================================================================
# API Endpoints
# ============================================================================
@app.get("/", tags=["General"])
async def root():
    return {"service": "Amazing Customer Segmentation", "version": "1.2.0", "status": "operational"}

@app.get("/health", response_model=HealthResponse, tags=["Monitoring"])
async def health_check():
    db_connected = await db_manager.health_check()
    cache_connected = model_manager.redis_client.ping() if model_manager.redis_client else False
    ml_model_loaded = model_manager.classifier is not None
    api_status = "healthy" if all([ml_model_loaded, db_connected]) else "degraded"
    
    return HealthResponse(
        status=api_status,
        timestamp=datetime.now().isoformat(),
        ml_model_loaded=ml_model_loaded,
        database_connected=db_connected,
        cache_connected=cache_connected
    )

@app.post("/predict", response_model=PredictionResponse, tags=["Prediction"])
async def predict_segment(request: UserEvents, background_tasks: BackgroundTasks, save_to_db: bool = True):
    try:
        response = model_manager.predict(request)
        if save_to_db:
            background_tasks.add_task(save_prediction_to_database, response)
        return response
    except ValueError as e:
        error_counter.labels(error_type="validation").inc()
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        error_counter.labels(error_type="prediction").inc()
        logger.error(f"Prediction error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error")

@app.get("/segments/profiles", tags=["Segments"])
async def get_segment_profiles():
    if not model_manager.segment_definitions:
        raise HTTPException(status_code=503, detail="Segment profiles not loaded")
    return list(model_manager.segment_definitions.values())

@app.get("/metrics", tags=["Monitoring"])
async def metrics():
    try:
        return generate_latest()
    except Exception as e:
        logger.error(f"Failed to generate metrics: {e}")
        return "# Metrics temporarily unavailable\n"

# ============================================================================
# Main Entry Point
# ============================================================================
if __name__ == "__main__":
    log_level = "debug" if config.ENV == "development" else "info"

    uvicorn.run(
        "serving.api:app",
        host="0.0.0.0",
        port=config.PORT,
        log_level=log_level,
        reload=(config.ENV == "development")
    )