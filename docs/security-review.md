# Independent review handoff

Status: internal engineering tests completed. Independent assessment outstanding.

Review the deployed revision, production configuration and test evidence with a reviewer outside the implementation team. Use disposable accounts and synthetic data. Record the reviewer, date, exact commit, scope, exceptions, evidence, remediation owner and retest decision.

| Control area | Evidence to review |
|---|---|
| Sign-in and session lifecycle | checks/production.py and checks/owner_browser.py, TLS boundary, restart and revocation |
| Account separation | checks/infrastructure.py, workspace selection, schema grants, job ownership, saved snapshots and exports |
| Data lifecycle | Restore logs, retention and external storage policy, removal and non-reuse of accounts |
| Operational safety | Proxy limits, egress policy, Redis access controls and worker credentials |
| Monitoring and privacy | Error identifiers, log access, retention, alert routing and incident ownership |
| Supply chain | Approved container sources, dependency inventory and local model provenance |

The schema boundary is enforced by the application using a shared database role. Operations metrics are process-local. Backup success in CI does not certify hosted recovery. Do not give the reviewer production passwords or send private records in a report.
