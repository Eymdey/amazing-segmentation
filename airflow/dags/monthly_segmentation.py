from datetime import datetime
import os
from docker.types import Mount
from airflow import DAG
from airflow.providers.docker.operators.docker import DockerOperator

# --------- Paramètres ---------
# Chemin absolu host (doit exister sur ta machine)
HOST_DIR = os.environ.get("HOST_PROJECT_DIR", "/ABSOLUTE/PATH/TO/PROJECT")
DB_URL = "postgresql://postgres:your-super-secret-password@db:5432/amazing_db"
NETWORK = "segmentation-network"

default_args = {
    "owner": "amazing-segmentation",
    "depends_on_past": False,
    "retries": 0,
}

with DAG(
    dag_id="monthly_segmentation",
    description="ETL + Training mensuels pour la segmentation",
    default_args=default_args,
    start_date=datetime(2025, 1, 1),
    schedule_interval="0 6 1 * *",   # mensuel, 06:00
    catchup=False,
    tags=["segmentation", "monthly", "demo"],
) as dag:

    etl = DockerOperator(
        task_id="etl",
        image="amazing-etl:latest",
        api_version="auto",
        auto_remove=True,
        command="python /app/etl-pipeline.py",
        environment={
            "DATABASE_URL": DB_URL,
            "PYTHONPATH": "/app",
            # ↓ Limiter le parallélisme interne pour réduire les pics mémoire/CPU
            "POLARS_MAX_THREADS": "4",         # si tu utilises Polars
            "OMP_NUM_THREADS": "1",            # libs BLAS
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            # Optionnel (pandas 2.x + pyarrow)
            "PANDAS_BACKEND": "pyarrow"
        },
        docker_url="unix://var/run/docker.sock",
        network_mode=NETWORK,
        mount_tmp_dir=False,
        mounts=[
            Mount(target="/app/data", source=f"{HOST_DIR}/data", type="bind", read_only=False),
            Mount(target="/app/results", source=f"{HOST_DIR}/results", type="bind", read_only=False),
            Mount(target="/app/etl-pipeline.py", source=f"{HOST_DIR}/etl-pipeline.py", type="bind", read_only=True),
        ],
        # ← Ajoute ces deux lignes :
        mem_limit="6g",            # alloue plus de RAM au conteneur
        shm_size=1 * 1024 * 1024 * 1024,  # 1 GiB de /dev/shm (parsing/joins volumineux)
    )

    train = DockerOperator(
        task_id="train_model",
        image="amazing-etl:latest",
        api_version="auto",
        auto_remove=True,
        command="python /app/segmentation-model.py",
        environment={
            "DATABASE_URL": DB_URL,
            "PYTHONPATH": "/app",
            # ↓ Limiter le parallélisme interne pour réduire les pics mémoire/CPU
            "POLARS_MAX_THREADS": "4",         # si tu utilises Polars
            "OMP_NUM_THREADS": "1",            # libs BLAS
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            # Optionnel (pandas 2.x + pyarrow)
            "PANDAS_BACKEND": "pyarrow"
        },
        docker_url="unix://var/run/docker.sock",
        network_mode=NETWORK,
        mount_tmp_dir=False,
        mounts=[
            Mount(target="/app/data", source=f"{HOST_DIR}/data", type="bind", read_only=False),
            Mount(target="/app/results", source=f"{HOST_DIR}/results", type="bind", read_only=False),
            Mount(target="/app/segmentation-model.py", source=f"{HOST_DIR}/segmentation-model.py", type="bind", read_only=True),
        ],
        # ← Ajoute ces deux lignes :
        mem_limit="6g",            # alloue plus de RAM au conteneur
        shm_size=1 * 1024 * 1024 * 1024,  # 1 GiB de /dev/shm (parsing/joins volumineux)
    )

    etl >> train
