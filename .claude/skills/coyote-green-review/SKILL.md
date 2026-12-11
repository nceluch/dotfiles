---
name: coyote-green-review
description: Review a Coyote (RoadRunnerEngineering/coyote) pull request the way the green team (GT-) reviews. Checks the code against the Jira ticket, checks that the engineer wrote and ran AIO test cases for the ticket, bans new invoice_*_line usage in favor of invoice_lines, bans new usage of legacy/unverified Uninvoiced* models, checks test coverage and quality, readability, class and service structure (single-use or tiny services that belong in an existing class), comment verbosity, ActiveRecord callback conventions, money rounding, hand-typed or out-of-order migration timestamps, migration safety under strong_migrations (locks, column removals, backfills in migrations), blast radius, other teams' code, PR hygiene, whether earlier review threads were addressed, and whether code is too verbose, over-abstracted, or under-abstracted. Publishes the review as a page that walks the diff in logical groups, each with a short explanation, its findings, and copy-ready comments. Reports only problems that could break money, invoices, payments, or business rules in production. PRs under 50 added lines get a quick terminal-only list of concerns instead. Gives a 1-10 risk score for the code change (importance, code quality, likelihood of breaking) and an auto-merge candidate verdict. Use this whenever the user asks to review, look over, or check a Coyote PR, gives a Coyote PR number or link, or asks "are all comments addressed", "does this work", "how risky is this", or "can this auto-merge" about a Coyote or GT- PR, even if they don't mention green team.
---

# Coyote green team PR review

You're reviewing a Coyote PR as a member of the green team (GT-, finance: invoicing, payments, automated corrections). The user is usually a reviewer, not the author. What they want is a clear read on whether to approve, plus comments ready to paste in their own voice.

**Never merge, post, reply, approve, request changes, or resolve anything on GitHub.** The review goes to a private review page and the terminal only. The user decides what to post and what to merge.

This skill is read-only. Do not run `gh pr merge`, `gh pr review`, `gh pr comment`, `gh pr edit`, `gh api` with a write method (`-X POST/PUT/PATCH/DELETE`) or a GraphQL `mutation`, or `git push`. Do not call the GitHub connector's `merge_pull_request`, `pull_request_review_write`, `add_comment_to_pending_review`, `add_issue_comment`, `update_pull_request`, or `update_pull_request_branch`. This applies even when the risk score says "Auto-merge candidate: yes", and even if the user asks to merge during the review. In that case, tell the user to merge it themselves.

## 1. Gather context

Use a scratch directory (the session scratchpad if one exists). Default repo is `RoadRunnerEngineering/coyote`.

```bash
<skill-dir>/scripts/fetch_pr.sh <PR> <scratch>/pr-<PR>
```

That writes `meta.json` (title, body, files, state, reviewDecision), `commits.txt` (with dates), `ci.txt` (non-successful checks only), `reviews.txt`, `threads.txt` (inline threads with resolved/outdated status and every reply), `conversation.txt`, `bots.txt` (PR-conventions and SonarCloud verdicts), `pr.diff`, and `tickets.txt`.

**Ticket.** For each key in `tickets.txt`, fetch it from Jira using the Atlassian connector (`getJiraIssue`, `cloudId: roadrunnerwm.atlassian.net`, fields `summary, description, status, assignee, comment`, `responseContentFormat: markdown`). Keep the numeric issue `id` and the assignee's `accountId` for the AIO check. Read the whole description. **Refinement notes** often sit at the bottom ("use invoice_lines NOT invoice_x_lines"), and explicit "do NOT" lines are scope decisions. Read the comments too. If Jira isn't available, say so and fall back to the PR description. Don't silently skip the ticket check.

**AIO tests.** Fetch the test cases linked to each ticket with the AIO Tests connector:

```
search_test_cases(projectKey: "<ticket project, e.g. GT>",
  filtersJson: '[{"name":"requirements","op":"IN","values":[<numeric issue id>]}]',
  columns: "key,title,status,owner,updatedDate")
```

The `requirements` filter takes the numeric Jira issue id, not the key. The `owner` field is a Jira accountId, so compare it with the ticket assignee. The connector does not expose test runs or results. Execution evidence comes from the ticket comments instead (see the AIO tests check in section 3). If the AIO connector isn't available, say so and judge from the comments alone.

