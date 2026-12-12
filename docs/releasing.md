# Publish a release as ezurinho

The Windows workflow uses `${{ github.token }}`. GitHub treats that token as
`github-actions[bot]`. The bot can upload `pares.exe`, but it cannot own the
release as `ezurinho`.

Do this to publish as `ezurinho`:

```bash
gh auth login --hostname github.com --git-protocol https
gh auth status
gh api user --jq .login        # must print ezurinho
```

The classic token needs the `repo` scope. A fine-grained token needs
`Contents: Read and write` and `Metadata: Read`.

Create the release from `master`. This command creates the tag too:

```bash
gh release create v0.2.41 \
  --repo ezurinho/pares \
  --target master \
  --title "pares 0.2.41" \
  --notes-file RELEASE_NOTES.txt \
  pares.exe Pares-0.2.41-windows-x64.zip LICENSE SHA256SUMS.txt
```

Check the author and the hashes:

```bash
gh release view v0.2.41 --repo ezurinho/pares --json author,assets
gh release download v0.2.41 --repo ezurinho/pares --dir /tmp/pares-check
cd /tmp/pares-check && sha256sum -c SHA256SUMS.txt
```

Trading stays paper. `live_enabled` stays `false`. Do not change the workflow
token.
