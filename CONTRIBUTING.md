# Contributing to Purgatory

Thanks for helping test Purgatory. It's a release candidate, so real-world results matter most.

Purgatory is source-available under the PolyForm Shield License 1.0.0 (see
[LICENSE](LICENSE)). You can use, change and share it, but not to make a
product that competes with Purgatory.

## Reporting results and bugs

- **Calibration results:** use the *Calibration result* issue form. Photos of your blocks help a lot.
- **Bugs:** use the *Bug report* form. Include your OrcaSlicer version, printer, AMS/MMU and nozzle size.
- **Ideas:** use the *Feature request* form.

Please don't post printer access codes, API keys or serial numbers in issues or screenshots.

## Code

The plugin lives in `plugin/purgatory/purgatory_any.py`. Please keep to how it's built:

- One file, standard library only, no extra packages.
- Read-only on G-code and the open project. Changes go to a project copy.
- The printer link only reads. It never sends commands.
- Keep code lean: short names, comments of a sentence or two.
- UI text short and plain. Say "potential to save", not "saves".

Before opening a pull request:

```bash
pip install ruff
ruff check plugin scripts
python scripts/check_version.py
python scripts/build.py
```

## Releasing

1. Bump the version in **both** places at the top of `purgatory_any.py`: `# version = "x.y.z"` and `PLUGIN_VERSION`.
2. Add a `## [x.y.z] - YYYY-MM-DD` section to `CHANGELOG.md`. It becomes the release notes and the OrcaCloud changelog.
3. Push a tag `vx.y.z`. The Release workflow builds a file per OS and opens a **draft** GitHub release.
4. Check the draft and click **Publish release**. That runs the OrcaCloud publish workflow (when the `ORCACLOUD_PUBLISH` repository variable is `true`).

## Contributor Licence Agreement

By opening a pull request you agree that:

1. The contribution is your own work, or you have the right to submit it.
2. You keep the copyright in your contribution.
3. You grant Dan J Moore a perpetual, worldwide, non-exclusive,
   royalty-free and irrevocable licence to use, copy, change, distribute,
   sublicense and relicense your contribution, as part of Purgatory or
   otherwise.
4. Your contribution is given "as is", without warranty.

Please tick the agreement box in the pull request template. Pull requests
without it cannot be merged.
