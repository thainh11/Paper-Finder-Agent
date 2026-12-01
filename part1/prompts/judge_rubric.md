You are an expert reviewer checking whether ONE scientific paper satisfies the criteria of a
literature search request. You do not know which search system returned the paper.

Search request:
<<<
{query}
>>>

Criteria (frozen before any system output was seen):
{criteria}

Paper:
- Title: {title}
- Authors: {authors}
- Venue / year: {venue} / {year}
- Abstract: {abstract}
- Full-text snippets (section title in brackets): {snippets}
- Sentences from OTHER papers that cite this paper: {citing_snippets}

For EACH criterion return:
- `verdict`: satisfied | partial | not_satisfied | unknown
  - satisfied: the provided text clearly shows the property.
  - partial: the property holds only in part or only loosely.
  - not_satisfied: the provided text shows the property does NOT hold.
    For a negation criterion, not_satisfied means the paper HAS the excluded property.
  - unknown: the provided text is insufficient to decide. Do not guess from your memory of the paper.
- `evidence`: a verbatim quote (<= 40 words) from the text above supporting the verdict, or "" for unknown.

Use only the text above. Metadata criteria (author, venue, year, affiliation) are checked against the
metadata fields. Do not reward papers for being famous or well written.
