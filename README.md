# Chromatic

Chromatic is a browser engine written in Omega. Its native headless browser
parses trusted HTML fixtures, applies a subset of CSS, lays out blocks and
renders PNG screenshots. Agents can inspect links and controls, edit text,
activate checkboxes and compare snapshots within a document.

The native browser works offline by default. An optional Linux
[trusted origin session](docs/origin.md) can follow HTTPS links and
fetch same-origin stylesheets. It does not run page JavaScript or support
general web browsing. Desktop browsing is a longer-term goal. The comparison
tools launch a pinned Chromium build only when selected explicitly.

## Linux x86-64 quick start

Use the [pinned Omega revision](docs/inventory.json) and its matching library.
With Omega checked out beside Chromatic, use Rustup and the toolchain
specified in Omega to build the compiler.

```sh
(cd ../Omega && cargo build --locked --release -p omega)
export PATH="$PWD/../Omega/target/release:$PATH"
export OMEGA_LIBRARY_ROOT="$PWD/../Omega/source/library"
omega build build.omg </dev/null
printf '<!doctype html><main style="height:25px;background-color:teal">' |
  build/chromatic png >build/page.png
printf '<td>cell' | build/chromatic tree table
```

The [package guide](docs/architecture.md) explains where to add reusable
engine code, optional applications and subsystem tests.

## Agent workflows

With Node 24, open a trusted fixture and inspect its links without fetching
their destinations.

```sh
node --input-type=module <<'JS'
import {withBrowser} from './tools/automation/agent.mjs';

await withBrowser({backend: 'native'}, async browser => {
  const page = await browser.open('<nav><a href="https://example.org/">Home</a></nav>');
  const {nodes} = await page.links();
  console.log(nodes[0].name, nodes[0].href);
  await page.close();
});
JS
```

See the [agent API](tools/automation/README.md) for screenshots, scoped
handles, document replacement and control actions. The [control model](docs/controls.md)
describes the supported elements and edit operations.

## Verification on Linux

Use Python 3.10+ and Node 24. The first corpus run fetches pinned test data
and verifies its checksums. Run each profile in a clean checkout.

```sh
node --test tests/automation/native.test.mjs
python3 tools/verify.py all --list
python3 tools/verify.py native
```

The [verification guide](docs/verification.md) lists requirements for
ICU, sandboxed Chromium and the optional profiles. It also links to
previous results and explains how to reproduce screenshot measurements.

## Engine guides

| Area | What the guide covers |
| --- | --- |
| [HTML](docs/html.md) | Input normalization, tokenizer traces, document trees and detached fragments |
| [URLs](docs/url.md) | Construction, resolution, origins and internationalized domain names |
| [JavaScript](docs/javascript.md) | Script recognition, Unicode providers and parse-only [Test262 results](docs/verification.md#native-script-recognition) |
| [Style and rendering](docs/rendering.md) | CSS, block geometry, controlled text, screenshots and PNG encoding |
| [Text](docs/latin.md) | Pinned fonts, shaping and Latin rendering limits |
| [Document encoding](docs/encoding.md) | HTML byte prescan and optional Strings decoders |
| [Trusted HTTPS fixtures](docs/hosted.md) | Opt-in Network and Cryptography dependencies, navigation policy and stylesheet integrity |
| [Chromium reference](tools/reference/README.md) | Differential tests on isolated static fixtures |

The [development plan](docs/plan.md) tracks open work and known differences.
The [inventory](docs/inventory.json) records dependencies, pins and test commands.
