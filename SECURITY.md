# Security and reporting

Use the [threat model](THREAT_MODEL.md) and [deployment checklist](docs/DEPLOYMENT.md). Send findings privately to the project maintainer with a minimal reproduction on synthetic data. Exclude tokens, documents and coordinates.

The demo belongs on loopback. APP_ENV=production requires ENABLE_DEMO_DATA=false and a private RETURNLOAD_SECRET. Use a fresh database and a separately built demo-disabled client. Public registration supports truck_owner and shipper. Provision trusted staff separately.

The API uses parameterized ORM queries, private document retrieval, explicit token headers and rotating refresh hashes. Redis supports throttling with a process-local fallback. Booking correctness is enforced in PostgreSQL. No automated fraud penalties are applied. Login limits are per IP and email. An upstream body limit, TLS, stronger account recovery, centralized quotas, malware scanning and security review are still required.

Initial and final scans are in artifacts. The final Python inventory used pip-audit against backend/runtime-linux.lock. npm audit covered the frontend lockfile. Audit results describe known package advisories at scan time. Base images, hosting, provider terms and business logic need separate review.

