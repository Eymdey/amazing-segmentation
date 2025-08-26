from airflow import DAG
from airflow.operators.bash import BashOperator
from datetime import datetime
with DAG(dag_id="hello_test", start_date=datetime(2025,1,1), schedule_interval=None, catchup=False):
    BashOperator(task_id="echo_ok", bash_command="echo OK")
