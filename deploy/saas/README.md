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
only and uses a private test certificate. Run the browser on the host, or use an
SSH tunnel only when the host's existing access policy permits forwarding.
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

## Sale, rental and evaluation

New private instances default to a one-day **evaluation**, with no charge.
`--license-mode owned` creates a purchased installation; `--license-mode rental`
requires an active verified subscription before writes are allowed. Existing
legacy companies are not silently enrolled or suspended by this release.

The operator identity allowlist `CRM_RENTAL_OPERATOR_IDS` controls both prices
and license changes. Being a company owner does not grant platform-operator
rights. The rental settings page lets the operator change mode, evaluation end
and suspension with optimistic version checks and an audit event. No prices are
seeded. Expiry/suspension stops authenticated writes and new paid agent calls;
read/export and renewal endpoints remain available. Verified renewal changes
access immediately without restarting the application. This is service access
control, not tamper-proof licensing against a purchaser with server root access.

Each installation runs its own internal worker. It reports a heartbeat but does
not claim paid work until its own provider key is configured. The private
acceptance network blocks provider egress; public activation must explicitly
configure authorized outbound connectivity. No third-party messaging is tested
or enabled by provisioning.

Use `python3 -m deploy.saas.resume <instance-directory> --source ... --ui ...
--bundle ...` from the reviewed source directory only for a failed pre-owner
setup. It preserves the instance's keys and database; a verified restored schema
is not restored again. Once owner creation starts, stop and inspect the recorded
credential and Auth/employee state. Never reset/adopt an existing identity to
force a bootstrap retry.