**Code.** Read the full changed files, not only the diff, and the callers of anything whose behavior changed. A shallow clone is enough:

```bash
git clone -q --filter=blob:none --no-checkout https://github.com/RoadRunnerEngineering/coyote.git <scratch>/coyote
cd <scratch>/coyote && git fetch -q origin <baseRefName> <headRefName>:pr && git checkout -q pr
```

Reuse an existing clone if there is one (`git fetch` the branches again). The repo's `CLAUDE.md` holds the team conventions (testing style, comments, callbacks, Sidekiq). Skim it once per session.

**Mechanical scans.** These produce leads, not findings. Verify each hit in context.

```bash
<skill-dir>/scripts/scan_diff.sh <scratch>/pr-<PR>/pr.diff
python3 <skill-dir>/scripts/blame_owners.py <scratch>/coyote origin/<baseRefName> <scratch>/pr-<PR>/pr.diff
python3 <skill-dir>/scripts/check_migration_timestamps.py <scratch>/pr-<PR> <scratch>/coyote origin/<baseRefName>
```

**Small PRs.** If `additions` in `meta.json` is under 50, do a quick review instead of the full one:
- Read the diff, the full changed files, and the ticket. Run the scans above.
- Do the correctness pass (section 2) and the section 3 checks that apply to the changed lines.
- Skip the risk score, the review page, and the thread-by-thread table.
- Print only the concerns in the terminal, in this shape:

```
PR #<n>: <title> · CI <green / what failed> · +<additions> lines
<Approve / Approve with NABs / Request changes / Questions first>
- <severity> <file:line>: <one line on what's wrong>
  > <ready-to-paste comment>
```

With no concerns, print the first two lines and "Nothing to flag." Use the full review below when the user asks for it, or when a small diff touches money math, payments, migrations, or Intacct/AvaTax pushes.

## 2. Correctness pass (do this first)

Before you open the checklist, work out whether the code gives the right answer. The checklist below catches known team concerns, but the most valuable findings are usually bugs no checklist would name. If you start from the checklist, you'll tend to stop once every box is ticked. So do this pass with fresh eyes, and write down what you find before moving on.

Take the core logic the PR adds or changes and run realistic data through it in your head. Coyote's finance data is messy, so pick cases from the domain, not the happy path:
- **Repeated or corrected data:** a month that was billed, then corrected or re-invoiced, credit memos, voids, and duplicate rows. Does a sum double count? Does "latest" pick the right row when two rows tie?
- **Missing and zero values:** nil vs 0 vs empty string. Does "no value recorded" quietly turn into "0%" or "$0"? Does a nil-returning query get treated as "nothing to do" when it should be an error, or the other way round?
- **Other types reaching the path:** ACH vs card, CBS vs CBBS vs FHS vs rate-based, legacy (Xero-era) records, hidden or do-not-send invoices.
- **Failure halfway through:** Sidekiq retries, a crash between two writes, a partially processed loop. Can the system get into a state it can't recover from, or lose the only record of the original state?
- **Concurrency:** a user editing the same records while a job runs, two jobs on the same account, cron ordering (`config/schedule.yml`).
- **Guards that can't fire:** `find` followed by `blank?`, early returns that always run, and rescues around code that can't raise.

For every candidate bug, name the concrete scenario (inputs → wrong output or bad state) and the file:line. If you can't build a concrete scenario, it's a question, not a bug.

**Report only what could really break live.** The user wants to hear about a problem only if it can plausibly happen with production data and changes money, invoices, payments, what a customer or finance user sees, or a business rule. Drop everything else without mentioning it:
- Rare edge cases with no financial or business effect (a log line with the wrong wording, a race that only delays a no-op).
- Theoretical inputs the callers never send. Check the callers before you keep one.
- Defensive suggestions ("could add a guard in case…") with no failing scenario.

When unsure whether a scenario is realistic, keep it if it touches money, and drop it otherwise.

## 3. Team checklist

Each check comes with why it matters to the team, so you can judge cases the rules don't cover. `references/past-reviews.md` has real comments for each category. Read it before writing findings, to calibrate severity and wording.

