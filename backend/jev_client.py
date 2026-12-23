"""Minimal stdlib client for TypeSafe Jev (POST /v1/systemone).

Copy into a project as-is. Wire format matches typesafe-sdk 0.7.x and the owner's
freefall JevDecider. Reads TYPESAFE_API_KEY, TYPESAFE_BASE_URL, TYPESAFE_DEFAULT_MODEL.
"""

import json
import logging
import os
import random
import time
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.typesafe.ai"
RETRY_STATUSES = {408, 429, 500, 502, 503, 504, 529}


class JevError(Exception):
    def __init__(self, message, status=None, request_id=None):
        super().__init__(message)
        self.status = status
        self.request_id = request_id


def noul(instructions, true=None, false=None):
    question = {"type": "noul", "instructions": instructions}
    if true or false:
        question["criteria"] = {"true": true, "false": false}
    return question


def choice(instructions, criteria):
    return {"type": "choice", "instructions": instructions, "criteria": criteria}


def score(instructions, levels):
    return {"type": "score", "instructions": instructions, "criteria": list(levels)}


class Jev:
    def __init__(self, api_key=None, model=None, base_url=None, timeout=10.0, max_retries=2, headers=None):
        self.api_key = api_key or os.environ.get("TYPESAFE_API_KEY", "").strip()
        if not self.api_key:
            raise JevError("TYPESAFE_API_KEY is not set")
        self.model = model or os.environ.get("TYPESAFE_DEFAULT_MODEL") or "jev-latest"
        self.base_url = (base_url or os.environ.get("TYPESAFE_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.headers = headers or {}

    def decide(self, state, questions, model=None):
        """Return {"model", "answers", "usage", "request_id"}; answers keyed by question name."""
        body = json.dumps({"model": model or self.model, "state": state, "questions": questions}).encode()
        request = urllib.request.Request(
            f"{self.base_url}/v1/systemone",
            data=body,
            method="POST",
            headers={
                **self.headers,
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        for attempt in range(self.max_retries + 1):
            started = time.monotonic()
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    payload = json.loads(response.read())
                    payload["request_id"] = response.headers.get("x-typesafe-request-id")
                    logger.info(
                        "[JEV] ok questions=%d model=%s ms=%.0f request_id=%s",
                        len(questions), payload.get("model"), (time.monotonic() - started) * 1000, payload["request_id"],
                    )
                    return payload
            except urllib.error.HTTPError as error:
                request_id = error.headers.get("x-typesafe-request-id")
                if error.code not in RETRY_STATUSES or attempt == self.max_retries:
                    detail = error.read()[:200].decode(errors="replace")
                    raise JevError(f"Jev HTTP {error.code}: {detail}", error.code, request_id) from None
                delay = _retry_after(error.headers) or _backoff(attempt)
            except (urllib.error.URLError, TimeoutError) as error:
                if attempt == self.max_retries:
                    raise JevError(f"Jev unreachable: {error}") from None
                delay = _backoff(attempt)
            logger.warning("[JEV] retry attempt=%d delay=%.2fs", attempt + 1, delay)
            time.sleep(delay)


def _backoff(attempt, initial=0.5, maximum=5.0):
    return min(maximum, initial * 2**attempt) * (1 - random.random() * 0.25)


def _retry_after(headers):
    if value := headers.get("retry-after-ms"):
        return float(value) / 1000
    value = headers.get("retry-after")
    return float(value) if value and value.replace(".", "", 1).isdigit() else None

