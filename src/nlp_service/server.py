"""
SFi Python NLP & Geoparsing Microservice (FastAPI)
Exposes REST endpoints for Machine Translation, Dual-Track NER, Fusion, and Geocoding.
"""

import os
import sys
from pathlib import Path
from typing import List, Optional
from pydantic import BaseModel
from fastapi import FastAPI, APIRouter, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware

# Setup sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.nlp_service.db import fetch_scraped_articles, fetch_article_by_id
from src.nlp_service.processor import (
    translate_article_step,
    extract_and_geocode_step,
    process_full_pipeline
)

app = FastAPI(
    title="SFi NLP & Geoparsing Microservice",
    description="Microservice for Thai-to-English translation, Dual-Track NER, Hierarchical Fusion, and OSM Geocoding",
    version="1.0.0"
)

# Enable CORS for Admin Service & Dashboard
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class BatchProcessRequest(BaseModel):
    article_ids: Optional[List[int]] = None
    process_all_scraped: bool = False
    limit: int = 20


nlp_router = APIRouter(prefix="/nlp")


@nlp_router.get("/health")
def health_check():
    """Health check endpoint."""
    import torch
    from src.nlp_service.processor import get_geocode_cache
    cache = get_geocode_cache()
    return {
        "status": "OK",
        "service": "SFi-nlp-service",
        "cuda_available": torch.cuda.is_available(),
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "models": {
            "translation": "facebook/nllb-200-distilled-1.3B",
            "ner": "dslim/bert-base-NER + thai_gazetteer",
            "geocoder": "OSM Nominatim (Hierarchical)",
            "geocoder_cache_entries": len(cache) if cache else 16522
        }
    }


@nlp_router.post("/translate/{article_id}")
def run_translation(article_id: int):
    """
    Step 1: Run Preprocessing & NLLB Machine Translation for single article.
    """
    try:
        result = translate_article_step(article_id)
        return {
            "success": True,
            "message": f"Article #{article_id} translated successfully",
            "data": result
        }
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Translation failed: {str(e)}")


@nlp_router.post("/extract/{article_id}")
def run_extraction_and_geocoding(article_id: int):
    """
    Step 2: Run Dual-Track NER, Hierarchical Fusion, and OSM Geocoding for single article.
    """
    try:
        result = extract_and_geocode_step(article_id)
        return {
            "success": True,
            "message": f"Article #{article_id} NER & Geocoding completed",
            "data": result
        }
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Extraction & Geocoding failed: {str(e)}")


@nlp_router.post("/process-full/{article_id}")
def run_full_pipeline_single(article_id: int):
    """
    Run Complete End-to-End Pipeline (Translate -> NER -> Geocode) for single article.
    """
    try:
        result = process_full_pipeline(article_id)
        return result
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        import logging
        logging.getLogger("uvicorn.error").exception(f"Unhandled error processing article #{article_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Pipeline processing failed: {str(e)}")


@nlp_router.post("/batch-process")
def run_batch_pipeline(req: BatchProcessRequest):
    """
    Batch process articles (either provided article_ids or all pending 'SCRAPED' articles).
    """
    target_ids = []
    if req.article_ids:
        target_ids = req.article_ids
    elif req.process_all_scraped:
        scraped = fetch_scraped_articles(limit=req.limit)
        target_ids = [a["id"] for a in scraped]

    if not target_ids:
        return {
            "success": True,
            "message": "No articles found to process",
            "processed_count": 0,
            "results": []
        }

    results = []
    errors = []

    for aid in target_ids:
        try:
            res = process_full_pipeline(aid)
            results.append({"article_id": aid, "status": "SUCCESS"})
        except Exception as e:
            errors.append({"article_id": aid, "error": str(e)})

    return {
        "success": True,
        "message": f"Batch process completed: {len(results)} succeeded, {len(errors)} failed",
        "processed_count": len(results),
        "results": results,
        "errors": errors
    }


app.include_router(nlp_router, prefix="/api/v1")
app.include_router(nlp_router, prefix="/api", include_in_schema=False)


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("NLP_PORT", "8000"))
    uvicorn.run("src.nlp_service.server:app", host="0.0.0.0", port=port, reload=True)