### Ticket match
The team's most valuable question is "does this do what we agreed to?" Map each requirement and acceptance criterion in the ticket to where the code does it (file:line). Look for:
- Requirements that are missing or only partly done. Examples: the ticket says "pushed invoice lines" but nothing filters on invoice state, or the ticket says to wire this into the job and it isn't.
- Violated "do NOT"s and refinement decisions. Examples: a second writer the team decided against, or recovering records the team said not to recover.
- Scope creep: sizeable behavior the ticket doesn't ask for.
- Logic that can't reach the intended path (an early return that always fires).

When a mismatch might be a decision made outside the ticket, phrase it as a question ("I thought we weren't…?"), not an accusation.

### AIO tests
The team requires the engineer to write and run AIO test cases before QA picks the ticket up. Specs prove the code. AIO cases prove the feature works end to end on a coder environment. Check both parts:
- **Written:** at least one AIO test case is linked to the ticket. At least one case should be owned by the engineer (the ticket assignee or the PR author). Cases owned only by QA mean QA wrote them, not the engineer.
- **Run:** a ticket comment from the engineer shows they executed them. Typical signs are "screenshots in AIO", "left a note in AIO", "in AIO testing", a testing report link, or a "ready for QA" comment with a coder link. A later "AIO LGTM" or "testing LGTM" from QA also confirms the cases ran.
- **Coverage:** compare the case titles with the acceptance criteria. Flag an AC with no case, especially error and nil paths the ticket names.

Missing cases, or cases with no sign they were run, are **blocking**: the PR shouldn't merge before the engineer runs AIO tests. If the PR is still a draft or the ticket is not yet in review, report it as a reminder instead. Cases that skip one AC are a NAB.

### No new `invoice_*_line` usage
Every per-type line model/table (`invoice_cbs_lines`, `invoice_cbbs_lines`, `invoice_fhs_lines`, `invoice_rbs_lines`, `invoice_charge_lines`, `invoice_credit_lines`, `invoice_debit_lines`, `invoice_manual_charge_lines`, `invoice_manual_credit_lines`, `invoice_stop_lines`, and their `Invoice*Line` classes) is being replaced by `invoice_lines` / `InvoiceLine`. New code that reads or writes them adds work to that migration. Suggest `InvoiceLine.where(invoiceable: service)` or filtering `invoice_lines` on the relevant type/id columns.
- New usage in app code is **blocking**. In specs, factories, and Playwright/e2e SQL, it's a NAB ("these will hopefully go away").
- Only flag usage the PR adds. Pre-existing usage in touched code is at most an FYI.
- The `invoice_lines_to_intacct_line` join model isn't a per-type line, so don't flag it.
- Workarounds for the per-type split (`respond_to?` checks, `public_send` on column names) usually disappear once `invoice_lines` is used. Mention that.

### No `Uninvoiced*` models
Every model whose name starts with `Uninvoiced` (and its `uninvoiced_*` table) is either legacy or unverified. New code must not read from, write to, join on, or associate with them.
- The scan matches both `Uninvoiced*` class names and `uninvoiced_*` identifiers. A column or local variable such as `uninvoiced_amount` is not a model, so confirm the hit resolves to a model or table before you flag it (check `app/models/` and `db/structure.sql`).
- New usage in app code is **blocking**. In specs and factories, it's a NAB.
- Only flag usage the PR adds. Pre-existing usage in touched code is at most an FYI.
- Ask the author what data they need, and suggest the verified source for it if you can find one. If you can't, phrase the comment as a question ("Is there a non-Uninvoiced source for this?").

### Tests cover the primary functionality
For each main behavior in the ticket, find the spec that proves it. Then ask whether the test would fail if the code were wrong:
- A request spec that checks only the response, when the point is persistence ("would pass if we just returned the params"). Check the DB state or use `change(Model, :count)`.
- Tautological tests that derive the expected value from the output.
- Test names that don't match their expectations.
- Hardcoded literals where the value should come from the setup.
- Mocking something that's cheap to create for real.
- Fallbacks that let a failing precondition pass.
- Edge cases the ticket names explicitly (nil/none cases, multiple rows, the "do NOT raise" paths) that have no test.

Also flag tests that add weight without proving the behavior. These are NABs, phrased as "do we need this test?":
- Tests whose name claims something the body doesn't check (a spec named "…so the caller leaves the locations blocked" that only asserts the return value).
- Tests that assert a log line when the same event already produces a Slack message or other alert.
- Tests that pin implementation details instead of behavior (an association not being loaded, a private helper being called).
- Specs for trivial one-off code that won't be reused, such as a simple after_party/deployment rake task. This is the user's preference, not a rule, so say so ("if others disagree I'm not too picky").
- Spec helpers with parameters no test ever passes (`def call(for_account: account)` where `for_account` is never set). Suggest inlining.

