# Global news selection policy

Before this change the producer used BBC feeds exclusively. Its legacy culture category used
Entertainment & Arts twice each week. Legacy candidate ranking counted distress words
and then followed feed order without assessing international relevance, place,
cultural context or celebrity recognition. Article retrieval accepted only
BBC domains. Adding feed URLs alone therefore cannot fix the selection policy.

## editorial rules

- Judge the story's relevance independently of the outlet's home country. A
  local story is welcome if its central idea is interesting without familiarity
  with local personalities, television programmes or institutions.
- For celebrity-led stories, require international recognition or a clearly
  international achievement. Recognition of a person does not automatically
  make their domestic television appearance globally interesting. Reject local
  reality-TV results, domestic awards gossip and similar insider stories.
- Explain unfamiliar cultural references naturally in the lesson. Avoid making
  every region's coverage consist only of disasters, conflict or poverty.
- Prefer science, nature, technology, everyday life, food, arts, sport and useful
  social changes with broad appeal. Preserve serious news in the rotation.

## source pool to evaluate

Use a blend of global reporting (Reuters, AP, BBC World) and regional reporting
such as Al Jazeera, CNA, NHK World, Africanews and suitable Latin American
English-language reporting. These are candidates for technical/editorial
assessment, not a claim that every outlet provides an accessible RSS feed or
reusable full text. Test each approved publisher's article extraction, redirects,
source attribution and evidence quality before enabling it. Do not bypass
paywalls, subscribe or use paid feeds without separate authorization.

References: https://reutersbest.com/region/ ;
https://www.ap.org/news-highlights/ ; https://www.aljazeera.com/africa/

## measurable balance

Use a rolling 14-edition window, with targets rather than a rigid daily geography
calendar: at least five broad regions represented, no single country above
four stories, at least half the stories centred outside the UK and US, and at
least four publishers, with no publisher supplying more than half the editions.
Track East/Southeast Asia, South Asia, Africa, Middle East, Europe,
Latin America/Caribbean, North America and Oceania separately. Record genuinely
cross-border stories separately rather than labelling them by publisher location.
If evidence availability prevents a target, record the exception and prefer an
underrepresented region on the next run; do not invent geographic labels or
sacrifice factual quality to satisfy a quota.

## selection process

Gather a small candidate pool across approved sources before drafting. Save the
headline, publisher, date, story location, topic, international-relevance reason,
celebrity relevance when applicable, and rejection reason. Deduplicate the same
event across outlets. Rank for evidence quality, relevance to global learners,
recent country/topic/publisher balance and teachability. Apply the existing full
source evidence and independent lesson reviews after selection. Never change an
already completed edition to meet new editorial targets.

Implement publisher adapters and candidate-selection regression tests together;
keep the current source-evidence requirements. Report a concise weekly balance
summary and any exceptions. The sole producer now runs this policy through `global_news.py` before lesson
creation. Its enabled publishers are BBC, Al Jazeera, CNA, MercoPress and France 24.
Each new selection uses one ChatGPT-authenticated gpt-6.2-sol/Extra High editorial
assessment of the retrieved candidate pool; no API service is used. It retains
its pool, assessments, rejection reasons, rolling balance and exceptions under
`.daily-agent/DATE/news-selection-report.json`. Selected metadata is archived
with the edition so balance improves as the 14-edition window rolls forward.
Unknown historical geography is explicitly reported rather than guessed.

Live feed and article extraction checks passed for the four added publishers.
Africanews was evaluated but is not enabled: tested pages did not reliably
expose sufficient full article evidence. Reuters/AP/NHK remain candidates for
future tested adapters; their names in this policy are not enabled feeds.
A publisher outage is recorded and other publishers remain eligible. If no
candidate meets factual/relevance standards, production stops before lessons.
Completed and already saved valid sources are preserved during recovery.
Diversity targets are preferences after factual quality and relevance, so any
unmet targets are explicit in the balance report rather than forced selections.


Historical geography is now stored separately in `data/news-geography.json`.
Fourteen editions (November 25–December 8, 2026) were reviewed against their
saved source passages. Each label records region, central countries, rationale,
a short evidence excerpt and a source checksum. The selector loads matching
labels only when the archive has no selection geography. A changed source
invalidates its sidecar label; completed lesson bytes are never rewritten.
Cross-border stories with no single national centre keep an empty country list.
The outside-UK/US count requires explicit countries and excludes any story
centred partly on the UK or US; global skywatching or connected-car security is
therefore not counted as a country-specific outside-UK/US story.

CNA extraction removes the embedded `.in-article-games` module and reads leaf
paragraphs, avoiding malformed parent paragraphs that repeat child reporting.
The full-text minimum is still checked after cleanup.
