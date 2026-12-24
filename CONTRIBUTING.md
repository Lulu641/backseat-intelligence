# Contributing

Use a feature branch and Python 3.12. Create the virtual environment in the [README](README.md), install the test extra and ensure both FFmpeg tools are on PATH.

```sh
python -m pytest -q
python -m pip wheel . --no-deps -w dist
```

Use generated geometric images, silence and temporary storage in tests. Keep tests independent of accounts, subscriptions, hardware permissions and private files. Label provider doubles clearly. Include failure paths for new sources and providers. Never enable capture on startup or silently change the data destination. Document new retained fields, access scopes, deletion behavior and network transfers.

Before opening a pull request, inspect every staged file for private information. Describe the platform, exact tests run, what remains untested and any new dependency terms. Include only sanitized app screenshots with original synthetic evidence. See [security reporting](SECURITY.md) for sensitive findings.
