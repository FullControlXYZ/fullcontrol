"""Printer profiles that may be selected for G-code export.

Only profiles that have passed the documented validation sequence are listed.
`None` (no profile) keeps the printer-independent debug export.
"""

from __future__ import annotations

from app.printers.bambu_p2s.configuration import SUPPORTED_CONFIG


def list_printers() -> list[dict]:
    """Wire format for the printer picker in the web UI."""
    return [
        {
            "id": SUPPORTED_CONFIG["id"],
            "name": "Bambu Lab P2S · 0.4 mm · PLA · Textured PEI",
            "printerModel": SUPPORTED_CONFIG["printer_model"],
            "nozzleDiameterMm": SUPPORTED_CONFIG["nozzle_diameter_mm"],
            "material": SUPPORTED_CONFIG["material"],
            "bedType": SUPPORTED_CONFIG["bed_type"],
            "status": SUPPORTED_CONFIG["status"],
        }
    ]
