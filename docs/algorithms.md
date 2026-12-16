# Algorithms

## Implemented Git comparison

1. Resolve explicit local branches, tags, HEAD or unambiguous hexadecimal object IDs and verify the target is a commit. Accept SHA-1 and SHA-256 repository object IDs. Resolve each input once per comparison. History records committer timestamps with offsets, full parent IDs and subjects.
2. Enumerate a pinned commit with NUL-separated `ls-tree` records. Read regular blobs by object ID with `cat-file`. List symlink and submodule metadata without dereferencing them. File reads keep exact LF/CRLF source endings and accept inclusive one-based line ranges.
3. Read NUL-separated raw `diff-tree` records between the commits. Detect additions, modifications, deletions, renames and type changes. Git rename detection ordinarily uses 50% similarity and records its score. If candidate blobs exceed 256 KiB each or 8 MiB together, use exact object matching. The response includes the threshold used. Copy detection is disabled. A missing side has null path, mode and object ID. Renames keep both paths and deletions keep the path at base.
4. Request a bounded Git unified diff for pairs of readable text blobs, with three context lines and the Myers algorithm. For a single-sided file, construct the equivalent unified range from its committed lines. Context has both old and new one-based coordinates, additions have only a new coordinate, and removals have only an old coordinate. The diff preserves carriage returns and marks missing trailing newlines. Counts are null for skipped text and zero for an empty or mode-only change.
5. Preserve both commit IDs in each comparison. The summary aggregates only files with available counts and includes the number of those files. Snapshot paging returns the commit ID so callers can pin subsequent pages.

Snapshot categorization starts with known binary extensions, then documentation, configuration, test conventions, source extensions and other. UTF-8 decoding and NUL checks can identify further binary content during reads or comparison. Classification describes naming and content characteristics. Git comparison reports file and line changes. The Python analyzer adds syntax-level observations.

Evaluation callers must use the manifest's pinned base and head IDs for reads, avoid the interactive history API as a model tool, and key cached evidence by repository and commit. Future commits and oracle labels stay outside retrieval and verification inputs. [Experimental protocol](../research/methodology/experimental-protocol.md)

