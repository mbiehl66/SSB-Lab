#!/usr/bin/env python3
"""Reproducible local ASR evaluation for SSB Speech Lab experiments.

`faster-whisper` is an optional runtime dependency. Its model weights are
not included in the project package; use install_asr.command on an
Internet-connected computer to download them to this project folder.

Compare *the same references* and *the same recognition settings* for each
variant. Automated clean-ASR references are proxies, NOT human-validated WER.
"""
from __future__ import annotations
import argparse
import csv
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

AUDIO_COLUMNS = ("original_wav", "frontend_wav", "stock_wav", "pilot_wav")
REFERENCE_COLUMN = "clean_wav"


def words(text: str) -> list[str]:
    return re.findall(r"[\w]+(?:'[\w]+)?", text.casefold().replace('’', "'"), flags=re.UNICODE)


def edit_distance(a: list[str], b: list[str]) -> int:
    prev = list(range(len(b)+1))
    for i, x in enumerate(a, 1):
        cur = [i] + [0]*len(b)
        for j,y in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j-1] + 1, prev[j-1] + (x != y))
        prev = cur
    return prev[-1]


def score(reference: str, recognized: str) -> dict:
    r, h = words(reference), words(recognized)
    if not r:
        return {'n_ref_words': 0, 'n_edits': None, 'wer_pct': None, 'word_accuracy_pct': None}
    n = edit_distance(r, h)
    return {'n_ref_words': len(r), 'n_edits': n, 'wer_pct': 100*n/len(r),
            'word_accuracy_pct': 100*(1 - n/len(r))}


def relative_accuracy(accuracy, frontend_accuracy):
    """100 means identical to front-end baseline; may exceed 100.

    Word accuracy as 1 - WER can be negative for hallucination-heavy speech.
    Negative/zero baseline makes a ratio misleading; report undefined.
    """
    if accuracy is None or frontend_accuracy is None or frontend_accuracy <= 0:
        return None
    return accuracy/frontend_accuracy*100


def write_csv(path: Path, rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise ValueError('No rows to write')
    cols = list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader(); w.writerows(rows)


class Recognizer:
    def __init__(self, model_dir: Path, model_name: str='base.en',
                 device: str='cpu', compute_type: str='int8',
                 offline: bool=True, beam_size: int=5):
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError('ASR package not installed. Run install_asr.command first.') from exc
        self.beam_size=beam_size
        self.model = WhisperModel(model_name, device=device, compute_type=compute_type,
                                  download_root=str(model_dir), local_files_only=offline)

    def __call__(self, path: Path):
        segments, _ = self.model.transcribe(str(path), language='en', task='transcribe',
                                             beam_size=self.beam_size, temperature=0,
                                             condition_on_previous_text=False,
                                             vad_filter=False)
        return ' '.join(seg.text.strip() for seg in segments).strip()


def evaluate_manifest(manifest: Path, recognize, *, skip_non_test: bool=True):
    """Return transcripts and scoring; does not invent a front-end output.

    Only calculate baseline-relative figures when `frontend_wav` is present.
    For missing ground truth, the clean-audio ASR serves as *pseudo-reference*.
    """
    with manifest.open(encoding='utf-8-sig', newline='') as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames or 'clip_id' not in reader.fieldnames:
            raise ValueError('Manifest must contain clip_id')
        rows=list(reader)
    if len({r['clip_id'] for r in rows}) != len(rows):
        raise ValueError('Duplicate clip_id values')
    cache = {}
    transcripts=[]; detail=[]
    for src in rows:
        if skip_non_test and src.get('split','').strip().lower() in ('train','training','val','validation'):
            continue
        clip_id=src['clip_id']
        if not clip_id.strip():raise ValueError('Missing clip_id')
        def transcribe(col):
            value=(src.get(col) or '').strip()
            if not value:return ''
            path=(manifest.parent / value).resolve()
            if not path.is_file():raise FileNotFoundError(f'{clip_id} {col}: {path}')
            if path not in cache:
                cache[path]=recognize(path)
            return cache[path]
        is_human=bool((src.get('reference_text') or '').strip())
        reference=src['reference_text'].strip() if is_human else transcribe('clean_wav')
        if not reference.strip():
            raise ValueError(f'{clip_id}: No reference transcript: add reference_text or clean_wav')
        ref_kind='human' if is_human else 'clean_asr'
        text={'clip_id':clip_id,'reference_kind':ref_kind,'reference_text':reference}
        result={'clip_id':clip_id,'speaker_id':src.get('speaker_id',''),
                'snr_db':src.get('snr_db',''), 'reference_kind':ref_kind}
        for name in AUDIO_COLUMNS:
            base=name.removesuffix('_wav')
            text[base+'_asr'] = transcribe(name)
            if (src.get(name) or '').strip():
                result.update({f'{base}_{k}':v for k,v in score(reference,text[base+'_asr']).items()})
        baseline=result.get('frontend_word_accuracy_pct')
        for name in ('original','stock','pilot'):
            accuracy=result.get(f'{name}_word_accuracy_pct')
            result[f'{name}_asr_vs_frontend_pct']=relative_accuracy(accuracy,baseline)
            result[f'{name}_asr_change_pp']=(accuracy-baseline
                            if accuracy is not None and baseline is not None else None)
        transcripts.append(text);detail.append(result)
    return transcripts,detail


def summary_by_snr(rows):
    groups=defaultdict(list)
    for row in rows:
        groups['ALL'].append(row)
        groups[row.get('snr_db') or 'unknown'].append(row)
    out=[]
    for snr,items in sorted(groups.items(),key=lambda x:(x[0]!='ALL',x[0])):
        z={'snr_db':snr,'n_clips':len(items),'n_speakers':len({x['speaker_id'] for x in items})}
        fields=sorted(set().union(*(item.keys() for item in items)))
        for field in fields:
            if not (field.endswith('pct') or field.endswith('_pp')):continue
            vals=[float(item[field]) for item in items if item.get(field) is not None]
            z[field+'_mean']=sum(vals)/len(vals) if vals else None
            z[field+'_n']=len(vals)
        out.append(z)
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest',type=Path,help='CSV with clip_id, clean_wav or reference_text, and variant WAV paths')
    p.add_argument('--model',default='base.en',help='Fixed model for ALL variants (default: base.en)')
    p.add_argument('--model-dir',type=Path,default=Path(__file__).resolve().parent/'models')
    p.add_argument('--device',default='cpu')
    p.add_argument('--compute-type',default='int8')
    p.add_argument('--beam-size',type=int,default=5)
    p.add_argument('--allow-download',action='store_true',help='May download missing weights, requiring network')
    p.add_argument('--out',type=Path,default=Path('results/asr'))
    args=p.parse_args()
    r=Recognizer(args.model_dir,args.model,args.device,args.compute_type,
                 offline=not args.allow_download,beam_size=args.beam_size)
    raw,detail=evaluate_manifest(args.manifest,r)
    output=args.out.resolve()
    write_csv(output/'asr_transcripts.csv',raw)
    write_csv(output/'asr_per_clip.csv',detail)
    write_csv(output/'asr_by_snr.csv',summary_by_snr(detail))
    print(f'ASR evaluation complete: {len(detail)} clips; model={args.model}')
    print(f'ASR files: {output}')
    print('Note: clean-ASR references are pseudo-references unless reference_kind=human.')
    print('Noise metrics must be measured separately on aligned audio using the supplied noise script.')

if __name__=='__main__':main()
