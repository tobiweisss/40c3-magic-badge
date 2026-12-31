"""Shared by all tests. Being here, without an __init__.py next to it, this file puts tests/ on the import path, so tests
in the folders below import the shared helpers (show_helpers.py, golden.py) by their plain names. The folders below are
packages (they have an __init__.py), so two test files may have the same name in different folders."""
