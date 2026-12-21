# SLOP

Shadoh's library of programs. Small command-line tools. Each tool is one Python file.

## Requirements

- Python 3.10 or later.
- Pillow, for the image tools (marked *P*).
- pefile, for `pe-inspect.py`. Capstone, for its `disasm` command.
- Blender 4.2 or later, for the `blender-` tools.

## Tools

### Images and video

| Tool | Function |
|---|---|
| `frame-diff.py` *P* | Compares two images, or two folders of images. Shows the pixel difference. |
| `frame-shift.py` *P* | Finds the pixel shift of an area between frames. |
| `crop-compare.py` *P* | Puts the same area of each image in one strip. |
| `image-label-sheet.py` *P* | Makes a grid of images with labels. |
| `frames-to-gif.py` *P* | Makes an animated GIF from frames. Can add captions. |
| `obs-record.py` | Starts and stops OBS Studio recording. |

### Performance and tests

| Tool | Function |
|---|---|
| `presentmon-summary.py` | Shows frame-time data from a PresentMon CSV file. |
| `apitrace-frame-stats.py` | Shows the OpenGL draws and texture uploads in each frame of one or two apitrace captures. |
| `profile-marker-diff.py` | Compares the profiler markers of two captures. |
| `alloc-stack-summary.py` | Shows the methods that allocate the most memory. |
| `nunit-failures.py` | Shows the failed tests in an NUnit 3 XML file. |
| `nunit-select.py` | Makes a test filter from an NUnit 3 XML file. |
| `window-input.py` | Sends timed key presses, clicks and drags to the window of a program. Windows only. |

### Archives

| Tool | Function |
|---|---|
| `zip-grep.py` | Finds file names and text in ZIP and PK3 files. |
| `zip-usage.py` | Shows which folders in a ZIP file are the largest. |
| `zip-image-stats.py` *P* | Shows alpha and brightness data of images in a ZIP file. |
| `zip-vorbis-info.py` | Shows audio data of Ogg files in a ZIP file. |
| `pk3-find.py` | Finds the archives that have a file or a map. |
| `delta-zip.py` | Makes and checks an update ZIP between two folders. |

### Games and engines

| Tool | Function |
|---|---|
| `q3-bsp-inspect.py` | Shows and checks data in a Quake 3 map (BSP) file. |
| `darkstar-vol.py` | Lists and extracts Starsiege and Tribes 1 VOL files. Lists all the files in a folder, and the files in its VOL and ZIP files. |
| `tribes-mis-inspect.py` | Shows data from Tribes 1 mission files. |
| `tribes-script-diff.py` | Compares Tribes 1 mod scripts with the stock scripts. |
| `tribes-server-info.py` | Gets the status of a Tribes 1 server. |
| `unity-guid-copy.py` | Copies Unity assets and their dependencies to a different project. |
| `unity-scene-path.py` | Shows the hierarchy path of objects in a Unity scene. |
| `unity-scene-remove-roots.py` | Removes top-level objects from a Unity scene file. |
| `blender-rotor-clearance.py` | Measures the clearance of a turning part in Blender. |
| `blender-ortho-ruler.py` | Renders a model with a metric grid in Blender. |

### Files and code

| Tool | Function |
|---|---|
| `pe-inspect.py` | Shows data from Windows EXE and DLL files. Its disassembly shows the values and text at the addresses that the code uses. |
| `line-endings.py` | Shows or changes the line endings of files. |
| `diff-pick-hunks.py` | Keeps only the selected hunks of a diff. |
| `conflict-keep-both.py` | Keeps both sides of merge conflicts. |
| `ste-check.py` | Checks a Markdown file against some ASD-STE100 rules. |

## Use

To see the options of a tool, do this command:

```
python frame-diff.py --help
```

## Tests

To do the tests, do this command:

```
python -m unittest discover tests
```

## License

MIT No Attribution. Refer to `LICENSE`.
