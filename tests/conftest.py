"""Tests never touch the real home folder: studio.py keeps this machine's plan default under STUDIO_HOME."""
import os
import tempfile

os.environ["STUDIO_HOME"] = tempfile.mkdtemp(prefix="studio-home-")
