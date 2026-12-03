# releasegate-worker

Background job workers on a Redis queue. They run document parsing, OCR and model extraction outside the request path, with idempotency keys and retries.
