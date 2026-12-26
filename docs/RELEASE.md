# Release checklist

1. Verify that the distribution name is available on PyPI and TestPyPI.
2. Run CI on main (lint, mypy, tests on 12 OS/Python combinations, wheel, sdist, twine check and isolated installation).
3. Configure repository environments `testpypi` and `pypi`. For production set required reviewers, disable administrator bypass, allow only tags matching v*.
4. Register pending trusted publishers on both package indexes, using owner YUCAVALCANTE, repository parqlens, workflow publicar.yml and respective environment.
5. Once CI is green, update the changelog release date and create a GitHub release tagged v0.1.0. The release workflow publishes on TestPyPI first.
6. The workflow tests TestPyPI installation in a fresh venv. To reproduce, run `pip install pyarrow`, then `pip install --no-deps --index-url https://test.pypi.org/simple/ parqlens==0.1.0`. Review deployment and approve production only after verification.
7. Verify `pip install parqlens==0.1.0` and smoke test. Never overwrite a published version.
