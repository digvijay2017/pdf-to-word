"""uvicorn --factory editable_pdf.main:app"""

import logging

from fastapi import FastAPI

from .app import create_app
from .settings import Settings


def app() -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    return create_app(Settings())
