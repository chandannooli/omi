#!/bin/bash
cd /Users/chandannooli/Documents/dev/OMI/omi/backend
source venv/bin/activate
set -a
source .env
set +a
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
