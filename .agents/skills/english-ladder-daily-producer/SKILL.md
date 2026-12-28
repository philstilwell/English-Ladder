---
name: english-ladder-daily-producer
description: Produce, recover, publish, and verify the daily English Ladder news edition through the sole ChatGPT-authenticated Codex producer. Use for scheduled editions and manual recovery of their lessons, reviews, translations, illustration, or publication.
---

# English Ladder daily producer

Work on Phils-2024-MacBook-Pro.local in `/Users/philstilwell/.local/share/EnglishLadder/English-Ladder`
using the existing checkout and installed environment. The static archive is
too large for a second checkout. GitHub Actions runs offline checks only.

Use the ChatGPT-authenticated Codex CLI with `gpt-6.2-sol`. Routine supervision,
lesson drafting, translation, translation editing and the image-tool request use
High reasoning. Source selection and each independent final lesson review use
Extra High. PDFs are generated offline. Use ChatGPT's built-in image generation. Use included allowance first; authorized
existing credits may cover any shortfall, including the image.
[Estimate credit use](references/recovery.md#usage-or-capacity) before it begins. Stop if neither can
support the work. No paid API fallback, API keys, Gemini, fallback publisher, purchases, resets,
top-ups, subscription, billing, credential, security, hosting, schedule, or
audio changes. The runner alone handles generation and rebuilds.

## Preflight and run

1. Run this gate **before resolving the edition or checking publication**:

   ```bash
   .venv/bin/python daily_schedule.py --wait-for-start
   ```

   Wait through any early dispatch and use only the printed date as `DATE`.
   The opportunities are 22:30, 23:30, and 00:30 in America/New_York.
   The two evening starts target the next local date. The 00:30 start recovers
   that same edition. Keep local wall-clock times across daylight saving.

2. In the required checkout, check the local completion record first:

   ```bash
   .venv/bin/python daily_publication.py --date "$DATE" --completed-only
   ```

   If successful, exit immediately. This matches the saved edition files to a
   receipt written after full live verification and requires no pending handoff.
   For December 23, 2026 onward the receipt also requires independent verification
   of the permanent public archive, including the dated manifest and catalog.
   Skip repository fetches, dependency/sign-in checks, live probes, browser checks,
   generation, tests and rebuilds on this path. A missing, invalid or changed
   receipt, or a pending handoff, continues through the normal checks below;
   it does not authorize regeneration or handoff clearing.
   For scheduled runs, keep the printed edition date and the completed-only
   result together in the run log. Record a successful shortcut in automation
   memory before exiting so it can be distinguished from an active producer
   lock or a publication handoff.

3. Confirm the required checkout, installed dependencies, ChatGPT sign-in and
   `CODEX_THREAD_ID`. Inspect status and fetch `origin/main`. Fast-forward a
   clean checkout as needed. Ignore untracked dotfiles under `generated_images/`,
   including Finder's `.DS_Store`. The repository's `.gitignore` applies this
   rule to both status and staging. Preserve only recognized edition artifacts
   backed by `.daily-agent/DATE/`. Stop on other unrelated changes, a checkout
   you cannot safely synchronize, or an unavailable prerequisite.

4. Check for a completed edition:

   ```bash
   .venv/bin/python daily_publication.py --date "$DATE" --require-published
   ```

   If already live with no handoff and `public_archive_pending` is absent or
   false, exit. If already live with a handoff, go to ownership and live
   verification below. If already live with no handoff but
   `public_archive_pending` is true, verify the live browser interactions and
   finish publication without regenerating, rebuilding, or pushing the edition.
   Otherwise run:

   ```bash
   .venv/bin/python plan_daily_runner.py --date "$DATE"
   ```

   Preserve saved source, approved levels, reviewed translations and matching
   illustration. A valid draft can resume at review. The runner caps lesson
   attempts at five per level per run. After a failure, retain state and logs.
   See [recovery guidance](references/recovery.md) for manual repairs, capacity
   errors, and credit estimates. During an authorized manual recovery, use
   a precise source-supported correction when the saved reviewer identifies
   an isolated problem. Validate the corrected draft and let the runner
   submit the whole lesson to a fresh independent reviewer.

   New editions use `global_news.py` through the sole runner. It gathers full
   evidence across BBC, Al Jazeera, CNA, MercoPress and France 24, then uses one
   ChatGPT-authenticated gpt-6.2-sol/Extra High editorial assessment before drafting.
   Include that assessment in any required credit estimate. No paid feed or API
   fallback. Factual quality and international relevance precede rolling
   country/region/publisher/topic balance; celebrity stories must pass both
   international recognition and international event-interest gates.
   Never bypass a rejected or empty candidate pool by selecting BBC feed order.
   Preserve saved valid sources and completed editions. Inspect
   `.daily-agent/DATE/news-selection-report.json` for failures and exceptions.
   In Sunday's completion report include the concise rolling balance and any
   unknown historical geography; no new schedule is needed.

5. Follow the runner's final status:

   - `already_running`: exit immediately.
   - `ready_to_publish`: this chat owns the durable publication handoff.
   - `publication_pending`: recover only the saved publication, as follows.

   For pending publication, use the reported owner (or the saved owner in
   `publication-pending.json` on the already-live path). Read only that chat
   with the supported Codex app `read_thread` tool, one recent turn and bounded
   output. Leave active, waiting, unavailable and unknown owners alone, along
   with any owner whose chat has an ambiguous status. Do not infer abandonment
   from a marker's age or an absent producer process. If the app
   confirms the chat failed or ended and its last commands/tools also stopped,
   transfer ownership under the lock:

   ```bash
   .venv/bin/python plan_daily_runner.py --date "$DATE" --resume-publication-from STOPPED_THREAD_ID
   ```

   Continue only on `ready_to_publish`. This checks the expected owner,
   saved completeness and archive checksum. Do not guess a missing owner,
   delete a marker. Never regenerate or rebuild a pending edition. If resuming the current chat's own
   handoff after an explicit retry, confirm its prior commands ended before
   continuing; no ownership transfer is needed.

## Validate, push, and verify

1. For an unpushed edition, inspect the changed files, illustration and
   provenance, and run `git diff --check`. Stage only expected generated
   publication files; keep state, usage logs, secrets and audio out of Git.
   Review `git diff --name-status HEAD` and untracked paths before staging.
   A site rebuild can also refresh older dated reading pages or move an
   unchanged stylesheet link. If the preflight showed those files were clean,
   compare with `HEAD` and restore only the prior dated files or unrelated
   layout changes that this run generated. Preserve required shared navigation
   and sitemap updates and the runner's scheduled expiry deletions. Leave
   other people's changes in place and stop if their origin is unclear.
   Use the complete-file helper instead of manual path lists or globs:

   ```bash
   .venv/bin/python daily_publication_files.py --date "$DATE" --stage
   ```

   This includes the dated archive JSON, three dated and current pages, Discover,
   lesson data, image metadata/bytes, reviewed translation records, generated
   navigation/sitemaps and expiry deletions. It rejects unrelated work and checks
   that every required file in Git's staging area matches the validated bytes.
   Starting with the December 9, 2026 edition, the same build renders the
   three illustrated teacher/learner PDFs and dated Lesson Plans page from the
   reviewed source. The staging helper includes these files and the permanent
   plan archive. During browser verification open Lesson Plans beneath the
   featured level selector and confirm all three downloads. Include its dated
   link in the completion report. A missing or incorrect packet must be
   recovered before finishing publication.
   Use the current shared templates in `editorial.py`, `lesson_plan_pdfs.py`
   and their stylesheets for every new edition. Check the following details
   in the generated files before pushing and during the existing live check.

   - **Homepage and top menu.** Keep “Free English lessons for real life.”
     and its one-sentence linked introduction. On phones the illustration follows
     the headline. The featured story uses the illustrated
     Lesson Plans cover style, a compact dateline and three spaced,
     color-coded level choices. The dated Lesson Plans link sits below the
     selector. Center the study-route link beneath the captioned illustration.
     Keep the ladder artwork beside the Review panel and retain the requested
     menu capitalization, “Today's Story” and “Daily Stories”.
   - **Reading pages and news archive.** On a phone, open Menu, switch levels
     on the same story, and use the single sticky Read / Practice / Discuss
     row. Check that the serif headline and readable date and topic appear on
     the dated lesson and that tapping an underlined word opens its definition.
     The news archive shows the three newest stories with their available
     illustrations, then groups older stories by week. Filtering hides empty weeks.
   - **Lesson Plans page.** Use the same edition's illustration, alt text and
     AI caption. Show the 45-minute lesson with its 30- and 60-minute options,
     the archive link, and one download card for each level. Each card gives
     the CEFR band, learning goal and actual student handout page range.
   - **Printed packets.** Use the enlarged, high-resolution ladder artwork in
     the upper-right margin on every teacher-guide and student-handout page,
     with “English Ladder” on the left. Keep the section label, first-page
     print instructions and long story titles clear of the artwork. Derive
     student page ranges from the rendered packet after the guide and answer
     key. In the student handout story, follow each paragraph number with a
     colon and a space (`1: Story text.`). Inspect the story numbering, headers,
     and print ranges in the generated PDFs for all three levels.
   - **Live edition.** Open the homepage and its dated Lesson Plans link at
     desktop and mobile widths. Follow the three download links and compare
     the public PDFs with the validated edition files. Use the new edition's
     date, story and artwork throughout.

   Once the runner has returned `ready_to_publish`, file writes have stopped,
   and the final edition is staged, run all three checks (they may run in
   parallel). Confirm the working files match the staged version before
   starting the checks:

   ```bash
   .venv/bin/python audit_site.py
   .venv/bin/python -m unittest discover -s tests
   /Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node --test tests/*.test.cjs
   ```

   Fetch `origin/main` again before pushing. Use a normal rebase if safe, then
   recheck saved completeness and repeat checks invalidated by changes. Stop
   on conflicts you cannot resolve without altering unrelated work. Commit
   with `Auto-update daily lessons [skip-daily-workflow]`. Before pushing, run
   `.venv/bin/python daily_publication_files.py --date "$DATE" --check-head`.
   Push to `main` only after this passes.
   If the matching complete commit is already on `origin/main`, skip commit
   and push; proceed to live verification.

2. Wait for hosting and verify on `https://englishladder.com`:

   ```bash
   /Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node cloudflare/check-daily-publication.cjs "$DATE" --wait
   ```

   Keep supervising this command through its full 30-minute rollout window,
   using tool waits of at most 60 seconds and concise progress updates. A stale
   response or archive 404 during rollout is not a reason to end the chat.
   Inspect the pushed commit's `Workers Builds: englishladder` check through
   `gh api repos/philstilwell/English-Ladder/commits/HEAD/check-runs`.
   GitHub Pages deployment is not the production Cloudflare deployment.
   If Cloudflare fails or the wait expires, inspect its detailed build log,
   fix a concrete safe publication issue when authorized, and retry the saved
   publication. Never regenerate. An unresolved failure report must identify
   the commit, Cloudflare build link/status, exact failing file, diagnosed cause
   (or remaining uncertainty), attempted fixes and next recovery action.
   Do not stop at “pushed; rollout pending” while rollout is still progressing.

   This checks the dated pages, live data and matching image bytes. In a
   temporary browser tab, also verify the Discover feature and its three level
   links. On each dated Beginner, Intermediate and Advanced page, select all
   seven definition languages, check the displayed definitions against the
   reviewed values, and verify English reset. Restore the original preferences
   and close the tab. Stale data or a 404 during rollout calls for bounded
   read-only rechecks, not regeneration.

3. Only after the live verifier **and** browser checks pass, finish publication:

   ```bash
   .venv/bin/python plan_daily_runner.py --date "$DATE" --finish-publication
   ```

   This command checks the permanent archive independently, waits for any active
   archive workflow, and automatically dispatches up to two date-specific retries
   of the existing GitHub workflow if needed. Keep supervising it through the
   full, bounded recovery window using waits of at most 60 seconds. It verifies
   every archived file against the saved bytes, the permanent edition URLs, the
   dated manifest, and the edition's catalog links and title on the public site.
   A workflow success or an upload acknowledgment alone cannot establish completion.

   Report the edition, commit, offline workflow link, and public archive status,
   or the failing stage, failed file, last archive workflow link and recovery
   action. If the archive still fails, report the main site as live and the
   public archive as pending; retain the handoff and do not regenerate.

   Finishing writes `publication-complete.json` with the public archive verification
   receipt under the producer lock before clearing the handoff. Future opportunities
   use this receipt for the local-only exit. Do not create receipts from memory,
   workflow status alone, marker age, or incomplete checks.


## Permanent daily story archive

Starting with the December 9, 2026 edition, finishing publication captures the published files and production materials in a private, checksummed ZIP under the ignored `.daily-agent/archive-queue/` directory. The same producer attempts delivery to the private Backblaze B2 bucket and verifies the downloaded bytes. A completed-edition check retries pending backups without regenerating lessons. Report B2 pending when the returned status is pending. The existing GitHub workflow publishes public teaching materials to R2 without producing lessons. From December 23 onward, full completion and the local-only shortcut require the verified permanent public archive receipt. `public_archive_recovery.py` performs the independent verification and retries through the existing workflow. Keep main site, permanent public archive, and private B2 status distinct in the publication report.
