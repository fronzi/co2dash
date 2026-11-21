# Deploying co2dash

co2dash's dashboard is a running Python (Streamlit) process, not a static site —
it computes on the server (Monte-Carlo, Sobol, calibration). So it needs a host
that runs a process, and a place for secrets and cached data. Two paths:

## A. Fast partner demo (Streamlit Community Cloud / Hugging Face Spaces)

Best for sharing a link with a few invited people. No ops.

1. Push the repo to GitHub.
2. Point share.streamlit.io (or a HF Space) at `app/streamlit_app.py`.
3. Dependencies install from `requirements.txt` / `pyproject.toml`.
4. Put any API token (e.g. `ELECTRICITYMAPS_TOKEN`) in the platform's **secrets**
   manager — never in the repo.
5. The app runs on slider/YAML input out of the box. Live connectors and the
   descriptor/FE data steps run separately (see the examples) and their cached
   outputs are read by the app.

## B. Durable, controlled (container on your own server)

Best once it's infrastructure rather than a demo.

1. `docker build -t co2dash .`
2. `docker run -p 8501:8501 --env-file .env co2dash` (tokens live in `.env`,
   which is **not** committed).
3. Front with a reverse proxy (HTTPS) on a domain you control. Persist the cached descriptor/data files as a mounted volume
   (version them with DVC so the deployed app and your laptop agree).

## C. Private pilot instance (sign-in + invited e-mails)

For two or three pilot users. Works on either path above.

1. Create an OpenID Connect client at an identity provider (Google, Microsoft
   Entra, Auth0, Okta…). Redirect URI: `https://<your-app-url>/oauth2callback`.
2. Copy `.streamlit/secrets.toml.example` to the host's secret store (Streamlit
   Cloud: *App → Settings → Secrets*; container: mount it at
   `/app/.streamlit/secrets.toml`). Fill in the client id and secret, a random
   `cookie_secret`, and the invited addresses under `[access]`.
3. Set `CO2DASH_REQUIRE_AUTH=1` on the host. With it, an instance whose
   secrets are missing shows an operator message instead of coming up open.
4. Check from a private browser window: you must see the sign-in screen, and
   an address that is not on the list must be refused.

Behaviour: no `[auth]` → open (local use). `[auth]` without a non-empty
`[access] allowed_emails` → nobody is admitted. What it does not give you:
per-user saved work, audit logs, or roles. Inviting or removing a user means
editing the secrets.

## Secrets & data (both paths)

- Tokens → host secret store / `.env`, never the image or repo.
- The app reads a **cached** descriptor/data file; the fetch + calibration steps
  (`examples/…`) run beforehand and produce that cache.
- No user data is persisted by the app unless you add it deliberately.

## Before any public or paid use — clear the rights (do NOT skip)

Hosting is a technical step. These are not, and no file in this repository
settles them:

- **Ownership of the code.** If any of it was written under an employment
  contract or a grant, those terms decide who owns it. Get this confirmed in
  writing, by an independent IP lawyer, before selling or licensing anything.
- **Users' data.** If the instance receives data from other people, you need a
  privacy notice and terms of use, and you must know where the host stores it.
- **Third-party licences.** See `THIRD_PARTY_NOTICES.md`, in particular the open
  questions at the end.

A private instance with invited users and public or their own data (path A with
section C) is the low-risk first step.

## Readiness checklist

- [x] Package installs, core and headless app tests pass, engine validated (see docs/VALIDATION.md)
- [x] Exports carry a run manifest; uploads capped at 20 MB; container runs non-root
- [x] Sign-in gate with e-mail allow-list available (off until configured; section C)
- [ ] Per-user storage / isolation beyond the browser session (none)
- [ ] Third-party data licence review
- [x] Container + deploy paths documented
- [ ] Hosted instance stood up and load-tested (never done yet)
- [ ] Secrets configured on the host
- [ ] Data-governance / foreign-interference review cleared
- [ ] Descriptor→activity model finished on real (public) data before outputs are
      presented as trustworthy to others
