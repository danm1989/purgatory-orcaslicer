<p align="center">
  <img src="assets/purgatory-banner.png" alt="Purgatory for OrcaSlicer" width="100%">
</p>

<p align="center"><em>Where your print waits for judgement.</em></p>

<p align="center">
  <a href="https://cloud.orcaslicer.com/p/3cdf713da63c"><img alt="OrcaCloud Subscribers" src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fapi.orcaslicer.com%2Fapi%2Fv1%2Fplugins%2Fshare%2F3cdf713da63c&query=%24.subscriber_count&label=OrcaCloud%20Subscribers&style=flat-square&color=7E86F0&cacheSeconds=3600"></a>
  <a href="https://cloud.orcaslicer.com/p/3cdf713da63c"><img alt="OrcaCloud Likes" src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fapi.orcaslicer.com%2Fapi%2Fv1%2Fplugins%2Fshare%2F3cdf713da63c&query=%24.like_count&label=Likes&style=flat-square&color=7E86F0&cacheSeconds=3600"></a>
  <a href="https://cloud.orcaslicer.com/p/3cdf713da63c"><img alt="Release" src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fapi.orcaslicer.com%2Fapi%2Fv1%2Fplugins%2Fshare%2F3cdf713da63c&query=%24.version&label=Release&prefix=v&style=flat-square&color=7E86F0&cacheSeconds=3600"></a>
  <a href="LICENSE"><img alt="Licence: PolyForm Shield 1.0.0" src="https://img.shields.io/badge/Licence-PolyForm%20Shield%201.0.0-7E86F0?style=flat-square"></a>
  <img alt="OrcaSlicer 2.5+" src="https://img.shields.io/badge/OrcaSlicer-2.5%2B-5A61C9?style=flat-square">
  <img alt="Python, single file" src="https://img.shields.io/badge/python-single%20file-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="No extra packages" src="https://img.shields.io/badge/Dependencies-none-2E9E6A?style=flat-square">
</p>

Purgatory is an OrcaSlicer plugin that shows where your purge goes on multi-colour prints, helps you find the lowest flush each colour swap really needs, and tracks the time, filament and money you could save.

**Calibrate once. Save time.**

