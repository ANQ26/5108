import logging
import sys
import time
from datetime import datetime
from contextlib import asynccontextmanager
from typing import Any, Dict

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from backend.app.core.config import get_settings
from backend.app.core.database import init_db
from backend.app.core.exceptions import AppException
from backend.app.workers.scheduler import start_scheduler, stop_scheduler
from backend.app.api import auth, files, tasks, videos

settings = get_settings()

logger = logging.getLogger("backend")


def setup_logging():
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper()),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout)
        ]
    )
    
    uvicorn_logger = logging.getLogger("uvicorn")
    uvicorn_logger.setLevel(logging.INFO)
    
    logger.setLevel(logging.INFO)


startup_time = time.time()


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    
    logger.info(f"Starting {settings.app_name} v{settings.app_version}")
    logger.info(f"Debug mode: {settings.debug}")
    
    try:
        init_db()
        logger.info("Database initialized")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        raise
    
    try:
        start_scheduler()
        logger.info("Scheduler started")
    except Exception as e:
        logger.warning(f"Scheduler initialization failed: {e}")
    
    logger.info("Application startup complete")
    
    yield
    
    logger.info("Shutting down application...")
    
    try:
        stop_scheduler()
        logger.info("Scheduler stopped")
    except Exception as e:
        logger.error(f"Scheduler shutdown failed: {e}")
    
    logger.info("Application shutdown complete")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Text2Video API - Intelligent Text to Video Conversion System",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"]
)

api_prefix = settings.api_prefix

app.include_router(auth.router, prefix=api_prefix)
app.include_router(files.router, prefix=api_prefix)
app.include_router(tasks.router, prefix=api_prefix)
app.include_router(videos.router, prefix=api_prefix)


@app.exception_handler(AppException)
async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    logger.error(
        f"AppException: {exc.message} | "
        f"Code: {exc.error_code} | "
        f"Status: {exc.status_code} | "
        f"Path: {request.url.path}"
    )
    
    return JSONResponse(
        status_code=exc.status_code,
        content=exc.to_dict()
    )


@app.exception_handler(ValidationError)
async def validation_exception_handler(request: Request, exc: ValidationError) -> JSONResponse:
    logger.error(f"ValidationError: {exc} | Path: {request.url.path}")
    
    errors = []
    for error in exc.errors():
        errors.append({
            "field": ".".join([str(loc) for loc in error["loc"] if loc != "body"]),
            "message": error["msg"],
            "type": error["type"]
        })
    
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "success": False,
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Request validation failed",
                "details": {"errors": errors}
            }
        }
    )


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    logger.error(f"SQLAlchemyError: {exc} | Path: {request.url.path}")
    
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "success": False,
            "error": {
                "code": "DATABASE_ERROR",
                "message": "A database error occurred",
                "details": {}
            }
        }
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error(
        f"Unhandled Exception: {type(exc).__name__}: {exc} | "
        f"Path: {request.url.path}",
        exc_info=True
    )
    
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "success": False,
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
                "details": {}
            }
        }
    )


@app.get("/")
async def root() -> Dict[str, Any]:
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "status": "running",
        "api_prefix": api_prefix,
        "docs": "/docs",
        "redoc": "/redoc",
        "timestamp": datetime.utcnow().isoformat()
    }


@app.get("/health")
async def health_check() -> Dict[str, Any]:
    uptime = time.time() - startup_time
    
    return {
        "success": True,
        "data": {
            "status": "healthy",
            "app_name": settings.app_name,
            "version": settings.app_version,
            "uptime_seconds": round(uptime, 2),
            "timestamp": datetime.utcnow().isoformat()
        }
    }


@app.get(f"{api_prefix}/health")
async def api_health_check() -> Dict[str, Any]:
    return await health_check()


@app.get("/ready")
async def readiness_check() -> Dict[str, Any]:
    return {
        "success": True,
        "data": {
            "ready": True,
            "services": {
                "database": "connected",
                "api": "running"
            }
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug
    )
