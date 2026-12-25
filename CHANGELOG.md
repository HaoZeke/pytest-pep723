# Changelog

<!-- towncrier release notes start -->

## [0.1.2](https://github.com/HaoZeke/pytest-pep723/releases/tag/v0.1.2) - 2026-12-19

### Fixed

- Confine PEP 723 script discovery to the repository root, evaluate PEP 508 environment markers, and harden script/metadata parsing.
- Handle UTF-8 BOM, non-testpaths collection, and package metadata edge cases.

## [0.1.1](https://github.com/HaoZeke/pytest-pep723/releases/tag/v0.1.1) - 2026-12-17

### Added

- Meerkat adoption statistics page and weekly refresh workflow.
- Pixi environment (`pixi.toml` / `pixi.lock`) for reproducible local development.
- Documentation SEO and discovery assets (`context7.json`, `robots.txt`, `llms.txt`, Open Graph card, JSON-LD, semantic line-break reader toggle, Zenodo DOI badge).

### Changed

- Deploy documentation to Cloudflare Pages, gate releases on docs builds, and auto-create GitHub Releases for Zenodo on publish.
- SHA-pin GitHub Actions workflows.

### Fixed

- Use TOML arrays for pytest options in documentation examples and align the index heading.
- Update documentation reader line breaks and service badge links.

## [0.1.0](https://github.com/HaoZeke/pytest-pep723/releases/tag/v0.1.0) - 2026-04-06

### Added

- Built-in import-to-package mappings for 20+ packages where import name differs from PyPI name (PIL/pillow, sklearn/scikit-learn, etc.).
- CLI options: `--pep723-check`, `--pep723-paths`, `--pep723-ignore` for controlling scan scope.
- INI configuration: `pep723_paths`, `pep723_ignore_imports`, `pep723_extra_mappings` in pyproject.toml.
- Initial release of pytest-pep723. Statically verifies PEP 723 inline script metadata covers all imports.
- `pep723` pytest marker for selective test runs (`-m pep723` or `-m "not pep723"`).
