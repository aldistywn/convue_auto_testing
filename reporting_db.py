import mysql.connector
import os
import json
from datetime import datetime


# ==============================
# DATABASE CONFIG
# ==============================

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "automation_reporting")
DB_PORT = int(os.getenv("DB_PORT", 3308))


# ==============================
# CONNECTION HELPER
# ==============================

def get_connection():
    return mysql.connector.connect(
        host=DB_HOST,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
        port=DB_PORT
    )


# ==============================
# INIT DB (Optional)
# ==============================

def init_db():
    # Tables are assumed to be created manually
    pass


# ==============================
# INSERT TEST RUN
# ==============================

def insert_test_result(
    test_name,
    status,
    total_api,
    validated_api,
    duration,
    error_message
):

    conn = get_connection()
    cursor = conn.cursor()

    try:
        query = """
            INSERT INTO test_runs
            (
                test_name,
                status,
                total_api,
                validated_api,
                duration,
                error_message,
                screenshot_path,
                video_path,
                created_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """

        values = (
            test_name,
            status,
            total_api,
            validated_api,
            duration,
            error_message,
            None,   # screenshot_path (initially null)
            None,   # video_path (initially null)
            datetime.now()
        )

        cursor.execute(query, values)
        conn.commit()

        return cursor.lastrowid

    finally:
        cursor.close()
        conn.close()


# ==============================
# UPDATE TEST RUN
# ==============================

def update_test_result(
    test_run_id,
    status,
    total_api,
    validated_api,
    duration,
    error_message,
    screenshot_path=None,
    video_path=None
):

    conn = get_connection()
    cursor = conn.cursor()

    try:
        query = """
            UPDATE test_runs
            SET status = %s,
                total_api = %s,
                validated_api = %s,
                duration = %s,
                error_message = %s,
                screenshot_path = %s,
                video_path = %s
            WHERE id = %s
        """

        values = (
            status,
            total_api,
            validated_api,
            duration,
            error_message,
            screenshot_path,
            video_path,
            test_run_id
        )

        cursor.execute(query, values)
        conn.commit()

    finally:
        cursor.close()
        conn.close()


# ==============================
# INSERT API VALIDATION
# ==============================

def insert_api_validation(
    test_run_id,
    api_name,
    status,
    message,
    response_json=None,
    duration=None
):

    conn = get_connection()
    cursor = conn.cursor()

    try:
        query = """
            INSERT INTO api_validations
            (
                test_run_id,
                api_name,
                status,
                message,
                response_json,
                duration,
                created_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """

        values = (
            test_run_id,
            api_name,
            status,
            message,
            json.dumps(response_json) if response_json else None,
            duration,
            datetime.now()
        )

        cursor.execute(query, values)
        conn.commit()

    finally:
        cursor.close()
        conn.close()