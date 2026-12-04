import time as time_module
import logging
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from pydantic_classes import *
from sql_alchemy import *
from database import get_db, integrity_error_detail
from routers import yearsummary as yearsummary_router
from routers import taxon as taxon_router
from routers import speciesatrisk as speciesatrisk_router
from routers import occurrence as occurrence_router
from routers import multimedia as multimedia_router
from routers import mapcell as mapcell_router
from routers import location as location_router
from routers import kingdomsummary as kingdomsummary_router
from routers import event as event_router
from routers import datasetsummary as datasetsummary_router
from routers import dataset as dataset_router
from routers import conservationstatus as conservationstatus_router

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title='Species Invader API',
    description='Auto-generated REST API with full CRUD operations, relationship management, and advanced features',
    version='1.0.0',
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_tags=[
        {"name": "System", "description": "System health and statistics"},
        {"name": "YearSummary", "description": "Operations for YearSummary entities"},
        {"name": "Taxon", "description": "Operations for Taxon entities"},
        {"name": "Taxon Relationships", "description": "Manage Taxon relationships"},
        {"name": "SpeciesAtRisk", "description": "Operations for SpeciesAtRisk entities"},
        {"name": "Occurrence", "description": "Operations for Occurrence entities"},
        {"name": "Occurrence Relationships", "description": "Manage Occurrence relationships"},
        {"name": "Multimedia", "description": "Operations for Multimedia entities"},
        {"name": "Multimedia Relationships", "description": "Manage Multimedia relationships"},
        {"name": "MapCell", "description": "Operations for MapCell entities"},
        {"name": "Location", "description": "Operations for Location entities"},
        {"name": "Location Relationships", "description": "Manage Location relationships"},
        {"name": "KingdomSummary", "description": "Operations for KingdomSummary entities"},
        {"name": "Event", "description": "Operations for Event entities"},
        {"name": "Event Relationships", "description": "Manage Event relationships"},
        {"name": "DatasetSummary", "description": "Operations for DatasetSummary entities"},
        {"name": "Dataset", "description": "Operations for Dataset entities"},
        {"name": "Dataset Relationships", "description": "Manage Dataset relationships"},
        {"name": "ConservationStatus", "description": "Operations for ConservationStatus entities"},
        {"name": "ConservationStatus Relationships", "description": "Manage ConservationStatus relationships"},
    ]
)

# Enable CORS for all origins (for development)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Or restrict to ["http://localhost:3000"]
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

############################################
#
#   Middleware
#
############################################

# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all incoming requests and responses."""
    logger.info(f"Incoming request: {request.method} {request.url.path}")
    response = await call_next(request)
    logger.info(f"Response status: {response.status_code}")
    return response

# Request timing middleware
@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    """Add processing time header to all responses."""
    start_time = time_module.time()
    response = await call_next(request)
    process_time = time_module.time() - start_time
    response.headers["X-Process-Time"] = str(process_time)
    return response

############################################
#
#   Exception Handlers
#
############################################

# Global exception handlers
@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    """Handle ValueError exceptions."""
    # The client sees a 400; the server log keeps the traceback of the real cause.
    logger.exception("ValueError on %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={
            "error": "Bad Request",
            "message": str(exc),
            "detail": "Invalid input data provided"
        }
    )


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError):
    """Handle database integrity errors."""
    logger.error(f"Database integrity error: {exc}")

    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={
            "error": "Conflict",
            "message": "Data conflict occurred",
            "detail": integrity_error_detail(exc)
        }
    )


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_error_handler(request: Request, exc: SQLAlchemyError):
    """Handle general SQLAlchemy errors."""
    logger.exception(f"Database error: {exc}", exc_info=exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "Internal Server Error",
            "message": "Database operation failed",
            "detail": "An internal database error occurred"
        }
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Handle HTTP exceptions with consistent format.

    `detail` carries the endpoint's actual message — clients (including the
    generated frontend dialog) read it to show the user what went wrong.
    """
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.detail if isinstance(exc.detail, str) else "HTTP Error",
            "message": exc.detail,
            "detail": exc.detail
        }
    )

############################################
#
#   Routers
#
############################################

app.include_router(yearsummary_router.router)
app.include_router(taxon_router.router)
app.include_router(speciesatrisk_router.router)
app.include_router(occurrence_router.router)
app.include_router(multimedia_router.router)
app.include_router(mapcell_router.router)
app.include_router(location_router.router)
app.include_router(kingdomsummary_router.router)
app.include_router(event_router.router)
app.include_router(datasetsummary_router.router)
app.include_router(dataset_router.router)
app.include_router(conservationstatus_router.router)

############################################
#
#   Global API endpoints
#
############################################

@app.get("/", tags=["System"])
def root():
    """Root endpoint - API information"""
    return {
        "name": app.title,
        "version": app.version,
        "status": "running"
    }


@app.get("/health", tags=["System"])
def health_check(database: Session = Depends(get_db)):
    """Health check endpoint for monitoring.

    Actually touches the database — a health check that hardcodes
    "connected" is worse than none.
    """
    from datetime import datetime
    from sqlalchemy import text as _sql_text
    try:
        database.execute(_sql_text("SELECT 1"))
        db_status = "connected"
    except Exception:
        raise HTTPException(status_code=503, detail={
            "status": "unhealthy",
            "timestamp": datetime.now().isoformat(),
            "database": "error",
        })
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "database": db_status,
    }


@app.get("/statistics", tags=["System"])
def get_statistics(database: Session = Depends(get_db)):
    """Get database statistics for all entities"""
    stats = {}
    stats["yearsummary_count"] = database.query(YearSummary).count()
    stats["taxon_count"] = database.query(Taxon).count()
    stats["speciesatrisk_count"] = database.query(SpeciesAtRisk).count()
    stats["occurrence_count"] = database.query(Occurrence).count()
    stats["multimedia_count"] = database.query(Multimedia).count()
    stats["mapcell_count"] = database.query(MapCell).count()
    stats["location_count"] = database.query(Location).count()
    stats["kingdomsummary_count"] = database.query(KingdomSummary).count()
    stats["event_count"] = database.query(Event).count()
    stats["datasetsummary_count"] = database.query(DatasetSummary).count()
    stats["dataset_count"] = database.query(Dataset).count()
    stats["conservationstatus_count"] = database.query(ConservationStatus).count()
    stats["total_entities"] = sum(stats.values())
    return stats


############################################
# Maintaining the server
############################################
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)