#!/usr/bin/env python3
"""
Fix migration using backup data
"""

import psycopg2
import logging
import json
from psycopg2.extras import RealDictCursor

# Logging setup
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def fix_migration():
    """Fix migration using backup data"""
    
    # Local PostgreSQL connection settings
    local_db_params = {
        'host': 'localhost',
        'port': 5432,
        'database': 'postgres',
        'user': 'postgres',
        'password': 'admin'
    }
    
    # Docker pgvector connection settings
    vector_db_params = {
        'host': 'localhost',
        'port': 5433,
        'database': 'mydb',
        'user': 'myuser',
        'password': 'mypassword'
    }
    
    try:
        # 1. Get data from backup tables
        with psycopg2.connect(**vector_db_params) as vector_conn:
            with vector_conn.cursor(cursor_factory=RealDictCursor) as cur:
                # Get data from backup tables
                cur.execute("""
                    SELECT cnr.*, cn.summary, cn.embedding
                    FROM crypto_news_raw_backup3 cnr
                    LEFT JOIN crypto_news_backup3 cn ON cn.raw_id = cnr.id
                    ORDER BY cnr.created_at DESC
                    LIMIT 20
                """)
                backup_data = cur.fetchall()
                
        logger.info(f"Found {len(backup_data)} records in backup tables")
        
        if not backup_data:
            logger.error("No backup data found")
            return False
        
        # 2. Migrate data properly
        migrated_count = 0
        
        for data in backup_data:
            try:
                # Handle raw_data properly - convert dict to JSON string
                raw_data_json = '{}'
                if data.get('raw_data'):
                    if isinstance(data['raw_data'], dict):
                        raw_data_json = json.dumps(data['raw_data'])
                    else:
                        raw_data_json = str(data['raw_data'])
                
                # 2-1. Store content data in local PostgreSQL
                with psycopg2.connect(**local_db_params) as local_conn:
                    with local_conn.cursor() as cur:
                        cur.execute("""
                            INSERT INTO crypto_news_content 
                            (title, content, url, source, published_date, keywords, sentiment, raw_data)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                            ON CONFLICT (url) DO NOTHING
                            RETURNING id
                        """, (
                            data.get('title', ''),
                            data.get('content', ''),
                            data.get('url', ''),
                            data.get('source', ''),
                            data.get('published_date'),
                            data.get('keywords', []) if data.get('keywords') else [],
                            data.get('sentiment', 'neutral'),
                            raw_data_json
                        ))
                        
                        result = cur.fetchone()
                        if not result:
                            # If not inserted due to conflict, get existing ID
                            cur.execute("SELECT id FROM crypto_news_content WHERE url = %s", (data.get('url'),))
                            result = cur.fetchone()
                        
                        if result:
                            content_id = result[0]
                        else:
                            logger.warning(f"Failed to store content data: {data.get('url')}")
                            continue
                        
                        local_conn.commit()
                
                # 2-2. Store vector data in Docker pgvector (only if summary and embedding exist)
                if data.get('summary') and data.get('embedding'):
                    with psycopg2.connect(**vector_db_params) as vector_conn:
                        with vector_conn.cursor() as cur:
                            cur.execute("""
                                INSERT INTO crypto_news_vectors 
                                (content_id, title, summary, url, source, published_date, 
                                 keywords, sentiment, embedding)
                                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                                ON CONFLICT DO NOTHING
                            """, (
                                content_id,
                                data.get('title', ''),
                                data.get('summary', ''),
                                data.get('url', ''),
                                data.get('source', ''),
                                data.get('published_date'),
                                data.get('keywords', []) if data.get('keywords') else [],
                                data.get('sentiment', 'neutral'),
                                data.get('embedding')
                            ))
                            
                            vector_conn.commit()
                
                migrated_count += 1
                
                if migrated_count % 5 == 0:
                    logger.info(f"Migration progress: {migrated_count}/{len(backup_data)}")
                    
            except Exception as e:
                logger.error(f"Data migration failed ({data.get('url')}): {e}")
                continue
        
        # 3. Verify results
        with psycopg2.connect(**local_db_params) as local_conn:
            with local_conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM crypto_news_content")
                content_count = cur.fetchone()[0]
        
        with psycopg2.connect(**vector_db_params) as vector_conn:
            with vector_conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM crypto_news_vectors")
                vector_count = cur.fetchone()[0]
        
        logger.info("Fixed migration completed!")
        logger.info(f"Local PostgreSQL (content): {content_count} articles")
        logger.info(f"Docker pgvector (vectors): {vector_count} articles")
        
        return True
        
    except Exception as e:
        logger.error(f"Fix migration failed: {e}")
        return False

if __name__ == "__main__":
    print("Fixing migration with backup data...")
    success = fix_migration()
    
    if success:
        print("Migration fix completed successfully!")
    else:
        print("Migration fix failed.")