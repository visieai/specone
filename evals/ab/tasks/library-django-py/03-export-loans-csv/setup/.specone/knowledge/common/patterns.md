# Patterns

How we do things here. One entry per pattern: reuse it; never add a second way.

## CSV downloads

- Use: `catalog/exports.py:13` (`csv_response(filename, columns, rows)`)
- Paths: `catalog/**`
- One view per export at `<things>/export/`; rows come from `catalog/serializers.py`. <!-- source: BOOK-EXPORT-AC01, updated: 2026-11-25 -->
