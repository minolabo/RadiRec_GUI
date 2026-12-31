# RadiRec GUI

<img src="gui_image.png" width="50%">

A cross-platform (Windows/Mac/Linux) GUI tool for recording programs from radiko.
Based on the logic of [rec_radiko_ts.sh](https://github.com/uru2/rec_radiko_ts) (by uru).
It may stop working due to updates on the radiko side.

It supports radiko TimeFree, TimeFree 30, and AreaFree, and can save a 30-minute program in roughly 15 seconds.
In URL mode it reads the program guide to record the full program length automatically, and can embed chapter metadata (one chapter per program) in the recorded m4a file.
Since it interferes with the radiko service, it does not include features like scheduled recording or automatic saving, and none are planned.

It is close to a recording tool called radikopad that I used to use.

Recorded files are sorted into folders per broadcast station.

## Requirements
*   Python 3.x (not needed if using the .exe on Windows)
*   ffmpeg 3.x (must support AAC and HLS)

## Usage

### Windows (when using the .exe)
Works without a Python environment.
1. Download and extract `RadiRec_GUI.exe` from [Releases](https://github.com/minolabo/RadiRec_GUI/releases).
2. Run `RadiRec_GUI.exe`.
    *   Note: Place `ffmpeg.exe` in the same folder, or add it to the system PATH. If you don't have it, download it following the steps below.

### Windows / Mac / Linux (when a Python environment is available)
Run directly from the source code.
1. **Prepare ffmpeg**:
    *   Download from the [ffmpeg official site](https://ffmpeg.org/download.html), place the extracted `ffmpeg.exe` in the same folder as the script, or add it to PATH.
    *   Mac: `brew install ffmpeg`
    *   Linux: `sudo apt install ffmpeg`
2. **Run**:
    ```bash
    python RadiRec_GUI.py
    # or
    python3 RadiRec_GUI.py
    ```

## Feature Description

### Modes
*   **Record from URL**: Paste the program page URL (e.g., `https://radiko.jp/#!/ts/JORF/20260208000000`) to record.
    *   The full program length is taken from the program guide when available (falls back to 1 hour).
    *   **Time offset feature**: Enabling "Enable time offset" lets you cut out and record only "Y minutes" starting "X minutes" after the program start.
*   **Record by Date/Time**: Manually specify the station, start date/time, and recording duration (minutes) to record.

### Settings & Options
*   **Premium login**: Enter credentials when using radiko premium member features such as out-of-area listening or TimeFree.
*   **Filename pattern**: Specify the format of the saved filename.
    *   `{DATE}`: Date of the recording start (YYYYMMDD)
    *   `{TIME}`: Time of the recording start (HHMM)
    *   `{TITLE}`: Program title
    *   `{STATION}`: Station ID
    *   Note: When a time offset is used in URL recording, `{DATE}` and `{TIME}` reflect the **actual recording start time after the offset**.
*   **Chapters & cover art**: Recorded m4a files get chapter metadata from Radiko's public content API — the full intra-program event timeline (segments, guests, songs) when available, falling back to one chapter per program from the guide. The program's cover art (square image, landscape as fallback) is embedded as attached artwork when available. Both are optional checkboxes ("Embed chapter metadata" / "Embed cover art"). With "Split recording into separate files per program" enabled, the recording is split at **program boundaries** into one m4a file per program, named with the same filename pattern. Titles come from the API and are in Japanese.

### Languages
The GUI labels can be switched live via the "Language" dropdown (English / 日本語 — the original Japanese strings are preserved). Log messages and code comments remain in Japanese (the original language of the codebase). Adding another language only requires adding one dictionary entry to `LANGUAGES` in `RadiRec_GUI.py`.

## Author
 minolabo

## License
MIT License

Copyright (c) 2026 minolabo
Original Script (rec_radiko_ts.sh) Copyright (c) 2017-2026 uru