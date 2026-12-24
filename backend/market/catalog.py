"""Stable section keys persist independently of translated display labels."""
import json
from pathlib import Path

PROFILES = json.loads(Path(__file__).with_name('catalog.json').read_text(encoding='utf-8'))
SECTIONS = {s['key']: s for profile in PROFILES.values() for s in profile['sections']}


def requires_contact(catalog):
    if not catalog:
        return False
    return SECTIONS.get(catalog.get('section'), {}).get('kind') != 'product'
