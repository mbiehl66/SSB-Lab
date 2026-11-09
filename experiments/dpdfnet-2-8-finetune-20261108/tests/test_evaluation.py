import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from score_asr import edits
from make_evaluation import SNRS, PRIOR


def test_edit_breakdown():
    assert edits('A B C', 'A X C') == {'N': 3, 'S': 1, 'D': 0, 'I': 0}
    assert edits('A B C', 'A C') == {'N': 3, 'S': 0, 'D': 1, 'I': 0}
    assert edits('A B C', 'A X B C') == {'N': 3, 'S': 0, 'D': 0, 'I': 1}
    assert edits('A B', 'A B') == {'N': 2, 'S': 0, 'D': 0, 'I': 0}


def test_eval_snr_grid():
    assert SNRS == (-10, -5, 0, 5, 10)
    assert len(PRIOR) == 16