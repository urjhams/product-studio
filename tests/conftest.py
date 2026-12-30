"""Tests never touch the real home folder: studio.py keeps this machine's plan default under STUDIO_HOME."""
import os
import tempfile

os.environ["STUDIO_HOME"] = tempfile.mkdtemp(prefix="studio-home-")
os.environ["STUDIO_HEAVY_DIR"] = tempfile.mkdtemp(prefix="studio-heavy-")  # nor wait for a heavy run of this machine
