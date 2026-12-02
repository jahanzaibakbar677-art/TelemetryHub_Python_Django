import logging
import time
import uuid

from django.conf import settings
from django.http import JsonResponse

logger = logging.getLogger("telemetryhub")


class RequestSizeLimitMiddleware:
    """Reject requests whose body exceeds MAX_REQUEST_BODY_BYTES before Django parses it."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.max_bytes = getattr(settings, "MAX_REQUEST_BODY_BYTES", 2 * 1024 * 1024)

    def __call__(self, request):
        content_length = request.META.get("CONTENT_LENGTH")
        if content_length:
            try:
                length = int(content_length)
            except (TypeError, ValueError):
                length = None
            if length is not None and length > self.max_bytes:
                return JsonResponse(
                    {
                        "error": {
                            "code": "payload_too_large",
                            "message": f"Request body exceeds the {self.max_bytes}-byte limit.",
                        }
                    },
                    status=413,
                )
        return self.get_response(request)


class RequestIDLoggingMiddleware:
    """Attach a request ID to every request and log structured access entries."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.request_id = request.META.get("HTTP_X_REQUEST_ID", str(uuid.uuid4()))
        start = time.monotonic()
        response = self.get_response(request)
        duration_ms = round((time.monotonic() - start) * 1000, 2)
        response["X-Request-ID"] = request.request_id
        logger.info(
            "request_handled",
            extra={
                "request_id": request.request_id,
                "method": request.method,
                "path": request.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response
