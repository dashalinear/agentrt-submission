# Build and verify the defence materials

The [PowerPoint file](../presentation.pptx) contains 23 main slides, two backup slides, editable tables, three charts with embedded Excel workbooks and English speaker notes. The [PDF](../presentation.pdf) is ready to present. Allow 17–19 minutes for the main talk at 120–130 words per minute and another six minutes for the [demo](../demo_script.md). The demo execution time was measured. The speaking times are estimates.

## Check the supplied files

Set up the [Python environment](../README.md) and set `PYTHONPATH` to `src`. Run these commands from the repository root.

```text
python -m pip install -r defence/requirements.txt
python -m defence.slides
python -m defence.check
python scripts/check_report.py
```

[slides.py](slides.py) reads the current measurements and [speaker notes](notes.json). It generates the [talk script](../speaker_notes.md), [source map](../slide_source_map.md) and slide data. If you change the sample, review the numerical commentary in the notes, especially slides 15, 16 and 18, and update the report.

The checks compare slide text with the rendered PDF, tables and chart values with the prepared data, and speaker notes and references with the PowerPoint file. They also check page counts and question numbering. Opening and checking the supplied files requires no Node installation.

## Rebuild the presentation

First run `python -m experiments.make_report` to recompute the report from the verified measurements. Install the [report dependencies](../requirements-report.txt) and either Arial or DejaVu Sans. The original build used Node 24.24.0, `@oai/artifact-tool` 2.8.268 and LibreOffice in headless mode. If you have access to the npm package, run `npm install --prefix defence`. Its availability on external registries is unverified. Without it, you can still inspect the source tables, regenerate the report and its figures, verify the supplied deck and edit it in an office application.

```text
python -m defence.slides
node defence/build.mjs .build/author.pptx
python -m defence.chart_data .build/author.pptx presentation.pptx
soffice --headless --convert-to pdf --outdir . presentation.pptx
python -m defence.check
```

The original build environment can supply optional helpers through `SLIDE_HELPERS` for layout titles and formatted speaker notes. Without the helpers, the script uses text boxes and plain notes. Both modes use the same content, table and chart checks. The local verification covered PPTX import and LibreOffice rendering. Rehearse on the presentation machine if you plan to use Microsoft PowerPoint, which was unavailable for this check.
