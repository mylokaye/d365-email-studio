#!/usr/bin/env python3
"""Build a standalone Copilot skill, including the unchanged HTML guard."""
import argparse
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
WORKBOOK_SKILL = 'email-translation-workbook'
AUTOMATIC_SKILL = 'd365-email-auto-translate'


def package_bytes(root=ROOT, skill_name=WORKBOOK_SKILL):
    skill = root / 'copilot' / skill_name
    files = {p.relative_to(skill).as_posix(): p.read_bytes() for p in skill.rglob('*')
             if p.is_file() and '__pycache__' not in p.parts and p.suffix not in {'.pyc', '.pyo'} and not p.name.startswith('.')}
    if skill_name == AUTOMATIC_SKILL:
        files['scripts/html_blocks.py'] = (root / 'copilot' / WORKBOOK_SKILL / 'scripts/html_blocks.py').read_bytes()
    files['scripts/source_guard.py'] = (root / 'plugin/skills/d365-email-studio/scripts/validate_email.py').read_bytes()
    files['LICENSE'] = (root / 'LICENSE').read_bytes()
    manifest = dict(version='0.1.0', guard_source='plugin/skills/d365-email-studio/scripts/validate_email.py',
                    sha256={name: hashlib.sha256(data).hexdigest() for name, data in sorted(files.items())})
    files['package-manifest.json'] = (json.dumps(manifest, indent=2) + '\n').encode('utf-8')
    output = io.BytesIO()
    with ZipFile(output, 'w', compression=ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            info = ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    return output.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--skill', choices=(WORKBOOK_SKILL, AUTOMATIC_SKILL), default=WORKBOOK_SKILL)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    output_folder = 'copilot-auto' if args.skill == AUTOMATIC_SKILL else 'copilot-workbook'
    output = args.output or ROOT / 'outputs' / output_folder / f'{args.skill}.zip'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(package_bytes(skill_name=args.skill))
    print(output)


if __name__ == '__main__':
    main()
