# K-Ventures on Render

The Render Blueprint starts Flask with Gunicorn and checks /health. The service
uses a paid Starter instance and a 1 GB persistent disk at /var/data. SQLite
and profile images are kept on that disk. Render generates the Flask session
secret. Add mail and SMS credentials in the Render dashboard.

Push the contents of this archive to an authorized private repository and
select it when creating a Render Blueprint. The repository root must contain
render.yaml. Do not run the development seed script in production.

The service starts with an empty database. Before switching the production
domain, import the approved records from the current Cloudflare D1 site into
the Flask schema, provision owner access, and verify the resulting records.
The database bundled with the original upload is not part of this package.

Check HTTPS, owner and employee sign-in, attendance, the daily close and
persistent storage at the Render URL before configuring the custom domains.