Git semantics used here are documented for [revision resolution](https://git-scm.com/docs/git-rev-parse), [tree listing](https://git-scm.com/docs/git-ls-tree), [raw changes and rename detection](https://git-scm.com/docs/git-diff-tree), and [global options and environment](https://git-scm.com/docs/git).

## Implemented documentation ingestion

1. Resolve the requested revision once. Enumerate the pinned commit's entire tracked tree and read eligible blobs by object ID. Discover case-insensitive `.md`, `.markdown`, and extensionless `README` at any depth. Recognized unsupported document formats, excluded directories, binary content, and special objects appear in skip counts. Evaluation should pass the manifest's base or head ID explicitly.
2. Parse CommonMark with the table rule enabled and HTML parsing disabled. Use top-level ATX and Setext headings to delimit sections and a level stack for their heading paths. Retain leading material in an unheaded section when it has content. Parser maps identify intact paragraphs, lists, quotes, fenced and indented code, and tables. All evidence is sliced from Git's original text, with LF and CRLF preserved. Bare-CR documents are reported as unmappable because Git and Markdown disagree about those line boundaries.
3. `SECTION_AWARE` groups blocks inside one section. It favors mapped block boundaries near the target and preserves a block through the maximum when it fits. Oversized blocks split at a line boundary when possible or at a Unicode character offset. Overlap applies on a forced split within a section. `FIXED_SIZE` slides directly through the document at the target character width with configured overlap. It can cross a heading and labels the chunk with the section at its starting offset. Both strategies cap source excerpt length at the configured maximum.
4. Record one-based inclusive Git line numbers, zero-based half-open character offsets, original source text and per-file ordinals. The derived retrieval text prefixes the file path and heading path. The SHA-256 content fingerprint covers verbatim UTF-8 source. Location identity covers the repository ID, path, headings and offsets. Version-specific chunk identity additionally includes commit SHA, ordinal, source fingerprint and a fingerprint of the strategy and chunking settings. Location identity is deterministic and does not align moved sections.
5. Keep sections and chunks only for documents that fit all processing budgets. Count all discovered candidates in the bounded Git tree. Resource or provenance skips make the ingestion incomplete. The HTTP preview reports when it omits chunks to fit the byte cap.

Repository-wide discovery supplies the documentation search space. Exact provenance lets later experiments audit every citation against the correct historical revision. The two chunking strategies allow a controlled comparison with the same historical inputs. Their defaults are provisional and their relative retrieval quality remains unmeasured. [Markdown parser options](https://markdown-it-py.readthedocs.io/en/latest/using.html)

## Implemented Python structural analysis

1. Resolve base and head once. Use Git's file correspondence, including its rename decisions, to obtain old and new blob IDs. Inspect changed `.py` files and report recognized non-Python source files as unsupported. A missing side of an addition or deletion is distinct from a side that failed parsing.
2. A Python AST is a tree of language constructs such as a function definition, parameter, call, or literal. Parse committed bytes with Python 3.12's built-in `ast` after size, encoding, and token checks. Extract simple name assignments and annotated assignments at module or class scope, imports by alias, classes, functions and methods, async definitions, signatures, decorators, bases and class keywords, bodies, and module/class/function docstrings. Inspect declarations inside conditional blocks in their lexical scope. Record conditions and runtime-dependent expressions as syntax. [Python AST documentation](https://docs.python.org/3.12/library/ast.html)
3. Match unique bindings by qualified lexical path within corresponding files. Imports also use their normalized import form. Duplicate bindings and descendants of ambiguous scopes are withheld and reported. A symbol rename appears as removal and addition. Signature comparison preserves positional-only, positional-or-keyword, variadic positional, keyword-only, and variadic keyword parameters. It compares relative order among shared names and distinguishes absent values, literal `None`, other literals, and expressions.
4. Hash normalized AST fields without source positions. Formatting, comments, and unrelated line shifts leave those hashes unchanged. Compare docstrings separately. When fingerprinting residual bodies, omit declarations compared independently to avoid counting a nested function or method edit again on its enclosing symbol. Unmapped structural differences can produce an unclassified record. Fingerprint equality is a syntactic observation, with no guarantee of runtime equivalence.
5. Slice exact evidence from each committed blob. Record one-based inclusive lines, zero-based UTF-8 byte columns with an exclusive end, and an excerpt hash. Preserve CRLF and account for a UTF-8 BOM in first-line byte columns. Associate hunks only if an added or removed line overlaps the evidence range on the correct side. Report uncertain correspondence when available hunks have no overlap, and unavailable correspondence when Git supplies no text hunks.
6. Compute stable IDs from the repository, both commits, old and new paths, qualified symbol, category, property, and fingerprints. Keep exact excerpts separate from normalized properties. File-level failures and ambiguity affect analysis completeness. The byte-bounded HTTP preview reports when it omits records or file details.

| Changes reported | Examples |
| --- | --- |
| Literal and assignment changes | `CONSTANT_ADDED`, `CONSTANT_REMOVED`, `CONSTANT_VALUE_CHANGED`, assignment additions, removals, annotation changes and expression changes |
| Function and signature changes | Function addition, removal, async/sync kind and body changes. Parameter addition, removal, default, annotation, order and kind changes. Return annotation changes. |
| Classes, imports and metadata | Class addition, removal, base and residual body changes. Import addition and removal. Decorator and docstring changes. |
| Other structural differences | `UNCLASSIFIED_STRUCTURAL_CHANGE` for syntax outside the specific categories. |

The analyzer handles UTF-8 source and compatible ASCII declarations. The literal payload supports JSON-compatible scalars and unary signed numbers. Containers, complex values, and dynamic expressions retain source and fingerprints as expressions. Function-local assignments and complex assignment targets participate in residual body comparison. Dynamic binding, type resolution, runtime usage, and interprocedural effects remain out of scope.

AST parsing and structural comparison are established techniques. DeltaRAG will evaluate whether the resulting identifiers, values, categories, file paths and excerpts improve change-aware retrieval and support version-specific verification. The current records report observed structure. A default value change or body edit does not establish a behavioral effect or a documentation contradiction.

## Implemented B0 deterministic baseline

1. Open one authorized repository and resolve the base and head references once. Compare the pinned source snapshots and ingest the pinned head documentation. Use the complete bounded internal records from both services. The detector validates repository and commit identities and requires documentation excerpts to agree with their original source segments.
2. Extract qualified symbol names, distinctive bare identifiers, exact old and new relative source paths, and named parameters from `parameters.<name>` changes. Emit mechanically normalized sequences of two to eight parts by splitting underscores and ASCII camel-case transitions, then case-folding. Bare names shorter than four characters, generic names in the fixed stop set, and dunder names require a qualified or path reference instead. Bare members require an exact path on the same line, and same-file collisions suppress their bare form. Qualified names that collide across changed files require the path as context. A parameter requires a symbol reference before it on the same line, within the same evidence chunk.
3. Index requested words, qualified identifiers, exact paths, and normalized sequences from verbatim Markdown. Match whole identifier tokens. Normalized prose sequences can span horizontal whitespace on one line. Do not use isolated values as references. Inline backtick spans and fenced examples are recognized without rendering them. Code context can break ranking ties. Every match points to original text and offsets in a head chunk.
4. Rank by the strongest distinct match. The fixed weights are 60 for exact qualification, 50 for exact path, 40 for exact identifier, 35 for case-folded qualification, 30 for case-folded identifier, 20 for normalization, and 10 for contextual parameter. Ties use code context first, then path, chunk offset, and change ID. Weights express ordering.
5. Deduplicate multiple forms matching the same change and absolute source occurrence. Assign an occurrence to the earliest chunk containing it and its contextual witness. Record other containing chunk IDs. Group retained occurrences by structured change and canonical chunk. Candidate IDs hash the method version, repository, pinned commit pair, change ID, and canonical chunk ID. Separate changes remain separate candidates even when they share a document.
6. Run separate narrow rules over retained candidates. `EXPLICIT_INTEGER_V1` requires a changed integer literal, exact symbol reference, both code excerpts, and a standalone head statement in the supported `NAME defaults to N` or code `NAME = N` grammar. Suppress the finding if the same document provides another recognized value for the identifier. `REMOVED_SYMBOL_V1` requires a removed function or class with old evidence and an exact qualified reference or exact reference in a code span. Re-exports, alternative definitions, and historical examples can still make the reference valid. Emit at most one finding of each kind per change and document.

Docstring and unclassified changes are outside matching. All other structured categories can localize references, including body and signature changes. Formatting-only edits supply no structured change. Candidates describe evidence-backed reference matches. Rule findings describe possible issues for review. Unsupported or limited upstream processing, truncated matching, and unavailable chunk evidence prevent an otherwise unmatched change from being reported as a complete `NO_MATCH`. Even a complete `NO_MATCH` only describes the supported search. A paraphrase like “one hour” lacks the mechanical identifier evidence used by B0.

Shared unqualified names can refer to another module, and historical code examples can contain intentionally old values. Aliases, paraphrases, multipart references crossing chunk boundaries, and literal statements outside the supported grammar can escape detection. B0 records contextual parameters for localization. Its optional findings cover explicit integers and removed definitions.

B0 v1.0.0 freezes these matching and ranking rules for comparison. A new rule that changes output requires a new version and a recorded run configuration. Use the same pinned case manifests and labeling protocol when comparing B0 with lexical, semantic, or hybrid approaches. Keep B0 rule findings separate from reference localization metrics. [Experimental protocol](../research/methodology/experimental-protocol.md)

## Planned pipeline

1. Build search queries from old and new symbols, configuration keys, paths, and changed values. Include old identifiers to help locate stale references.
2. Index the versioned documentation chunks. Retrieve lexical candidates via BM25 and semantic candidates via embedding similarity. Fuse ranks using the sum of `1 / (k + rank)` across lists that contain a candidate. Use one-based ranks and freeze the fusion constant and tie-break rule before evaluation. [RRF paper](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf)
3. For a candidate claim, compare the head documentation with base code and head code. A code-induced contradiction requires evidence that the base behavior supported the claim and head behavior conflicts with it. Verify head documentation too, so a simultaneous documentation correction can resolve the candidate. Classify pre-existing issues separately and abstain when the evidence cannot establish the transition.
4. Explore selectively when the initial evidence leaves a concrete unresolved question, such as the definition of a changed default. Read only authorized snapshot evidence through a small set of typed operations. Cap steps, time, tokens, and cost. Stop once evidence is sufficient or a budget is exhausted.
5. Validate paths, revisions, line ranges, quoted excerpts, and evidence roles against immutable snapshots. A finding requires both valid citations and evidence that supports the stated claim. Report uncertainty when the available evidence cannot justify an impact decision.

See the [experimental protocol](../research/methodology/experimental-protocol.md) for comparisons, measurement, and leakage controls.
## Implemented version-aware retrieval

### Corpus and technical tokens

The service reuses internal documentation ingestion. It pins the requested Git revision once, keeps the exact committed excerpts and derived retrieval text, and builds a new index per request. The corpus fingerprint covers repository ID, full commit, chunking, the ordered chunk IDs and derived text hashes, and the representation/model metadata. A search over a partial corpus includes warnings. The byte-bounded HTTP preview has its own completeness flag.

The versioned lexical tokenizer uses NFC normalization and Unicode case folding. It keeps complete technical forms and splits their components at path separators, dots, colons, hyphens, underscores and camel-case/acronym boundaries where appropriate. For example, `TokenExpiry` yields `tokenexpiry`, `token` and `expiry`, and `src/auth.py` yields `src/auth.py`, `src`, `auth` and `py`. Numbers remain searchable. Tokens generated twice from one source match count once for that match. There is no synonym dictionary, stemming or stop-word list.

### BM25 Okapi

For query term `t` and document `d`, `tf` counts token occurrences in `d`, `df` counts chunks containing `t`, `N` is the indexed chunk count, and `avgdl` is the mean chunk token count. Here, each indexed chunk is one BM25 document.

~~~text
idf(t) = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5))
BM25(d, q) = sum over distinct query tokens t:
    idf(t) * tf(t,d) * (k1 + 1)
    / (tf(t,d) + k1 * (1 - b + b * len(d) / avgdl))