> [!WARNING]
> Individual results will vary greatly on your printer, there is no exact science. Your time savings could be less than the reference test print, or offer no savings at all. Please read [Downsides](#downsides) before you rely on it, and [report anything odd](https://github.com/danm1989/purgatory-orcaslicer/issues).

---

## Who it's for

Purgatory helps most where a colour change means pushing filament through a shared nozzle:

- **Dual-nozzle printers** such as the Bambu Lab H2D
- **IDEX printers**
- **Single-nozzle printers with an AMS or MMU** (Bambu AMS, Happy Hare, AFC and similar)

Printers that swap toolheads and hotends, like the Snapmaker U1 or Bambu Lab H2C, already purge very little, so there's no gain here.

## Potential savings

Our test print was the **Majora's Mask**\* (8 colours, about 75 h, Bambu Lab X2D, 4 colour swaps calibrated), Purgatory's proven flush values showed the potential to save, per print:

| Less purge | Less flushing time | Filament cost |
|---:|---:|---:|
| **212 g** | **4 h 45 m** | **4.87** |

Out of the box, Purgatory's suggestions match OrcaSlicer's own filament-saving defaults. The savings above only come once you **calibrate** your swaps and prove they need less than Orca's values.

<sub>\* Potential savings, estimated against OrcaSlicer's default flushing volumes. Results vary with your printer, PTFE tube length, slicer profile and filament.</sub>

<p align="center">
  <img src="assets/orca-cloud/purgatory-hero.png" alt="Purgatory: where your print waits for judgement" width="100%">
</p>

---

## What it does

Purgatory adds a **Purgatory** tab to OrcaSlicer. Slice a plate and it reads the result.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/overview-dark.png">
  <img src="assets/screenshots/overview-light.png" alt="Overview tab" width="100%">
</picture>

### Overview
The headline numbers for the slice: purge waste, filament changes, flush and prime tower weight, purge cost and an estimated time saving. Below that, **Suggested optimisations** lists what you could change and roughly what each one has the potential to save.

### Flush Values
One row per colour swap, with how often it happens, Orca's value, Purgatory's estimate and a **New value** column showing exactly what will be applied.

- New values follow Orca's own flush estimate. No hidden contingency is added on top, since Orca's figures already carry a margin.
- Purgatory still suggests a contingency for each swap, worked out from the colours (dark to light gets more, light to dark less, translucent and support swaps a little extra). It's only used if you click the suggestion or type your own, and the new value updates as you type.
- **After applying** shows the change in flush over the whole print. Select **Show each change** to see it per filament change instead (one per layer where that swap happens).
- Select the swaps you want and **apply** them to a copy of your project.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/flush-dark.png">
  <img src="assets/screenshots/flush-light.png" alt="Flush Values tab" width="100%">
</picture>

### Calibrate
Builds small test prints to find the lowest flush that comes out clean for each swap. See [How calibration works](#how-calibration-works).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/calibrate-dark.png">
  <img src="assets/screenshots/calibrate-light.png" alt="Calibrate tab" width="100%">
</picture>

### Colour Changes
A colour-coded chart of changes per layer, a **Filament Timeline** with a layer scrubber (drag or use the arrow keys), the costliest colour changes and changes per object.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/changes-dark.png">
  <img src="assets/screenshots/changes-light.png" alt="Colour Changes tab" width="100%">
</picture>

### Filaments
Each filament's use, purge and which nozzle it's on, plus live checks against your printer if Live Link is on.

### Costs
What the print and its purge cost. Prices come from your filament profiles (`filament_cost`), or type your own per filament. Spoolman users: sync your prices into your Orca filament profiles and Purgatory picks them up.

### History
A running log of potential savings, one entry per plate. The first flush seen for each swap becomes the baseline, or set any slice as the baseline yourself. With Live Link on, a print only counts once the printer reports it finished. Export to CSV at any time.

### Settings (gear button)
- **Printer:** **Live Link**, an optional, **read-only** link to your printer. Supports Bambu Lab (LAN MQTT), Klipper via Moonraker (Happy Hare, AFC) and OctoPrint. Used to check loaded filaments, confirm finished prints and measure real change times. It never sends commands.
- **Timings:** load, unload, nozzle switch, hotend change and flush speed per printer model. The order is your value, then measured times, then your profile, then an assumed value. Every figure is labelled with where it came from.
- **Appearance:** Default (Purgatory's own palette), Orca theme (follows OrcaSlicer's theme) or Custom, plus text font and size, and currency (GBP by default).

---

## How calibration works

1. **Pick the swaps.** The Calibrate tab lists the swaps that may bleed first. Other swaps sit in a fold below. Calibrating every swap has the potential to save the most printing time. The tab shows an estimated print time before you start.
2. **Print the test.** Purgatory saves a copy of your project, `<project> (Purgatory calibration) <date-time>.3mf`, with one small two-colour block per swap, 5 layers each, printed one block at a time. Blocks that share a colour are grouped on the same side. Layer height is set as high as your nozzle allows, grid infill, no prime tower and a traditional timelapse, all to keep the print short. Purge volume doesn't depend on layer height. See [why there's no prime tower](#why-the-test-prints-have-no-prime-tower).
3. **Mark each block** Clean, Streaks or Not sure.
4. **Repeat.** The first test starts at 70% of Orca's value. Clean blocks step down, streaky ones step back up halfway. Each swap stops once clean and streaky are within 25 mm³, or after 4 tests.
5. **Use your proven values.** The lowest clean value becomes the **Proven** value for that swap, used exactly as printed with no extra margin. Proven values are kept per printer and nozzle, and can be exported and shared.

<p align="center">
  <img src="assets/guide/calibration-blocks-grouped.png" alt="Calibration blocks laid out on the plate" width="70%">
</p>

### Why the test prints have no prime tower

- **It's a stricter test.** With a prime tower, the first bit of filament after each swap goes into the tower, Orca adds a small extra prime there, and the tower wipes the outside of the nozzle. Without one, that first extrusion lands straight on the block, so any leftover colour shows. A value that's clean without a tower should also be clean in a real print with one.
- **It's quicker.** There's no tower to build on every layer, and the blocks can print one at a time, so each block only ever swaps between its own two colours.
- **The trade-off.** Because the test is stricter, proven values may sit a little higher than someone printing with a tower strictly needs. That costs a little filament, not quality.
- **Printers without a purge chute.** Bambu Lab printers flush out of the chute, tower or not. Printers that flush into the prime tower instead (Prusa MMU, Happy Hare, AFC and similar) have nowhere to put the flush when the tower is off, so the blocks won't show a real result. Calibration isn't reliable on those printers yet. The rest of Purgatory still works on them.

### Reading the blocks

<p align="center">
  <img src="assets/guide/calibration-block-guide.png" alt="How to read a calibration block: good versus bad" width="100%">
</p>

- **Ignore the bottom layer.** It prints straight after the previous block, so it can carry any colour.
- **Check the lighter half first.** Dark colours hide streaks.
- **Not sure? Leave it on Not sure** and it gets tested again.
- Check in good light, ideally against a white background.

---

## Install

**From Orca Cloud:** subscribe to [Purgatory on Orca Cloud](https://cloud.orcaslicer.com/p/3cdf713da63c) or in the Plugin Hub, then in OrcaSlicer open ***File > Plugins***, click ***Refresh*** and select ***Activate***.

**Manually:** download the file for your system from the [latest release](https://github.com/danm1989/purgatory-orcaslicer/releases/latest), then in OrcaSlicer go to ***File > Plugins > Install local plugin*** and pick it.

| System | File |
|---|---|
| Windows (x86_64) | `purgatory_win_x86_64.py` |
| Windows (arm64) | `purgatory_win_arm64.py` |
| Linux (x86_64) | `purgatory_linux_x86_64.py` |
| Linux (arm64) | `purgatory_linux_arm64.py` |
| macOS (Apple silicon) | `purgatory_macosx_arm64.py` |
| macOS (Intel) | `purgatory_macosx_x86_64.py` |

The files are identical apart from the build name. Needs OrcaSlicer 2.5 or newer and no extra Python packages. Slice a multi-colour plate and open the **Purgatory** tab.

Settings, proven values and history are stored in Purgatory's data folder (`flush.json`, `calibration.json`, `prices.json`, `timings.json`, `history.json`).

---

## Upsides

- **Potential to save time, filament and money** on every multi-colour print once your swaps are calibrated.
- **Proven, not guessed.** Values come from your own printer and filament, not a one-size-fits-all multiplier.
- **Safe by design.** Read-only on G-code. Changes go to a project copy you open yourself. Live Link only reads.
- **Calibrate once.** Proven values are reused on every project with the same swaps, printer and nozzle.
- **See where the purge goes.** Per layer, per swap and per object, with time and cost alongside.
- **Every estimate says where it came from**, whether that's your profile, a measurement or an assumption.

## Downsides

- **Individual results will vary.** As the warning at the top says, there is no exact science: your savings could be less than our test print, or there may be none at all.
- **No calibration, no extra savings.** Without proven values Purgatory matches Orca's filament-saving defaults rather than beating them.
- **Calibration costs a little time and filament up front.** Each test round is a separate print, and a swap can take up to 4 rounds.
- **It can't edit the open project.** OrcaSlicer's plugin API doesn't allow it, so applied values and test prints are saved as copies of your project to open yourself.
- **Calibration needs a purge chute for now.** Test prints turn the prime tower off, which suits Bambu Lab printers and makes the test stricter. Printers that flush into the tower (Prusa MMU, Happy Hare, AFC) can't calibrate reliably yet. See [why](#why-the-test-prints-have-no-prime-tower).
- **Little to gain on hotend-swapping printers** such as the H2C.
- **All times and savings are estimates.** Flush speed can't be measured over Live Link, so it uses your value or an assumed 10 mm³/s.
- **Proven values may be slightly conservative** if you print with a prime tower, because the test has none.
- **Lower flushes carry some risk.** A value that's clean on a test block may show faint bleed on a large light-coloured surface. If you see that, you can raise any swap's contingency.

---

## Also by me: Spoolio

<a href="https://github.com/danm1989/spoolio-orcaslicer"><img alt="Spoolio on GitHub" src="https://img.shields.io/badge/check%20out-Spoolio%20for%20OrcaSlicer-7E86F0?style=for-the-badge&logo=github"></a>

[**Spoolio**](https://github.com/danm1989/spoolio-orcaslicer) is my other OrcaSlicer plugin. Have a look.

---

## Contributing

Testers wanted. Share calibration results, bugs and ideas through the [issue forms](https://github.com/danm1989/purgatory-orcaslicer/issues/new/choose). See [CONTRIBUTING.md](CONTRIBUTING.md) and the [CHANGELOG](CHANGELOG.md).

---

## Licence

Purgatory is source-available under the [PolyForm Shield License 1.0.0](LICENSE).

Required Notice: Copyright (c) 2026 Dan J Moore

Independent community project. Not affiliated with OrcaSlicer or any printer maker.
