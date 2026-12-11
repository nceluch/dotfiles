---
name: ac-driven-development
description: Acceptance-criteria-driven workflow for any code change. Writes AIO test cases from the acceptance criteria first and reviews them one at a time with the human, then presents a grouped change plan, then builds each group test-first (failing specs shown and approved, then application code approved, then a ready-to-run git commit command). Use this for EVERY development task, including features, bug fixes, Jira tickets (GT-1234), refactors, new endpoints, UI changes, migrations, workers, and small "just add X" or "can you fix Y" requests, even when the user does not mention tests, AIO, or acceptance criteria. Skip it only for pure questions, code reviews, or when the user explicitly says to skip the workflow.
---

# Acceptance-criteria-driven development

The human wants to stay in control of what gets built and to review it in small pieces. Every phase ends with a gate: present the work, stop, and wait for explicit approval. Do not start the next phase in the same turn as a gate. A gate exists so the human can change direction cheaply, and work done past a gate is work they may have to throw away.

If the human asks to change something at a gate, make the change and present it again. Approval of one gate does not approve the next.

Track the phases and groups in a todo list so nothing gets lost across many turns.

## Phase 0: Understand the change

Find the acceptance criteria before you write anything.

- If there is a ticket key (for example `GT-1234`), read the whole ticket and every comment. Refinement notes at the bottom and "do NOT" lines are scope decisions.
- If there is no ticket, the user's request is the spec. If it does not say what "done" looks like, ask.
- Read the code the change touches, enough to know the real entry points (controller, worker, UI page, rake task) and the existing behavior.
- If the request is ambiguous about a design decision, ask now. Do not pick one quietly.

## Phase 1: AIO test cases (gate)

AIO test cases describe the feature from the outside, the way QA or the engineer runs it on a coder environment. They are not unit tests. They are not exhaustive. Cover:

- every user-driven behavior in the acceptance criteria (each AC maps to at least one case)
- the most likely failures: invalid input, missing or nil data, permissions, the "do NOT" paths, and the realistic messy data for the domain (for finance: credits, voids, duplicates, nil vs 0)

Aim for the smallest set that would convince a reviewer the feature works. Usually 3 to 8 cases.

First show a short index so the human sees coverage at a glance:

```
AIO cases for GT-1234 (5):
1. Admin voids a pushed invoice — AC1
2. Void is blocked for a draft invoice — AC2
...
```

Then present the cases **one at a time**. Each case must stand on its own: no "same setup as case 2". The human reasons about each case independently, so each needs its full context.

```
### AIO 1 of 5: <title>
Covers: <AC reference, or "error case">
Preconditions:
- <data and user state that must exist>
Steps:
1. <user action>
2. <user action>
Expected result:
- <observable outcome: what the user sees, what is saved, what is sent>
```

Write steps as user actions (click, submit, run the rake task, wait for the job), not code. Write expected results as things a person can check on screen or in the database.

After each case, stop and ask: approve, edit, or drop. Only show the next case after the human answers. After the last case, offer to add any case the human thinks is missing. The approved set is the contract for the rest of the work.

## Phase 2: Change plan (gate)

Present a short plan of the application code changes. Leave test files out of this plan.

Group changes by code path, not by file:

- Changes in several files that serve one code path go in **one group**.
- Changes in one file that serve different behaviors go in **different groups**. The same file can appear in more than one group.
- Order groups so each can be built, tested, and committed on its own. Put dependencies first (migration before model, model before controller).
- Each group should be a commit the human is happy to see on its own.

```
## Plan

### Group 1: <behavior name> — AIO 1, 3
- `app/models/invoice.rb` — add `voidable?` check for pushed status
- `app/services/invoices/void.rb` — **new class**: voids in Intacct and records the void. Callers: `InvoicesController#void`, `BulkVoidWorker`.