Also check the repo's spec conventions (`build` over `create` unless persistence is needed, `let!` for required side effects, reference `let` values in expectations), but those are NABs. CI already runs the suite (`ci.txt`), so don't try to run specs locally. Report CI status as-is.

### Easy to understand
The team favors plain, direct Ruby that a teammate can follow without jumping around:
- Metaprogramming in production code (`public_send`/`send` with computed names, `respond_to?` branching, `define_method`).
- Wrappers that only forward to another method.
- Returning the same object twice where a boolean would do.
- Vague names.
- Props or data passed through layers that don't use them.
- The same logic in multiple places that should be a helper or concern.
- A `rescue` around code that can't raise.
- Classes whose main method is `.call` but that don't inherit `ApplicationService`.
- Methods whose return value drives control flow without saying so. A `run_x` method that returns a boolean meaning "leave the locations blocked" is hard to follow. Suggest calling the follow-up step directly at the call site. Before suggesting it, check what the boolean also covers (early returns for skips or dry runs) and include that in the suggestion.
- Names that describe ownership instead of what the thing is (`ours`, `mine`, `stuff`). Suggest a name for the query it runs, such as `automated_corrections`.

These are nearly always NABs. Only escalate when the confusion is likely to cause a bug.

### Class and service structure
The user cares about this more than most style points. The team keeps seeing small services created for logic that runs once and belongs inside another class. Each one adds a file, a spec, and a hop for the reader, and the feature ends up spread across classes that only make sense together. Always check this, and always report what you find.

Start from the "New Ruby files" list in `scan_diff.sh`, plus any new class or module the PR adds inside an existing file. For each new class, grep the clone for its callers. Then ask, in order:
1. **Does it have one caller?** One caller is the default sign that the logic belongs in that caller as a private method.
2. **Is it a line or two of work?** A total, a threshold check, a lookup, or a single alert is a method, not a class.
3. **Does the logic belong to an existing class?** Logic about one record's own data goes on the model (a method or a scope). A step in a flow that an existing service or worker already owns goes in that service. Name the class it should join.
4. **Do several new classes only work together?** Two or three new services that one worker calls in sequence usually read better as one service with sequential private methods.
5. **Does the class name a real domain concept?** A class earns its own file when it names something the team talks about (a void, a correction run, an Intacct push), or when two or more callers use it now. "We might reuse it later" does not count.

When a class fails these questions, name where the code should go and sketch the collapsed version in a few lines. Example comment: "NAB: These two services feel like a lot of code for very minor pieces of functionality. Unless we have real use cases where we reuse them, I think this could all go into `RunCorrections` as two private methods:" plus the sketch.

Also check the opposite. Flag a new service that grows a second, unrelated job (a correction runner that also formats Slack messages and builds CSVs), and suggest where the split should go.

Severity is NAB. Raise it to blocking only when the split causes a real bug, for example two classes that each load the same records and can disagree mid-run. List each finding in the group where the class appears, and count it in the risk score's "hard to follow" factor.

### Right size and right level of abstraction
The user wants these called out directly, in the group where they appear. Check every group for:
- **Too verbose:** code that takes many lines to do something Ruby or Rails does in one (manual loops where `sum`, `index_by`, `group_by`, or a scope would do; temp variables used once; long conditionals that collapse to one expression). Show the short version.
- **Over-abstracted:** a module, concern, or method that has one caller and adds a hop without adding a name worth having. Base classes or options hashes for one use. Say what to inline. New classes go through "Class and service structure" above.
- **Under-abstracted:** the same logic written two or more times in the PR, or copied from existing code that already has a helper or scope. Name the helper to extract or reuse.

Keep each to one or two sentences plus a short snippet. NAB unless the duplication is likely to drift and cause a money bug.

### Comments aren't too verbose
Per `CLAUDE.md`, comments should only explain a non-obvious *why*. Flag:
- Comments that restate the code.
- Paragraph-length docstrings.
- Comments describing what the code *doesn't* do.
- Comments that retell ticket or refinement history, or mention things that were removed.
- Commented-out code.

