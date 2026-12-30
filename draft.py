"""Stage one release per pack, or publish previously reviewed drafts."""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from catalogue import ROOT, REPO, digest, history, pack_tag, require, stage


def release(tag):
    # Listing by exact tag via the CLI also finds authenticated draft releases.
    result = subprocess.run(['gh', 'release', 'view', tag, '--repo', REPO,
                             '--json', 'assets,isDraft,isPrerelease,tagName'],
                            capture_output=True, text=True)
    if result.returncode:
        require('release not found' in result.stderr.lower(), result.stderr)
        return None
    return json.loads(result.stdout)


def check(info, tag, assets):
    require(info and info['tagName'] == tag and not info['isPrerelease'] and
            {a['name']: a['digest'] for a in info['assets']} ==
            {p.name: 'sha256:' + digest(p) for p in assets}, f'{tag}: uploaded assets differ')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, required=True)
    parser.add_argument('--publish', action='store_true')
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    folders, packs = history(ROOT / 'manifests')
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    remote = subprocess.check_output(['gh', 'api', f'repos/{REPO}/commits/main',
                                      '--jq', '.sha'], text=True).strip()
    require(head == remote and not subprocess.check_output(['git', 'status', '--porcelain'],
                                                           cwd=ROOT), 'Use clean published main')
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp) / 'assets'
        stage(args.source.resolve(), directory, args.app, not args.publish and len(folders) > 1)
        for pack in packs:
            if pack['since'] != len(folders):
                continue
            tag = pack_tag(pack)
            assets = sorted((directory / tag).iterdir())
            info = release(tag)
            if info is None:
                require(not args.publish, f'Review a draft for {tag} first')
                notes = (f"Campaign levels **{pack['first']:,} to {pack['last']:,}**.\n\n"
                         "| Puzzles | Pack | Format | Integrity |\n"
                         "| ---: | --- | --- | --- |\n"
                         f"| 10,000 | `{pack['number']:06d}` | v1 | SHA-256 |\n\n"
                         "Pathwise downloads this pack automatically when needed. "
                         "[Catalogue format](https://tabletop-games.github.io/Pathwise/catalogue/catalogue-format/)")
                subprocess.run(['gh', 'release', 'create', tag, '--repo', REPO, '--draft',
                                '--target', head, '--title', f"Pathwise Pack {pack['number']:06d}",
                                '--notes', notes, *assets], check=True)
                info = release(tag)
            check(info, tag, assets)
            if args.publish and info['isDraft']:
                subprocess.run(['gh', 'release', 'edit', tag, '--repo', REPO,
                                '--draft=false', '--latest' if pack == packs[-1] else '--latest=false'], check=True)
                info = release(tag)
                check(info, tag, assets)
                require(not info['isDraft'], f'{tag}: still draft')
            print(tag, 'draft' if info['isDraft'] else 'published', flush=True)


if __name__ == '__main__':
    main()
