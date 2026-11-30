"""Pytest configuration using an isolated SQLite database so tests never overwrite dev data."""

import os

os.environ["DATABASE_URL"] = "sqlite:///./test_agriconnect.db"
