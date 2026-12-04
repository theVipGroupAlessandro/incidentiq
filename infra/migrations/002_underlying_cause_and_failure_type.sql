-- The incident's "cause" is why the failure happened (e.g. a nightly batch job), not the failure itself:
-- rename it so "cause" in the answer can mean only the failure, as in the brief's example.
ALTER TABLE incidents RENAME COLUMN cause TO underlying_cause;

-- Failure type of the incident behind a searchable document (NULL for ADRs), so retrieval can tell
-- whether a past incident has the same failure type as the best match.
ALTER TABLE knowledge_documents ADD COLUMN failure_type text;
