#!/usr/bin/env python3
"""
Check current data structure in Docker pgvector
"""

import psycopg2
import logging
import json
from psycopg2.extras import RealDictCursor

# Logging setup
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def check_data_structure():
    """Check current data structure"""
    
    # Docker pgvector connection settings
    vector_db_params = {
        'host': 'localhost',
        'port': 5433,
        'database': 'mydb',
        'user': 'myuser',
        'password': 'mypassword'
    }
    
    try:
        with psycopg2.connect(**vector_db_params) as vector_conn:
            with vector_conn.cursor(cursor_factory=RealDictCursor) as cur:
                # Check existing tables
                cur.execute("""
                    SELECT table_name FROM information_schema.tables 
                    WHERE table_schema = 'public' AND table_name LIKE 'crypto_news%'
                """)
                tables = [row['table_name'] for row in cur.fetchall()]
                logger.info(f"Available tables: {tables}")
                
                # Check crypto_news_raw structure
                if 'crypto_news_raw' in tables:
                    cur.execute("SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'crypto_news_raw'")
                    columns = cur.fetchall()
                    logger.info(f"crypto_news_raw columns: {columns}")
                    
                    # Get sample data
                    cur.execute("SELECT * FROM crypto_news_raw LIMIT 1")
                    sample_raw = cur.fetchone()
                    if sample_raw:
                        logger.info(f"Sample crypto_news_raw data types: {[(k, type(v)) for k, v in sample_raw.items()]}")
                
                # Check crypto_news structure
                if 'crypto_news' in tables:
                    cur.execute("SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'crypto_news'")
                    columns = cur.fetchall()
                    logger.info(f"crypto_news columns: {columns}")
                    
                    # Get sample data
                    cur.execute("SELECT * FROM crypto_news LIMIT 1")
                    sample = cur.fetchone()
                    if sample:
                        logger.info(f"Sample crypto_news data types: {[(k, type(v)) for k, v in sample.items()]}")
                
                # Check if there's a relationship
                if 'crypto_news_raw' in tables and 'crypto_news' in tables:
                    cur.execute("""
                        SELECT COUNT(*) as total_raw,
                               (SELECT COUNT(*) FROM crypto_news) as total_summary
                        FROM crypto_news_raw
                    """)
                    counts = cur.fetchone()
                    logger.info(f"Data counts - Raw: {counts['total_raw']}, Summary: {counts['total_summary']}")
                
                # Get backup table structure if exists
                if 'crypto_news_backup3' in tables:
                    cur.execute("SELECT * FROM crypto_news_backup3 LIMIT 1")
                    backup_sample = cur.fetchone()
                    if backup_sample:
                        logger.info(f"Backup table sample: {list(backup_sample.keys())}")
                        
    except Exception as e:
        logger.error(f"Check failed: {e}")
        return False
    
    return True

if __name__ == "__main__":
    check_data_structure()