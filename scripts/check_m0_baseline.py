#!/usr/bin/env python3
"""M0 structural smoke check, standard library only (not a build/test substitute)."""
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
files = [
    'frontend/package.json', 'frontend/package-lock.json',
    'frontend/index.html', 'frontend/vite.config.js',
    'frontend/src/App.jsx', 'frontend/src/main.jsx',
    'frontend/src/components/Layout.jsx', 'frontend/src/styles.css',
    'frontend/src/pages/MainDashboard.jsx',
    'frontend/src/pages/AcademicIntake.jsx',
    'frontend/src/pages/TaskPriority.jsx',
    'frontend/src/pages/Dashboard.jsx',
    'frontend/src/pages/ResourceRequest.jsx',
    'docs/architecture/ADR-001-layered-modular-monolith.md',
    'docs/architecture/diagrams/software-system-architecture.puml',
]
missing = [x for x in files if not (root / x).is_file()]
if missing:
    print('FAIL: missing baseline files:', *missing, sep='\n - ')
    sys.exit(1)
app = (root / 'frontend/src/App.jsx').read_text(encoding='utf-8')
routes = ['/courses', '/study-plan', '/analytics', '/resources']
# Existing App JSX uses relative path strings instead of root prefixes.
if not all(f'path="{p.lstrip("/")}"' in app for p in routes):
    print('FAIL: expected FA routes are missing from React App.jsx')
    sys.exit(1)
styles = (root / 'frontend/src/styles.css').read_text(encoding='utf-8')
if not all(key in styles for key in ['--bg:', '--panel:', '--text:', '.sidebar']):
    print('FAIL: the original digital-paper baseline style tokens are missing')
    sys.exit(1)
print(f'PASS: M0 layout contains {len(files)} key files, FA1-FA4 routes and digital-paper style tokens.')
print('NOTE: This verifies file structure only; run npm ci && npm run build locally.')