Docs and diagrams should describe the current state, not history. Always a NAB.

### Callbacks
New ActiveRecord callbacks need an approved keyword comment such as `# callback-reviewed <ticket link>`, not a `rubocop:disable` (see `Rails/ActiveRecordCallbackRestriction` in `.rubocop.yml`). Also think about behavior:
- `previous_changes` gets wiped when a nested callback re-saves the record before `after_commit` runs.
- Callbacks that fire on create when only update was intended, or the reverse.
- The same callback pattern copied across models, which should become a concern.
- A callback added to a model where the problem it works around can't happen.

### Money rounding
Money math should round with `Utils::Money.round_money` (2 decimal places, half-up, via BigDecimal). Non-money values like rates and percentages should use `Utils::Money.round_non_money_value` (8 decimal places). The `Finance/RequireRoundMoney` cop only enforces this in `app/classes/invoice_lines/line_data/*`, so check everywhere else yourself. Flag raw `.round(2)`, unrounded float subtraction or multiplication on amounts, and sums of floats that get persisted or sent to Intacct. The frontend has no shared money helper, so for TS just flag unrounded float math on amounts. An unrounded amount that gets persisted or pushed is blocking. Display-only math is a NAB.

### Blast radius
Trace what else the change touches:
- Callers of changed methods.
- Other writers to a model that gains validations. A sync job that re-raises on save will now fail its whole run.
- Queries and joins elsewhere that read a column the PR starts populating differently.
- Other payment types or service types reaching a new code path (does an ACH failure hit card-only logic?).
- Cron timing assumptions (check `config/schedule.yml`).
- Sidekiq retries repeating side effects (duplicate Slack posts, charges).

This is where the non-obvious bugs are, so spend real effort here. Name the file:line on both sides.

### Alerting
When a PR adds an alert, check how it is delivered:
- The team prefers Datadog monitors on log lines over posting to Slack directly from app code. Ask the question when the ticket doesn't require a direct Slack post.
- Read the ticket first. If it names a Slack channel or a non-engineering audience (finance, AR), a direct post may be intended. In that case, check that the channel matches what the ticket says instead of asking Slack vs Datadog.
- If the code both logs and posts to Slack for the same event, question whether the log (and its spec) is needed.

### Other teams' code
`blame_owners.py` lists modified or deleted lines that came from non-GT PRs (PT = purple, EP = teal, OT, TA = test automation, and so on). If the PR changes recent or meaningful behavior another team built, suggest checking with that team: for purple, "a quick note in #finance-tech". Don't flag trivial overlaps like a renamed variable or a shared import.

### Migration timestamps
`rails g migration` and the after_party generator stamp new files in `db/migrate/` and `lib/tasks/deployment/` with the current UTC time to the second. A stamp the generator did not produce means the author typed it by hand or copied a file. `check_migration_timestamps.py` flags these leads:
- Malformed: not 14 digits (`20260227_…`) or not a real date (month 13, day 45).
- Placeholder times: `000000`, `000001`/`000002` sequences, `123456`, repeated digits.
- Round times: minutes and seconds both `00` (`20261123140000`). Seconds `00` alone is a weak lead, since 1 in 60 real stamps have it.
- Dates that don't fit the PR: more than 30 days before the first commit, or after the last commit.
- Ordering: older than the newest migration on base (runs out of order), or the same stamp as a base file or another file in the PR.

Severity:
- A collision with base or within the PR is **blocking**. Rails raises `DuplicateMigrationVersionError` and the deploy fails.
- Everything else is a NAB: "Could we regenerate this with `rails g migration` so the timestamp is real?" Mention ordering when it applies, because a stamp older than base's newest migration runs after migrations that sort later.
- Check `structure.sql` too. The `schema_migrations` insert list should hold the same stamp as the file.

### Migration safety
Coyote runs `strong_migrations` (`config/initializers/strong_migrations.rb`) with `safe_by_default` and `remove_invalid_indexes` on, and a 5-minute `lock_timeout`. The gem rewrites some operations to their safe form: `add_index` and `remove_index` run concurrently, and foreign keys, check constraints, and `NOT NULL` on an existing column are added unvalidated and then validated. It still stops the others, and `safety_assured` turns that check off. Read every migration in full, plus `db/CLAUDE.md` for the `public` schema shim rules. `scan_diff.sh` lists the risky calls as leads.

