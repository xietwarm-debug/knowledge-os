"""Bounded deterministic scale probe; synthetic in-memory notes, not client performance."""
import hashlib
import json
import sqlite3
import time
from pathlib import Path
from uuid import uuid4
from verify_research import Candidate, build_index, retrieve

ROOT = Path(__file__).resolve().parents[1]


def run(size):
    started = time.perf_counter()
    candidates = [Candidate(str(uuid4()), f'合成主题 {i:06}', (f'别名 {i:06}',), ('D02',), f'r{i}') for i in range(size)]
    index = build_index(candidates)
    built = time.perf_counter() - started
    query = f'请解释别名 {size - 1:06}'
    started = time.perf_counter()
    hits = retrieve(query, index)
    retrieval = time.perf_counter() - started
    db = sqlite3.connect(':memory:')
    started = time.perf_counter()
    db.execute('CREATE VIRTUAL TABLE notes USING fts5(note_id, title, aliases, tokenize="unicode61")')
    db.executemany('INSERT INTO notes VALUES (?, ?, ?)', ((c.id, c.title, ' '.join(c.aliases)) for c in candidates))
    db.commit()
    fts_build = time.perf_counter() - started
    started = time.perf_counter()
    fts_hits = [row[0] for row in db.execute('SELECT note_id FROM notes WHERE notes MATCH ? LIMIT 5', (f'"{size - 1:06}"',))]
    fts_query = time.perf_counter() - started
    return {'synthetic_notes': size, 'index_build_seconds': round(built, 3),
            'substring_query_seconds': round(retrieval, 3), 'substring_exact_target': hits == [candidates[-1].id],
            'fts5_build_seconds': round(fts_build, 3), 'fts5_query_seconds': round(fts_query, 6),
            'fts5_exact_target': fts_hits == [candidates[-1].id],
            'note': 'In-memory generated title lookup only; no Markdown parsing, embeddings, Obsidian, sync or real corpus.'}


def main():
    print(json.dumps({'runs': [run(size) for size in (1000, 10000, 100000)]}, indent=2))


if __name__ == '__main__':
    main()
