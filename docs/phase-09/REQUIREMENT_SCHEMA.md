# Requirement extraction API and schema

`POST /api/v1/repositories/{repository_id}/analysis/requirements/extract` is part of the existing opt-in local repository API. Send an authorized repository ID and one Git revision. The request body accepts the single field `revision`. A full commit SHA makes the input reproducible.

```http
POST /api/v1/repositories/demo/analysis/requirements/extract
Content-Type: application/json

{"revision":"HEAD"}
```

The service pins the revision before discovery. Unknown repositories and revisions return the existing 404 errors. Invalid revision syntax and invalid request bodies return 422. Repository access, Git availability and Git timeouts follow the established repository API error mapping. Unsafe, malformed or unsupported evidence inside a successfully opened snapshot is reported in the response diagnostics. The existing local API enablement and authorization settings apply.

| Response field | Contents |
| --- | --- |
| `repository_id`, `commit_sha`, `policy_version` | Repository ID, resolved Git object identity, and frozen policy version. |
| `facts` | Stable fact ID, category, state, normalized alternatives and evidence. States are `DECLARED`, `DERIVED`, `CONFLICTING` and `UNRESOLVED`. |
| `requirements` | Stable requirement ID, category, required information, applicability, policy rule and version, normalized expected facts, supporting fact IDs, evidence, methods and limitations. |
| `diagnostics` | Fixed issue codes, affected categories and a safe repository-relative path when available. |
| `summary` | Successful blob read count, fact count, applicability totals and extraction completeness. A complete scan can still yield unknown applicability when declarations are missing. |

Each fact uses normalized fields for name, scope, numeric constraint, declared target and dependency extras as applicable. When applicability is unknown, conflicting alternatives remain visible on their supporting facts. The rule does not emit them as expected facts.

Every citation includes the repository ID, immutable SHA, relative blob path, extraction method and a structured locator. The locator is a list of configuration keys and zero-based entry indexes for TOML or INI, or a key/symbol with a 1-based inclusive line range for line-based sources and AST observations. For INI, entry positions refer to nonblank parsed entries. Supporting evidence is represented as a safe projection of declarations through the normalized values and locator. Raw excerpts and arbitrary metadata values are excluded.

See the [verified example](TEST_RESULTS.md#loopback-demonstration) for two committed snapshots of a synthetic project without a README. See the [policy spec](EXTRACTION_POLICY.md) for identity and applicability rules.
