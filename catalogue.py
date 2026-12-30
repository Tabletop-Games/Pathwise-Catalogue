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
APP = '6226be17a972488e8dbe4525d9fe8297f0f8fa30'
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


def git(root, *args):
    return subprocess.check_output(['git', *args], cwd=root).strip().decode()


def pair(directory):
    return tuple((directory / name).read_bytes() for name in FILES)


def history(root=ROOT):
    """Replay published states on main, ignoring intermediate branch commits."""
    require(git(root, 'rev-parse', '--is-shallow-repository') == 'false',
            'Full history required. Run git fetch --unshallow')
    paths = ['production/' + name for name in FILES]
    commits = git(root, 'log', '--first-parent', '--reverse', '--format=%H',
                  'HEAD', '--', *paths).splitlines()
    require(commits, 'Missing production history')
    packs = []
    previous = None
    for version, commit in enumerate(commits, 1):
        current = tuple(subprocess.check_output(['git', 'show', f'{commit}:{path}'],
                                                cwd=root) for path in paths)
        require(all(0 < len(data) <= 1 << 20 for data in current), 'Client download limit')
        require(not previous or current[1] != previous[1], 'Signature must change with manifest')
        packs = validate(json.loads(current[0]), version, packs)
        previous = current
    require(pair(root / 'production') == previous, 'Uncommitted production changes')
    return len(commits), packs


def candidate(source, root=ROOT):
    version, previous = history(root)
    data, signature = pair(source)
    require(0 < len(data) <= 1 << 20 and 0 < len(signature) <= 1 << 20,
            'Client download limit')
    require(signature != (root / 'production' / FILES[1]).read_bytes(),
            'Expected a new signed export')
    return version + 1, validate(json.loads(data), version + 1, previous)


def published_head():
    head = git(ROOT, 'rev-parse', 'HEAD')
    remote = subprocess.check_output(['gh', 'api', f'repos/{REPO}/commits/main',
                                      '--jq', '.sha'], text=True).strip()
    require(head == remote and not git(ROOT, 'status', '--porcelain'),
            'Use clean published main')
    return head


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
    version, packs = candidate(source)
    verify(app, source, full)
    destination.mkdir(parents=True, exist_ok=False)
    for pack in packs:
        if pack['since'] != version:
            continue
        tag = pack_tag(pack)
        directory = destination / tag
        directory.mkdir()
        name = tag + '.pwlp'
        shutil.copyfile(source / name, directory / name)
        (directory / 'SHA256SUMS').write_bytes(checksum(pack))
        check_pack(directory, pack)
    print(f'Catalogue {version}: {len(packs)*10000:,} total levels')
    return [pack for pack in packs if pack['since'] == version]


def pack_tag(pack):
    return f"pack-{pack['number']:06d}"


def checksum(pack):
    return f"{pack['sha256']}  {pack_tag(pack)}.pwlp\n".encode('ascii')


def check_pack(directory, pack, *, legacy=False):
    name = pack_tag(pack) + '.pwlp'
    expected = {name, 'SHA256SUMS'}
    sums = checksum(pack)
    if legacy:
        # The first ten releases retain their original checksums and files.
        original = pack_tag(pack) + '.pwc'
        expected.add(original)
        sums = sums.replace(b'.pwlp', b'.pwc')
        require(digest(directory / original) == pack['sha256'], 'Legacy pack mismatch')
    require({p.name for p in directory.iterdir()} == expected,
            f'{name}: unexpected assets')
    data = directory / name
    require(data.stat().st_size == pack['bytes'] and digest(data) == pack['sha256'],
            f'{name}: pack mismatch')
    require((directory / 'SHA256SUMS').read_bytes() == sums,
            f'{name}: checksum mismatch')


def audit(app, source=None):
    if source is None:
        _, packs = history()
        directory = ROOT / 'production'
    else:
        head = published_head()
        _, packs = candidate(source)
        directory = source
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in FILES:
            shutil.copyfile(directory / name, root / name)
        for pack in packs:
            tag = pack_tag(pack)
            directory = root / tag
            subprocess.run(['gh', 'release', 'download', tag, '--repo', REPO,
                            '--dir', str(directory)], check=True)
            check_pack(directory, pack, legacy=pack['since'] == 1)
            (directory / (tag + '.pwlp')).replace(root / (tag + '.pwlp'))
        verify(app, root, False)
        if source is not None:
            require(head == published_head(), 'Main changed during verification')
            _, checked = candidate(root)
            require(checked == packs, 'Candidate changed during verification')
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
    modes.add_parser('promote').add_argument('source', type=Path)
    args = parser.parse_args()
    if args.mode == 'stage':
        stage(args.source.resolve(), args.destination, args.app, args.recertify)
    else:
        audit(args.app, args.source.resolve() if args.mode == 'promote' else None)
