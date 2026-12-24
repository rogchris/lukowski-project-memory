# Third-party notices and distribution boundaries

The project is licensed under Apache License 2.0. See LICENSE and NOTICE.
Third-party components retain the licenses and copyright notices identified
in the versioned inventory and in their upstream distributions.

The source checkout references dependencies through pyproject.toml and uv.lock.
The [versioned inventory](docs/dependencies.md) lists all 63 external lock entries
and two build tools. Development, platform-only and audit dependencies differ
from installed runtime components. The project wheel declares requirements.
Docker images also contain CPython, Alpine and native code.

## Runtime notices

- MIT family includes MCP, mcp-types, Pydantic, pydantic-core, PyJWT, jsonschema,
  referencing and other packages in the inventory. Preserve applicable copyright,
  permission and warranty notices. cffi declares MIT-0.
- BSD packages include Starlette, Uvicorn, httpx2, httpcore2, idna and Click.
  Keep the relevant upstream license, disclaimer and non-endorsement conditions.
- cryptography declares Apache-2.0 OR BSD-3-Clause. Its wheel includes OpenSSL.
  The Python builds also include python-multipart and opentelemetry-api under
  Apache-2.0. Preserve applicable notices and licenses. Check upstream NOTICE
  files and changes under [section 4](https://www.apache.org/licenses/LICENSE-2.0).
- The image contains native extensions from cryptography, pydantic-core, rpds-py
  and cffi. Keep their distributed license files and embedded SBOMs. Review
  transitive Rust notices, Unicode data and LLVM exceptions separately. The
  OpenSSL build in the cryptography wheel differs from Alpine's libssl.
- Keep the [Python license and bundled notices](https://docs.python.org/3/license.html)
  from the interpreter. [SQLite](https://www.sqlite.org/copyright.html) is
  dedicated to the public domain. The Alpine identifier is blessing.

- sqlean-py declares the zlib/libpng license. Its wheel bundles SQLite and extensions
  with their own licenses. The container images do not include it.

## Image distribution gate

The image is a separate distribution. Retain all applicable notices in the
image or accompanying materials. Account for files in inherited layers even
when they are removed in a later layer. Inspect the released digest for each
architecture. An SBOM by itself does not satisfy source provision duties.

| Component examples | Review before shipping |
|---|---|
| BusyBox, apk-tools, Alpine baselayout, scanelf | [GPLv2 §3](https://www.gnu.org/licenses/old-licenses/gpl-2.0.html). Supply the matching complete source, downstream patches and build/install scripts through a compliant route. |
| readline, gdbm | [GPLv3 §6](https://www.gnu.org/licenses/gpl-3.0.html). For network distribution arrange equivalent access to corresponding source at no additional charge. |
| libintl, libnsl, parts of libcom_err and keyutils | [LGPL](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html). Check the exact version, replacement/relinking rights and source provision. |
| ca-certificates and certificate bundle | [MPL 2.0 §§3.1–3.2](https://www.mozilla.org/en-US/MPL/2.0/). Inform recipients where to obtain the covered source and retain applicable notices. |
| musl, ncurses, bzip2, zlib, OpenSSL and other native packages | Check APK declarations against upstream copyright and source files. Retain distinct permissive and mixed-license notices. |

Review the exact library relationships before treating components as separate
aggregates. Inspect compiler runtime exceptions and bundled code. Archive source
and build recipes for each applicable component alongside the release. A link
to a moving upstream branch is inadequate evidence. Until those materials and
rights are cleared, keep image distribution disabled.

Ollama and Qwen weights are optional external examples. Neither is distributed
in the image or Python package. GitHub-hosted CI actions and the external badge
service retain their respective terms. No third-party logo is bundled.
