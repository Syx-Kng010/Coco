#!/usr/bin/env python3
"""Download pinned CTranslate2 candidates and verify model LFS checksums."""
import argparse
import hashlib
import json
from pathlib import Path
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]
REPOS = [('Systran/faster-whisper-medium', 'medium-ct2'),
         ('mad1999/pho-whisper-medium-ct2', 'phowhisper-medium-ct2'),
         ('erax-ai/EraX-WoW-Turbo-V1.1-CT2', 'erax-turbo-ct2'),
         ('Systran/faster-whisper-large-v3', 'large-v3-ct2')]


def sha256(path):
    result = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(4 * 1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, default=ROOT / 'evaluation/results/voice-new-20261212/downloaded-models.json')
    parser.add_argument('--candidate', choices=[folder for _, folder in REPOS], action='append',
                        help='Download only the named candidate (repeatable).')
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text()) if args.manifest.exists() else []
    with httpx.Client(follow_redirects=True, timeout=120) as client:
        for repo, folder in REPOS:
            if args.candidate and folder not in args.candidate:
                continue
            existing = [x for x in manifest if x['repo'] == repo]
            if existing:
                entries = existing
            else:
                response = client.get('https://huggingface.co/api/models/' + repo, params={'blobs': 'true'})
                response.raise_for_status()
                info = response.json()
                allowed = {'model.bin', 'config.json', 'preprocessor_config.json', 'tokenizer.json', 'vocabulary.txt', 'vocabulary.json'}
                entries = [{'repo': repo, 'revision': info['sha'], 'file': f['rfilename'],
                            'destination': f'models/whisper/{folder}/{f["rfilename"]}',
                            'size': f['size'], 'sha256': f.get('lfs', {}).get('sha256')}
                           for f in info['siblings'] if f['rfilename'] in allowed]
                manifest.extend(entries)
                args.manifest.parent.mkdir(parents=True, exist_ok=True)
                args.manifest.write_text(json.dumps(manifest, indent=2))
            for entry in entries:
                destination = ROOT / entry['destination']
                destination.parent.mkdir(parents=True, exist_ok=True)
                if destination.exists() and destination.stat().st_size == entry['size'] and (not entry['sha256'] or sha256(destination) == entry['sha256']):
                    entry['sha256'] = sha256(destination)
                    print('verified', destination, flush=True)
                    continue
                partial = destination.with_suffix(destination.suffix + '.part')
                url = f"https://huggingface.co/{repo}/resolve/{entry['revision']}/{entry['file']}"
                print('downloading', entry['destination'], entry['size'], flush=True)
                for attempt in range(4):
                    try:
                        offset = partial.stat().st_size if partial.exists() else 0
                        if offset < entry['size']:
                            headers = {'Range': f'bytes={offset}-'} if offset else {}
                            with client.stream('GET', url, headers=headers) as response:
                                response.raise_for_status()
                                append = offset and response.status_code == 206
                                with partial.open('ab' if append else 'wb') as output:
                                    for chunk in response.iter_bytes(2 * 1024 * 1024):
                                        output.write(chunk)
                        if partial.stat().st_size != entry['size']:
                            raise ValueError('Download size mismatch')
                        checksum = sha256(partial)
                        if entry['sha256'] and checksum != entry['sha256']:
                            raise ValueError('Download checksum mismatch')
                        entry['sha256'] = checksum
                        partial.replace(destination)
                        print('verified', destination, flush=True)
                        break
                    except (httpx.HTTPError, OSError) as error:
                        print('retry', attempt + 1, str(error), flush=True)
                        if attempt == 3:
                            raise
                        time.sleep(2)
                args.manifest.write_text(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
