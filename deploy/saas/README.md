# Dedicated company installation

The canonical entry point is `provision.py` (`provision.sh` delegates to it).
The old shared-auth/shared-key installer is retired. Existing installations are
not changed by this command. `fleet.sh` and the old templates are legacy tools;
do not use them to create new companies.

Each company gets a separate PostgreSQL database, Auth service, PostgREST role,
upload directory, signing keys, company identity and private Docker network.
No customers, employees, catalogues, payment settings, provider keys, channel
sessions or company logos are copied from the source installation.

## Private acceptance installation

Run on a Linux Docker host using an immutable, locally available app image and
reviewed source/UI directories. A schema-only SQL bundle must include a manifest
with its SHA-256, exact source commit, applied migration checksums and extension
list. Initialization refuses a nonempty database or an existing instance path.
It restores the verified schema and migration ledger, then applies later
migrations normally. It never blindly marks an unknown schema as migrated.

```sh
python3 deploy/saas/provision.py sample-co "Sample Company" \
  --owner-email owner@sample.example.test --port 18110 \
  --source /srv/release/source --ui /srv/release/ui \
  --bundle /srv/release/schema --app-image sha256:<immutable-image-id>
```

The root defaults to `/srv/crm-tenants`. The HTTPS listener binds to loopback
only and uses a private test certificate. Use an SSH tunnel for browser testing.
Public self-registration is disabled. The synthetic owner credential is written
only to `owner-access.json` with mode 0600, never printed. Secrets also remain in
0600 files. A failed installation keeps a status receipt and its data for
inspection; it never reports success or overwrites another company.

Paid providers and WhatsApp are intentionally unconfigured. Agent spending
starts at zero until the operator configures the company's own provider and
approved budget. A healthy private instance is not evidence of a completed live
payment, email, WhatsApp, or paid-model test. Public commercial activation needs
a proper domain/TLS certificate, reviewed channel/provider configuration,
license mode, backup/restore proof and a completed acceptance report.

The company name and coordinator are configurable. A new company without its
own logo displays no logo; the legacy installation's logo is never substituted.
English documents remain in their original language.
