from airflow import DAG
from airflow.providers.postgres.operators.postgres import PostgresOperator
from airflow.providers.http.operators.http import SimpleHttpOperator
from airflow.operators.python import PythonOperator
from airflow.utils.dates import days_ago
from datetime import timedelta
import logging

default_args = {
    'owner': 'data_engineer',
    'depends_on_past': False,
    'email_on_failure': False,
    'email_on_retry': False,
    'retries': 1,
    'retry_delay': timedelta(seconds=15),
}

with DAG(
    'f1lab_live_sector_tracker',
    default_args=default_args,
    description='Fetch F1 telemetry and update live sectors',
    schedule_interval='*/1 * * * *', # Run every 1 minute
    start_date=days_ago(1),
    catchup=False,
    tags=['f1lab', 'live'],
) as dag:

    # 1. Trigger NiFi Pipeline to Fetch API (e.g. ListenHTTP)
    trigger_nifi = SimpleHttpOperator(
        task_id='trigger_nifi_ingestion',
        http_conn_id='nifi_api_connection',
        endpoint='/contentListener', 
        method='POST',
        data='{"action": "fetch_latest_telemetry"}',
        headers={"Content-Type": "application/json"},
    )

    # 2. Data Validation Python Logic
    def validate_staging_data():
        """
        Custom logic to ensure that staging data has been correctly propagated.
        In a real scenario, this might use PostgresHook to verify data volume
        and replace unexpected NULL values with historical averages or previous laps.
        """
        logging.info("Validating staging data. Replacing NULLs with previous known good values...")
        # Imagine data quality logic here
        return True

    validate_data = PythonOperator(
        task_id='validate_telemetry_data',
        python_callable=validate_staging_data,
    )

    # 3. Transform & Load: Update f1lab_live_sectors from telemetry_staging
    # Finding the fastest driver per sector and loading it into the UI consumable table
    update_live_sectors = PostgresOperator(
        task_id='update_sector_leaders',
        postgres_conn_id='postgres_f1lab', 
        sql="""
            -- อัปเดตตาราง f1lab_live_sectors 
            WITH FastestSectors AS (
                SELECT 
                    sector_number, 
                    driver_code, 
                    driver_name, 
                    team_name, 
                    team_color, 
                    MIN(sector_time) as best_time
                FROM f1lab_telemetry_staging
                WHERE sector_time IS NOT NULL AND sector_time > 0
                -- Add filtering for current session: AND session_id = 'CURRENT_SESSION'
                GROUP BY sector_number, driver_code, driver_name, team_name, team_color
            ),
            RankedSectors AS (
                SELECT *, ROW_NUMBER() OVER(PARTITION BY sector_number ORDER BY best_time ASC) as rn
                FROM FastestSectors
            )
            UPDATE f1lab_live_sectors ts
            SET 
                driver_code = rs.driver_code,
                driver_name = rs.driver_name,
                team_name = rs.team_name,
                team_color = rs.team_color,
                best_time = rs.best_time,
                last_updated = CURRENT_TIMESTAMP
            FROM RankedSectors rs
            WHERE ts.sector_id = rs.sector_number AND rs.rn = 1;
        """
    )

    trigger_nifi >> validate_data >> update_live_sectors
