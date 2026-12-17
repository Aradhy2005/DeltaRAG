# Offline annotation format

Run the CLI from `backend/` using the approved locked Python 3.12 environment. It writes deterministic JSON to stdout, so send each record to a new file in restricted data storage. There is no HTTP endpoint or retrieval input for this package.

```text
python -m research_annotations template --repository-id repo-001 --commit-sha <full-sha> --reviewer-id reviewer-001 --origin SYNTHETIC
python -m research_annotations validate <packet.json> --repository <authorized-local-repository>
python -m research_annotations compare <left.json> <right.json> <alignment.json> --repository <authorized-local-repository>
```

Create one template per reviewer and revision. Use `INDEPENDENT_HUMAN` only for actual independently collected labels. A template uses `complete: false` and an empty reference array. Complete the array before marking the assignment complete. A verified completed packet may contain no candidates. The portable paths in the packet never include the local repository root.

| Object | Required fields and validation |
| --- | --- |
| Unit | `repository_id` (`repo-001` form), full lowercase Git `commit_sha`, `origin`, frozen `protocol_version` 1.0.0 and `policy_version` 0.1.0. |
| Packet | `unit`, `reviewer_id` (`reviewer-001` form), boolean `complete`, and up to 192 `references`. Reviewer-local semantic keys must be unique. |
| Reference | `semantic_key`, extractor `category`, `required_information`, `expected_facts`, `applicability`, `priority`, `evidence`, `confidence`, and `reason`. Applicable requires facts and evidence. Confirmed non-applicability requires scope evidence and no settled facts. Unknown can retain citations without settled facts. Duplicate facts or citations are rejected. |
| Evidence | `path`, inclusive 1-based `start_line` and `end_line`. Use a safe relative file and at most 100 lines per reference. Citation checks resolve the packet SHA and inspect tracked regular UTF-8 blobs. They reject missing, out-of-range, symlink and oversized sources. They do not assess whether the cited lines justify the label. |
| Alignment | Same `unit`, distinct `left_reviewer` and `right_reviewer`, a `decision` of `HUMAN_REVIEWED` or `SCRIPTED_FIXTURE` as appropriate, and one-to-one `matches` with explicit `left_key` and `right_key`. Unmatched keys are retained in the report. No keys are auto-matched. |

An example reference for a synthetic revision:

```json
{
  "semantic_key": "python-runtime",
  "category": "RUNTIME_COMPATIBILITY",
  "required_information": "State the declared compatibility constraint.",
  "expected_facts": ["python>=3.10"],
  "applicability": "APPLICABLE",
  "priority": "MANDATORY",
  "evidence": [{"path": "pyproject.toml", "start_line": 3, "end_line": 3}],
  "confidence": "HIGH",
  "reason": "The pinned package metadata declares the supported runtime for installation."
}
```

For two packets from the same synthetic unit, an alignment records `"left_reviewer": "reviewer-001"`, `"right_reviewer": "reviewer-002"`, `"decision": "SCRIPTED_FIXTURE"`, and for example `"matches": [{"left_key": "python-runtime", "right_key": "python-compatibility"}]`. Copy the exact unit record into that alignment. Complete validated packets should be frozen before alignment. The CLI verifies reviewer order and exact unit identity and validates both sets of citations before emitting a comparison.

Canonical output sorts object keys and packet reference, fact and evidence arrays. A packet is capped at 2 MiB of input. Citation discovery uses at most 12,000 tree entries, 32 distinct files per packet and 64 KiB per read. Git commands retain their existing limits. Human review still owns evidence adequacy and privacy. [Rubric](ANNOTATION_RUBRIC.md) · [Agreement statistics](PILOT_PROTOCOL.md#agreement-statistics)
