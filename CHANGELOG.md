# Changelog

## [Unreleased]

First release candidate, for real-world testing. Purgatory has only been tested against a stand-in for OrcaSlicer and mock printers so far, not yet in a real OrcaSlicer install or on a real printer.

Best suited to H2D, IDEX, dual-nozzle and single-nozzle AMS/MMU printers.

### Added
- **Overview**: purge waste, filament changes, flush and prime tower weight, purge cost, estimated time saving and suggested optimisations.
- **Flush Values**: per-swap estimates that follow Orca's own flush volumes with no hidden contingency, a suggested contingency per swap (dark to light, light to dark, translucent, support, material change) that you can click to use or override, a New value column, an After applying column that shows the whole print or, when selected, each change, and apply to a project copy.
- **Calibrate**: stepped test prints from 70% of Orca's value, one small 5-layer block per swap, grouped by colour and fitted to your bed. Mark blocks Clean, Streaks or Not sure. Proven values (the lowest clean value, used as printed) are kept per printer and nozzle, with export and import.
- **Colour Changes**: changes per layer chart, Filament Timeline with layer scrubber, costliest colour changes and changes per object.
- **Filaments**, **Costs** (prices from filament profiles or typed overrides) and **History** (potential savings per plate, CSV export).
- **Settings**: read-only **Live Link** to your printer (Bambu Lab LAN MQTT, Moonraker, OctoPrint), timings per printer model, and Appearance (Default, Orca theme or Custom; text font and size; currency).
- Buttons use the theme's accent: Purgatory's palette by default, Orca's own accent only with the Orca theme.

### Please note
- Without calibration, Purgatory matches Orca's defaults rather than beating them.
- Test prints have no prime tower. That makes the test stricter and quicker on Bambu Lab printers, which flush out of a chute. Printers that flush into the tower (Prusa MMU, Happy Hare, AFC) can't calibrate reliably yet.
- If a test block sits off the plate, press **A** in Orca to arrange.
- All times and savings are estimates. On our Majora's Mask test print, potential savings were 212 g less purge, 4 h 45 m less flushing and £4.87 per print. Results vary with your printer, PTFE tube length, slicer profile and filament.
