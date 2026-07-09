import json
import sys
from pathlib import Path

sys.stdout = open(sys.stdout.fileno(), mode='w', encoding='utf-8', buffering=1)
base = Path(__file__).resolve().parent / 'assets' / 'psych_models' / 'moderator_criteria'
files = sorted(base.iterdir())
for f in files:
    if f.suffix == '.json':
        data = json.loads(f.read_bytes().decode('utf-8'))
        vd = data.get('VARIABLE_DEFINITIONS', {})
        print('=== ' + f.name + ' ===')
        for var, info in vd.items():
            desc = info.get('desc','')
            plus = info.get('+','')
            minus = info.get('-','')
            print('  ' + var + ': desc=' + desc)
            print('    +: ' + plus[:80])
            print('    -: ' + minus[:80])
        print()
