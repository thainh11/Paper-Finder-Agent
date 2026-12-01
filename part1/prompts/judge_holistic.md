Given a literature search request and one paper, rate how well the paper answers the request.
(Holistic secondary judge, UMBRELA-style; it sees no rubric.)

Search request:
<<<
{query}
>>>

Paper:
- Title: {title}
- Venue / year: {venue} / {year}
- Abstract: {abstract}
- Full-text snippets: {snippets}

Consider what the user actually needs, then measure how well the paper's content matches each
part of the request, and how trustworthy that match is given only the text above.

Return `grade`:
3 = perfectly relevant: satisfies every stated requirement.
2 = highly relevant: satisfies the core requirements, minor gaps or one requirement unverifiable.
1 = somewhat relevant: on topic but misses at least one stated requirement.
0 = not relevant.
