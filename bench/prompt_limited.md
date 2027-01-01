## Working in one context
You have about {context_budget} tokens of context for the whole job, including
everything you read and every command's output. You must finish in one run,
without your context being compacted. If it is compacted, the run doesn't count.
So:

----
**Stop after {minutes} minutes.** Only commits made within {minutes} minutes and
within the context budget are scored, so commit after every
step that passes the tests, starting with the first easy one. Check
the time with `date`.
