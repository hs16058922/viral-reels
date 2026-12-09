#!/usr/bin/env bash
# Commit the pipeline's data files and push them to main (retrying when another run pushed first).
git config --local user.email "action@github.com"
git config --local user.name "GitHub Action Bot"
git add automation/published_history.json data/comedy_history.json data/comedy_playbook.json data/comedy_stats.json data/joke_bank.json 2>/dev/null || true
git diff --staged --quiet && exit 0
git commit -q -m "$1 [skip ci]"
git checkout -- . && git clean -fdq -e export -e cartoon/node_modules
for i in 1 2 3 4 5; do git pull -q --rebase origin main && git push -q origin HEAD:main && exit 0; sleep 10; done
exit 1