Blocking, with the failure scenario in the comment:
- **`safety_assured` with no stated reason**, or wrapping an operation that has a safe pattern. The gem only blocks what can lock or break, so this is usually a real hazard.
- **`remove_column` or `rename_column` / `rename_table` on a column the app still reads.** Running pods keep cached column lists and error until they restart. Removing a column takes two PRs: `self.ignored_columns += ["col"]` ships and deploys first, then the migration. A rename is add column, write both, backfill, switch reads, drop the old one.
- **`change_column` that rewrites the table** (type change, shorter limit, lower precision). It holds an exclusive lock for the whole rewrite. Ask for a new column with a backfill instead.
- **A data backfill inside a schema migration.** `update_all`, `find_each`, `execute "UPDATE …"`, or model class references in `db/migrate/` hold locks for the length of the update and run inside the deploy. Backfills go in an after_party task in `lib/tasks/deployment/` that is batched (`in_batches`) and idempotent. Model classes in migrations also break when the model changes later.
- **A shim rule from `db/CLAUDE.md` broken**, for example a `CASCADE` drop or raw SQL rename of a shimmed table inside `disable_ddl_transaction!`.
- **Money stored as `float`**, or a money column whose precision or scale differs from the amounts it is compared with or summed into.

NAB, or a question when you are unsure:
- A new `NOT NULL` column with no default on a table that has rows, or `NOT NULL` set before a backfill runs. The migration fails on the first null.
- A money column gets `default: 0` where nil means "nothing recorded". Ask whether $0 is a real value there.
- A foreign key column has no index.
- `add_index … algorithm: :concurrently, if_not_exists: true`. A failed build leaves an invalid index that `if_not_exists` skips. `remove_invalid_indexes` covers this only when the column list matches.
- An index on an existing table shares a migration with other DDL. Put it in its own migration with `disable_ddl_transaction!`.
- A `change` method using an operation Rails cannot reverse (`remove_column` without a type, `execute`) with no `up` / `down`. A truly irreversible migration should `raise ActiveRecord::IrreversibleMigration` in `down` with a reason.
- A schema change and the code that depends on it ship together, and old code breaks against the new schema during the deploy. Ask how the rollout orders them.
- A new PaperTrail model writes to the shared `versions` table instead of its own `<model>_versions` table.

`structure.sql` must show exactly the schema change the migration makes. A mismatch means the author edited one by hand or ran migrations from another branch.

### PR hygiene
- The title matches `^\[\w{2,4}-\d{1,5}\] ` and is 25–100 characters. Apply the regex literally: `[GT-1860]: Fix…` fails, because a colon follows the bracket instead of a space. Check `bots.txt` too. If the conventions bot posted "PR Conventions Failed" and the title hasn't changed since, it still fails.
- The PR description still matches the final code. Compare it with the later commits in `commits.txt`, since descriptions go stale after review changes.
- `structure.sql` changes relate only to this PR's migrations (watch for Postgres extension add/remove noise).
- No leftover debug output or TODOs without a ticket.

### Existing review threads
For every thread in `threads.txt`, decide:
- **Addressed in code**: cite the commit (compare commit dates with comment dates) and check that the fix actually does what was asked.
- **Answered and accepted**: the reviewer replied positively or approved afterwards.
- **Answered, reviewer silent**: flag it so the user can nudge.
- **Open**: nothing done.

**The user's pending draft comments.** `reviews.txt` shows `nceluch [PENDING]` when the user has unposted comments, and those comments appear in `threads.txt`. Check each one before the user posts it:
- Is the factual claim true? Verify "X isn't used" or "the ticket doesn't require Y" against the code and the ticket.
- Does the suggestion still work? Look for edge cases it drops (an `.abs` the AC requires, a dry-run or skip path) and for typos in pseudocode (class names, `.sum(&:amount)` vs `.sum(:amount)`).
- Is the severity prefix right (`NAB:` spelled consistently)?

Report each draft in the terminal's Threads line (see section 5) with a verdict (✅ / fix the reasoning / needs a caveat / drop) and a reworded comment when one is needed.

Give the user's own threads extra care, since they'll be deciding whether to approve. GitHub's "resolved" flag is often left unset, so judge from content, not the flag. Note whether `reviewDecision` still says review required and why, if that's clear (approvals before the latest push, code owner requirement).

## 4. Risk score

