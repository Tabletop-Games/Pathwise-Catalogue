"""Create a new draft from an approved, signed export. Never publish or overwrite."""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from catalogue import ROOT, REPO, digest, history, require, stage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, required=True)
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    folders, packs = history(ROOT / 'manifests')
    tag = folders[-1].name
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    remote = subprocess.check_output(['gh', 'api', f'repos/{REPO}/commits/main',
                                      '--jq', '.sha'], text=True).strip()
    require(head == remote and not subprocess.check_output(['git', 'status', '--porcelain'],
                                                           cwd=ROOT), 'Use clean published main')
    version = len(folders)
    newest = [p for p in packs if p['since'] == version]
    first, last = newest[0]['first'], newest[-1]['last']
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp) / tag
        stage(args.source.resolve(), directory, args.app, True)
        assets = sorted(directory.iterdir())
        notes = (f"Campaign levels {first:,} to {last:,}. "
                 f"{len(newest)} new packs of 10,000 puzzles.\n\n"
                 "Includes the cumulative signed manifest and SHA256SUMS. "
                 "[Download Pathwise for Android](https://github.com/Tabletop-Games/Pathwise/releases/tag/v1.0.0).")
        subprocess.run(['gh', 'release', 'create', tag, '--repo', REPO, '--draft',
                        '--target', head, '--title', f'Pathwise Catalogue {version}',
                        '--notes', notes, *assets], check=True)
        uploaded = json.loads(subprocess.check_output(
            ['gh', 'release', 'view', tag, '--repo', REPO, '--json', 'assets,isDraft']))
        require(uploaded['isDraft'] and
                {a['name']: a['digest'] for a in uploaded['assets']} ==
                {p.name: 'sha256:' + digest(p) for p in assets}, 'Draft asset mismatch')
        print(f'Checked {len(assets)} draft assets. Review {tag} before publishing.')


if __name__ == '__main__':
    main()
