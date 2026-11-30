#!/usr/bin/env python3
"""Extract English email copy and apply a validated set of translations."""
import argparse
import json
from pathlib import Path
import sys

from html_blocks import EmailDocument, language_selection


def load_job(original, target, keep_html_lang):
    _, (target,) = language_selection('en', [target])
    document = EmailDocument(original.read_bytes().decode('utf-8'), preserve_line_breaks=True)
    job = dict(version=1, source_sha256=document.sha256,
               inventory_sha256=document.inventory_sha256, target=target,
               update_html_lang=not keep_html_lang)
    return document, job


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON key: {key}')
        result[key] = value
    return result


def complete(document, job, translation_file, output):
    payload = json.loads(translation_file.read_text(encoding='utf-8'), object_pairs_hook=unique_object)
    if not isinstance(payload, dict) or set(payload) != {'job', 'translations'} or payload['job'] != job:
        raise ValueError('Translation job does not match the original HTML, target or language setting. Extract the original again.')
    translations = payload['translations']
    if not isinstance(translations, dict):
        raise ValueError('Translations must be a JSON object keyed by block ID.')
    expected = {block.id for block in document.blocks}
    if set(translations) != expected:
        missing = sorted(expected - translations.keys())[:10]
        extra = sorted(translations.keys() - expected)[:10]
        raise ValueError(f'Translation IDs do not match the source. Missing: {missing}. Unexpected: {extra}.')
    updated = document.render(translations, job['target'], job['update_html_lang']).encode('utf-8')
    if len(updated) > 10_000_000:
        raise ValueError('The translated email exceeds the Copilot created-file limit of 10 MB.')
    with output.open('xb') as file:
        file.write(updated)
    lang = document.lang_field
    lang_changed = job['update_html_lang'] and lang is not None and lang['before'] != job['target']
    return dict(ok=True, target=job['target'], blocks=len(document.blocks),
                changed_blocks=sum(translations[b.id] != b.source for b in document.blocks),
                html_lang_changed=lang_changed,
                notices=document.notices, output=str(output))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('extract', 'complete'):
        command = commands.add_parser(name)
        command.add_argument('original', type=Path)
        command.add_argument('--target', required=True)
        command.add_argument('--keep-html-lang', action='store_true')
        if name == 'complete':
            command.add_argument('--translations', required=True, type=Path)
            command.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    try:
        document, job = load_job(args.original, args.target, args.keep_html_lang)
        if args.command == 'extract':
            blocks = [dict(id=b.id, kind=b.kind, source=b.source, context=b.context) for b in document.blocks]
            result = dict(ok=True, job=job, blocks=blocks, notices=document.notices)
        else:
            result = complete(document, job, args.translations, args.output)
    except (ValueError, OSError) as error:
        result = dict(ok=False, error=str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
