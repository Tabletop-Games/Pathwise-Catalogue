import copy
import json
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
        self.original = c.validate(json.loads(
            (c.ROOT/'manifests/catalogue-v1/manifest.json').read_bytes()), 1, [])

    def test_current(self):
        c.history(c.ROOT/'manifests')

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

    def test_production_pair(self):
        folders, _ = c.history(c.ROOT / 'manifests')
        self.assertIn(c.active(folders), (len(folders), len(folders)-1))

    def test_pack_assets(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            folder = c.Path(tmp)
            file = folder / 'pack-000010.pwc'
            file.write_bytes(b'test')
            pack = dict(self.original[9], bytes=4, sha256=c.digest(file))
            (folder / 'SHA256SUMS').write_bytes(c.checksum(pack))
            c.check_pack(folder, pack)
            file.write_bytes(b'fail')
            with self.assertRaises(ValueError):
                c.check_pack(folder, pack)
