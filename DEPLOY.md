# Deployment

## GitHub repository and Pages

Project repository: https://github.com/Joshua-K-Johnson/neuroscope-studio

The static interface uses `index.html`, `styles.css`, `app.js` and `io.js`. Publish these assets with `.nojekyll` via GitHub Pages. For branch publishing use `main` and `/ (root)` in Settings → Pages. A custom Pages workflow can instead deploy a clean directory containing only those assets.

GitHub Pages does **not** execute the Python service. On Pages, browser-native data can be interpreted locally, while scientific-reader imports require the user's local service or a deliberately configured server. Opening the locally served app at http://127.0.0.1:8766 avoids cross-origin/HTTPS-to-localhost restrictions.

## Local scientific service

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[scientific,live,test]'
python -m neuroscope serve --port 8766
```

Windows PowerShell uses `.venv\Scripts\Activate.ps1` for activation.

The local API stages an uploaded bundle in a temporary directory, rejects unsafe paths, reads it through explicit adapters, and returns a bounded preview plus provenance. It is intended for the machine's user, not an unauthenticated public processing endpoint.

For real hardware, run `bridge.py` on the acquisition computer. Neither GitHub Pages nor a Vercel deployment automatically acquires local USB/serial/BLE hardware or connects to a private scanner network.

## Why not require Vercel?

Vercel adds convenient branch/PR preview deployments, production rollbacks and optional server-side functions. Those features can be useful later; they are not necessary to share the current static interface. Large neuroimaging and persistent acquisition still need deliberate compute, storage and privacy choices. Keeping the repository on GitHub does not prevent using another host later.

Official references:

- https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages
- https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site
- https://vercel.com/docs/git
- https://vercel.com/docs/functions/limitations
