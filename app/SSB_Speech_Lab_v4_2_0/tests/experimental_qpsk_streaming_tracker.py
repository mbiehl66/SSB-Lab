# SPDX-License-Identifier: GPL-3.0-or-later
"""Test-compatibility import for the opt-in streaming QPSK module.

The implementation lives in pydigi_vendor.qpsk_tracking, not tests.
"""
from pydigi_vendor.qpsk_tracking import StreamingQPSKTracker

__all__ = ["StreamingQPSKTracker"]
