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
    destination.mkdir(parents=True, exist_ok=False)
    for pack in packs:
        if pack['since'] != len(folders):
            continue
        tag = pack_tag(pack)
        directory = destination / tag
        directory.mkdir()
        name = tag + '.pwc'
        shutil.copyfile(source / name, directory / name)
        (directory / 'SHA256SUMS').write_bytes(checksum(pack))
        check_pack(directory, pack)
    print(f'{latest.name}: {len(packs)*10000:,} total levels')


def pack_tag(pack):
    return f"pack-{pack['number']:06d}"


def checksum(pack):
    return f"{pack['sha256']}  {pack_tag(pack)}.pwc\n".encode('ascii')


def check_pack(directory, pack):
    name = pack_tag(pack) + '.pwc'
    require({p.name for p in directory.iterdir()} == {name, 'SHA256SUMS'},
            f'{name}: unexpected assets')
    data = directory / name
    require(data.stat().st_size == pack['bytes'] and digest(data) == pack['sha256'],
            f'{name}: pack mismatch')
    require((directory / 'SHA256SUMS').read_bytes() == checksum(pack),
            f'{name}: checksum mismatch')


def active(folders):
    for i, folder in enumerate(folders, 1):
        if all((ROOT / 'production' / name).read_bytes() == (folder / name).read_bytes()
               for name in FILES):
            return i
    raise ValueError('Production must match a reviewed signed pair')


def audit(app, promote=False):
    folders, packs = history(ROOT / 'manifests')
    current = active(folders)
    if promote:
        require(len(folders) == current + 1, 'Expected exactly one pending version')
    version = len(folders) if promote else current
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in FILES:
            shutil.copyfile(folders[version-1] / name, root / name)
        for pack in packs:
            if pack['since'] > version:
                break
            tag = pack_tag(pack)
            directory = root / tag
            subprocess.run(['gh', 'release', 'download', tag, '--repo', REPO,
                            '--dir', str(directory)], check=True)
            check_pack(directory, pack)
            (directory / (tag + '.pwc')).replace(root / (tag + '.pwc'))
        verify(app, root, False)
        if promote:
            for name in FILES:
                shutil.copyfile(root / name, ROOT / 'production' / name)
            print('Review and commit both production files together.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, required=True)
    modes = parser.add_subparsers(dest='mode', required=True)
    build = modes.add_parser('stage')
    build.add_argument('source', type=Path)
    build.add_argument('destination', type=Path)
    build.add_argument('--recertify', action='store_true')
    modes.add_parser('audit')
    modes.add_parser('promote')
    args = parser.parse_args()
    if args.mode == 'stage':
        stage(args.source.resolve(), args.destination, args.app, args.recertify)
    else:
        audit(args.app, args.mode == "promote")
