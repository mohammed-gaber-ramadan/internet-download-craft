"""Validate authoritative native text assets and refresh JSON guide copies.
Edit Assets/guide.txt, guide-ar.txt and text.json. The retiring Python product
is no longer a native build dependency.
"""
import json
from pathlib import Path
assets = Path(__file__).resolve().parents[1] / 'DownloadCraft' / 'Assets'
path = assets / 'text.json'
data = json.loads(path.read_text(encoding='utf-8'))
data['ar'].update(json.loads((assets / 'native-ar.json').read_text(encoding='utf-8')))
data['guide'] = (assets / 'guide.txt').read_text(encoding='utf-8')
data['guide_ar'] = (assets / 'guide-ar.txt').read_text(encoding='utf-8')
assert data['guide'].count('\n= ') == data['guide_ar'].count('\n= '), 'Guide chapter counts differ'
path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
print('Validated native guide assets and', len(data['ar']), 'translations')
