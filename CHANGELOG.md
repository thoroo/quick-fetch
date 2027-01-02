# Changelog

## Unreleased

- Sped up image batches, URL collection, and XPath gate checks.
- Added per-instruction keyboard bindings for Direct and Indirect actions. Use a list to assign multiple shortcuts to an action or an empty list to disable its shortcuts.
- Added keyboard navigation and immediate numeric selection to the startup menus. Group names appear alongside instruction labels, and bundled destinations can be customized by copying instructions. Normal logs show a batch count, with individual URLs in debug output.
- Fixed shutdown so Esc skips pending manual actions and QuickFetch stops ChromeDriver while leaving attached Chrome open.
- Updated the bundled Civitai instruction to target original images directly.
- Added a catalog for bundled and custom instructions, per-instruction destinations, and persistent selections. QuickFetch generates the root `config.ini` from built-in defaults when needed.
- Added tag-triggered GitHub Releases with version checks, Windows smoke tests, and notes from this changelog.
- Fixed browser ZIP extraction so it uses the configured download folder, preserves existing destinations, and cleans up after failed extraction.
- Fixed manual pagination and shortcuts. Pagination uses the selected profile's button images and checks the destination hostname. Manual sessions register only applicable shortcuts, report conflicts, and support ordered action blocks through `macro`.
- Added startup profile validation and read-only `--check-config` and `--dry-run` commands. Normal startup creates missing output destinations and reports failures with a nonzero exit code. The Windows launcher works from other directories.
- Made automatic batches resumable. The input queue is updated atomically after each saved or already-present image, and the batch summary reports outcomes and failure reasons.
- Raised the minimum Python version to 3.10.
- Fixed interrupted image downloads so partial files are removed and retries can succeed without overwriting existing files.
- Fixed Chrome download tracking so delayed and partial transfers are handled correctly and timeouts no longer close QuickFetch.
- Updated certifi, idna, Pygments, Requests, and urllib3 to fix 13 Dependabot alerts.

## 0.4.0

- Added automatic image downloads from a URL list. Skipped and failed URLs stay in the list.
- Moved named instructions under `manual` and `automatic`. Existing instructions belong under `manual`.
- Added URL collection and optional duplicate checks against a separate directory.
- Added site examples and startup templates for missing settings files.
- Updated the Windows launcher to start Chrome with remote debugging when needed.

## 0.3.0

Major rewrite of code while maintaining same functionality but improved ways for user input. Now takes a instruction codebook (in json5 format) in which you write down stepwise instructions for either direct or indirect handling.

- Removed
    - Mode operations `Mouse` and `XPath`
- Changed
    - From multi config setup to now using only a single config for general settings
- Added
    - Better exception handling
    - Download file from a direct source (missing previously)
    - Use of instructions to download images/files

## 0.2.0

Restructured scripts while maintaining functionality.

- Changed
    - Moved `Mode` selection into config
- Added
    - Added option to disable sound
    - Added hotkey/URL validation with added exception handling
    - Added basic config validation
    - Added check for hostname match for navigation buttons

## 0.1.0

Initial commit with working version of project.

- Added
    - Download image directly
    - Download image indirectly
    - Download file directly
    - Download file indirectly
    - Ability to unzip files
    - Custom path for output
    - Mode selector
    - Config selector
    - Sounds for success, warning and errors
    - Clean and colorful console
    - Page navigator buttons, i.e. next and previous
