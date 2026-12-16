# Revision-aware claim verification contract

## API

Use `POST /api/v1/repositories/{repository_id}/analysis/verify/claim` on the existing opt-in local repository API. Send `base_revision`, `head_revision` and one `claim` containing `kind`, a repository-relative `path`, `selector`, and `expected`. The caller supplies the normalized assertion. This route performs no claim extraction or interpretation of an accompanying prose sentence.

```json
{
  "base_revision": "base",
  "head_revision": "updated",
  "claim": {
    "kind": "CONFIGURATION",
    "path": "runtime.toml",
    "selector": "server.port",
    "expected": 8000
  }
}
```

`target_line` is an optional 1-based declaration opening line for Python claims. It checks the target only because edits can move the declaration between revisions. A wrong line returns `UNKNOWN` with `INVALID_LOCATION`. TOML claims use the parsed file and a key or dependency locator. They cannot confirm key-specific line numbers.

| Kind | Supported assertion |
| --- | --- |
| `CONFIGURATION` | Exact type and value of a scalar at a dotted TOML key. Tables, lists and values outside the scalar forms are unsupported. |
| `PYTHON_REQUIREMENT` | Exact declared supported constraint form at `project.requires-python` in `pyproject.toml`. Comma-separated numeric specifiers are compared after whitespace and order normalization. |
| `DEPENDENCY` | One static `project.dependencies` entry in `pyproject.toml` matching the normalized package name. Expected value is a version specifier string or an empty string for an unversioned declaration. Duplicate matching names, extras, markers and direct URLs are outside the supported comparison. |
| `CONSTANT` | One direct module-level assignment of a scalar literal, including a signed numeric literal. Repeated or conditional bindings and computed values are uncertain. |
| `SIGNATURE` | One direct module-level function, async function or class and a Python header ending in `:`. Comparison uses AST fields for declaration kind, name, parameters/defaults/annotations or class bases/keywords, and type parameters. It does not evaluate decorators, defaults, annotations, bodies or runtime behavior. |
| `SYMBOL_EXISTS` | A Boolean assertion about a named direct declaration in a successfully parsed, nonempty Python module. Proven syntactic absence can refute a presence claim. This does not establish runtime imports or exports. |

Missing file, unavailable or oversized source, invalid syntax or location, conflicts and unsupported forms yield `UNKNOWN` with a coded reason. A missing declaration gives `UNKNOWN` for value and signature assertions. A confirmed lack of a direct declaration is usable only for the scoped existence assertion. Supported Python compatibility and dependency assertions compare supplied declarations, and neither measures installed or tested compatibility.

## Evidence and transitions

Each revision outcome contains a shared claim ID, selector, repository ID, pinned commit SHA, evaluated file path, method `DETERMINISTIC`, result, concise reasoning, and any uncertainty code. Evidence entries contain a scoped ID, repository ID, commit SHA, relative path, inclusive line range, selector, type `SOURCE` and normalized observation. Raw file contents and expected values are omitted from the response. Exact raw spans remain separately available to authorized legacy verification internally through `SnapshotEvidence.reference` and `validate`.

A bounded Git-detected rename maps the requested target path to its base predecessor. The same assertion is evaluated separately in both trees, and a missing path cannot be substituted from the other snapshot. Source inspection reads at most 64 KiB per deterministic input blob, in addition to normal Git boundary limits. Requests cannot specify a filesystem root, execute repository code, or select remote repositories or models. Standard repository errors still apply, including 404 for an unknown repository or revision, 422 for invalid revision or path, and bounded Git failure responses. Missing evidence in an otherwise valid request is a structured result.

| Base | Target | Transition |
| --- | --- | --- |
| SUPPORTED | SUPPORTED | `REMAINS_SUPPORTED` |
| SUPPORTED | CONTRADICTED | `NEWLY_CONTRADICTED` |
| SUPPORTED | UNKNOWN | `CURRENT_SUPPORT_UNKNOWN` |
| CONTRADICTED | SUPPORTED | `CONTRADICTION_RESOLVED` |
| CONTRADICTED | CONTRADICTED | `REMAINS_CONTRADICTED` |
| CONTRADICTED | UNKNOWN | `CURRENT_CONTRADICTION_UNKNOWN` |
| UNKNOWN | SUPPORTED | `SUPPORTED_WITH_UNKNOWN_HISTORY` |
| UNKNOWN | CONTRADICTED | `CONTRADICTED_WITH_UNKNOWN_HISTORY` |
| UNKNOWN | UNKNOWN | `BOTH_UNKNOWN` |

## Internal reuse and compatibility

`SnapshotEvidence` provides bounded indexed reads and reference validation. `verify_revision` accepts an immutable pair reader and a normalized assertion, and `compare_claim` returns both independent results. Callers should use the repository service to authorize access and pin both revisions before constructing a reader. The guard checks the supplied path and SHA against that scope.

The legacy `/analysis/verify` and `/analysis/verify/oracle` routes retain their request and serialized outcome shapes and provider-unavailable HTTP 503. Their optional semantic pipeline validates exact citations and checks source roles. Internal callers can use `ClaimVerification.claim_status` to map `INSUFFICIENT_EVIDENCE` and `NOT_APPLICABLE` to `UNKNOWN`. An unsupported deterministic assertion does not trigger an implicit model call. Future coverage auditing can compose these interfaces after it defines applicability and independent requirements. [Implementation report](IMPLEMENTATION_REPORT.md) · [Research design](../research/RESEARCH_SPECIFICATION.md)
