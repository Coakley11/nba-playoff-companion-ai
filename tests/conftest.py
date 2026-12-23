"""Shared test setup: Command Center reporting is off unless a test turns it on and captures it."""

import os

os.environ.setdefault("HOOPS_ACTIVITY", "off")
