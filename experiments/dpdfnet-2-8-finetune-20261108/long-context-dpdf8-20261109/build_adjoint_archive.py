from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED,ZIP_STORED
import hashlib,json
root=Path(__file__).resolve().parent
out=Path('/mnt/data/SSB_DPDFNet8_Exact2s_BPTT_WRR_20261109.zip')
single=[
 'README_ADJOINT_BPTT_20261109.md','train_adjoint_two_second.py',
 'train_long8.py','long_mixtures.py','mixtures.py','prepare_parallel.py',
 'patch_onnx.py','recover.py','inspect_proto.py','verify_parity.py',
 'evaluate_wrr.py','score_asr.py','monitor_generalization.py','suppression_policy.py',
 'reports/ADJOINT_CONNECTED_BPTT_20261109.md',
 'tests/test_adjoint_bptt.py','tests/test_real_model_adjoint_parity.py',
 'data/manifest.json','models/recovered8.pt','models/stock8.onnx',
 'runs/adjoint_full_2s_stock_20261109/step0001.pt',
 'runs/adjoint_full_2s_stock_20261109/step0001.onnx',
 'runs/adjoint_full_2s_stock_20261109/metrics.json',
 'runs/adjoint_full_2s_stock_20261109/config.json',
 'runs/adjoint_full_2s_stock_20261109/wrr_comparison.json',
 'runs/adjoint_full_2s_stock_20261109/wrr_fresh40/summary.json',
 'runs/fresh_v2_stock/summary.json',
]
files=[root/p for p in single]
for directory in ['DPDFNet-main/onnx_model','DPDFNet-main/model',
                  'eval/fresh_dev_clean_40',
                  'runs/adjoint_full_2s_stock_20261109/wrr_fresh40/observations',
                  'runs/fresh_v2_stock/observations',
                  'runs/adjoint_full_2s_stock_20261109/wrr_fresh40/audio']:
 files+=list((root/directory).rglob('*'))
files=[f for f in dict.fromkeys(files) if f.is_file() and '__pycache__' not in str(f) and f.suffix not in ('.pyc','.pyo')]
for f in files:
 if not f.exists():raise FileNotFoundError(f)
with ZipFile(out,'w',compression=ZIP_DEFLATED,compresslevel=4,allowZip64=True) as z:
 for f in sorted(files):
  z.write(f,arcname=str(f.relative_to(root)))
with ZipFile(out) as z:
 assert z.testzip() is None
 n=len(z.namelist())
sha=hashlib.sha256(out.read_bytes()).hexdigest()
print(json.dumps({'archive':str(out),'files':n,'bytes':out.stat().st_size,'sha256':sha}))