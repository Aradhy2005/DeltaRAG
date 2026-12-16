# Phase 09 implementation report

Phase 09 independently derives repository-level documentation requirements from a single pinned Python repository snapshot. It adds an opt-in extraction endpoint and six initial policy rules. Markdown content, previous revisions and model output are outside the extraction input.

## Architecture

- `requirement_extraction.py` authorizes the repository, resolves one immutable commit, discovers supported tracked sources, and reuses bounded Git blob reads. Known console scripts can contribute a statically located Python function using the existing bounded AST parser.
- `requirement_facts.py` parses the bounded metadata formats, projects safe declaration fields, and attaches revision-specific evidence. `requirement_policy.py` reconciles alternatives and applies policy 0.1.0 independently of HTTP and Git.
- `schemas/requirements.py` defines the typed evidence, facts, applicability and API results. The existing opt-in repository router is the only integration point. Existing API operations and error handling remain available.

Fact identity and requirement identity address different needs. A declared dependency is a fact. Its setup relevance is assessed in a scoped requirement so the policy does not mandate listing every package. A conflict retains evidence and alternatives with an unknown applicability decision. A successful read of a supported manifest can justify non-applicability only within the declared dependency and console scopes. Stable requirement IDs do not include values, line numbers or commits.

## Security and bounds

The authorized Git adapter performs read-only, time- and output-bounded commands. The extraction service inspects at most 12,000 tree entries, reads at most 32 blobs of up to 64 KiB, emits at most 192 declaration observations, and uses a 5,000-node AST limit per parsed Python blob. It stops starting further blob reads after the 20-second request read budget. A started Git call retains its existing per-command timeout. Unsupported or constrained discovery produces diagnostics. Symlinks, submodules and unsupported object types are not opened as sources. Tracked content is neither executed nor checked out. Values from environment examples and raw parser errors never appear in responses.

## Research scope

This implements part of O1 under a small engineering policy tested on synthetic fixtures. O2 VDRD differencing, O3 multi-agent generation and repair, O4 independent document-quality validation and O5 controlled evaluation remain proposed. The 20-repository, 60-pair, four-configuration experiment remains as specified. A useful Phase 10 scope is literature-grounded policy refinement and an annotation rubric that can assess evidence and eligibility separately from requirement alignment.

[Policy](EXTRACTION_POLICY.md) · [API schema](REQUIREMENT_SCHEMA.md) · [Verification and fixture](TEST_RESULTS.md) · [Research traceability](../audit/phase-07a/RESEARCH_TRACEABILITY_MATRIX.md#phase-09-requirement-extraction)
