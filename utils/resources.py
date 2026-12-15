"""Resolve read-only resources in the checkout or a PyInstaller bundle."""
from pathlib import Path
import sys


def resource_path(*parts: str) -> Path:
    root = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
    return root.joinpath(*parts)
