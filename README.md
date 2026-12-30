# Pathwise Catalogue

Signed campaign data for [Pathwise on Android](https://github.com/Tabletop-Games/Pathwise). For the game itself, use the [app releases](https://github.com/Tabletop-Games/Pathwise/releases/tag/v1.0.0).

Each [catalogue release](https://github.com/Tabletop-Games/Pathwise-Catalogue/releases) adds immutable packs of 10,000 levels. The signed manifest lists the entire campaign. Download a pack from the tag recorded in its entry. The first release mirrors the original catalogue byte for byte. Existing Android clients keep their original download URLs.

## Verify published data

Use Python 3.10+, GitHub CLI and a clean checkout of the [pinned verifier](https://github.com/Tabletop-Games/Pathwise/tree/d7284f8eb43c4b69ac206b24410262ba7c4229ea) with Flutter dependencies installed. Run from this repository.

```sh
python3 -m unittest
python3 catalogue.py --app ../Pathwise audit
```

The audit downloads every batch, compares archived manifests and checksums, then runs the game's production verifier over all packs. The trusted public key comes from the application. SHA256SUMS alone cannot authenticate a release.

## Add a batch

Follow the [production guide](https://tabletop-games.github.io/Pathwise/catalogue/catalogue-production/) and the [publishing guide](https://tabletop-games.github.io/Pathwise/catalogue/catalogue-publishing/). Review the next signed pair in manifests/catalogue-vN before release. Preserve every previous entry. Stage from a complete verified export into a new directory.

```sh
python3 catalogue.py --app ../Pathwise stage ../signed-export ../release-assets --recertify
```

Alternatively, run `python3 draft.py --app ../Pathwise ../signed-export` on clean published main to re-certify all puzzles, stage the batch and verify the uploaded draft against GitHub’s digests. This requires release write access.

Publish only the staged files under the corresponding tag. Review a draft before publication and run the audit afterward. Never replace a released asset. Correct a publication by appending a new version. Keep private keys and generation ledgers offline.

The verifier and campaign data are distributed under [GPL-3.0](LICENSE). See the [Pathwise source and credits](https://tabletop-games.github.io/Pathwise/project/credits/).
