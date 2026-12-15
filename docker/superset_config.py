# Minimal Superset config for local use. Change SECRET_KEY if you expose it anywhere.
import os

SECRET_KEY = os.environ.get("SUPERSET_SECRET_KEY", "local-dev-only-change-me")
SQLALCHEMY_DATABASE_URI = "sqlite:////app/superset_home/superset.db"
FEATURE_FLAGS = {"ENABLE_TEMPLATE_PROCESSING": True}
