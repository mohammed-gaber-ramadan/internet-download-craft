"""Ship the same reviewed extension scripts in both browser packages."""
from pathlib import Path
import shutil

extension = Path(__file__).resolve().parents[2] / 'extension'
for browser in ('chromium', 'firefox'):
    for script in (extension / 'src').iterdir():
        if script.suffix in ('.js', '.html'):
            shutil.copyfile(script, extension / browser / script.name)
