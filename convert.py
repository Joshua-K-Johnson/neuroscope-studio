#!/usr/bin/env python3
"""Compatibility entrypoint for the typed, metadata-preserving local converter.

Use: python -m neuroscope convert INPUT --output OUTPUT.json --metadata '{...}'
Legacy untyped/default-250-Hz conversion is intentionally removed.
"""
import sys
from neuroscope.__main__ import main

if __name__ == '__main__':
    sys.argv.insert(1, 'convert')
    main()
