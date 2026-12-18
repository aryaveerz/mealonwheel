"""Test-suite environment guard.

Integration and stress tests must use the self-contained local signed-URL
storage adapter, even when the developer .env enables Supabase Storage for
runtime. Supabase Storage is covered by explicit provider tests.
"""

from __future__ import annotations

import os

os.environ["STORAGE_PROVIDER"] = "local"
os.environ["EMAIL_PROVIDER"] = "console"