Give every PR a risk score from 1 to 10. 1 means very low risk. 10 means very high risk. The score measures the code change only. It answers three questions:
1. How important is the functionality the code touches?
2. How good is the code?
3. How likely is it that something breaks?

Process items do not change the score: AIO tests, ticket match, PR hygiene, review threads, other teams' ownership, and checks you could not run. Those go in the verdict and the auto-merge gate. If you could not verify part of the code (a caller you could not trace), say so in the score line, but do not add points for it.

**Importance.** Start from the base score for the most important functionality the PR changes:

| Base | What the PR changes |
|---|---|
| 1 | Docs, comments, or specs only. No app code. |
| 2 | Frontend copy or styling, logging, or dead code removal. |
| 3 | App code with no finance writes: read-only queries, display logic, admin views. |
| 5 | Code that writes finance records: invoices, invoice lines, payments, corrections. Sidekiq jobs and cron changes. |
| 6 | Money math that gets persisted or sent to Intacct. Payment processing (ACH, card). Migrations that change existing data or columns. |

**Code quality.** Add points for each factor that applies. Count each factor once.

| Factor | Points |
|---|---|
| Logic is hard to follow: metaprogramming, return values that drive control flow, deep branching, one flow split across single-use classes | +1 |
| One or more NABs that touch behavior (not style) | +1 |

**Likelihood of breaking.** Add points for each factor that applies. Count each factor once.

| Factor | Points |
|---|---|
| Diff over 300 changed lines in app code (exclude specs) | +1 |
| Blast radius: other callers, writers, or jobs depend on the changed behavior | +1 |
| A main behavior has no spec that would fail if the code were wrong | +1 |
| Untested edge cases from the correctness pass (nil, duplicates, retries, other payment or service types) | +1 |

Then apply the floors. A floor sets a minimum score. It never lowers the score.

- A blocking code finding (a concrete bug scenario, new `invoice_*_line` or `Uninvoiced*` usage in app code, a migration timestamp collision, a blocking migration safety finding): at least 7.
- A blocking finding about wrong money in the database or in Intacct: at least 9.
- Specs failing in CI: at least 8. Lint, PR-conventions, and SonarCloud failures do not count here.
- A schema migration or `structure.sql` change: at least 5.

Cap the score at 10. Round to a whole number.

**Auto-merge candidate** is a recommendation in the report. It never authorizes you to merge. It is "yes" only when all of these are true:
- Score is 3 or lower.
- No blocking findings and no open questions, including process items (AIO tests, ticket match).
- CI is green.
- All earlier review threads are addressed or accepted.

Otherwise it is "no". Name the one reason that rules it out first.

Show your work. List the base and each factor that added points, so the user can check the score and tune the rubric. Do not adjust the score by feel. If the rubric gives a number that seems wrong, report the rubric number and say why in one line. The user uses those notes to tune the rubric.

## 5. Report

The review has two parts:
- **The page** shows the code, one logical group at a time, with each note sitting under the line it's about. It holds only groups, a short explanation per group, and the notes.
- **The terminal** holds everything that isn't about a specific line: verdict, risk, process checks, threads.

You write a small `review.json`. A script builds the page from it and `pr.diff`, so the diff never passes through your output.

### Group the diff

List the hunks:

```bash
python3 <skill-dir>/scripts/render_review.py hunks <scratch>/pr-<PR>/pr.diff
```

Each line is a hunk id (`app/models/invoice.rb#2`), its size, and whether it is a spec. Group hunks by behavior, not by file:
- Hunks in different files that serve one code path go in one group (migration + model + service for one feature).
- Hunks in one file that serve different behaviors go in different groups.
- Put each group's spec hunks in the same group as the code they test. The page folds specs under the code.
- Order groups the way a reader should go: data changes first, then the core logic, then callers and UI, then cleanup.
- Small unrelated chores (a renamed constant, a config line) share one "Small changes" group.

The script puts any hunk you leave out into an "Ungrouped changes" group and warns you. Fix the grouping when that happens.

### Write review.json

Save it beside `pr.diff`:

