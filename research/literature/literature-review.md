# Literature review

The [original project brief in Git](../../docs/repository-audit.md) supplies the software maintenance problem and the fixed-baseline comparison. The sources below establish methods used in the design. Their evaluation settings differ from historical documentation change impact analysis.

- Robertson and Zaragoza describe BM25 within the probabilistic relevance framework. DeltaRAG plans to use BM25 for exact symbols, flags and configuration keys. [Publisher record](https://doi.org/10.1561/1500000019)
- Cormack, Clarke and Büttcher combine rank positions without comparing raw scores across retrieval systems. DeltaRAG plans to use RRF to combine lexical and semantic rankings. [Author-hosted paper](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf)
- Lewis et al. show how a generation model can consume explicitly retrieved evidence on knowledge-intensive NLP tasks. DeltaRAG plans to retrieve evidence from pinned repository snapshots and validate citations against their original sources. [NeurIPS proceedings](https://papers.nips.cc/paper/2020/hash/6b493230205f780e1bc26945df7481e5-Abstract.html)

The [literature matrix](literature-matrix.csv) and [BibTeX entries](references.bib) record source metadata. Related work on documentation drift, temporal verification and selective exploration still requires verification. See [research gaps](../../docs/research-gaps.md).
