"""Run a file of SQL on the Databricks SQL warehouse and print each result."""

import json
import os
import sys
import time
import urllib.request
from pathlib import Path


def call(path: str, body: dict | None = None) -> dict:
    request = urllib.request.Request(
        os.environ["DATABRICKS_HOST"].strip().rstrip("/") + path,
        data=json.dumps(body).encode() if body else None,
        headers={
            "Authorization": f"Bearer {os.environ['DATABRICKS_TOKEN'].strip()}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request) as response:
        return json.load(response)


def run(sql: str, warehouse: str) -> None:
    body = {"statement": sql, "warehouse_id": warehouse, "wait_timeout": "50s"}
    result = call("/api/2.0/sql/statements", body)
    while result["status"]["state"] in ("PENDING", "RUNNING"):
        time.sleep(3)
        result = call(f"/api/2.0/sql/statements/{result['statement_id']}")
    if result["status"]["state"] != "SUCCEEDED":
        sys.exit(json.dumps(result["status"], indent=2))
    print(" | ".join(c["name"] for c in result["manifest"]["schema"]["columns"]))
    for row in result.get("result", {}).get("data_array", []):
        print(" | ".join("" if value is None else value for value in row))
    print()


def main() -> None:
    warehouse = call("/api/2.0/sql/warehouses")["warehouses"][0]["id"]
    for sql in Path(sys.argv[1]).read_text().split(";"):
        if sql.strip():
            print(sql.strip().splitlines()[0])
            run(sql, warehouse)


if __name__ == "__main__":
    main()
