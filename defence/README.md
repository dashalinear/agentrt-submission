# Present AgentRT in 15 minutes

Use slides 1–12 for the ten-minute talk. Start the [demo](../demo_script.md) at 10:00. End it by 14:00 and leave the last minute free. The [English script](../speaker_notes.md) gives time marks and optional cuts. The [evidence index](../slide_source_map.md) identifies every dataset. Slides 13–25 answer follow-up questions. The 25-slide [PowerPoint](../presentation.pptx) includes English notes, 18 editable tables and four charts with embedded Excel workbooks. A [light PDF](../presentation.pdf) is included.

Download the [HTML file](../AgentRT_Defense.html) before presenting. It contains all styles, script, notes and inline SVG. No network connection or special installation is necessary. Use the arrow keys to advance and go back. Home and End reach the first and last pages. Press **B** for the appendix and again to return. **N** shows or hides notes on the current screen, so close them before sharing that screen. **F** requests full screen and **P** opens printing. Hover over the chart data to see observations and counts. Use landscape print with no headers, footers or margins. The [dark PDF](../AgentRT_Defense_HTML.pdf) uses the same vector layout as the SVG renderer and does not depend on browser printing.

## Check the downloaded files

Follow [setup](../README.md), set `PYTHONPATH` to `src` and run the commands below from the repository root.

```text
python -m pip install -r requirements-report.txt
python -m pip install -r defence/requirements.txt
python -m defence.slides
python -m defence.check
python -m defence.check_web
node defence/check_player.mjs
python scripts/check_report.py
```

The Python checks inspect the PPTX, tables, chart series, notes, rendered PDF text, inline SVG, hover values and denominators, and compare the two slide sets with the source model. The optional Node command runs controller unit tests with mocked browser APIs. For a live check, open the HTML file on your presentation machine. Verify **F**, **N**, the chart on slide 10 and the printer preview. A browser can refuse full-screen requests. Use the PDF if the browser blocks local files or scales a printed page incorrectly.

## Rebuild

[slides.py](slides.py) reads the primary study in `results/verified/` and the separate model archives. [handouts.py](handouts.py) adds the script and evidence map. The original build used Node 24.24.0, `@oai/artifact-tool` 2.8.268 and LibreOffice. The HTML renderer uses ReportLab with Arial and Georgia, or the Linux fonts listed in [web.py](web.py). Use `npm install --prefix defence` if the presentation package is available to you. Its external availability has not been verified. Rebuilding the PowerPoint is the only task that requires this package.

```text
python -m experiments.make_report
python -m defence.slides
python -m defence.handouts
python -m defence.web
node defence/build.mjs .build/author.pptx
python -m defence.chart_data .build/author.pptx presentation.pptx
soffice --headless --convert-to pdf --outdir . presentation.pptx
python -m defence.check
python -m defence.check_web
node defence/check_player.mjs
```

The original environment provides optional helpers through `SLIDE_HELPERS` for layout titles and formatted speaker notes. The standalone fallback uses text boxes and plain notes. The checked export used LibreOffice. Native Microsoft PowerPoint and live browser rendering require a presentation-machine check. Review the narration and the numerical claims when changing datasets. Primary observations, later checks and archived Windows and Linux runs have different denominators.
