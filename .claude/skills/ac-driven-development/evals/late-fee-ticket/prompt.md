---
tags: [skill-creator]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

GT-2210: Add late fees to overdue invoices. AC1: when an invoice is overdue, applying late fees adds a line called "Late fee" for 1.5% of the invoice total. AC2: running it twice on the same invoice does not add a second late fee. AC3: the fee is rounded to cents half-up. Refinement note: do NOT apply late fees to credit memos. Can you build this?

Input files: lib/invoice.rb, lib/invoice_line.rb, spec/invoice_spec.rb, README.md
