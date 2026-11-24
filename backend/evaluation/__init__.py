"""Offline accuracy evaluation for Scanora report extraction.

This package is deliberately isolated from the production pipeline:

* it never imports the Gemini client, so no network or API key is used;
* it scores synthetic fixtures and mocked model outputs only;
* it changes no production schema, prompt, endpoint, or UI behaviour.

See ``evaluation/README.md`` for the dataset format, metric definitions, and
known limitations.
"""
