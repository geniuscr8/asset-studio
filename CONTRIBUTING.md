# Contributing

Thanks for helping improve Asset Studio!

## Development setup

- Node 22+ for `debug/test-engine.js` / `debug/test-engine.ts`
- Python 3.10+ for the webapp and CLI (standard library only)

```bash
node debug/test-engine.js
node --experimental-strip-types debug/test-engine.ts
cd python_webapp && python3 -m unittest discover -s tests
```

## Guidelines

- Keep the browser tool dependency-free (vanilla JS, no build step).
- The engine inside `debug/index.html` lives between `// ==ENGINE_START==` and
  `// ==ENGINE_END==`; the test suites extract exactly that block. Keep it pure
  (no DOM access) so it stays testable in Node.
- Mirror UI changes in `debug/index.html` and `python_webapp/static/index.html`
  (they are kept identical).
- Add tests for engine changes in `debug/test-engine.js` (and the Python suite
  for `python_webapp/engine.py`).
- Preserve the GitHub Pro editor theme and the responsive layout.

## Pull requests

1. Fork and create a branch.
2. Make your change with tests passing.
3. Open a PR describing the change (screenshots welcome for UI tweaks).
