# Windows environment diagnostics

**Observed 15 December 2026, Asia/Calcutta.** Windows Application Control denied the native extension `internal.cp312-win_amd64.pyd`. The Code Integrity operational log records enforcing event 3077 under policy `VerifiedAndReputableDesktop`, policy ID field `27555.1000.240208`, status `0xc0e90002`, at 16:48:59 IST. Event 3033 accompanied it. The same policy denied CPython's `_socket.pyd` and `unicodedata.pyd`. This explains why resolving the MyPy dependency alone would leave the current Windows application and test runner blocked.

## Interpreter and installed package

- Probed `<approved-managed-python>`, CPython 3.12.13, 64-bit AMD64, MSC v.1944. `sys.prefix` equaled `sys.base_prefix` and neither `VIRTUAL_ENV` nor `CONDA_PREFIX` was set. The command aliases point to WindowsApps. Probes used the managed executable with `-I -B` and explicitly inserted the existing `backend/.venv/phase06-base/Lib/site-packages`; no activation or environment creation occurred.
- The tested binary is `backend/.venv/phase06-base/Lib/site-packages/librt/internal.cp312-win_amd64.pyd`. The same relative file also exists in the existing `final`, `phase03`, `phase06` and `verify` environments. Only the phase06-base copy was examined for provenance.
- Its owning distribution is `librt==0.17.0`, the Mypyc runtime library. `librt-0.17.0.dist-info/METADATA` records MIT and `mypy_extensions>=1.2.0`. `WHEEL` declares `cp312-cp312-win_amd64` and non-pure. `INSTALLER` says `uv`. `direct_url.json` is absent. Its 40,448 bytes matched the installed `RECORD` SHA-256, `66cf4d64a534a86c79980b0c2259847d57530ec03f7362219aae29e887f9003e`. Local Authenticode inspection returned `NotSigned`. The matching RECORD and signature status describe the installed file. They do not establish the reputation decision process or a verified chain back to a previously installed archive.
- The lock declares the PyPI registry and a CPython 3.12 Windows x64 `librt` wheel on files.pythonhosted.org with archive SHA-256 `1c172aef403e2f26d0ea7c68201e8137cc0f349773202bea6bfbe82777bcdb91`. This is a wheel hash, whereas RECORD hashes the installed member. Dependency chain is development group → `mypy==2.4.1` → `librt==0.17.0` on CPython → native `librt.internal`. `librt` is a type-checking dependency here. [Project manifest](../../../backend/pyproject.toml) · [Lockfile](../../../backend/uv.lock)

## Isolated import results

| Probe | Exit | Result |
| --- | ---: | --- |
| `ast` | 0 | Imported from base CPython. |
| `librt.internal` | 1 | Application Control blocked the named extension. MyPy's historical startup failure is consistent with it. |
| `unicodedata` | 1 | Application Control blocked the standard-library extension. Project BM25 tokenization imports it. |
| `_socket` | 1 | Application Control blocked the standard-library extension. |
| `fastapi` | 1 | Starlette → HTTP/email standard library → `socket` → blocked `_socket`. The API and API-backed verification are affected. |
| `pytest` | 1 | Startup reached blocked `unicodedata` before collection. All pytest modules are affected in this environment. |
| `coverage` | 1 | No module in the probed package path. Coverage tooling is absent from the lock. |

Each probe had its own fresh process. The dependent FastAPI and pytest imports were checked once to localize their actual startup failures. No model initialization was attempted after the dependency gates failed. Native Python starts, AST/static work passes, and Git `2.55.0.windows.3`, uv `0.12.2` and Ruff `0.17.6` run. Native test collection, full API and dense execution are blocked in the inspected runtime. This is a statement about the measured interpreter and installed packages.

The sandbox denied Event Log access. An approved read-only query of `Microsoft-Windows-CodeIntegrity/Operational` filtered event IDs 3033/3077 and matched filenames. The bounded result associated all three modules with the same enforcing policy. No security changes or bypasses were attempted. [Verification commands and results](REGRESSION_VERIFICATION.md)
