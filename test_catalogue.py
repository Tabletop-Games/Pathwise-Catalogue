import copy
import json
import subprocess
import tempfile
import unittest

import catalogue as c


def extend(packs, version, count):
    entries = copy.deepcopy(packs)
    for number in range(len(packs)+1, len(packs)+count+1):
        entries.append(dict(packs[-1], number=number, first=(number-1)*10000+1,
                            last=number*10000, since=version,
                            tag=f'catalogue-v{version}',
                            package=f'@tabletop-games/pathwise-pack-{number:06d}'))
    return dict(format=1, rulesVersion=2, channel='production', packSize=10000,
                catalogueVersion=version, totalLevels=len(entries)*10000, packs=entries)


class HistoryTest(unittest.TestCase):
    def setUp(self):
        data = json.loads((c.ROOT / 'production' / 'manifest.json').read_bytes())
        self.original = [pack for pack in data['packs'] if pack['since'] == 1]

    def test_current(self):
        version, packs = c.history()
        self.assertEqual(version, packs[-1]['since'])

    def test_synthetic_ten_million(self):
        packs = self.original
        for version in range(2, 12):
            batch = extend(packs, version, 90 if version == 2 else 100)
            packs = c.validate(batch, version, packs)
        self.assertEqual(packs[-1]['last'], 10_000_000)
        self.assertLess(len(json.dumps(batch, indent=2).encode()), 1 << 20)

    def test_invalid_batches(self):
        for n in (0, 101):
            with self.assertRaises(ValueError):
                c.validate(extend(self.original, 2, n), 2, self.original)
        for index, key, value in [(0,'sha256','0'*64), (-1,'first',100002),
                                  (-1,'since',1), (-1,'tag','latest')]:
            data = extend(self.original, 2, 1)
            data['packs'][index][key] = value
            with self.assertRaises(ValueError):
                c.validate(data, 2, self.original)

    def test_pack_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = c.Path(tmp)
            file = folder / 'pack-000010.pwlp'
            file.write_bytes(b'test')
            pack = dict(self.original[9], bytes=4, sha256=c.digest(file))
            (folder / 'SHA256SUMS').write_bytes(c.checksum(pack))
            c.check_pack(folder, pack)
            file.write_bytes(b'fail')
            with self.assertRaises(ValueError):
                c.check_pack(folder, pack)


    def test_rejects_duplicate_assets_and_obsolete_checksums(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = c.Path(tmp)
            file = folder / 'pack-000010.pwlp'
            file.write_bytes(b'test')
            pack = dict(self.original[9], bytes=4, sha256=c.digest(file))
            sums = folder / 'SHA256SUMS'
            sums.write_bytes(c.checksum(pack))
            duplicate = file.with_suffix('.pwc')
            duplicate.write_bytes(file.read_bytes())
            with self.assertRaisesRegex(ValueError, 'unexpected assets'):
                c.check_pack(folder, pack)
            duplicate.unlink()
            sums.write_text(f"{pack['sha256']}  {duplicate.name}\n")
            with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
                c.check_pack(folder, pack)


class GitHistoryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = c.Path(temp.name)
        self.production = self.root / 'production'
        self.production.mkdir()
        self.source = self.root / 'candidate'
        self.source.mkdir()
        self.git('init', '-q')
        original = json.loads((c.ROOT / 'production/manifest.json').read_bytes())
        initial = [p for p in original['packs'] if p['since'] == 1]
        self.first = extend(initial, 1, 0)
        self.second = extend(initial, 2, 1)
        self.commit(self.first, b'first')
        self.write(self.source, self.second, b'second')

    def git(self, *args):
        subprocess.run(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.org',
                        '-c', 'commit.gpgsign=false', *args], cwd=self.root, check=True)

    def write(self, directory, data, signature):
        (directory / 'manifest.json').write_text(json.dumps(data))
        (directory / 'manifest.sig').write_bytes(signature)

    def commit(self, data, signature):
        self.write(self.production, data, signature)
        self.git('add', 'production')
        self.git('commit', '-qm', 'Promote')

    def test_append_and_replay(self):
        self.assertEqual(c.candidate(self.source, self.root), (2, self.second['packs']))
        self.commit(self.second, b'second')
        self.git('commit', '--allow-empty', '-qm', 'Unrelated change')
        self.assertEqual(c.history(self.root), (2, self.second['packs']))
        with self.assertRaises(ValueError):
            c.candidate(self.source, self.root)

    def test_changed_old_pack(self):
        self.second['packs'][0]['sha256'] = '0' * 64
        self.commit(self.second, b'second')
        with self.assertRaisesRegex(ValueError, 'historical'):
            c.history(self.root)

    def test_gap(self):
        self.second['catalogueVersion'] = 3
        self.commit(self.second, b'third')
        with self.assertRaises(ValueError):
            c.history(self.root)

    def test_partial_update(self):
        self.commit(self.second, b'first')
        with self.assertRaisesRegex(ValueError, 'Signature'):
            c.history(self.root)

    def test_shallow_checkout(self):
        self.commit(self.second, b'second')
        self.git('clone', '-q', '--depth=1', self.root.as_uri(), 'shallow')
        with self.assertRaisesRegex(ValueError, 'unshallow'):
            c.history(self.root / 'shallow')
