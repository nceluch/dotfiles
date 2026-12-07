---
tags: [skill-creator]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

invoice totals are off by a cent sometimes, i think InvoiceLine#amount is doing float rounding. can you fix it

Input files: lib/invoice.rb, lib/invoice_line.rb, spec/invoice_spec.rb, README.md
