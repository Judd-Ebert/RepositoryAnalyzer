Flow for Database:
App startup
Backend starts and initializes SQLite automatically.

- Frontend collects embedding/chat provider + model + keys.
- User starts ingestion
- Frontend sends github_url + selected provider/model references.
- Frontend navigates to loading/progress UI with job_id.
- Frontend polling
- Frontend polls GET /jobs/{job_id} every 1 to 2 seconds.
- UI renders live progress from that response.
- Completion
- Frontend stops polling and moves to query screen.
- Failure handling
- Frontend stops polling and shows actionable error text.
- Ongoing schema evolution
- New table/column later: add migration step tied to schema version.
- Existing users upgrade automatically on next startup without manual DB setup.



# Current Todos

- Polish injestion UI
- Validate chat API key after injestion
- Better filtration for chat vs. embedding models
- Allow usage of local for one but not both models
- Run ollama check on startup
- Design chat screen