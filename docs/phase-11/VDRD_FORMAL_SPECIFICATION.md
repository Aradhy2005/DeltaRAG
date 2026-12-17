# VDRD requirement evolution

Let \(V_b,V_t\) be immutable commits of one authorized repository and \(P\) its supported versioned policy. Compute \(R_b=\operatorname{Extract}(V_b,P)\) and \(R_t=\operatorname{Extract}(V_t,P)\) independently. An observation carries a stable ID, category, required information, policy rule and version, normalized expected facts, applicability and revision-local evidence.

The discovered ID universe is the union of the two indexed record sets. The determinate applicable comparison domain is narrower. It contains IDs with a valid semantic identity, confirmed applicability on at least one side, and either confirmed supported absence on the other side or a comparable pair of applicable fact sets. Let \(I_b,I_t\) contain the determinate IDs applicable at the base and target respectively. Then

- \(A=I_t\setminus I_b\) is **ADDED**.
- \(X=I_b\setminus I_t\) is **REMOVED**.
- \(M=\{i\in I_b\cap I_t:f_b(i)\not\equiv f_t(i)\}\) is **MODIFIED**.
- \(U=\{i\in I_b\cap I_t:f_b(i)\equiv f_t(i)\}\) is **UNCHANGED**.

These sets are mutually exclusive and partition \(I_b\cup I_t\). Duplicate IDs, incompatible identities, unknown applicability, unconfirmed absence and facts without a supported equivalence decision are reported as **UNRESOLVED** outside the partition. Confirmed absence on both sides is counted as excluded and has no evolution record. IDs absent from both discovered sets have no row at all.

```text
authorize repository, then pin both refs
extract base and target independently from the resolved Git commits
reject incompatible policy identity or version
build maps of identity -> list of records, and inspect each side's discovery scope
for ID in sorted union of both maps:
    if duplicate IDs or incompatible rule/category semantics: emit unresolved
    else if either applicability unknown: emit unresolved
    else apply the confirmed-absence table
    if both applicable: compare normalized fact components or emit unresolved
    keep full counts, and return at most the requested number of records
```

## Applicability table

A is applicable. N is explicit and supported non-applicability. C is an absent record with closed comparable discovery. U is unknown. Q is absent with no proof, or a non-applicable assertion whose evidence is insufficient for this comparison. Cells are base → target and assume identity compatibility.

| Base / target | A | N | C | U | Q |
| --- | --- | --- | --- | --- | --- |
| A | Compare facts | Removed | Removed | Unresolved | Unresolved |
| N | Added | Excluded | Excluded | Unresolved | Unresolved |
| C | Added | Excluded | No ID discovered | Unresolved | Unresolved |
| U | Unresolved | Unresolved | Unresolved | Unresolved | Unresolved |
| Q | Unresolved | Unresolved | Unresolved | Unresolved | Unresolved |

The C/C and Q/C cases where neither side has any record cannot enter the discovered universe. The table still applies when one side supplies a non-applicable record reclassified as Q.

## Complexity

Extraction runs twice and is bounded by the existing Git tree, blob, parsing and read budgets. Its cost depends on tree size and source parsing. With expected constant hash lookup and bounded identifier lengths, index construction, category validation and identity alignment require expected \(O(n+m+d)\) time for \(n,m\) requirements and \(d\) diagnostics. There is no all-pairs search. Sorting \(k\) unique IDs costs \(O(k\log k)\). Comparing each pair indexes its \(f\) facts in expected \(O(f)\) time, then sorts their fact key union in \(O(f\log f)\). Sorting duplicate candidates adds work proportional to the duplicate group sizes and serialized content. Version and field normalization depend on their bounded input lengths. The implementation retains both input results, ID lists and an output preview, plus per-pair fact indexes. Memory is linear in retained input and output size under the usual hash-table assumptions. Pathological hash collisions and costly values fall outside those expected bounds.

A requirement evolution result is a statement about the obligations at two commits. Documentation coverage and temporal deficiency status require a separate audit. [Alignment contract](ALIGNMENT_CONTRACT.md)