### Group 2: <behavior name> — AIO 2
- `app/models/invoice.rb` — block void for drafts
- `app/controllers/invoices_controller.rb` — return 422 with the reason
```

One line per file per group, stating the purpose. Map each group to the AIO cases it satisfies, so the human can see every case is covered. Then stop and wait for approval.

### Where the code lives

Decide where each piece of logic goes before you write the plan. The team keeps seeing small services created for logic that runs once and belongs inside another class. Avoid that. For each piece of new logic, use the first home that fits:

1. **The model**, when the logic is about one record's own data: a method or a scope.
2. **An existing service, worker, or controller** that already owns this flow: a private method there.
3. **A new class**, only when it names a real domain concept (a void, a correction run, an Intacct push) or two or more callers use it now. "We might reuse it later" does not count.

Read the classes around the change in Phase 0, so you know the existing homes. A total, a threshold check, a lookup, or a single alert is a method, not a class. Several steps that one worker runs in sequence go in one service as private methods, not in one service per step.

Mark every new class in the plan as **new class** and list its callers. If it has one caller, add one line on why it is not a private method in that caller. If you cannot write that line, fold the logic into the caller.

### Migrations

A migration runs against production tables during a deploy while the old code is still serving requests. Plan it so neither the lock nor the old code breaks anything. In Coyote, read `db/CLAUDE.md` and `config/initializers/strong_migrations.rb` first. `strong_migrations` runs with `safe_by_default`, so indexes, foreign keys, check constraints, and `NOT NULL` on an existing column already get their safe form. It still stops the other unsafe operations.

- **Generate the file** with `rails generate migration <Name>`. Never write the timestamp by hand. If the Rails CLI is not available, give the human the command.
- **Keep schema and data apart.** A schema migration changes structure only. A backfill goes in its own group as an after_party task (`rails generate after_party:task`) that runs in batches (`in_batches`) and is safe to run again. Never reference app model classes in `db/migrate/`.
- **Split removals and renames across deploys.** Removing a column is two PRs: `self.ignored_columns += ["col"]` first, the `remove_column` migration after it deploys. A rename is add new, write both, backfill, switch reads, drop old. Say in the plan which parts ship later.
- **Avoid table rewrites.** Do not `change_column` a type or shrink a limit on a table with rows. Add a new column and backfill it.
- **Add `NOT NULL` last.** Add the column nullable, backfill, then add the constraint in a later migration.
- **Put each index on an existing table in its own migration** with `disable_ddl_transaction!`. Do not add `if_not_exists` to a concurrent index. A failed build leaves an invalid index that `if_not_exists` skips.
- **Index every foreign key column.**
- **Store money as `decimal`** with the same precision and scale as the amounts it is compared with. Never `float`. Leave money columns nullable without a default when nil means "nothing recorded", so a missing value does not become $0.
- **Make it reversible.** Use `change` only with operations Rails can reverse. Otherwise write `up` and `down`, or raise `ActiveRecord::IrreversibleMigration` in `down` with the reason.
- **Do not use `safety_assured`** to get past a check. Use the safe pattern the error message gives. If there is a real reason to bypass it, put the reason in the plan and get approval at the gate.
- **Check old code against the new schema.** For each migration, state in the plan that the code currently in production still works after it runs.

A migration is its own group in the plan, placed before the code that uses it. After it runs, check that `db/structure.sql` holds only this migration's changes and its timestamp in `schema_migrations`. Drop unrelated diffs such as Postgres extension lines.

## Phase 3: Failing tests for one group (gate)

Work on exactly one group from the plan.

1. Write the specs for this group's behavior. Follow the project's test conventions (CLAUDE.md). Tests must fail if the code were wrong: check saved state and outcomes, not only return shapes.
2. Run them with the project's test command.
3. Confirm each test fails **for the right reason**: the behavior is missing (undefined method, wrong value, missing record). A failure from a syntax error, a broken factory, or a typo proves nothing. Fix those and rerun.
4. Present:
   - the test files and a one-line description of what each example asserts
   - the failure output, trimmed to the relevant lines per example
   - which AIO cases these tests back
5. Ask the human to review the tested behavior, then stop and wait.

## Phase 4: Application code for the same group (gate)

1. Write the application code to make this group's tests pass.
2. **Do not change the tests.** They are the approved spec. If a test now looks wrong, stop and explain why, and let the human decide. Do not edit it to make it pass.
3. **Do not add classes the plan did not approve.** If the code seems to need a new class, module, or concern, stop and explain why, using the "Where the code lives" rules. Extract a private method instead when that works.
4. Run the group's tests until they pass. Also run the lint command on the changed files, and rerun earlier groups' tests if this group touched shared code.
5. Present:
   - the changed application files, each with a short explanation of what changed
   - the passing test output (summary line is enough)
   - anything you noticed but left out of scope, as a suggested follow-up
6. Stop and wait for approval.

After approval, print a commit command for this group. Do not run it. The human runs it themself.

```bash
git add app/models/invoice.rb app/services/invoices/void.rb spec/models/invoice_spec.rb spec/services/invoices/void_spec.rb && git commit -m "GT-1234: Void pushed invoices"
```

- Name every file explicitly (application and test files for this group). Never use `git add .` or `-A`, because other work may be in the tree.
- Start the message with the ticket key when there is one. Keep the summary under about 60 characters.
- Do not add a co-author or any Claude attribution line.

## Phase 5: Repeat, then close

Move to the next group and repeat Phases 3 and 4 until every group is done. Wait for the human to confirm the commit before starting the next group, so the tree stays clean between groups.

When all groups are done:

- Run every spec file touched during the work, plus lint, and report the result.
- Walk the approved AIO cases. For each one, say which specs back it and whether it still needs a manual run on a coder environment.
