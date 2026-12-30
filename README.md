# Pathwise Catalogue

[Pathwise for Android](https://github.com/Tabletop-Games/Pathwise) downloads campaign puzzles in [individual releases](https://github.com/Tabletop-Games/Pathwise-Catalogue/releases). Each tag such as `pack-000010` holds one 10,000-level Pathwise Catalogue file and its SHA256SUMS. GitHub also supplies source archives.

[Production](production) contains the signed cumulative manifest and signature for build 16. [Git history](https://github.com/Tabletop-Games/Pathwise-Catalogue/commits/main/production/) preserves the previous signed pairs. The signed tag field still identifies the legacy batch on the application repository. The dedicated mirror uses the pack number. Keep the original assets while older builds depend on them.

## Verify

Use a full clone of this repository. For a shallow checkout, run `git fetch --unshallow`. Use Python 3.10+, authenticated GitHub CLI and a clean checkout of [the pinned application verifier](https://github.com/Tabletop-Games/Pathwise/tree/d7284f8eb43c4b69ac206b24410262ba7c4229ea) with Flutter dependencies installed.

```sh
python3 -m unittest
python3 catalogue.py --app ../Pathwise audit
```

The tools replay changes to the two production files along the first parent of main. Each promotion must increment the catalogue version by one, change the signature and append 1 to 100 packs without changing earlier entries. Keep main history intact. Inspect past releases with `git log --first-parent -- production/`.

The audit downloads every active release, checks its exact assets and hashes, then verifies all packs against the signed manifest using the game's trusted public key.

## Publish

1. Follow the [production](https://tabletop-games.github.io/Pathwise/catalogue/catalogue-production/) and [publishing](https://tabletop-games.github.io/Pathwise/catalogue/catalogue-publishing/) guides. Publish immutable npm packs first. Keep the next complete signed export outside this repository. Use a clean checkout of published main and leave production unchanged while staging.
2. Run the first command below against the full signed export. New batches are re-certified before staging. Inspect each draft. Matching releases are reused on retries. Mismatches stop publication.
3. Run the second command to publish the drafts. Publish the original GitHub batch for legacy clients. Then run the third command to download and verify all releases before updating production locally.

```sh
python3 draft.py --app ../Pathwise ../signed-export
python3 draft.py --app ../Pathwise --publish ../signed-export
python3 catalogue.py --app ../Pathwise promote ../signed-export
```

4. Review and commit both production files together. Verify the public URLs and run the audit. Publish the signed npm manifest last. Never overwrite a published pack or commit signing keys. A failed promotion leaves the previous production pair on GitHub.

For local staging use `python3 catalogue.py --app ../Pathwise stage ../signed-export ../release-assets --recertify` with a new output directory.

[GPL-3.0](LICENSE) · [Credits](https://tabletop-games.github.io/Pathwise/project/credits/)
