# Paperflow — PDF Toolkit

A full-stack PDF workspace built with React, Vite and Python FastAPI.

## Features
- Merge multiple PDFs
- Compress PDF (raster-based, adjustable DPI and JPEG quality)
- Split PDFs into page-range files (ZIP)
- Extract or delete pages
- Reorder and rotate pages
- Resize to A4, A3, Letter or custom dimensions
- Export PDF pages as PNG/JPEG images (ZIP)
- Convert multiple images into a PDF

## Requirements
- Python 3.10+
- Node.js 18+

## Run locally

### 1. Start the API
```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
API docs: http://localhost:8000/docs

### 2. Start the frontend
In a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173.

## Notes
Page numbers are 1-based. Files are processed in memory and are not intentionally persisted. Compression rasterizes pages, so selectable/searchable text is not retained in compressed output. For production, add authentication, HTTPS, rate limits, malware scanning, request-size limits and monitoring.
