# Dependency review

Inventory from uv.lock and distribution metadata. Includes development, audit and platform-specific packages. Labels reflect upstream declarations. Check the actual license files and bundled native code before distributing wheels or images.

| Package | Version | Declared license |
|---|---|---|
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| attrs | 26.1.0 | MIT |
| boolean-py | 5.0 | BSD-2-Clause |
| cachecontrol | 0.15.0 | Apache-2.0 |
| certifi | 2026.11.20 | MPL-2.0 |
| cffi | 2.1.1 | MIT-0 |
| charset-normalizer | 3.5.3 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| colorama | 0.4.6 | BSD License |
| cryptography | 51.0.0 | Apache-2.0 OR BSD-3-Clause |
| cyclonedx-python-lib | 11.14.0 | Apache-2.0 |
| defusedxml | 0.7.1 | PSFL |
| filelock | 4.3.2 | MIT |
| h11 | 0.16.0 | MIT |
| httpcore2 | 2.17.0 | BSD-3-Clause |
| httpx2 | 2.17.0 | BSD-3-Clause |
| httpx2-jsfetch | 1.0 | BSD-3-Clause |
| idna | 3.20 | BSD-3-Clause |
| iniconfig | 2.3.1 | MIT |
| jsonschema | 4.26.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| license-expression | 30.4.4 | Apache-2.0 |
| markdown-it-py | 4.3.0 | MIT License |
| mcp | 2.3.0 | MIT |
| mcp-types | 2.3.0 | MIT |
| mdurl | 0.1.2 | MIT License |
| msgpack | 1.2.4 | Apache-2.0 |
| opentelemetry-api | 1.45.3 | Apache-2.0 |
| packageurl-python | 0.17.6 | MIT |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pip | 26.3 | MIT |
| pip-api | 0.0.35 | Apache License |
| pip-audit | 2.10.1 | Apache Software License |
| pip-requirements-parser | 32.0.1 | MIT |
| platformdirs | 4.14.9 | MIT |
| pluggy | 1.7.0 | MIT |
| py-serializable | 2.2.0 | Apache-2.0 |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic-core | 2.50.5 | MIT |
| pygments | 2.21.0 | BSD-2-Clause |
| pyjwt | 2.15.1 | MIT |
| pyparsing | 3.3.3 | MIT |
| pytest | 9.2.0 | MIT |
| python-multipart | 0.0.34 | Apache-2.0 |
| pywin32 | 312 | PSF |
| referencing | 0.37.0 | MIT |
| requests | 2.34.2 | Apache-2.0 |
| rich | 15.0.0 | MIT |
| rpds-py | 2026.9.1 | MIT |
| ruff | 0.17.6 | MIT |
| sortedcontainers | 2.4.0 | Apache 2.0 |
| sqlean-py | 3.55.0 | zlib/libpng |
| sse-starlette | 3.7.1 | BSD-3-Clause |
| starlette | 1.10.0 | BSD-3-Clause |
| tomli | 2.5.0 | MIT |
| tomli-w | 1.2.0 | MIT License |
| truststore | 0.10.5 | MIT |
| typing-extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.5 | MIT |
| urllib3 | 2.8.0 | MIT |
| uvicorn | 0.55.0 | BSD-3-Clause |
| uv | 0.13.15 | MIT OR Apache-2.0 |
| uv-build | 0.13.15 | MIT OR Apache-2.0 |

sqlean-py bundles SQLite and optional extensions, which stay disabled. Only `--stdio`
uses it. The container images leave it out. It was added after the release audit below.

The runtime also uses CPython, SQLite and Alpine Linux. Run apk info -vv
in the image and inspect the license fields in /lib/apk/db/installed.
Before distributing an image, collect notices and corresponding source
for the exact package versions, including BusyBox, readline, apk-tools,
other GPL/LGPL packages and MPL certificate data. Check upstream terms
for scanner labels such as blessing and X-11. No binary distribution is approved.
Ollama and model weights are optional external examples and are not bundled.

## 0.1.0 release audit

The declared licenses of the 62 third-party lock entries and two uv tools
were checked against their version-specific PyPI metadata on 2026-12-13.
The target images contain 28 external Python distributions and 38 Alpine
records, including one virtual dependency group. Five upstream SBOMs in
cryptography, pydantic-core and rpds-py also describe native components.
For the 127 registry crates with SHA-256 digests, the license files were
collected from matching crate archives. Seven cryptography workspace crates
inherit Apache-2.0 OR BSD-3-Clause from the verified 51.0.0 source archive.
Upstream SBOMs can include build-only code. A recorded dependency alone does
not prove a specific binary linkage.

Check OpenSSL 4.1.1 in the cryptography wheel separately from the Alpine
library. The libgcc entry in auditwheel metadata needs confirmation of the
actual distributed files and applicability of the GCC Runtime Library Exception.
Keep [Unicode notices](https://www.unicode.org/license.txt) and review
compiler-specific exceptions. See [third-party notices](../THIRD_PARTY_NOTICES.md).
