#!/bin/sh
set -e
python scripts/migrate_db.py upgrade
exec streamlit run app.py --server.port="${PORT:-8501}" --server.address=0.0.0.0 --server.headless=true
