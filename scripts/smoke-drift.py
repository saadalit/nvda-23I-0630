from pathlib import Path
import pandas as pd
from evidently import Report
from evidently.presets import DataDriftPreset

reference = pd.DataFrame({'feature': [float(i % 10) for i in range(200)]})
current = pd.DataFrame({'feature': [float(i % 10 + 20) for i in range(200)]})
result = Report([DataDriftPreset()]).run(reference_data=reference, current_data=current)
Path('reports').mkdir(exist_ok=True)
result.save_html('reports/drift-smoke.html')
print('PASS: Evidently synthetic drift report')
