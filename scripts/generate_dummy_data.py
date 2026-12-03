"""Run the Phase 1 synthetic data generator from the repository root."""
import os
import sys
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.core.management import call_command  # noqa: E402


if __name__ == "__main__":
    call_command("seed_demo_data", *sys.argv[1:])
