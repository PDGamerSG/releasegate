"""ASGI entry point: ``uvicorn releasegate_api.main:app``.

Importing this module builds the app from the ``RG_`` environment. Tests import
``create_app`` from :mod:`releasegate_api.app` instead.
"""

from __future__ import annotations

from releasegate_api.app import create_app

app = create_app()