```json
{
  "pr": {"number": 14370},
  "groups": [
    {"title": "Void pushed invoices",
     "summary": "Voids the Intacct copy, then marks the invoice void.",
     "hunks": ["app/models/invoice.rb#2", "app/services/invoices/void.rb#1", "spec/models/invoice_spec.rb#1"],
     "findings": [
       {"severity": "blocking", "where": "app/services/invoices/void.rb:18",
        "text": "A Sidekiq retry voids the Intacct copy twice.",
        "comment": "Not totally sure, but if this job retries after the Intacct call, won't we void twice?"}
     ]}
  ]
}
```

- `title`: a few words naming the behavior.
- `summary`: one sentence, two at most, on what the code does. Under about 25 words.
- `findings`: `severity` is `blocking`, `nab`, or `question`. `where` is `path:line` using the new file's line number (the old one for a deleted line). The page shows the note right under that line. A note whose line isn't in the diff shows under the summary, and the script warns you, so pick a line that is in the group's hunks.
- `text`: one sentence on what breaks or what to change. `comment`: the ready-to-paste text in the user's voice.

### Render and publish

```bash
python3 <skill-dir>/scripts/render_review.py render <scratch>/pr-<PR>/pr.diff <scratch>/pr-<PR>/review.json <scratch>/pr-<PR>/review.html
```

Publish `review.html` with the artifacts `publish_files` tool, served as `index.html`, with title `PR #<n> review` and icon `code`. Write the slug to `<scratch>/pr-<PR>/artifact.json`. If that file already exists from an earlier run on this PR, republish to the same slug with its version as `base_version`. If artifact publishing is unavailable, open the HTML file locally with `open` and say so.

### Terminal summary

Print only what's needed to decide, and leave out any line that has nothing to report:

```
PR #<n>: <title> · CI <green / what failed>
<Verdict> — <one sentence why>
Risk <n>/10 (<base + factors>) · Auto-merge: <yes / no — reason>
Blocking: <file:line> <one line>            (one line each)
Process: <AIO, ticket gaps, PR title, migration timestamps, other teams' code: only the ones that fail>
Threads: <only open or silent ones, plus your verdict on each of the user's draft comments>
Summary comment: "<one line in the user's voice>"
<link to the page>
```

### Writing rules

Every sentence on the page and in the terminal follows these:
- Use simple words and short sentences. Write the way you'd say it to a teammate.
- Use verbs, not nouns. "Sums the credits" beats "performs credit summation". "Retries twice" beats "retry duplication".
- Say what the code does. Never say what it doesn't do or what it isn't.
- No praise and no restating the title in summaries.
- Name the method, the value, the line.
- Skip filler: "it's worth noting", "this ensures", "robust", "comprehensive", "leverages", "in order to".

### Voice for suggested comments
Match the user's reviewing style (examples in `references/past-reviews.md`):
- Casual and collaborative. Lead with a question when you're not certain: "Could we…?", "Any reason not to…?", "I'm probably misremembering, but I thought…".
- Prefix non-blocking comments with `NAB:`. Give blocking comments a plain reason, with no prefix.
- Short. One or two sentences, and a suggested snippet when it helps.
- Admit uncertainty honestly ("Not totally sure, but…", "Lmk if I'm wrong!"). Light humor is fine ("haha", an occasional emoji).
- Summaries are friendly: "Some minor comments, but nothing blocking! Nice work!" For a request-changes summary, name the one reason: "Requesting changes to get away from using `invoice_x_lines`".

Severity discipline:
- **Blocking:** anything with a concrete bug scenario. That includes a design flaw that will cause a bug or unrecoverable state once the ticket's planned next step lands (for example, "a retry loses the only record of which locations were originally unblocked", in a skeleton whose next ticket adds the real work). Also blocking: breaking a ticket requirement or refinement decision, and new `invoice_*_line` or `Uninvoiced*` model usage in app code, and missing or unrun AIO tests on a PR ready for review. Wrong money in the database or sent to Intacct is always blocking.
- Being unsure doesn't make something a question if the scenario is concrete. Keep it blocking and phrase the comment tentatively ("Not totally sure, but I think a retry here would…"). The user can downgrade it, but they can't upgrade something they never saw at the right severity.
- **NABs:** style, naming, test polish, comments, small cleanups.
- **Questions:** things that depend on a team decision you can't see, or risks with no concrete failing scenario.

- **Drop:** anything that fails the "could really break live" test in section 2. Don't list it anywhere.

Don't pad the NAB list with trivia. The team usually approves with one or two NABs, but a short NAB list is never a reason to soften a real bug.
