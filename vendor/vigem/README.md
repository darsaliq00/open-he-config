# ViGEm files

Bundled so Gamepad mode can make a virtual Xbox 360 controller without a Python package that installs
the driver by itself.

- `ViGEmClient.dll` (x64): ViGEmClient by Nefarius Software Solutions, MIT licence,
  https://github.com/nefarius/ViGEmClient. Copied from the `vgamepad` 0.1.0 package (MIT licence).
  Licence text: `ViGEmClient-LICENSE.txt`.
- `ViGEmBusSetup_x64.msi`: the ViGEmBus driver installer by Nefarius Software Solutions, BSD-3-Clause
  licence, https://github.com/nefarius/ViGEmBus. The app only starts it when the user clicks
  "Install controller driver" on the Gamepad page. Licence text: `ViGEmBus-LICENSE.txt`.
