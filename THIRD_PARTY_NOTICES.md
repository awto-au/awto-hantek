# Third-Party Notices

This repository includes derivative work and references from upstream projects.

## Included in distributed code

1. mfg92/hantek1008py
- Origin: https://github.com/mfg92/hantek1008py
- Copyright: Mathias Grassmann and contributors
- License: Apache License 2.0
- Usage here: Core driver protocol implementation adapted in hantek1008/driver.py.

2. LyndonTate/hantek1008c-linux-gui
- Origin: https://github.com/LyndonTate/hantek1008c-linux-gui
- Copyright: Lyndon Tate and contributors
- License: Apache License 2.0
- Usage here: Additional improvements and behavior changes merged into hantek1008/driver.py.

## Present only as reference material

1. vadter/Hantek1008C
- Origin: https://github.com/vadter/Hantek1008C
- License: No clear OSS license text identified in the imported snapshot.
- Usage here: Stored under reference/ for study; not included in package wheel.
- Redistribution policy: Do not copy source files from this reference into shipped code unless explicit license terms are verified.

2. s-chivikov/hantek1008c-ruslang
- Origin: https://github.com/s-chivikov/hantek1008c-ruslang
- License: MIT
- Usage here: Stored under reference/ for study; not included in package wheel.

## Compatibility summary

- This project is released under Apache License 2.0.
- Apache-2.0 derived code is compatible with redistribution under Apache-2.0 when preserving attribution and notices.
- MIT-licensed reference material is compatible with Apache-2.0 and remains in reference/ only.

## Distribution notes

- The Python wheel includes only:
  - hantek1008/
  - examples/
- The reference/ directory is not included in the wheel output.
