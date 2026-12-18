# Upgrade the schema

Run python -m alembic upgrade head from backend with DATABASE_URL set to the intended database. The default is the repository-root SQLite file. The environment disables automatic table creation while running migrations. The Docker entrypoint runs the same upgrade before Uvicorn.

Revision 0001_initial can adopt older tables. Revision 0002_operations adds scheduling, consent, expiry and active-booking uniqueness. Existing requested bookings without expiry receive their creation time and expire on next processing. Check existing duplicate active shipments before upgrading. Resolve conflicts with the record owners. The migration does not discard history to resolve conflicts.

Back up the database and private files before upgrading. Restore a backup to reverse 0002_operations. See [deployment](../../docs/DEPLOYMENT.md).
