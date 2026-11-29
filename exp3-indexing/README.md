# Experiment 3: Indexing and writes

Owner: Stanislav Rayevskiy

This benchmark compares **InnoDB, Aria, and MyRocks** (called **ROCKSDB** in MariaDB) on equivalent event-log tables. The saved run covers 10,000, 100,000, and 1,000,000 rows with one and four insert writers. It measures insert throughput, average primary-key lookup latency, average secondary-index range latency, and estimated table and index size.

## Run the experiment

Use Docker Desktop or Docker Engine with Compose, Python, and a Jupyter notebook editor. The saved run used MariaDB **11.4.13** and Python **3.14.6**. Quarto is needed to export the notebook to HTML.

Run these commands from **exp3-indexing**:

```powershell
docker compose -f compose.yaml up -d --build --wait db
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Open **Experiment3.ipynb** and select the **.venv** Python interpreter as its kernel. On macOS or Linux, it is at **.venv/bin/python**. Run the notebook from top to bottom. The notebook creates the tables, generates and loads the synthetic event rows, runs the timed lookups, and drops its test tables.

This Compose project is named **group7-exp3**. Its local MariaDB connection is **127.0.0.1:3308**, database **experiment3**, user **benchmark**. The notebook and Compose file use the same built-in lab password. The image includes **init.sql**, which creates the MyRocks flush procedure and grants the benchmark user permission to call it when MariaDB initializes a fresh volume.

To export the saved notebook outputs:

```powershell
quarto render Experiment3.ipynb
```

The interactive chart loads Plotly.js from its CDN. Stop the experiment server with **docker compose -f compose.yaml stop db**.

## Results

- **Experiment3.ipynb** contains the saved measurements, chart, and hypothesis comparisons.
- **results/benchmark.csv** contains the same 18 saved measurements in machine-readable form. The insert, point, and range columns are in rows per second and milliseconds, respectively.
- **estimated_table_index_bytes** comes from MariaDB table and index statistics. The notebook flushes MyRocks and analyzes the table before reading its estimate.

Each dataset-size, writer-count, and engine combination was run once. A point lookup returns one row and a range lookup returns 25. The insert timing includes opening the writer connections.
