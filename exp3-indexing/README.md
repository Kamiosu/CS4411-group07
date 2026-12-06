# Experiment 3: Indexing and writes

Owner: Stanislav Rayevskiy

This benchmark compares **InnoDB, Aria, and MyRocks** (called **ROCKSDB** in MariaDB) on equivalent event-log tables. The saved run covers 10,000, 100,000, and 1,000,000 rows with one and four insert writers. It measures insert throughput, average primary-key lookup latency, average secondary-index range latency, and estimated table and index size.

## Run the experiment

Use Docker Desktop or Docker Engine with Compose, Python, and a Jupyter notebook editor. The saved run used MariaDB **12.3.4** and Python **3.14.10**. Quarto is needed to export the notebook to HTML.

Start the shared MariaDB service using the [root setup instructions](../README.md#the-shared-servers).
Then run these commands from **exp3-indexing** to set up Python.

```powershell
py -3.14.10 -m venv ..\.venv
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Open **Experiment3.ipynb** and select the **.venv** Python interpreter as its kernel. On macOS or Linux, it is at **.venv/bin/python**. Run the notebook from top to bottom. The notebook creates the tables, generates and loads the synthetic event rows, runs the timed lookups, and drops its test tables.

This Compose project is named **group7**. Its local MariaDB connection is **127.0.0.1:3306**, database **experiment3**, user **benchmark**. The notebook and `init.sql` use the same built-in lab password. The image includes **init.sql**, which creates the MyRocks flush procedure and grants the benchmark user permission to call it when MariaDB initializes a fresh volume.

To export the saved notebook outputs:

```powershell
quarto render Experiment3.ipynb
```

The interactive chart loads Plotly.js from its CDN.

## Benchmark Environment Information
| Component | Specification |
|---|---|
| CPU | Intel Core i5-9400 at 2.90 GHz, 6 cores and 6 threads |
| Host RAM | 15.9 GiB |
| Docker resources | 6 CPUs and approximately 7.7 GiB RAM |
| Database storage | Docker named volume on a Western Digital SATA SSD |
| OS and runtime | Windows 11 Home with Docker Desktop on WSL 2 |
| Database and client versions for saved results | MariaDB 11.4.13 and Python 3.14.6 |

## Results

- **Experiment3.ipynb** contains the saved measurements, chart, and hypothesis comparisons.
- **results/benchmark.csv** contains the same 18 saved measurements in machine-readable form. The insert, point, and range columns are in rows per second and milliseconds, respectively.
- **estimated_table_index_bytes** comes from MariaDB table and index statistics. The notebook flushes MyRocks and analyzes the table before reading its estimate.

Each dataset-size, writer-count, and engine combination was run once. A point lookup returns one row and a range lookup returns 25. The insert timing includes opening the writer connections.
