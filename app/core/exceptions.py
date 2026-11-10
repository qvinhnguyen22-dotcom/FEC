# -*- coding: utf-8 -*-
"""
Application Custom Exceptions & Global Exception Handlers.
"""

from datetime import datetime, timezone
from fastapi import Request, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from app.core.logging import logger

class FECBaseException(Exception):
    """Base exception for all domain exceptions in FEC."""
    def __init__(self, code: str, message: str, status_code: int = status.HTTP_400_BAD_REQUEST, details: dict = None):
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}
        super().__init__(self.message)

class EntityNotFoundException(FECBaseException):
    def __init__(self, entity_name: str, entity_id: str):
        super().__init__(
            code="ENTITY_NOT_FOUND",
            message=f"{entity_name} with identifier '{entity_id}' not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            details={"entity": entity_name, "id": entity_id}
        )

class ValidationException(FECBaseException):
    def __init__(self, message: str, details: dict = None):
        super().__init__(
            code="VALIDATION_ERROR",
            message=message,
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            details=details or {}
        )

class UnauthorizedException(FECBaseException):
    def __init__(self, message: str = "Authentication required or token expired."):
        super().__init__(
            code="UNAUTHORIZED",
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED
        )

class ForbiddenException(FECBaseException):
    def __init__(self, message: str = "Access denied: insufficient permissions."):
        super().__init__(
            code="FORBIDDEN",
            message=message,
            status_code=status.HTTP_403_FORBIDDEN
        )

class OptimizationException(FECBaseException):
    def __init__(self, message: str, solver_status: str = "INFEASIBLE", details: dict = None):
        super().__init__(
            code="OPTIMIZATION_ERROR",
            message=message,
            status_code=status.HTTP_400_BAD_REQUEST,
            details={"solver_status": solver_status, **(details or {})}
        )

async def fec_exception_handler(request: Request, exc: FECBaseException):
    """Global handler for FEC custom domain exceptions."""
    logger.warning(f"Domain Exception [{exc.code}]: {exc.message} on {request.url.path}")
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "status": "ERROR",
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details
            },
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    )

async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Handler for FastAPI request validation errors."""
    errors = []
    for err in exc.errors():
        field = ".".join(str(loc) for loc in err.get("loc", []))
        errors.append({"field": field, "issue": err.get("msg")})
        
    logger.warning(f"Validation Error on {request.url.path}: {errors}")
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "status": "ERROR",
            "error": {
                "code": "REQUEST_VALIDATION_ERROR",
                "message": "Payload validation failed.",
                "details": {"validation_errors": errors}
            },
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    )

async def generic_exception_handler(request: Request, exc: Exception):
    """Fallback handler for unhandled internal server exceptions."""
    logger.error(f"Unhandled Server Error on {request.url.path}: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "status": "ERROR",
            "error": {
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An unexpected server error occurred."
            },
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    )
