"""Stage or audit Pathwise campaign releases. No signing key or upload credentials needed."""
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = 'Tabletop-Games/Pathwise-Catalogue'
APP = 'd7284f8eb43c4b69ac206b24410262ba7c4229ea'
FILES = ('manifest.json', 'manifest.sig')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(data, version, previous):
    packs = data['packs']
    old = len(previous)
    tag = f'catalogue-v{version}'
    require((data['format'], data['rulesVersion'], data['packSize'], data['channel'],
             data['catalogueVersion']) == (1, 2, 10000, 'production', version),
            f'{tag}: unexpected production settings')
    require(packs[:old] == previous, f'{tag}: changed historical entries')
    require(1 <= len(packs) - old <= 100, f'{tag}: expected 1 to 100 new packs')
    require(data['totalLevels'] == len(packs) * 10000, 'Incomplete pack')
    for n, p in enumerate(packs[old:], old + 1):
        require((p['number'], p['first'], p['last'], p['since'], p['tag'],
                 p['package'], p['version']) ==
                (n, (n-1)*10000+1, n*10000, version, tag,
                 f'@tabletop-games/pathwise-pack-{n:06d}', '1.0.0'),
                f'{tag}: invalid entry {n}')
    return packs


def history(root):
    packs = []
    folders = sorted(root.glob('catalogue-v*'), key=lambda d: int(d.name.split('-v')[1]))
    require(folders, 'Missing catalogue history')
    for version, folder in enumerate(folders, 1):
        require(folder.name == f'catalogue-v{version}', 'Gap in catalogue history')
        for name in FILES:
            require(0 < (folder / name).stat().st_size <= 1 << 20, 'Client download limit')
        packs = validate(json.loads((folder / FILES[0]).read_bytes()), version, packs)
    return folders, packs


def verify(app, directory, full):
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=app, text=True).strip()
    require(git('rev-parse', 'HEAD') == APP and not git('status', '--porcelain'),
            f'Use a clean Pathwise checkout at {APP}')
    subprocess.run(['dart', 'run', 'tool/validate_catalogue.dart', 'verify-packs',
                    '--production', '--config', 'assets/catalogue/config.json',
                    '--packs', str(directory), '--recertify-every', '1' if full else '0'],
                   cwd=app, check=True)


def stage(source, destination, app, full):
    folders, packs = history(ROOT / 'manifests')
    latest = folders[-1]
    for name in FILES:
        require((source / name).read_bytes() == (latest / name).read_bytes(),
                f'{name} differs from reviewed archive')
    verify(app, source, full)
    names = list(FILES) + [f"pack-{p['number']:06d}.pwc" for p in packs
                            if p['since'] == len(folders)]
    destination.mkdir(parents=True, exist_ok=False)
    for name in names:
        shutil.copyfile(source / name, destination / name)
    checks = ''.join(f'{digest(destination / name)}  {name}\n' for name in names)
    (destination / 'SHA256SUMS').write_text(checks, encoding='ascii')
    print(f'{latest.name}: {len(names)-2} new packs, {len(packs)*10000:,} total levels')


def audit(app):
    folders, packs = history(ROOT / 'manifests')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for version, folder in enumerate(folders, 1):
            batch = root / folder.name
            subprocess.run(['gh', 'release', 'download', folder.name, '--repo', REPO,
                            '--dir', str(batch)], check=True)
            names = list(FILES) + [f"pack-{p['number']:06d}.pwc" for p in packs
                                    if p['since'] == version]
            require({p.name for p in batch.iterdir()} == set(names) | {'SHA256SUMS'},
                    f'{folder.name}: unexpected assets')
            checks = ''.join(f'{digest(batch / name)}  {name}\n' for name in names)
            require((batch / 'SHA256SUMS').read_text() == checks, 'Checksum mismatch')
            for name in FILES:
                require((folder / name).read_bytes() == (batch / name).read_bytes(),
                        f'{folder.name}: {name} changed')
            for name in names:
                (batch / name).replace(root / name)
        verify(app, root, False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, required=True)
    modes = parser.add_subparsers(dest='mode', required=True)
    build = modes.add_parser('stage')
    build.add_argument('source', type=Path)
    build.add_argument('destination', type=Path)
    build.add_argument('--recertify', action='store_true')
    modes.add_parser('audit')
    args = parser.parse_args()
    if args.mode == 'stage':
        stage(args.source.resolve(), args.destination, args.app, args.recertify)
    else:
        audit(args.app)
