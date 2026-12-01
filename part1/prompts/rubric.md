You are preparing a relevance rubric for a scientific literature search evaluation.
The rubric will be FROZEN before any system output is seen, and an LLM judge will later
check each retrieved paper against every criterion using the paper's title, abstract,
metadata and full-text snippets.

User query:
<<<
{query}
>>>

Write 1-6 criteria that a paper must or should satisfy to be a correct answer to THIS query.
Rules:
- Derive criteria ONLY from the query text. Never name a specific paper, author, system or method
  that the query does not mention: the judge must verify properties, not guess identities.
  Exception: if the query itself refers to one specific known paper (e.g. "the BERT paper",
  "the Vaswani 2017 paper"), write one `identity` criterion per referenced paper.
- Decompose only what the user actually asked for. Do not add requirements the user did not state
  or clearly imply; do not drop any stated requirement, including very specific experimental details.
- Ignore conversational filler and background that is not a requirement.
- One criterion = one independently checkable property. Keep each under 30 words.
- Mark `must: true` for requirements without which the paper is not an answer; `must: false`
  for preferences ("especially", "for example", "preferably").
- Ranking modifiers about recency or status ("latest", "most recent", "classic", "early",
  "highly cited", "top-tier") are `kind: metadata`, `must: false`. Explicit filters
  ("published in 2024", "at EMNLP 2024", "by author X") are `must: true`.
- `kind` is one of: content, study_design, metadata (author, venue, year, affiliation, citation),
  negation (the paper must NOT have a property), numeric (a quantity threshold), identity.
- `evidence` says where a judge will most likely find the evidence: title_abstract, full_text, or metadata.
- `gs_query`: the single best Google Scholar query string an expert would type for this need
  (<= 200 characters; quotes, OR, author:"...", source:"..." and -term are allowed; no year terms).
  Use only terms derivable from the query: do NOT add paper titles, author names, dataset or
  method names that the query does not contain.
- `year_from` / `year_to`: the Google Scholar date-range filter explicitly implied by the query, or null.
