"""Small read-only SQL prompt over the warehouse. End each query with ; and type exit to quit."""
from pathlib import Path

import duckdb

con = duckdb.connect(str(Path(__file__).parent / "warehouse" / "westvalley.duckdb"), read_only=True)
print("Tables:", ", ".join(r[0] for r in con.execute("SHOW TABLES").fetchall()))
buffer = []
while True:
    try:
        line = input("...> " if buffer else "sql> ")
    except (EOFError, KeyboardInterrupt):
        break
    if not buffer and line.strip().lower() in ("exit", "quit"):
        break
    buffer.append(line)
    if line.rstrip().endswith(";"):
        try:
            con.sql("\n".join(buffer)).show(max_rows=100, max_width=200)
        except duckdb.Error as error:
            print(error)
        buffer = []
