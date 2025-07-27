#!/usr/bin/env python3
"""
Simple dual database migration script
Content data: Local PostgreSQL (5432)
Vector data: Docker pgvector (5433)
"""

import psycopg2
import logging
import sys
import os
from psycopg2.extras import RealDictCursor

# Logging setup
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def migrate_to_dual_database():
    """Migrate to dual database"""
    
    # Local PostgreSQL connection settings (content data)
    local_db_params = {
        'host': 'localhost',
        'port': 5432,
        'database': 'postgres',
        'user': 'postgres',
        'password': 'admin'
    }
    
    # Docker pgvector connection settings (vector data)  
    vector_db_params = {
        'host': 'localhost',
        'port': 5433,
        'database': 'mydb',
        'user': 'myuser',
        'password': 'mypassword'
    }
    
    try:
        logger.info("Starting dual database migration...")
        
        # 1. Query existing data from Docker pgvector
        with psycopg2.connect(**vector_db_params) as vector_conn:
            with vector_conn.cursor(cursor_factory=RealDictCursor) as cur:
                # Check existing tables
                cur.execute("""
                    SELECT table_name FROM information_schema.tables 
                    WHERE table_schema = 'public' AND table_name LIKE 'crypto_news%'
                """)
                tables = [row['table_name'] for row in cur.fetchall()]
                logger.info(f"Existing tables: {tables}")
                
                # Query existing data
                if 'crypto_news_raw' in tables and 'crypto_news' in tables:
                    cur.execute("""
                        SELECT cnr.*, cn.summary, cn.embedding
                        FROM crypto_news_raw cnr
                        LEFT JOIN crypto_news cn ON cn.raw_id = cnr.id
                        ORDER BY cnr.created_at DESC
                        LIMIT 10
                    """)
                elif 'crypto_news_raw' in tables:
                    cur.execute("""
                        SELECT * FROM crypto_news_raw
                        ORDER BY created_at DESC
                        LIMIT 10
                    """)
                else:
                    logger.error("No suitable source tables found")
                    return False
                    
                existing_data = cur.fetchall()
                
        logger.info(f"Found {len(existing_data)} records in Docker pgvector")
        
        if not existing_data:
            logger.warning("No data to migrate")
            return False
        
        # 2. Initialize local PostgreSQL database
        with psycopg2.connect(**local_db_params) as local_conn:
            with local_conn.cursor() as cur:
                # Create crypto_news_content table
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS crypto_news_content (
                        id SERIAL PRIMARY KEY,
                        title TEXT NOT NULL,
                        content TEXT NOT NULL,
                        url TEXT UNIQUE NOT NULL,
                        source TEXT,
                        published_date TIMESTAMP,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        keywords TEXT[],
                        sentiment VARCHAR(20),
                        raw_data JSONB
                    );
                """)
                
                # Create indexes
                cur.execute("CREATE INDEX IF NOT EXISTS idx_crypto_news_content_url ON crypto_news_content (url);")
                cur.execute("CREATE INDEX IF NOT EXISTS idx_crypto_news_content_published_date ON crypto_news_content (published_date DESC);")
                
                local_conn.commit()
                logger.info("Local PostgreSQL table created")
        
        # 3. Initialize Docker pgvector tables
        with psycopg2.connect(**vector_db_params) as vector_conn:
            with vector_conn.cursor() as cur:
                # Backup existing tables
                cur.execute("DROP TABLE IF EXISTS crypto_news_backup3;")
                if 'crypto_news' in tables:
                    cur.execute("CREATE TABLE crypto_news_backup3 AS SELECT * FROM crypto_news;")
                cur.execute("DROP TABLE IF EXISTS crypto_news_raw_backup3;")
                if 'crypto_news_raw' in tables:
                    cur.execute("CREATE TABLE crypto_news_raw_backup3 AS SELECT * FROM crypto_news_raw;")
                
                # Drop existing tables
                cur.execute("DROP TABLE IF EXISTS crypto_news CASCADE;")
                cur.execute("DROP TABLE IF EXISTS crypto_news_raw CASCADE;")
                
                # Ensure pgvector extension
                cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                
                # Create new vector table
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS crypto_news_vectors (
                        id SERIAL PRIMARY KEY,
                        content_id INTEGER NOT NULL,  -- reference to local postgres crypto_news_content.id
                        title TEXT NOT NULL,
                        summary TEXT NOT NULL,
                        url TEXT NOT NULL,
                        source TEXT,
                        published_date TIMESTAMP,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        keywords TEXT[],
                        sentiment VARCHAR(20),
                        embedding vector(384)
                    );
                """)
                
                # Create vector indexes
                cur.execute("""
                    CREATE INDEX IF NOT EXISTS idx_crypto_news_vectors_embedding 
                    ON crypto_news_vectors USING ivfflat (embedding vector_cosine_ops) 
                    WITH (lists = 100);
                """)
                
                cur.execute("CREATE INDEX IF NOT EXISTS idx_crypto_news_vectors_content_id ON crypto_news_vectors (content_id);")
                cur.execute("CREATE INDEX IF NOT EXISTS idx_crypto_news_vectors_published_date ON crypto_news_vectors (published_date DESC);")
                
                vector_conn.commit()
                logger.info("Docker pgvector table created")
        
        # 4. Data migration
        migrated_count = 0
        
        for data in existing_data:
            try:
                # 4-1. Store content data in local PostgreSQL
                with psycopg2.connect(**local_db_params) as local_conn:
                    with local_conn.cursor() as cur:
                        cur.execute("""
                            INSERT INTO crypto_news_content 
                            (title, content, url, source, published_date, keywords, sentiment, raw_data)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (url) DO NOTHING
                            RETURNING id
                        """, (
                            data.get('title', ''),
                            data.get('content', ''),
                            data.get('url', ''),
                            data.get('source', ''),
                            data.get('published_date'),
                            data.get('keywords', []),
                            data.get('sentiment', 'neutral'),
                            data.get('raw_data', {})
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
                
                # 4-2. Store vector data in Docker pgvector (only if summary and embedding exist)
                if data.get('summary') and data.get('embedding'):
                    with psycopg2.connect(**vector_db_params) as vector_conn:
                        with vector_conn.cursor() as cur:
                            cur.execute("""
                                INSERT INTO crypto_news_vectors 
                                (content_id, title, summary, url, source, published_date, 
                                 keywords, sentiment, embedding)
                                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            """, (
                                content_id,
                                data.get('title', ''),
                                data.get('summary', ''),
                                data.get('url', ''),
                                data.get('source', ''),
                                data.get('published_date'),
                                data.get('keywords', []),
                                data.get('sentiment', 'neutral'),
                                data.get('embedding')
                            ))
                            
                            vector_conn.commit()
                
                migrated_count += 1
                
                if migrated_count % 5 == 0:
                    logger.info(f"Migration progress: {migrated_count}/{len(existing_data)}")
                    
            except Exception as e:
                logger.error(f"Data migration failed ({data.get('url')}): {e}")
                continue
        
        # 5. Verify migration results
        with psycopg2.connect(**local_db_params) as local_conn:
            with local_conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM crypto_news_content")
                content_count = cur.fetchone()[0]
        
        with psycopg2.connect(**vector_db_params) as vector_conn:
            with vector_conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM crypto_news_vectors")
                vector_count = cur.fetchone()[0]
        
        logger.info("Dual database migration completed!")
        logger.info(f"Local PostgreSQL (content): {content_count} articles")
        logger.info(f"Docker pgvector (vectors): {vector_count} articles")
        
        return True
        
    except Exception as e:
        logger.error(f"Migration failed: {e}")
        return False

if __name__ == "__main__":
    print("=" * 60)
    print("Dual Database Migration")
    print("Content data: Local PostgreSQL (5432)")
    print("Vector data: Docker pgvector (5433)")
    print("=" * 60)
    
    print("\nWarning:")
    print("1. Local PostgreSQL must be running (port 5432)")
    print("2. Docker pgvector must be running (port 5433)")
    print("3. Check local PostgreSQL connection info:")
    print("   - User: postgres")
    print("   - Password: admin (modify in script if needed)")
    print("   - Database: postgres")
    
    response = input("\nDo you want to continue? (y/N): ")
    if response.lower() != 'y':
        print("Migration cancelled.")
        sys.exit(0)
    
    success = migrate_to_dual_database()
    
    if success:
        print("\nMigration completed successfully!")
        print("Now operating with dual database structure:")
        print("- Content data: Local PostgreSQL (5432)")
        print("- Vector data: Docker pgvector (5433)")
    else:
        print("\nMigration failed.")
        print("Check logs and resolve issues before retrying.")
        sys.exit(1)