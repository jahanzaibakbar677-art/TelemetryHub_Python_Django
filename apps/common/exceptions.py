"""Consistent JSON error envelope for every API error.

Every error response looks like::

    {"error": {"code": "validation_error", "message": "...", "details": {...}}}

instead of DRF's default shape, so API clients only need to handle one shape.
"""

import logging

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError
from django.http import Http404
from rest_framework import exceptions as drf_exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger("telemetryhub")

_CODE_MAP = {
    drf_exceptions.ValidationError: "validation_error",
    drf_exceptions.AuthenticationFailed: "authentication_failed",
    drf_exceptions.NotAuthenticated: "not_authenticated",
    drf_exceptions.PermissionDenied: "permission_denied",
    drf_exceptions.NotFound: "not_found",
    drf_exceptions.MethodNotAllowed: "method_not_allowed",
    drf_exceptions.Throttled: "throttled",
    drf_exceptions.ParseError: "parse_error",
}


def api_exception_handler(exc, context):
    """Project-wide DRF exception handler registered in REST_FRAMEWORK settings."""
    if isinstance(exc, Http404):
        exc = drf_exceptions.NotFound()
    elif isinstance(exc, PermissionDenied):
        exc = drf_exceptions.PermissionDenied()
    elif isinstance(exc, IntegrityError):
        logger.warning("integrity_error", extra={"error": str(exc)})
        exc = drf_exceptions.ValidationError(
            {"detail": "The request conflicts with existing data (e.g. a duplicate key)."}
        )

    response = drf_exception_handler(exc, context)
    if response is None:
        logger.exception("unhandled_exception", extra={"view": context.get("view")})
        return Response(
            {"error": {"code": "internal_error", "message": "An unexpected error occurred."}},
            status=500,
        )

    code = _CODE_MAP.get(type(exc), "error")
    message = response.data.get("detail") if isinstance(response.data, dict) else None
    details = response.data if isinstance(response.data, (dict, list)) else None

    response.data = {
        "error": {
            "code": code,
            "message": str(message) if message else "Request could not be processed.",
            "details": details,
        }
    }
    return response