~~~

Defaults are `k1=1.5` and `b=0.75`. Repeated query tokens contribute once. A term in one of two chunks has IDF `ln(2)`. If its term frequency is one and that chunk has average length, its contribution is exactly `ln(2)`. Chunks with no matching token are omitted. Empty corpora and queries containing no searchable tokens yield empty lexical rankings. Scores are uncalibrated. [BM25 overview](https://doi.org/10.1561/1500000019)

### Local semantic search

The provider loads the pinned `sentence-transformers/all-MiniLM-L6-v2` MiniLM snapshot on the CPU. Prepared files are loaded locally with custom remote code disabled and safetensors required. The model card describes sentence and short-paragraph retrieval. This model uses the same encoder for queries and documents. At model initialization the provider checks 384 output dimensions and a 256-token sequence limit. It records actual model/library versions when initialization succeeds. [Official MiniLM model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) · [Pinned snapshot](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41)

The model's tokenizer measures exact input including path/heading prefix and special tokens. Query inputs beyond the effective limit fail explicitly. For oversized chunk inputs, the splitter recursively divides the original retrieval string near the midpoint, favoring a preceding space near that point. Each side is independently measured. It preserves contiguous ranges and uses a hard character cut if no nearby space exists. The parent ID and all original source evidence are preserved. Each semantic hit includes the winning half-open character range in the parent's `retrieval_text`, including its tokenizer count. Those offsets are distinct from the exact committed source offsets in the same hit.

The service encodes accepted ranges in bounded batches. A semantic or hybrid corpus limit excludes whole parents. Each vector is checked for dimension, finite values and nonzero norm, then normalized. The score is `dot(a,b) / (norm(a) * norm(b))`, or the dot product after normalization. A parent uses the maximum similarity over its subdivisions with earlier subdivision order breaking equal scores. This can favor longer parents with more chances to match. Semantic scores can be negative and do not establish whether a claim is true or contradicted.

### Reciprocal Rank Fusion

Hybrid search computes independent BM25 and semantic rankings across the same accepted corpus. It takes bounded prefixes at the configured lexical and semantic depths, then computes `RRF(d) = sum(1 / (k + rank(d)))` over lists containing the parent chunk. Ranks are one-based. With `k=60`, a rank-1 and rank-3 appearance yields `1/61 + 1/63`. An absent list contributes zero. Fusion deduplicates the version-specific parent chunk ID. It preserves scores and ranks for contributing lists. Each ranking sorts score descending, then path, source offset and chunk ID. RRF is an established algorithm by Cormack, Clarke and Büttcher. [SIGIR 2009 paper](https://doi.org/10.1145/1571941.1572114)

## Implemented structured change-aware retrieval

The change query builder is version **1.0.0**. It accepts one bounded structural change at a time and returns one combined old/new query or a reason that the change lacks usable query evidence. It uses no inferred behavior or corpus feedback.

~~~text
authorize the repository and pin base and head
compare the two Git trees once and analyze matched Python files
ingest committed Markdown at head and prepare one retrieval corpus
for each eligible structural record under the query budget:
    build the chosen query from the record and its corresponding changed file
    admit fields while the shared query policy allows them
    search the prepared corpus and retain ranked chunk associations
return linked code records, generated queries, documentation and stage flags
~~~

### Raw and structured inputs

- `UNSTRUCTURED_DELTA` uses the actual available Git hunks whose changed lines overlap the AST evidence spans. It keeps verbatim deletion/addition lines with diff signs, alternates sides in evidence priority order, and includes file paths and original hunk context. Changed lines inside the exact spans have priority. Same-file neighboring edits can remain in the hunk. A change with no overlapping hunk has an explicit query-unavailable outcome.
- `STRUCTURED_DELTA` uses the qualified symbol, category wording, available old and new values, parameter name, mechanically split qualified identifier, paths, symbol kind, property name and exact old/new excerpts. It omits body fingerprints from query text. The change record retains the fingerprints. The normalizer uses the existing B0 case and underscore splitting helper independently for each qualification component. For example, `Server.HTTPTimeout_SECONDS` becomes `server http timeout seconds` alongside the original spelling.
- Unclassified changes receive a query-unavailable result. Source ambiguity and unsupported languages typically surface earlier as file-analysis issues. The engine carries those issues forward even when some other files produce usable queries.

| Source category | Structured wording |
| --- | --- |
| Constant additions and removals | Constant assignment added or removed |
| Constant value changes | Constant assignment changed, with the old and new serialized literal values |
| Assignment additions, removals, expressions and annotations | Assignment added/removed or the named assignment expression/annotation changed |
| Function additions, removals, kind and body changes | Function definition added/removed, definition kind changed, or function body syntax changed |
| Parameter additions, removals, default, annotation, order and kind changes | Parameter added/removed or the named property changed, with the observed parameter name present when available |
| Return annotations | Return annotation changed |
| Decorators | Decorator syntax changed |
| Class additions, removals, bases and bodies | Class definition added/removed, class base syntax changed, or class body syntax changed |
| Imports | Import statement added/removed |
| Docstrings | Docstring changed |

One query per record uses whole fields. The common default budget is 768 characters. Raw queries inspect at most 64 fields by default. Dense modes also measure each proposed query using the actual model tokenizer with special tokens and enforce the smaller of the configured 256-token ceiling and the model limit. Lexical mode uses the character and raw-field ceilings and remains independent of an embedding model. Omitted fields are reported rather than silently clipped. The identity hashes the builder version, strategy, repository, pinned revisions, change ID, settings, effective model token ceiling, field decisions and exact query text. Q2 and Q3 use the same dense length policy, model and retrieval configuration.

### Associations, budgets and completeness

Q0 is raw/lexical, Q1 raw/semantic, Q2 raw/hybrid, and Q3 structured/hybrid. Structured/lexical and structured/semantic are independently selectable. The service sends each query to the same request-local BM25 and/or dense index. It uses Phase 06 scoring and RRF as configured. There is no cross-query score fusion. An association is keyed by structured change ID and version-specific chunk ID and holds the contributing query ID. The related change preserves the old and new source evidence; the related document holds exact head text, headings and source coordinates. Multiple changes may link to one chunk and a change may link to multiple chunks. Response joins preserve these relationships when the byte preview is shortened.

Limits default to 32 query attempts, five returned candidates per change, 256 associations and a 256 KiB HTTP preview. The source analyzer, ingestion and retrieval index retain their Phase 04/06 resource limits. A dense request encodes the document corpus once, then performs at most one query encoding per admitted query. Search absence, incomplete upstream inputs, skipped queries, omitted fields, and candidate limits are reported explicitly. Embedding failures return an HTTP error. The ranked results are candidates for later verification.

## Implemented temporal claim verification

Retrieval locates possibly relevant records. Verification asks whether one claim is supported or contradicted within the scope of one snapshot. Phase 08 uses a local generative model for extraction and per-side judgments. Python controls historical alignment, evidence provenance, abstention and temporal labels.

~~~text
authorize and pin both commits
retrieve head-document associations under the Phase 07 configuration
extract exact factual quotations from each selected chunk
for each quotation:
    locate the previous claim conservatively when temporal mode is selected
    reread source blobs and validate exact snapshot spans
    assess each available claim with only its own snapshot's source and quotation
    validate the response and every citation
    apply the deterministic temporal table
return evidence, statuses, limits and independent retrieval and preview counts
~~~

The extractor excludes fenced code, indented blocks, headings, blockquotes and recognized imperative or hypothetical openings. Each accepted quotation is unique within the supplied excerpt, meets standalone sentence/line boundaries and is reconstructed from the pinned file. Identifiers hash the repository, revision, path and verified offsets/content. The verifier treats repository content as untrusted data and receives no tools.

Base alignment uses Git file correspondence including recognized renames. A unique exact quotation in the same historical heading hierarchy aligns unchanged. The numeric-edit rule accepts a unique one-line replacement that has the same nonnumeric text and corresponding heading. A pure insertion or a new file can establish an added claim. Pure-deletion fragments in a selected historical file can yield removed claims. Duplicate, unrelated or complicated wording changes stay unaligned. Whole deleted files do not appear in head-only discovery. Line numbers locate verified spans after alignment.

Each side re-reads the committed AST byte span and checks its hash. It may add same-snapshot diff lines, nearby context and up to two deterministic usage excerpts from top-level functions returning an unshadowed name. The LLM sees only the one quotation and code excerpts for its own revision. An isolated assignment can directly support assessment of an explicitly named literal declaration. Behavioral claims require a cited usage connection to this assignment. An annotation, removed import or removed definition cannot alone settle runtime behavior.

| Reliable alignment | Base assessment | Head assessment | Result |
| --- | --- | --- | --- |
| Unchanged | Supported | Contradicted | Newly introduced drift |
| Unchanged | Contradicted | Contradicted | Pre-existing drift |
| Unchanged | Contradicted | Supported | Resolved drift |
| Unchanged | Supported | Supported | No detected drift |
| Unchanged | Not applicable | Not applicable | Not applicable |
| Modified | Supported | Supported | No detected drift with a synchronized update flag |
| Other or incomplete | Any | Any | Insufficient evidence |

For a synchronized change, base code is assessed against the previous quote and head code against the current quote. The optional counterfactual assessment of the previous quote on head is deferred. Adding or removing documentation does not manufacture a missing claim or verdict. Head-only mode omits temporal labels. Reference validation checks repository, commit, path, offsets and text, and rejects unknown, inappropriate or invented citations. Exact citations establish provenance. The supporting or contradicting interpretation is model-assessed.

Selection, historical blob reads, evidence bytes, prompt size, output size, call attempts, concurrency and wall-clock deadlines bound the process. Time checks between stages cannot preempt Git commands already running under their own timeouts. The approved model tag must exist on a local Ollama server. Explicit unavailability returns HTTP 503. Verification calls do not widen retrieval; oracle selection is a separate diagnostic endpoint. Later exploration can investigate specific missing evidence without changing these initial verification inputs.
