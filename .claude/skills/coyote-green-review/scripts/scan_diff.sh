#!/usr/bin/env bash
# Mechanical scan of lines ADDED by a PR. Hits are leads to verify, not findings.
# Usage: scan_diff.sh <pr.diff>
DIFF="$1"
added() { awk '/^\+\+\+ /{f=substr($2,3); next} /^\+/{print f": "substr($0,2)}' "$DIFF"; }

echo "## invoice_*_line usage (should be invoice_lines / InvoiceLine)"
# Matches invoice_cbs_lines, InvoiceFhsLine, invoice_manual_credit_line, etc.
# Excludes InvoiceLine/invoice_lines themselves and the invoice_lines_to_intacct_line join model.
added | grep -E 'invoice_[a-z_]+_lines?\b|Invoice[A-Z][A-Za-z]*Line\b' \
      | grep -vE 'invoice_lines_to_intacct_lines?\b|InvoiceLinesToIntacctLine' || echo "(none)"

echo; echo "## Uninvoiced* model usage (legacy or unverified; must not be used)"
# Also matches columns/variables like uninvoiced_amount, so confirm each hit is a model or table.
added | grep -E '\bUninvoiced[A-Z][A-Za-z]*|\buninvoiced_[a-z_]+' || echo "(none)"

echo; echo "## Raw rounding (money should use Utils::Money.round_money / round_non_money_value)"
added | grep -E '\.round\(|\.round\b|\.floor\(|\.ceil\(|toFixed\(|Math\.round' | grep -v 'Utils::Money' || echo "(none)"

echo; echo "## Callbacks added (need '# callback-reviewed <ticket>' style keyword, not rubocop:disable)"
added | grep -E '^\S+: *(before|after|around)_(validation|save|create|update|destroy|commit|rollback|initialize|find|touch)\b|after_(create|update|destroy|save)_commit\b' || echo "(none)"
added | grep -E 'rubocop:disable.*ActiveRecordCallbackRestriction' && echo "^ callback silenced with rubocop:disable"

echo; echo "## Metaprogramming"
added | grep -E '\.(public_send|send|__send__|instance_variable_get|instance_variable_set|define_method)\(|respond_to\?\(' || echo "(none)"

echo; echo "## New Ruby files in app/ and lib/ (check each against 'Class and service structure')"
awk '/^diff --git/{new=0} /^--- \/dev\/null/{new=1; next}
     /^\+\+\+ /{cur=substr($2,3); if (new && cur ~ /^(app|lib)\/.*\.rb$/) n[cur]=0; next}
     /^\+/ && (cur in n){n[cur]++}
     END{for (f in n) printf "%4d lines  %s\n", n[f], f}' "$DIFF" | sort -n | grep . || echo "(none)"

echo; echo "## Commented-out code / debug leftovers"
added | grep -E '^\S+: *#\s*(def |end$|if |return |[a-z_]+\.[a-z_]+\(|puts |binding\.)|binding\.pry|byebug|console\.log|debugger' || echo "(none)"

echo; echo "## Risky migration operations (see 'Migration safety')"
added | grep -E '^db/migrate/' \
      | grep -E 'safety_assured|remove_column|rename_column|rename_table|change_column\b|change_column_null|drop_table|update_all|find_each|in_batches|UPDATE |DELETE |CASCADE|:float|if_not_exists|null: false|\b[A-Z][A-Za-z]+\.(where|find|all|update|create)' \
      || echo "(none)"

echo; echo "## structure.sql changes (verify only PR-relevant; watch for extensions)"
grep -nE '^\+.*(CREATE EXTENSION|COMMENT ON EXTENSION)' "$DIFF" || echo "(no extension changes)"
grep -c '^+++ b/db/structure.sql' "$DIFF" | sed 's/^/structure.sql touched: /'
