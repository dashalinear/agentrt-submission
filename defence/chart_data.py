"""Label the automatically embedded Excel ranges. Do not edit the slide XML or chart values."""
from io import BytesIO
from pathlib import Path
import sys
import zipfile
import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

SOURCES = [
    ('Policy','Completed jobs per virtual second. results/tables/current/policies.csv, jobs_per_v_s. Five seeds per policy, including drain time.'),
    ('Case','Median job duration in seconds. results/verified/recovery_runs.csv, total_time_s by case, 10 jobs per case.'),
    ('Window start (s)','Queued jobs. results/verified/load_timeseries.csv, queued_total for seed 11, mean per 5 virtual seconds.'),
    ('Window start (s)','Active steps. results/verified/load_timeseries.csv, active_total for seed 11, mean per 5 virtual seconds.'),
]


def author(blob,index):
    wb=openpyxl.load_workbook(BytesIO(blob))
    sheet=wb.active
    title,note=SOURCES[index]
    for i in range(1,sheet.max_column+1):
        if i%2:
            assert sheet.cell(1,i).value is None
            sheet.cell(1,i).value=title
        sheet.column_dimensions[get_column_letter(i)].width=22
    sheet.freeze_panes='A2'
    sheet.cell(sheet.max_row+2,1).value=note
    for row in sheet:
        for cell in row:
            if cell.value is None:
                continue
            # Keep the native chart cache decimal, avoiding a second float-formatting pass.
            if isinstance(cell.value,float):
                cell.value=str(cell.value)
                cell.data_type='n'
            cell.font=Font(name='Arial',size=12,bold=cell.row==1,color='FFFFFF' if cell.row==1 else '102D46')
            if cell.row==1:
                cell.fill=PatternFill('solid',fgColor='006F68')
    out=BytesIO()
    wb.save(out)
    return out.getvalue()


def build(src,dst):
    assert Path(src).resolve()!=Path(dst).resolve()
    i=0
    with zipfile.ZipFile(src) as z, zipfile.ZipFile(dst,'w') as result:
        for item in z.infolist():
            content=z.read(item)
            if item.filename.endswith('.xlsx'):
                content=author(content,i)
                i+=1
            result.writestr(item,content)
    assert i==len(SOURCES)


if __name__=='__main__':
    build(sys.argv[1],sys.argv[2])
