# Security and privacy

Session tokens use cryptographic randomness. The database stores their SHA-256 digests and expiry times. Password verification uses salted scrypt and a constant-time digest comparison. Cookies are HTTP-only and SameSite Strict. Enable secure cookies behind HTTPS. Logout invalidates the server session. Authentication is scoped per request, including file downloads and training actions.

Each API write must carry a custom same-origin client header. Browser Origin checks reject unexpected sites. The server exposes no wildcard CORS policy. SQLAlchemy parameterizes database operations. Server-generated identifiers isolate private artifacts from client-supplied paths. The React interface sanitizes Markdown before syntax highlighting, limits external link schemes and disables embedded active content.

Parser subprocesses enforce size and time budgets. Office archives are inspected for excessive uncompressed size and entry count. PDF ingestion rejects password protection and more than 200 pages. All supported text documents have an extracted-character limit. Linux child parsers have an address-space limit. Images are decoded, dimension-checked, metadata-stripped and re-encoded. The database retains extracted text and the hash/vector index. Each chat retains its historical source snapshots. Delete the conversation to remove its stored answer and quoted sources.

Prompt instructions treat documents, web pages and tool results as untrusted data. Model output has no permission to call arbitrary URLs, run shell commands or access database records. Actual tool routing and authorization remain in application code. Language-model critique and citation checks cannot guarantee entailment or factual accuracy.

Search uses a configured fixed provider origin. Optional page fetching validates DNS answers, pins the connection to the checked public IP, verifies TLS for the original host, limits transfer size and time, checks robots rules and refuses redirects. Embedded page scripts are discarded. Disconnected services return an unavailable state or a bounded error.

The API exposes model names and availability. A per-user compatible key is write-only and encrypted with a separate server-side Fernet key. Remote model requests require explicit turn confirmation in the UI. Browser speech recognition requires a separate disclosure and opt-in. Queries sent through enabled web search and prompts sent to operator-configured inference services are processed by those services.

Rate limiting and generation leases currently live in one process. The parser child is a resource boundary and is not a hostile-code execution sandbox. Keep deployment images patched, use a private data directory, restrict registration at the perimeter and monitor disk usage. This project does not run arbitrary user code.
