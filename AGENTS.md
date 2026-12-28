# English Ladder

## Instructions for Codex Cloud chats

Apply these instructions only when working on English Ladder in Codex Cloud.
Existing local Mac workflows and scheduled jobs retain their own instructions.

- Before editing, inspect the working tree and branch, fetch the latest GitHub
  `origin/main`, and compare it with the checkout. Preserve unpublished work,
  including untracked files and local commits. If you cannot verify the latest
  version, say so. Never assume the Mac and cloud copies are synchronized.
- Make revisions on a separate working branch. Use an existing task branch
  when appropriate. Follow the README, relevant project documentation, and
  editorial standards. Update source files and generators where applicable
  so later rebuilds preserve the changes.
- Run relevant tests and verify the results. For visible changes, check the
  affected pages in a browser when possible. Report any checks you could
  not complete.
- Preserve daily publication, recovery, and monitoring unless the user
  explicitly requests changes to those processes. Keep the Mac scheduler
  as the sole daily producer unless explicitly directed otherwise.
- Obtain user authorization before initiating paid generation, changing
  production schedules, or publishing to the live site, including through
  pushes or merges that trigger deployment. Use offline checks or dry runs
  when testing without that authorization.
- In the final response, summarize the changes and verification results.
  Identify anything that needs to be synchronized with or applied on the
  local Mac, including the relevant branch or commit and any local steps.
