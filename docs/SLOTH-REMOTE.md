# Sloth Remote: how it works

## The parts

| Part | What it does |
|---|---|
| Windows app (this repository) | Shows an ID, sends a support request, lets a helper connect |
| `hbbs` and `hbbr` | RustDesk's own server: finds PCs by ID, and relays traffic when a direct connection isn't possible |
| Download page | Gives people the app under the right file name |
| Request service and ntfy | Records each request and alerts the owner's phone |

Everything except the app is in [`server/`](../server/README.md).

## What happens when someone needs help

1. They download the app and open it. Nothing is installed.
2. The app reads the server address and public key from **its own file name**, so the file must not be renamed.
3. Once registered, it posts `{"id", "name"}` to `https://<server>/support/request`. The home page shows whether that worked.
4. The owner gets a phone alert and connects with the ID. The person chooses **Accept**, or gives the one-time password.

The request is sent once per launch, tried up to three times, and only by the portable Windows app when its file name contains a server. The code is in [`src/support_request.rs`](../src/support_request.rs).

## Building

Pushing to the `sloth-remote` branch builds the app on GitHub (`.github/workflows/sloth-windows.yml`, about 25 minutes). Changes to Markdown files or `server/` do not start a build. To start one by hand, choose **Actions → Build Sloth Remote for Windows → Run workflow**.

The build opens the finished app, checks its window title and saves a screenshot. Each run has two artifacts: `sloth-remote-windows` (the app) and `screenshot`. The app in the artifact has no server; name the file with [`server/make-filename.py`](../server/README.md#3-name-the-app).

The internal name is `SlothRemote`, because RustDesk's installer code does not accept a space. People see `Sloth Remote`. Both are set in `src/common.rs`.

## Signing

The build signs the app and the unsigned files inside it with [Azure Artifact Signing](https://learn.microsoft.com/azure/artifact-signing/overview), then checks every signature. Without the two `AZURE_` secrets it still builds, unsigned.

You need an Artifact Signing account with a Public Trust certificate profile, and:

1. An app registration in Microsoft Entra ID with a **federated credential** (scenario *Other issuer*):
   - Issuer: `https://token.actions.githubusercontent.com`
   - Subject: `<prefix>:ref:refs/heads/sloth-remote`, where the prefix is `sub_claim_prefix` from `gh api repos/OWNER/REPO/actions/oidc/customization/sub`
   - Audience: `api://AzureADTokenExchange`
2. The role **Artifact Signing Certificate Profile Signer** for that app registration, on the signing account.
3. These repository secrets: `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `SIGNING_ENDPOINT`, `SIGNING_ACCOUNT` and `SIGNING_PROFILE`.

No password or key is stored on GitHub. To test the setup in about a minute, run the **Check code signing** workflow.

Windows can still show "Windows protected your PC" for a new file, even when it is signed.

## Updating to a new RustDesk version

1. Fetch the new tag from `rustdesk/rustdesk` and merge it into `sloth-remote`.
2. Compare upstream's `flutter-build.yml` with `sloth-windows.yml`, and update `VERSION` and the tool versions.
3. Push, then check the screenshot and the signatures.
4. Test on a real PC: *Ready*, *Support request sent*, the phone alert, and a connection.

## Security

- **The file name is not secret.** It holds the server address and the *public* key. The key lets the app check that it is talking to the right server. Anyone with the file can also register with the server and use its relay.
- **The private key (`id_ed25519`) must stay on the server.** Back it up: if it is lost, every copy of the app already handed out stops trusting the server.
- **Requests can be faked.** The request address is public, so anyone can send a false ID and name. It is limited to 10 an hour per address and 60 an hour in total, which also means a flood can hold back real requests. Only connect to someone you are expecting.
- **The ntfy topic works like a password.** Anyone who has it can read or send alerts.
- **On iPhones**, ntfy.sh receives a signal that a message exists, not its text.
- **Signing rights follow the branch.** Azure trusts builds of `sloth-remote`, so anyone who can push to it can sign an app in the publisher's name. Keep write access to people you trust.

Please report problems in Sloth Remote's own changes privately to the owner of this repository, and problems in RustDesk itself to the [RustDesk team](SECURITY.md).
