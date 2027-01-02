# QuickFetch

[![Windows CI](https://img.shields.io/github/actions/workflow/status/thoroo/quick-fetch/windows-tests.yml?branch=main&label=Windows)](https://github.com/thoroo/quick-fetch/actions/workflows/windows-tests.yml)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](#installation)
[![License GPLv3](https://img.shields.io/badge/License-GPLv3-blue)](LICENSE)

QuickFetch is a minimal Python package designed to automate the process of downloading a file or image from an active web browser tab when a keyboard button is pressed. It uses `pyautogui` to interact with the user's system and `selenium` to control a headless Chrome driver. QuickFetch is primarily designed for personal use but should be flexible enough to be applicable to other situations.

The script is a semi-automated tool that requires user input and is intended to reduce the time spent on downloading individual items in a page that use a grid or lazy loading. It uses `PyScreeze` to locate and interact with images on the screen for quick navigation.

## Common scenarios
### Enjoying Your Favorite Website
You have your go-to website for discovering art, and you love scrolling through endless pages to find new images that catch your eye. But let's face it, opening up a new tab for each image can quickly get out of hand. With `Quick-fetch`, you can automate the process by simply pressing a hotkey, and the image will be saved directly to a folder specified by you. Additionally, if you want to take a closer look at the image to better decide, you can open a new tab, but you can still quickly save the image with a single click.

### Finding Your Favorite Files
You have a website where you find all sorts of files, like ebooks or assets. You enjoy scrolling through page after page, and when you find something you like, you open it in a new tab to explore. But then you have to go through the trouble of downloading it, naming it, and moving it to your desired location. With `Quick-fetch`, you can simplify this process. It loads your instructions, you click a hotkey, and it automatically downloads the file, names it according to your specifications, and saves it to your chosen folder; it can even unzip it for you.

In both cases, `Quick-fetch` helps streamline the process, reducing the number of interactions you have to make, making it easier and more efficient to find and save the things you want.

## Key features

- **Multi-page support**: Quickly navigate between pages using keyboard shortcuts.
- **Flexible download options**: Choose from direct or indirect downloads for images and files.
- **Customizable download paths**: Choose a destination for each instruction.
- **Metadata-based file naming**: Customize file names using metadata from web elements.
- **Zip file extraction**: Automatically unzip downloaded files.
- **Interactive console**: Enjoy a clean and colorful console experience with rich logging.
- **Sound notifications**: Receive audio cues for successful or failed downloads.

## Current issues

- Checking for downloaded files has a timeout for 120 seconds. If download speed is low or if the file is large enough, it will cut off the download and close the application

## Installation

```bash
git clone https://github.com/thoroo/quick-fetch
cd quick-fetch
```

- QuickFetch requires **Python 3.10 or later**.
- Currently **only** runs using Chrome driver

## Usage
On Windows, run `run.bat` from any working directory. You can also run `python -m quick_fetch` after installing the dependencies and preparing Chrome. If `config.ini` is missing, QuickFetch creates it in the project root using the defaults below. Relative paths in instructions and destination overrides start at the project root.

Choose a mode and then an instruction. Use Up and Down to move, Enter to select, and Esc to go back or exit from the startup menu. In an interactive terminal, type the number beside an option to select it automatically. If that number also begins a longer option number, the menu waits briefly for the next digit. The menus show enabled instructions for each mode.

- **Manual** uses hotkeys to run direct or indirect actions. Hover over the image or link before pressing the configured hotkey. Set `output` to a directory for downloads or a file for the `append` action. QuickFetch creates missing destinations based on the action, regardless of filename extension. A browser file download specified as an XPath can also use an existing file as its destination. Press Esc to exit.
- **Automatic** reads a UTF-8 file with one page URL per line. Set `input_file`, the download directory in `output`, and `save_from_url` with an XPath and optional attribute (defaults to `src`). QuickFetch creates the output directory when needed and removes each URL from the input file after saving its image or finding an existing file through the configured duplicate checks. Run the same instruction again to resume with failed and unprocessed URLs. The batch summary reports saved images, existing images, and failures by reason.

### Validate or preview before starting

```bat
run.bat --check-config
run.bat --dry-run --mode manual --profile "Unsplash (default)"
```

These options also work with `python -m quick_fetch`. `--check-config` validates the settings and checks the paths of every profile, including disabled ones. `--dry-run` shows the selected enabled profile's actions, paths, and whether its output needs to be created. Pass its menu label or omit the selection arguments to choose it interactively. Both commands use the built-in defaults when `config.ini` is missing and run without creating settings files or output, launching Chrome, or registering hotkeys.

Normal startup validates profile actions and checks the selected profile's paths before launching Chrome. Invalid settings and execution errors return a nonzero exit code. Automatic batches also return a nonzero code if any entries are left for retry.

If you want to use page navigator buttons, create a copy of the button image(s), by taking a screenshot and then cropping the image, that are present on screen in the Chrome window, they can be setup anywhere as config reads which paths where they are located. However, a folder named './resources/' is created for the purpose of storing them.

Finding XPaths for an element can be done by going into DevTools (pressing F12 for Chrome), right clicking on the target element and copy the XPath string. A good tutorial can be found at [W3schools](https://www.w3schools.com/xml/xpath_intro.asp) for more advanced search methods. Double check that the XPath is correct by doing a search (CTRL + F) inside the elements tab of DevTools. You should only get a single hit, if it is 0 or >1, rewrite it.

**Note:** There is some validation of button clicks and copied URLs from the mouse pointer, however, Chrome has implemented quick access to *Reading Mode* that will be opened instead when pressing the hotkey for `Direct download` when hovering over a non-link element. A workaround is to disable *Reading Mode* from Chrome flags (<chrome://flags/>).

## Config settings

### General Settings
- **Custom Sound Theme**: Choosing theme based on [chime](https://github.com/MaxHalford/chime), or 'None' to disable it; Defaults to 'big-sur'
- **Log Level**: Can be changed for more output. Use `DEBUG` for more detailed logs.
- **Timeout**: Used as timeout in seconds for files (connection error or too large files). Default is set to 120 seconds.

### Hotkeys
You can configure custom hotkeys for the following actions:
- **Exit**: Closes the application and cleans up anything related to the Chrome driver. Defaults to `F4`.
- **Direct Download**: Key to initiate a direct download (i.e., downloading from the current page). Defaults to `Home`.
- **Indirect Download**: Key to initiate an indirect download (i.e., downloading from another page found on the current page). Defaults to `End`.
- **Next Page**: Key to move to the next page. Defaults to `Right`.
- **Previous Page**: Key to move to the previous page. Defaults to `Left`.

QuickFetch registers shortcuts for the selected profile's action groups and pagination images. Omit a shortcut in `config.ini` or leave it blank to disable that default. Esc always exits. Active shortcuts must be distinct and cannot begin with another active shortcut.

To override Direct or Indirect shortcuts for one manual instruction, add a `bindings` object alongside its action groups.

```json5
bindings: {
    direct: ['home', 'ctrl+shift+d'],
    indirect: [],
}
```

In this example either shortcut runs Direct, and the Indirect steps are kept with no shortcut registered for them. If you omit either entry, that action group uses its shortcut from `config.ini`. QuickFetch only registers shortcuts for action groups the instruction defines.

### Instructions

QuickFetch ships Civitai, Scrolller, and Unsplash instructions in [`catalog/default/`](catalog/default/), all enabled on first run. Open **Manage instructions** from the startup menu to enable or disable instructions individually or use **Copy to custom**. A copy starts with the bundled instruction's current destination. Edit its `output` field to change the destination.

Put custom `.json5` files directly in `catalog/`. Put each instruction under `manual` or `automatic` and set its destination with `output`. The instruction key supplies its menu name unless you provide a `label`. Bundled entries display `(default)` after the name, so **Civitai (default)** and a custom **Civitai** can both be enabled. QuickFetch saves enabled and disabled states in `config.ini` and honors any existing bundled destination overrides. Git ignores that file and the custom instructions.

Set an optional top-level `group` alongside `manual` and `automatic` to give instructions context in the menu. For example, an **Images** instruction with `group: 'Civitai'` appears as **Civitai / Images**. **Manage instructions** shows both modes and lets you enable or disable instructions individually.

When upgrading an older checkout, copy `settings/config.ini` to the project root and move your instructions into a JSON5 file directly under `catalog/`. Nest any older top-level instructions under `manual` or `automatic` as appropriate.

An automatic instruction looks like this.

```json5
{
    automatic: {
        image_list: {
            input_file: 'urls.txt',
            output: 'C:/downloads',
            save_from_url: { xpath: '//main//img', attr: 'src' }
        }
    }
}
```

Manual instructions support these keys.
- `output - Path`: Sets the destination for downloads or the URL list for `append`
- `page_next` and `page_prev` point to screenshots of the next and previous links. Relative paths start at the QuickFetch project directory. Crop each image around the link at the Chrome zoom and display scale you use. QuickFetch clicks only links whose hostname matches the current page.
- `click - XPath`: Clicks on a given XPath element
- `gatekeeper - XPath`: Works the same as click but only expects it once, for example a window pop up asking about cookies may block the screen (can happen in the headless driver).
- `url_from_mouse - image or link`: Grabs the URL from the mouse pointer, either image or link URL
- `url_from_window - None`: Grabs the URL from the page navigator
- `move_to_url - None`: Navigates to the given URL in Chrome
- `macro` runs an ordered object of manual actions within a `direct` or `indirect` group, for example `macro: { click: '//button', download: 'image' }`.
- `download - XPath or subset`:
    - `method - image or unzip`: Downloads an image or extracts a browser-downloaded ZIP. For other browser file downloads, use an XPath string directly.
    - `xpath - XPath`: Sets the XPath element to download
    - `attr - string`: Sets the attribute to download (e.g. `src` for an image)
    - `rename_file`:
        - `format`: Set the format of the file
        - `add_prefix`: Adds a prefix to the file name
        - `add_suffix`: Adds a suffix to the file name

- `check_against_dir` optionally skips downloads whose filenames match a stem in another directory.
- `append` adds a URL to the configured output file.

Note that non-unique keys gets pruned in json5 and if you are for example doing multiple `click`'s, just add a number after it; e.g `click`, `click2`, etc.. As long the key starts with correct string.

## Development

Time is sparse and currently will mainly be maintained and only critical issues will be fixed. Some planned things can be seen below. Having user submitted instructions would be particurly helpful in helping people use it.

### Publish a release

1. Choose the next `X.Y.Z` version. Increment the patch for fixes, the minor for backward-compatible features, or the major for breaking changes. Reset the lower components when incrementing the minor or major version. The runtime and latest changelog heading already agree on `0.4.0`. Choose a newer version to release the changes under `Unreleased`.
2. Set `__version__` in [quick_fetch/__init__.py](quick_fetch/__init__.py) to the chosen version. Move the `Unreleased` entries into a new `## X.Y.Z` section just below the empty `## Unreleased` heading in [CHANGELOG.md](CHANGELOG.md).
3. Merge those changes into `main`. Fetch `origin` and replace `MERGED_COMMIT_SHA` with the SHA of the merged release commit on `origin/main`. Substitute the chosen version for `X.Y.Z` and push the tag.

   ```bash
   git fetch origin main
   git tag -a vX.Y.Z MERGED_COMMIT_SHA -m "Release vX.Y.Z"
   git push origin refs/tags/vX.Y.Z
   ```

4. Check the Release workflow in GitHub Actions. It verifies the commit and versions, runs the Windows smoke test on the tagged commit, and publishes the matching changelog section to GitHub Releases. A failed check blocks publication. Rerunning a successful workflow leaves the existing release in place.

### To Do

* Create specific use scenarious for commonly used websites
* Add enable function/validation in instructions for next/prev buttons
* Naming file downloads using prefix or suffix
* Add macro functionality, eg looping through Chrome tabs until none left

## Code of Conduct
Use at you own risk and discretion. Do take in mind the **Terms of Service** of the website you are using this app for. **Be a good web scraper!**
